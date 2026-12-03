"""Technical analysis: windows/warm-up, conditions, overall signal and the agent."""

from datetime import date, timedelta

import pytest

from app.agents.llm import LLMError
from app.agents.technical_agent import TechnicalAgentError, TechnicalAnalysisAgent, rule_based_interpretation
from app.market_data.base import PriceBar, ProviderError
from app.market_data.markets import AnalysisPeriod, Market
from app.technicals.analysis import TechnicalCondition, compute_technical_analysis, summarize_signals
from tests.fakes import FakeProvider


def _bars(prices, end=date(2025, 6, 30)):
    out, d = [], end
    dates = []
    while len(dates) < len(prices):
        if d.weekday() < 5:
            dates.append(d)
        d -= timedelta(days=1)
    for day, p in zip(reversed(dates), prices):
        out.append(PriceBar(date=day.isoformat(), open=p, high=p * 1.01, low=p * 0.99, close=p, volume=1000))
    return out


def _cond(a, cid):
    return next(c for c in a.conditions if c.id == cid)


def test_agent_window_warmup_and_consistency():
    out = TechnicalAnalysisAgent(FakeProvider()).run("ACME", Market.NASDAQ, AnalysisPeriod.THREE_MONTHS)
    a = out.analysis
    assert a.bars_total > 1200 and 60 <= a.bars_in_window <= 70  # 5Y fetched for warm-up, 3M reported
    assert len(a.series) == a.bars_in_window and a.series[0].date == a.analysis_start
    assert a.latest.sma_200 is not None and a.series[0].sma_200 is not None  # warm-up made it available
    assert a.latest.close == pytest.approx(50.0)  # same history as the profile price
    L = a.latest
    assert (_cond(a, "above_sma50").status == "met") == (L.close > L.sma_50)
    assert (_cond(a, "macd_above_signal").status == "met") == (L.macd > L.macd_signal)
    assert (_cond(a, "rsi_overbought").status == "met") == (L.rsi_14 > 70)
    assert a.trend.period_return == pytest.approx(a.series[-1].close / a.series[0].close - 1, rel=1e-5)
    assert 0.05 < a.trend.period_volatility < 0.5
    assert out.generated_by == "rule-based"
    assert out.interpretation.overall_signal == a.signals.overall_signal != "insufficient_data"


def test_downtrend():
    prices = [200 * 0.997**i for i in range(300)]
    a = compute_technical_analysis(_bars(prices), "DOWN", "NYSE", AnalysisPeriod.SIX_MONTHS)
    assert a.trend.direction == "downward"
    assert _cond(a, "below_sma200").status == "met" and _cond(a, "rsi_oversold").status == "met"
    assert _cond(a, "near_52w_low").status == "met"
    assert a.signals.overall_signal == "downward"
    assert a.trend.max_drawdown < -0.3


def test_golden_cross_detected():
    # Long decline, then a sharp rally so SMA-50 overtakes SMA-200 near the end
    prices = [100 * 0.998**i for i in range(220)] + [64 * 1.02**i for i in range(48)]
    a = compute_technical_analysis(_bars(prices), "X", "NYSE", AnalysisPeriod.THREE_MONTHS)
    assert _cond(a, "golden_cross").status == "met"
    assert "occurred" in _cond(a, "golden_cross").detail


def test_sideways_trend():
    prices = [100 + (3 if i % 2 else -3) for i in range(300)]
    a = compute_technical_analysis(_bars(prices), "FLAT", "NYSE", AnalysisPeriod.ONE_YEAR)
    assert a.trend.direction == "sideways"
    assert _cond(a, "trend_up").status == "not_met" and _cond(a, "trend_down").status == "not_met"


def test_overall_signal_rules():
    def c(cid, signal, status="met"):
        return TechnicalCondition(id=cid, name=cid, status=status, signal=signal, detail="")

    base = [c("trend_up", "bullish", "not_met"), c("above_sma50", "bullish"), c("macd_above_signal", "bullish")]
    assert summarize_signals(base).overall_signal == "upward"  # 2 bullish vs 0 bearish
    mixed = base + [c("rsi_overbought", "bearish")]
    assert summarize_signals(mixed).overall_signal == "mixed"  # 2 vs 1
    bearish = mixed + [c("below_sma200", "bearish"), c("death_cross", "bearish"), c("near_52w_low", "bearish")]
    assert summarize_signals(bearish).overall_signal == "downward"  # 2 vs 4
    only_trend = [c("trend_up", "bullish"), c("above_sma50", "bullish", "unavailable"), c("macd_above_signal", "bullish", "unavailable")]
    assert summarize_signals(only_trend).overall_signal == "insufficient_data"


def test_short_history_flags_missing_indicators():
    a = compute_technical_analysis(_bars([100 + i for i in range(25)]), "NEW", "NYSE", AnalysisPeriod.ONE_MONTH)
    assert a.latest.sma_50 is None and a.latest.sma_200 is None and a.latest.macd_signal is None
    assert any("200-day SMA unavailable" in i for i in a.issues)
    assert any("52-week" in i for i in a.issues)
    assert _cond(a, "above_sma200").status == "unavailable"
    assert a.signals.overall_signal == "insufficient_data"  # only the trend line is available
    interp = rule_based_interpretation(a)
    assert interp.confidence == "low" and interp.data_gaps


def test_too_little_data_raises():
    with pytest.raises(ValueError):
        compute_technical_analysis(_bars([100]), "X", "NYSE", AnalysisPeriod.ONE_MONTH)


def test_unknown_ticker():
    with pytest.raises(TechnicalAgentError):
        TechnicalAnalysisAgent(FakeProvider()).run("NOPE", Market.NASDAQ, AnalysisPeriod.ONE_YEAR)


class _NoLongHistory(FakeProvider):
    def get_price_history(self, ticker, market, period):
        if period == AnalysisPeriod.FIVE_YEARS:
            raise ProviderError("rate limited")
        return super().get_price_history(ticker, market, period)


def test_falls_back_when_warmup_history_fails():
    out = TechnicalAnalysisAgent(_NoLongHistory()).run("ACME", Market.NASDAQ, AnalysisPeriod.ONE_YEAR)
    assert any("warm-up" in g for g in out.interpretation.data_gaps)
    assert out.analysis.bars_total == out.analysis.bars_in_window


class _FakeLLM:
    model_name = "fake-gemini"

    def __init__(self, rsi_text=None, fail=False):
        self.rsi_text, self.fail, self.prompts = rsi_text, fail, []

    def generate(self, system, prompt, schema):
        self.prompts.append(prompt)
        if self.fail:
            raise LLMError("timeout")
        return schema(
            summary="Uptrend over 3 months.", trend="Up.", moving_averages="Above the 50-day and 200-day SMAs.",
            momentum=self.rsi_text or "RSI above 70.", volatility="Low.", conditions_summary="Several bullish.",
            bullish_signals=["x"], bearish_signals=[], data_gaps=[],
            overall_signal="downward",  # deliberately wrong: the agent must override it
            confidence="medium",
        )


def test_llm_explains_but_does_not_decide_signal():
    llm = _FakeLLM()
    out = TechnicalAnalysisAgent(FakeProvider(), llm).run("ACME", Market.NASDAQ, AnalysisPeriod.THREE_MONTHS)
    assert out.generated_by == "gemini:fake-gemini"
    assert out.interpretation.overall_signal == out.analysis.signals.overall_signal != "downward"
    assert out.ungrounded_numbers == []
    assert f'"computed_overall_signal": "{out.analysis.signals.overall_signal}"' in llm.prompts[0]


def test_llm_invented_number_is_flagged():
    out = TechnicalAnalysisAgent(FakeProvider(), _FakeLLM(rsi_text="RSI is 777.7.")).run(
        "ACME", Market.NASDAQ, AnalysisPeriod.THREE_MONTHS
    )
    assert out.ungrounded_numbers == ["777.7"]


def test_llm_failure_falls_back():
    out = TechnicalAnalysisAgent(FakeProvider(), _FakeLLM(fail=True)).run("ACME", Market.NASDAQ, AnalysisPeriod.ONE_MONTH)
    assert out.generated_by == "rule-based" and out.llm_error == "timeout"
