"""Fixes from a live "Full analysis of INFY, NSE, 6 months" report:
1 one disagreement count everywhere, 2 revenue trend rule, 3 window labels on volatility and drawdown,
4 P/E and P/B converted at an exchange rate for cross-listed shares, 5 a reason instead of a blank peer change."""

import json

import pytest

from app.fundamentals.analysis import classify_trend, compute_fundamental_metrics, metrics_with_fx
from app.market_data.fx import FxRate, get_fx
from app.market_data.markets import AnalysisPeriod, Market
from app.risk.drawdown import history_window_label
from app.risk.text import disagreement_text
from app.technicals import comparison
from app.workflow.windows import dd_window, tech_window
from tests import fakes
from tests.fakes import FakeProvider
from tests.test_supervisor import by_step, demo, run_task, start, steps_of  # noqa: F401  (demo is a fixture)

# An Infosys-like company: shares trade on NSE in INR, statements are in USD (as Yahoo serves INFY.NS)
# revenue rises every year (growth 1.9%, 3.9%, 4.6%); net income goes up and down
XLIST = {
    "name": "Crosslist Infotech",
    "sector": "Technology",
    "price": 1600.0,
    "shares": 4.15e9,
    "currency": "INR",
    "financial_currency": "USD",
    "years": {
        # revenue, gross_profit, op_income, net_income, equity, debt, assets, liabilities, cur_assets, cur_liab, interest, ocf, capex, eps
        "2022-03-31": (18.21e9, 5.5e9, 4.3e9, 2.96e9, 10.0e9, 0.8e9, 18.0e9, 8.0e9, 10.0e9, 4.5e9, -0.03e9, 3.0e9, -0.3e9, 0.70),
        "2023-03-31": (18.56e9, 5.4e9, 3.9e9, 3.17e9, 10.5e9, 0.9e9, 18.5e9, 8.0e9, 10.2e9, 4.6e9, -0.03e9, 3.1e9, -0.3e9, 0.75),
        "2024-03-31": (19.28e9, 5.7e9, 4.0e9, 3.08e9, 11.0e9, 0.9e9, 19.0e9, 8.0e9, 10.5e9, 4.7e9, -0.04e9, 3.4e9, -0.3e9, 0.74),
        "2025-03-31": (20.16e9, 6.0e9, 4.2e9, 3.20e9, 11.5e9, 1.0e9, 19.8e9, 8.3e9, 11.0e9, 4.8e9, -0.04e9, 3.6e9, -0.3e9, 0.77),
    },
}


@pytest.fixture
def xlist(monkeypatch):
    monkeypatch.setitem(fakes.COMPANIES, ("XLIST", Market.NSE), XLIST)
    monkeypatch.setattr(FakeProvider, "fx_error", None)
    yield


def _out(task, agent):
    r = next(x for x in task["agent_results"] if x["agent_name"] == agent)
    o = r["output_json"]
    return json.loads(o) if isinstance(o, str) else o


def _fx(rate=85.0, base="USD", quote="INR"):
    return FakeProvider().get_fx_rate(base, quote) if (base, quote) == ("USD", "INR") and rate == 85.0 else FxRate(
        base=base, quote=quote, rate=rate, date="2025-06-30", symbol=f"{base}{quote}=X", provider="Fake provider",
        source=FakeProvider().get_fx_rate("USD", "INR").source)


# ---------- 1. one disagreement count everywhere

def test_disagreement_text_counts_agents_and_supervisor_checks_apart():
    assert disagreement_text(6) == "6 disagreements between agents"
    assert disagreement_text(6, 1) == "6 disagreements between agents + 1 Supervisor check"
    assert disagreement_text(1, 2) == "1 disagreement between agents + 2 Supervisor checks"
    assert disagreement_text(0) == "No disagreements between agents"


@pytest.mark.parametrize("simulate", [None, {"news": "fail_always"}])
def test_the_same_disagreement_count_appears_everywhere(auth_client, demo, simulate):  # noqa: F811
    tid, steps = run_task(auth_client, **({"simulate": simulate} if simulate else {}))
    task = auth_client.get(f"/api/research/{tid}").json()
    md = auth_client.get(f"/api/research/{tid}/report.md").text
    sup = len(steps["supervisor_conflicts"])
    risk = _out(task, "risk_analysis")
    agents = len(risk["conflicts"]["conflicts"]) if risk and risk.get("conflicts") else 0
    expected = disagreement_text(agents, sup)

    summary = md[md.index("## Executive summary"):md.index("## Company overview")]
    conflicts = md[md.index("## Conflicting findings"):]
    assert expected in summary  # executive summary
    if agents or sup:
        assert f"{expected}; each is listed with both sides." in conflicts  # conflicts section
    if risk:
        rel = next(r for r in risk["reliability"]["rows"] if r["factor"] == "Agreement between agents")
        assert rel["reason"] == disagreement_text(agents)  # reliability reason: the agents' count, the same number
        if agents:
            assert risk["conflicts"]["summary"].startswith(disagreement_text(agents))  # Risk header text
        titles = [t["title"] for t in risk["top_risks"] if "disagree" in t["title"]]
        assert titles in ([], [disagreement_text(agents)])  # Top risks show the total, not only the medium ones
    # no other count of disagreements anywhere in the report
    import re
    counts = {int(m) for m in re.findall(r"(\d+) disagreements? between agents", md)}
    assert counts <= {agents}


def test_top_risk_shows_the_total_not_only_the_medium_ones():
    from types import SimpleNamespace

    from app.agents import risk_agent
    src = open(risk_agent.__file__, encoding="utf-8").read()
    assert "disagreement_text(len(conflicts))" in src  # the title counts every conflict
    low_and_medium = [SimpleNamespace(severity="low")] * 2 + [SimpleNamespace(severity="medium")] * 4
    assert disagreement_text(len(low_and_medium)) == "6 disagreements between agents"


# ---------- 2. revenue trend

def test_revenue_rising_every_year_is_growing_even_with_small_growth():
    assert classify_trend([0.019, 0.039, 0.046]) == "growing"
    assert classify_trend([-0.03, -0.01]) == "declining"
    assert classify_trend([0.01, -0.01]) == "stable"
    assert classify_trend([0.1, -0.1]) == "mixed"


def test_infy_revenue_levels_give_a_growing_trend_judged_apart_from_net_income(xlist):
    p = FakeProvider()
    m = compute_fundamental_metrics(p.get_profile("XLIST", Market.NSE), p.get_financials("XLIST", Market.NSE), fx=_fx())
    growth = [round(y.revenue_growth, 3) for y in m.years[1:]]
    assert growth == [0.019, 0.039, 0.046]
    assert m.growth.revenue_trend == "growing"
    assert m.growth.earnings_trend == "mixed"  # net income up, down, up: judged on its own


# ---------- 3. window labels

def test_window_label_words():
    assert history_window_label("2021-12-30", "2026-12-30") == "5-year history"
    assert history_window_label("2026-06-30", "2026-12-30") == "6-month history"
    assert tech_window({"period": "6M"}) == "6M window"
    assert dd_window({"underwater": {"dates": ["2021-12-30", "2026-12-30"]}}) == "5-year history"  # older stored results


def test_every_volatility_and_drawdown_names_its_window(auth_client):
    tid, _ = run_task(auth_client, period="6M")
    md = auth_client.get(f"/api/research/{tid}/report.md").text
    assert "Max drawdown (6M window)" in md and "Volatility, annualised (6M window)" in md  # technical table
    risk = md[md.index("## Risk assessment"):md.index("## Conflicting findings")]
    assert "-year history)" in risk and "(1 year)" in risk  # risk drawdown and volatility
    import io

    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(auth_client.get(f"/api/research/{tid}/report.xlsx").content))
    tech = {row[1].value for row in wb["Technical"].iter_rows(min_row=2)}
    assert "Max drawdown (6M window)" in tech and "Volatility, annualised (6M window)" in tech
    rk = {row[1].value for row in wb["Risk"].iter_rows(min_row=2)}
    assert "Volatility (1 year)" in rk and any(str(k).startswith("Maximum drawdown (") for k in rk)
    assert auth_client.get(f"/api/research/{tid}/report.pdf").status_code == 200


# ---------- 4. P/E and P/B across currencies

def test_pe_and_pb_are_converted_at_the_exchange_rate(xlist):
    p = FakeProvider()
    profile, fin = p.get_profile("XLIST", Market.NSE), p.get_financials("XLIST", Market.NSE)
    m, sources = metrics_with_fx(p, profile, fin)
    v = m.valuation
    assert v.fx_rate == 85.0 and v.fx_pair == "USD/INR" and v.eps_reported == pytest.approx(0.77)
    assert v.eps == pytest.approx(0.77 * 85.0)
    assert v.pe_ratio == pytest.approx(1600.0 / (0.77 * 85.0), rel=1e-3)
    assert v.pb_ratio == pytest.approx(1600.0 / (11.5e9 / 4.15e9 * 85.0), rel=1e-3)
    assert v.basis == "Calculated - converted at 1 USD = 85.00 INR (Fake provider, 2025-06-30)"
    assert "converted at 1 USD = 85.00 INR" in v.eps_basis and v.unavailable_reason is None
    assert [s.source_type for s in sources] == ["fx_rate"]  # cited in Sources
    note = next(i.message for i in m.issues if "statements are in USD" in i.message)  # the data issue note stays
    assert "converted at 1 USD = 85.00 INR" in note


def test_without_an_exchange_rate_pe_stays_not_available_with_the_reason(xlist, monkeypatch):
    monkeypatch.setattr(FakeProvider, "fx_error", "rate service down")
    p = FakeProvider()
    m, sources = metrics_with_fx(p, p.get_profile("XLIST", Market.NSE), p.get_financials("XLIST", Market.NSE))
    v = m.valuation
    assert v.pe_ratio is None and v.pb_ratio is None and v.fx_rate is None and sources == []
    assert "rate service down" in v.unavailable_reason and "statements are in USD" in v.unavailable_reason
    assert any("P/E and P/B not computed" in i.message and "rate service down" in i.message for i in m.issues)


def test_fx_lookup_edge_cases():
    class NoFx:
        name = "Plain source"
    assert get_fx(FakeProvider(), "USD", "USD") == (None, None)  # same currency: nothing to convert
    rate, why = get_fx(NoFx(), "USD", "INR")
    assert rate is None and "has no exchange rates" in why
    p = FakeProvider()
    wrong = _fx(rate=1.1, base="EUR", quote="INR")  # a rate for another pair is never used
    m = compute_fundamental_metrics(p.get_profile("ACME", Market.NASDAQ).model_copy(update={"currency": "INR", "financial_currency": "USD"}),
                                    p.get_financials("ACME", Market.NASDAQ), fx=wrong)
    assert m.valuation.pe_ratio is None and "does not match" in m.valuation.unavailable_reason


def test_cross_listed_report_shows_the_converted_pe_and_cites_the_rate(auth_client, xlist):
    tid, _ = run_task(auth_client, ticker="XLIST", market="NSE")
    task = auth_client.get(f"/api/research/{tid}").json()
    md = auth_client.get(f"/api/research/{tid}/report.md").text
    v = _out(task, "fundamental_analysis")["metrics"]["valuation"]
    assert v["pe_ratio"] is not None and v["basis"].startswith("Calculated - converted at 1 USD = 85.00 INR")
    assert "**Basis:** Calculated - converted at 1 USD = 85.00 INR (Fake provider, 2025-06-30)" in md
    assert any(s["source_type"] == "fx_rate" for s in task["source_documents"])
    sources = md[md.index("## Sources"):]
    assert "Exchange rate USD/INR (USDINR=X)" in sources


# ---------- 5. similar companies: a reason, never a blank

def test_missing_period_change_comes_with_a_reason(provider, monkeypatch):
    real = comparison.analyze_stock

    def no_return(*a, **k):
        an = real(*a, **k)
        return an.model_copy(update={"trend": an.trend.model_copy(update={"period_return": None})})
    monkeypatch.setattr(comparison, "analyze_stock", no_return)
    s = comparison.snapshot(provider, "ACME", Market.NASDAQ, AnalysisPeriod("6M"))
    assert s.status == "ok" and s.period_return is None
    assert s.period_return_note and "6M price change could not be calculated" in s.period_return_note
    monkeypatch.setattr(comparison, "analyze_stock", real)
    assert comparison.snapshot(provider, "ACME", Market.NASDAQ, AnalysisPeriod("6M")).period_return_note is None
