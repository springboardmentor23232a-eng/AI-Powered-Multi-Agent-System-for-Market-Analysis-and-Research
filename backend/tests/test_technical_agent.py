"""Technical Analysis Agent with the offline fake provider."""

import numpy as np
import pandas as pd
import pytest

from app.agents.technical import TechnicalAnalysisAgent
from app.agents.technical.conditions import _crossed
from app.models.enums import AgentStatus, AnalysisPeriod, Market
from app.services.market_data import MarketDataService
from tests.conftest import API
from tests.fake_market import FakeMarketProvider, trading_days


@pytest.fixture()
def provider():
    return FakeMarketProvider()


@pytest.fixture()
def agent(provider):
    return TechnicalAnalysisAgent(MarketDataService(provider, cache_seconds=0))


def frame_from_closes(closes):
    """OHLCV frame ending on the fake provider's last date."""
    days = [pd.Timestamp(d) for d in trading_days(len(closes))]
    close = pd.Series(closes, index=pd.DatetimeIndex(days, name="date"), dtype=float)
    return pd.DataFrame({
        "open": close, "high": close * 1.005, "low": close * 0.995, "close": close,
        "adj_close": close, "volume": 1_000_000,
    })


def condition(result, key):
    return next(c for c in result.conditions if c.key == key)


def test_result_shape(agent):
    result = agent.run("INFY", Market.NSE, AnalysisPeriod.ONE_YEAR)
    assert result.status == AgentStatus.SUCCESS
    assert result.period == AnalysisPeriod.ONE_YEAR
    assert result.currency == "INR"
    n = len(result.chart.dates)
    assert 245 <= n <= 265  # one year of weekdays (the fake data has no holidays)
    for name in ("close", "sma20", "sma50", "sma200", "ema20", "ema50", "rsi14", "macd", "macd_signal",
                 "macd_histogram", "volatility20"):
        assert len(getattr(result.chart, name)) == n, name
    assert {i.key for i in result.indicators} >= {"sma50", "sma200", "ema20", "rsi14", "macd", "volatility20"}
    assert result.as_of.isoformat() == "2026-11-27"
    assert result.sources[0].url.endswith("INFY.NS")


def test_warmup_gives_sma200_from_the_first_day(agent):
    result = agent.run("INFY", Market.NSE, AnalysisPeriod.SIX_MONTHS)
    assert result.chart.sma200[0] is not None
    assert all(v is not None for v in result.chart.rsi14)
    assert not any(i.code == "short_for_sma200" for i in result.data_issues)


def test_statistics_cover_only_the_requested_period(agent):
    result = agent.run("AAPL", Market.NASDAQ, AnalysisPeriod.THREE_MONTHS)
    closes = result.chart.close
    assert result.period_return == pytest.approx(closes[-1] / closes[0] - 1, abs=1e-4)
    assert result.period_high >= max(closes) and result.period_low <= min(closes)


def test_steady_rise_is_upward(agent, provider):
    provider.history_override["UPCO.NS"] = frame_from_closes(100 * np.exp(0.002 * np.arange(500)))
    result = agent.run("UPCO", Market.NSE)
    assert result.verdict == "upward"
    assert condition(result, "price_vs_sma200").signal == "bullish"
    assert condition(result, "sma50_vs_sma200").signal == "bullish"
    assert condition(result, "range_position").name == "Near 52-week high"
    assert condition(result, "rsi_level").name == "RSI overbought"  # only gains -> RSI 100
    assert result.trend_slope == pytest.approx(np.exp(0.002 * 252) - 1, rel=1e-3)
    assert result.trend_r2 == pytest.approx(1.0)


def test_steady_fall_is_downward(agent, provider):
    provider.history_override["DOWNCO.NS"] = frame_from_closes(100 * np.exp(-0.002 * np.arange(500)))
    result = agent.run("DOWNCO", Market.NSE)
    assert result.verdict == "downward"
    assert condition(result, "price_vs_sma50").signal == "bearish"
    assert condition(result, "rsi_level").name == "RSI oversold"
    assert result.period_return < 0


def test_sideways_market_is_mixed(agent, provider):
    days = np.arange(500)
    provider.history_override["FLAT.NS"] = frame_from_closes(100 + 5 * np.sin(days / 9))
    result = agent.run("FLAT", Market.NSE)
    assert result.verdict in {"mixed", "insufficient_data"}


def test_short_history_without_sma200(agent, provider):
    provider.history_override["NEWCO.NS"] = frame_from_closes(100 + np.arange(120) * 0.1)
    result = agent.run("NEWCO", Market.NSE, AnalysisPeriod.SIX_MONTHS)
    assert result.status == AgentStatus.SUCCESS
    assert any(i.code == "short_for_sma200" for i in result.data_issues)
    assert condition(result, "sma50_vs_sma200").triggered is False


def test_too_little_data_is_unavailable(agent, provider):
    provider.history_override["TINY.NS"] = frame_from_closes([100, 101, 102] * 5)
    result = agent.run("TINY", Market.NSE)
    assert result.status == AgentStatus.UNAVAILABLE
    assert result.verdict == "insufficient_data"
    assert "15 trading day(s)" in result.summary


def test_unknown_stock_is_unavailable(agent):
    result = agent.run("NOSUCHCO", Market.NSE)
    assert result.status == AgentStatus.UNAVAILABLE
    assert result.conditions == [] and result.chart.dates == []


def test_summary_and_limitations(agent):
    result = agent.run("TCS", Market.NSE)
    assert "not a prediction" in result.summary
    assert any("not be treated as guaranteed predictions" in text for text in result.limitations)
    assert any(f.category == "Trend" for f in result.findings)


def test_crossover_detection():
    fast = pd.Series([1, 2, 3, 4, 5, 6], dtype=float)
    slow = pd.Series([3, 3, 3, 3, 3, 3], dtype=float)  # fast crosses above between index 2 and 3
    assert _crossed(fast, slow, 5) == "up"
    assert _crossed(-fast, -slow, 5) == "down"
    assert _crossed(fast, slow, 2) is None  # crossing is older than the window


# ---------- API ----------


def test_endpoint_requires_login(client):
    assert client.get(f"{API}/agents/technical/NSE/INFY").status_code == 401


def test_endpoint_returns_analysis(client, auth_headers):
    response = client.get(f"{API}/agents/technical/NSE/infy", params={"period": "6M"}, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["agent"] == "technical_analysis"
    assert body["ticker"] == "INFY" and body["period"] == "6M"
    assert body["verdict"] in {"upward", "downward", "mixed", "insufficient_data"}
    assert len(body["chart"]["dates"]) == len(body["chart"]["rsi14"])


def test_endpoint_rejects_bad_period(client, auth_headers):
    assert client.get(f"{API}/agents/technical/NSE/INFY", params={"period": "9Y"}, headers=auth_headers).status_code == 422


def test_endpoint_unknown_stock_and_outage(client, auth_headers, fake_market):
    body = client.get(f"{API}/agents/technical/NSE/NOSUCHCO", headers=auth_headers).json()
    assert body["status"] == "unavailable"
    fake_market.unavailable = True
    assert client.get(f"{API}/agents/technical/NSE/INFY", headers=auth_headers).status_code == 503
