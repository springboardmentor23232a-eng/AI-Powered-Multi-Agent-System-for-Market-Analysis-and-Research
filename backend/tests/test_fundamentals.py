"""Ratio formulas and the Fundamental Analysis Agent, checked against hand calculations."""

from datetime import date

import pytest

from app.agents.fundamental_agent import (
    FundamentalAgentError,
    FundamentalAnalysisAgent,
    FundamentalInterpretation,
    find_ungrounded_numbers,
    rule_based_interpretation,
)
from app.agents.llm import LLMError
from app.fundamentals import ratios as r
from app.fundamentals.analysis import PeerSnapshot, classify_trend, compare_with_peers, compute_fundamental_metrics
from app.market_data.markets import Market
from tests.fakes import FakeProvider

# ---------------- ratio formulas ----------------


def test_basic_ratios():
    assert r.gross_margin(400, 1000) == pytest.approx(0.4)
    assert r.operating_margin(150, 1000) == pytest.approx(0.15)
    assert r.net_margin(100, 1000) == pytest.approx(0.1)
    assert r.return_on_equity(100, 500) == pytest.approx(0.2)
    assert r.return_on_assets(100, 2000) == pytest.approx(0.05)
    assert r.debt_to_equity(250, 500) == pytest.approx(0.5)
    assert r.current_ratio(360, 240) == pytest.approx(1.5)
    assert r.interest_coverage(200, -10) == pytest.approx(20)
    assert r.interest_coverage(200, 10) == pytest.approx(20)
    assert r.free_cash_flow(150, -50) == pytest.approx(100)
    assert r.free_cash_flow(150, 50) == pytest.approx(100)
    assert r.earnings_per_share(100, 1000) == pytest.approx(0.1)
    assert r.book_value_per_share(500, 1000) == pytest.approx(0.5)
    assert r.price_to_earnings(50, 0.1) == pytest.approx(500)
    assert r.price_to_book(50, 0.5) == pytest.approx(100)


def test_growth_and_cagr():
    assert r.growth_rate(110, 100) == pytest.approx(0.10)
    assert r.growth_rate(-5, -10) == pytest.approx(0.5)  # loss narrowed
    assert r.growth_rate(5, 0) is None
    assert r.cagr(100, 121, 2) == pytest.approx(0.10)
    assert r.cagr(-100, 121, 2) is None


def test_ratios_return_none_when_not_meaningful():
    assert r.price_to_earnings(50, -1) is None
    assert r.price_to_earnings(50, 0) is None
    assert r.price_to_book(50, -2) is None
    assert r.return_on_equity(100, -50) is None
    assert r.debt_to_equity(100, 0) is None
    assert r.net_margin(10, 0) is None
    assert r.net_margin(None, 100) is None
    assert r.safe_div(1, 0) is None


def test_classify_trend():
    assert classify_trend([0.1, 0.05]) == "growing"
    assert classify_trend([-0.1, -0.2]) == "declining"
    assert classify_trend([0.01, -0.01]) == "stable"
    assert classify_trend([0.1, -0.1]) == "mixed"
    assert classify_trend([None]) == "insufficient_data"


# ---------------- metrics from statements ----------------


def _acme_metrics():
    p = FakeProvider()
    return compute_fundamental_metrics(
        p.get_profile("ACME", Market.NASDAQ), p.get_financials("ACME", Market.NASDAQ), today=date(2025, 6, 30)
    )


def test_metrics_match_hand_calculation():
    m = _acme_metrics()
    assert m.latest_period == "2024-12-31" and len(m.years) == 3
    y = m.latest
    assert y.gross_margin == pytest.approx(0.5)
    assert y.operating_margin == pytest.approx(0.2)
    assert y.net_margin == pytest.approx(0.1)
    assert y.roe == pytest.approx(0.2)
    assert y.roa == pytest.approx(100 / 1200)
    assert y.debt_to_equity == pytest.approx(0.5)
    assert y.current_ratio == pytest.approx(1.5)
    assert y.interest_coverage == pytest.approx(20)  # EBIT falls back to operating income 200 / |-10|
    assert y.free_cash_flow == pytest.approx(100)
    assert y.revenue_growth == pytest.approx(1000 / 900 - 1)
    assert m.growth.revenue_trend == "growing"
    # CAGR over 2022-12-31 -> 2024-12-31 (731 days)
    assert m.growth.revenue_cagr == pytest.approx((1000 / 800) ** (365.25 / 731) - 1)
    v = m.valuation
    assert v.eps == pytest.approx(0.10)
    assert v.pe_ratio == pytest.approx(500)
    assert v.book_value_per_share == pytest.approx(0.5)
    assert v.pb_ratio == pytest.approx(100)
    assert not [i for i in m.issues if i.severity == "warning"]


def test_missing_items_are_flagged():
    p = FakeProvider()
    m = compute_fundamental_metrics(
        p.get_profile("RELIANCE", Market.NSE), p.get_financials("RELIANCE", Market.NSE), today=date(2025, 12, 1)
    )
    fields = {i.field for i in m.issues}
    assert {"gross_profit", "current_assets", "interest_expense", "history", "latest_period"} <= fields
    assert m.latest.gross_margin is None and m.latest.current_ratio is None
    assert m.growth.revenue_trend == "insufficient_data"


def test_currency_mismatch_blocks_valuation():
    p = FakeProvider()
    profile = p.get_profile("ACME", Market.NASDAQ).model_copy(update={"financial_currency": "INR"})
    m = compute_fundamental_metrics(profile, p.get_financials("ACME", Market.NASDAQ), today=date(2025, 6, 30))
    assert m.valuation.pe_ratio is None and m.valuation.pb_ratio is None
    assert any(i.field == "currency" for i in m.issues)


def test_peer_comparison_positions():
    company = PeerSnapshot(ticker="A", market="NASDAQ", name="A", pe_ratio=20, roe=0.30, debt_to_equity=0.5)
    peers = [
        PeerSnapshot(ticker="B", market="NASDAQ", name="B", pe_ratio=10, roe=0.10, debt_to_equity=0.5),
        PeerSnapshot(ticker="C", market="NASDAQ", name="C", pe_ratio=30, roe=0.20, debt_to_equity=0.52),
    ]
    comp = {c.metric: c for c in compare_with_peers(company, peers).comparisons}
    assert comp["pe_ratio"].peer_median == 20 and comp["pe_ratio"].position == "in_line"
    assert comp["roe"].position == "above"
    assert comp["debt_to_equity"].position == "in_line"
    assert comp["pb_ratio"].position == "unavailable"


# ---------------- agent ----------------


def test_agent_rule_based_end_to_end():
    out = FundamentalAnalysisAgent(FakeProvider(), llm=None).run("ACME", Market.NASDAQ)
    assert out.generated_by == "rule-based"
    assert out.metrics.latest.roe == pytest.approx(0.2)
    assert [p.ticker for p in out.peer_comparison.peers] == []  # no default peers in the fake data's sector list exist
    assert out.interpretation.overall_assessment in {"strong", "moderate"}
    assert {s.source_type for s in out.sources} == {"company_profile", "financial_statements"}


def test_agent_with_requested_peers():
    out = FundamentalAnalysisAgent(FakeProvider(), llm=None).run("ACME", Market.NASDAQ, peers=["PEER1", "MISSING"])
    assert [p.ticker for p in out.peer_comparison.peers] == ["PEER1"]
    assert any("MISSING" in g for g in out.interpretation.data_gaps)
    roe = next(c for c in out.peer_comparison.comparisons if c.metric == "roe")
    assert roe.peer_median == pytest.approx(55 / 440)


def test_agent_unknown_ticker_raises():
    with pytest.raises(FundamentalAgentError):
        FundamentalAnalysisAgent(FakeProvider(), llm=None).run("NOPE", Market.NASDAQ)


def test_insufficient_data_interpretation():
    m = _acme_metrics()
    m.years[-1].net_income = None
    assert rule_based_interpretation(m, None).overall_assessment == "insufficient_data"


class _FakeLLM:
    model_name = "fake-gemini"

    def __init__(self, text_number="20.0%", fail=False):
        self.text_number, self.fail, self.prompts = text_number, fail, []

    def generate(self, system, prompt, schema):
        self.prompts.append(prompt)
        if self.fail:
            raise LLMError("quota exceeded")
        return schema(
            summary=f"ROE is {self.text_number} and net margin 10.0%.",
            revenue_and_earnings="Revenue grew 11.1%.", profitability="Fine.", financial_stability="Fine.",
            valuation="P/E 500.00x.", historical_performance="Up.", peer_comparison="None.",
            strengths=[], concerns=[], data_gaps=[], overall_assessment="strong", confidence="high",
        )


def test_agent_uses_llm_and_checks_grounding():
    llm = _FakeLLM()
    out = FundamentalAnalysisAgent(FakeProvider(), llm=llm).run("ACME", Market.NASDAQ)
    assert out.generated_by == "gemini:fake-gemini"
    assert out.ungrounded_numbers == []
    assert '"roe": 0.2' in llm.prompts[0]  # the model receives the computed metrics

    out2 = FundamentalAnalysisAgent(FakeProvider(), llm=_FakeLLM(text_number="37.4%")).run("ACME", Market.NASDAQ)
    assert out2.ungrounded_numbers == ["37.4"]


def test_agent_falls_back_when_llm_fails():
    out = FundamentalAnalysisAgent(FakeProvider(), llm=_FakeLLM(fail=True)).run("ACME", Market.NASDAQ)
    assert out.generated_by == "rule-based"
    assert "quota exceeded" in out.llm_error


def test_grounding_ignores_years_and_small_counts():
    m = _acme_metrics()
    assert find_ungrounded_numbers("In 2024, over 3 years, net margin was 10.0%", m, None) == []


def test_interpretation_schema_is_flat():
    # Gemini's response_schema doesn't accept free-form dicts; keep every field a str, list[str] or enum
    for name, field in FundamentalInterpretation.model_fields.items():
        assert field.annotation is not dict, name
