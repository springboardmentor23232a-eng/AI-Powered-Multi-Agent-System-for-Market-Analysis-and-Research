"""Risk Analysis Agent: cross-checks between agents, the score and the API."""

import numpy as np
import pandas as pd
import pytest

from app.agents.fundamental import FundamentalAnalysisAgent
from app.agents.news import NewsSentimentAgent
from app.agents.risk import RiskAnalysisAgent
from app.agents.risk import crosscheck as cc
from app.agents.technical import TechnicalAnalysisAgent
from app.models.enums import AgentStatus, Market
from app.services.market_data import MarketDataService
from tests.conftest import API
from tests.fake_market import FakeFilings, FakeMarketProvider, story, trading_days


@pytest.fixture()
def provider():
    return FakeMarketProvider()


@pytest.fixture()
def service(provider):
    return MarketDataService(provider, cache_seconds=0)


@pytest.fixture()
def agent(service):
    return RiskAnalysisAgent(service, FakeFilings())


def others(service, ticker="INFY", market=Market.NSE):
    return (FundamentalAnalysisAgent(service).run(ticker, market),
            TechnicalAnalysisAgent(service).run(ticker, market),
            NewsSentimentAgent(service, FakeFilings()).run(ticker, market))


def with_metric(fundamental, key, **changes):
    metrics = [m.model_copy(update=changes) if m.key == key else m for m in fundamental.metrics]
    return fundamental.model_copy(update={"metrics": metrics})


# ---------- the whole agent ----------


def test_result_shape(agent):
    result = agent.run("INFY", Market.NSE)
    assert result.status == AgentStatus.SUCCESS
    assert 0 <= result.risk_score <= 100
    assert result.risk_level in {"low", "moderate", "high"}
    keys = {m.key for m in result.metrics}
    assert {"volatility", "max_drawdown", "var_95", "expected_shortfall", "sharpe", "sortino", "beta"} <= keys
    assert result.benchmark.name == "NIFTY 50" and result.benchmark.symbol == "^NSEI"
    assert len(result.chart.dates) == len(result.chart.close) == len(result.chart.drawdown)
    assert len(result.chart.daily_returns) == len(result.chart.dates) - 1
    assert {a.agent for a in result.agents} == {"fundamental_analysis", "technical_analysis", "news_sentiment"}
    assert "not a guarantee" in result.summary


def test_score_is_the_weighted_sum_of_its_parts(agent):
    result = agent.run("INFY", Market.NSE)
    assert sum(c.weight for c in result.components) == pytest.approx(1.0)
    assert result.risk_score == round(sum(c.score * c.weight for c in result.components))
    level = "low" if result.risk_score < 35 else "moderate" if result.risk_score < 60 else "high"
    assert result.risk_level == level


def test_scenarios_are_ordered(agent):
    scenarios = {s.name: s for s in agent.run("INFY", Market.NSE).scenarios}
    assert scenarios["bear"].price < scenarios["base"].price < scenarios["bull"].price
    assert {"worst_past", "best_past"} <= set(scenarios)
    assert all(s.horizon_days == 63 for s in scenarios.values() if s.name in {"bear", "base", "bull"})


def test_us_stock_uses_the_sp500(agent):
    assert agent.run("AAPL", Market.NASDAQ).benchmark.name == "S&P 500"


def test_agents_passed_in_are_not_run_again(agent, service, provider):
    fundamental, technical, news = others(service)
    provider.calls.clear()
    agent.run("INFY", Market.NSE, fundamental=fundamental, technical=technical, news=news)
    kinds = {kind for kind, _symbol in provider.calls}
    assert "statements" not in kinds and "news" not in kinds


def test_missing_result_is_reported_and_not_run_again(agent, service, provider):
    fundamental, technical, _news = others(service)
    provider.calls.clear()
    result = agent.run("INFY", Market.NSE, fundamental=fundamental, technical=technical, news=None, run_missing=False)
    assert "news" not in {kind for kind, _symbol in provider.calls}
    assert any(f.title == "News sentiment missing" for f in result.risk_factors)
    assert result.status == AgentStatus.SUCCESS


def test_volatile_crashing_stock_is_high_risk(agent, provider):
    rng = np.random.default_rng(5)
    closes = 100 * np.exp(np.cumsum(rng.normal(-0.004, 0.045, 300)))  # about 70% volatility, falling
    days = [pd.Timestamp(d) for d in trading_days(len(closes))]
    close = pd.Series(closes, index=pd.DatetimeIndex(days, name="date"))
    provider.history_override["CRASH.NS"] = pd.DataFrame({
        "open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "adj_close": close, "volume": 1000,
    })
    result = agent.run("CRASH", Market.NSE)
    assert result.risk_level == "high"
    titles = {f.title for f in result.risk_factors}
    assert {"High volatility", "Deep drawdown"} <= titles


def test_unknown_stock_is_unavailable(agent):
    result = agent.run("NOSUCHCO", Market.NSE)
    assert result.status == AgentStatus.UNAVAILABLE
    assert result.risk_score is None and result.risk_level == "insufficient_data"
    assert any(f.category == "data" for f in result.risk_factors)


# ---------- cross-checks between agents ----------


def test_pdf_example_upward_trend_but_falling_profits(service):
    fundamental, technical, news = others(service)
    fundamental = with_metric(fundamental, "net_income_growth", value=-0.18)
    technical = technical.model_copy(update={"verdict": "upward"})
    conflicts = cc.find_conflicts(fundamental, technical, news)
    assert conflicts[0].agents == ["technical_analysis", "fundamental_analysis"]
    assert "weakening profitability" in conflicts[0].description
    assert any("net income growth was -18.0%" in e for e in conflicts[0].evidence)


def test_strong_fundamentals_but_downward_trend(service):
    fundamental, technical, news = others(service)
    fundamental = fundamental.model_copy(update={"overall": "strong"})
    technical = technical.model_copy(update={"verdict": "downward"})
    assert any("price trend is downward" in c.description for c in cc.find_conflicts(fundamental, technical, news))


def test_news_against_technical(service):
    fundamental, technical, news = others(service)
    fundamental = fundamental.model_copy(update={"overall": "mixed"})
    technical = technical.model_copy(update={"verdict": "downward"})
    news = news.model_copy(update={"overall_sentiment": "positive", "conflicts": []})
    conflicts = cc.find_conflicts(fundamental, technical, news)
    assert any(set(c.agents) == {"news_sentiment", "technical_analysis"} for c in conflicts)


def test_agreement_gives_no_conflicts(service):
    fundamental, technical, news = others(service)
    fundamental = fundamental.model_copy(update={"overall": "strong"})
    technical = technical.model_copy(update={"verdict": "upward"})
    news = news.model_copy(update={"overall_sentiment": "positive", "conflicts": []})
    assert cc.find_conflicts(fundamental, technical, news) == []


def test_financial_red_flags(service):
    fundamental = others(service)[0]
    for key, value in (("debt_to_equity", 3.0), ("interest_coverage", 0.8), ("net_margin", -0.05), ("pe", 55.0)):
        fundamental = with_metric(fundamental, key, value=value)
    risks = {r.title: r.severity for r in cc.financial_risks(fundamental, "Technology")}
    assert risks["High debt"] == "high" and risks["Thin interest cover"] == "high"
    assert risks["Loss-making"] == "high" and risks["High valuation"] == "medium"
    assert risks["Sector: Technology"] == "low"


def test_banks_are_not_flagged_for_debt(service):
    fundamental = with_metric(others(service)[0], "debt_to_equity", value=6.0)
    assert "High debt" not in {r.title for r in cc.financial_risks(fundamental, "Financial Services")}


def test_negative_legal_news_is_a_risk(service, provider):
    provider.news_override["INFY.NS"] = [story("Infosys faces regulatory probe and lawsuit over fraud", 0)]
    news = NewsSentimentAgent(service, FakeFilings()).run("INFY", Market.NSE)
    risks = cc.news_risks(news)
    assert any(r.title == "Legal or regulatory issue in the news" and r.severity == "high" for r in risks)


def test_missing_and_outdated_information_is_listed(service):
    fundamental, technical, news = others(service)
    technical = technical.model_copy(update={"status": AgentStatus.UNAVAILABLE, "summary": "Technical analysis is unavailable: no prices."})
    risks = cc.missing_information(fundamental, technical, news)
    assert any(r.title == "Technical analysis unavailable" for r in risks)
    assert any(r.title == "No official source" for r in risks)  # Indian stock, news only


# ---------- API ----------


def test_endpoint_requires_login(client):
    assert client.get(f"{API}/agents/risk/NSE/INFY").status_code == 401


def test_endpoint_returns_analysis(client, auth_headers):
    response = client.get(f"{API}/agents/risk/NSE/infy", params={"period": "6M"}, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["agent"] == "risk_analysis" and body["ticker"] == "INFY" and body["period"] == "6M"
    assert len(body["components"]) == 6 and body["risk_level"] in {"low", "moderate", "high"}


def test_endpoint_unknown_and_outage(client, auth_headers, fake_market):
    assert client.get(f"{API}/agents/risk/NSE/NOSUCHCO", headers=auth_headers).json()["status"] == "unavailable"
    fake_market.unavailable = True
    assert client.get(f"{API}/agents/risk/NSE/INFY", headers=auth_headers).status_code == 503
