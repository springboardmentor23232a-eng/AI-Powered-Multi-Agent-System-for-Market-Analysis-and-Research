"""Fundamental Analysis Agent with the offline fake provider.

The fake statements are built from simple rules (see fake_market.make_statements):
revenue grows 10% a year, net income is 12% of revenue, equity equals revenue,
debt is 40% of revenue and so on, so every expected value below can be worked
out by hand.
"""

from datetime import date

import pandas as pd
import pytest

from app.agents.fundamental import FundamentalAnalysisAgent
from app.agents.fundamental.peers import find_peer_group
from app.models.enums import AgentStatus, Market
from app.services.market_data import MarketDataService
from tests.conftest import API
from tests.fake_market import FakeMarketProvider

approx = pytest.approx


@pytest.fixture()
def provider():
    return FakeMarketProvider()


@pytest.fixture()
def agent(provider):
    return FundamentalAnalysisAgent(MarketDataService(provider, cache_seconds=0))


def metric(result, key):
    return next(m for m in result.metrics if m.key == key)


def test_metrics_match_hand_calculation(agent):
    result = agent.run("INFY", Market.NSE)
    assert result.status == AgentStatus.SUCCESS
    assert result.company_name == "Infosys Limited"

    assert metric(result, "revenue_growth").value == approx(0.10)
    assert metric(result, "revenue_cagr").value == approx(0.10)  # 3 years of 10%
    assert metric(result, "net_income_growth").value == approx(0.10)
    assert metric(result, "gross_margin").value == approx(0.40)
    assert metric(result, "operating_margin").value == approx(0.20)
    assert metric(result, "net_margin").value == approx(0.12)
    # net income / average equity = 0.12 * 1.331 / ((1.331 + 1.21) / 2)
    assert metric(result, "roe").value == approx(0.12 * 1.331 / ((1.331 + 1.21) / 2))
    assert metric(result, "debt_to_equity").value == approx(0.40)
    assert metric(result, "current_ratio").value == approx(1.5)
    assert metric(result, "interest_coverage").value == approx(20.0)
    assert metric(result, "fcf_margin").value == approx(0.10)


def test_valuation_uses_latest_price_and_eps(agent, provider):
    result = agent.run("INFY", Market.NSE)
    latest_revenue = 1500e6 * 1.1**3
    eps = 0.12 * latest_revenue / 1_000_000
    assert metric(result, "pe").value == approx(result.price / eps)
    assert metric(result, "pe").inputs["eps"] == approx(eps)
    # book value per share = equity / shares = latest revenue / 1e6
    assert metric(result, "pb").value == approx(result.price / (latest_revenue / 1_000_000))
    assert result.price_date == date(2026, 11, 27)


def test_every_metric_explains_itself(agent):
    result = agent.run("INFY", Market.NSE)
    for m in result.metrics:
        assert m.formula and m.inputs, m.key
        assert m.fiscal_year == 2026
    assert metric(result, "roe").provider_value == approx(0.12)  # cross-check value from the provider


def test_history_is_newest_first(agent):
    result = agent.run("INFY", Market.NSE)
    assert [row.fiscal_year for row in result.history] == [2026, 2025, 2024, 2023]
    assert result.history[0].revenue_growth == approx(0.10)
    assert result.history[-1].revenue_growth is None  # nothing older to compare with


def test_summary_overall_and_findings(agent):
    result = agent.run("INFY", Market.NSE)
    assert result.overall in {"strong", "mixed"}
    assert "Revenue changed by 10.0%" in result.summary
    assert {f.kind for f in result.findings} == {"calculated", "interpretation"}
    assert result.limitations


def test_peer_comparison(agent):
    result = agent.run("INFY", Market.NSE)
    assert result.peers.group == "Indian IT services"
    tickers = [row.ticker for row in result.peers.rows]
    assert tickers[:4] == ["TCS", "INFY", "HCLTECH", "WIPRO"]
    assert sum(row.is_target for row in result.peers.rows) == 1
    assert set(result.peers.ranks) >= {"roe", "pe"}


def test_peer_groups_lookup():
    assert find_peer_group("INFY", Market.NSE)[0] == "Indian IT services"
    assert find_peer_group("INFY", Market.BSE)[0] == "Indian IT services"  # BSE uses the NSE group
    assert find_peer_group("JPM", Market.NYSE)[0] == "US banks"
    assert find_peer_group("INFY", Market.NYSE) is None  # the US listing is not compared with Indian peers
    assert find_peer_group("ZOMATO", Market.NSE) is None


def test_no_peer_group(agent):
    result = agent.run("ZOMATO", Market.NSE)
    assert result.peers.rows == []
    assert "No peer group" in result.peers.note


def test_unknown_company_is_unavailable_not_invented(agent):
    result = agent.run("NOSUCHCO", Market.NSE)
    assert result.status == AgentStatus.UNAVAILABLE
    assert result.metrics == []
    assert result.overall == "insufficient_data"
    assert result.data_issues[0].code == "no_statements"


def test_banks_skip_ratios_that_do_not_apply(agent, provider):
    info = provider.info("JPM")
    provider.info_override["JPM"] = {**info, "sector": "Financial Services"}
    result = agent.run("JPM", Market.NYSE)
    keys = {m.key for m in result.metrics}
    assert "current_ratio" not in keys and "gross_margin" not in keys
    assert metric(result, "debt_to_equity").assessment is None


def test_statements_in_another_currency_are_converted(agent, provider):
    # Like Infosys: trades in INR on NSE, but the provider has its statements in USD.
    info = provider.info("INFY.NS")
    provider.info_override["INFY.NS"] = {**info, "financialCurrency": "USD"}
    provider.history_override["USDINR=X"] = provider.history("RELIANCE.NS", "1mo").assign(close=80.0)
    result = agent.run("INFY", Market.NSE)

    eps = 0.12 * 1500e6 * 1.1**3 / 1_000_000
    assert metric(result, "pe").value == approx(result.price / 80.0 / eps)
    assert any(i.code == "currency_converted" and "80.0000" in i.message for i in result.data_issues)
    assert any(s.url and s.url.endswith("USDINR=X") for s in result.sources)


def test_currency_mismatch_without_rate_skips_valuation(agent, provider):
    info = provider.info("AAPL")
    provider.info_override["AAPL"] = {**info, "financialCurrency": "NOSUCH"}
    result = agent.run("AAPL", Market.NASDAQ)
    assert "pe" not in {m.key for m in result.metrics}
    assert any(i.code == "currency_mismatch" for i in result.data_issues)


def test_missing_eps_is_calculated(agent, provider):
    statements = provider.statements("TCS.NS")
    statements["income"] = statements["income"].drop(index=["Diluted EPS"])
    provider.statements_override["TCS.NS"] = statements
    pe = metric(agent.run("TCS", Market.NSE), "pe")
    assert pe.value is not None
    assert pe.note.startswith("EPS not reported, calculated")


def test_inconsistent_data_is_reported(agent, provider):
    statements = provider.statements("WIPRO.NS")
    latest = statements["income"].columns[0]
    statements["income"].loc["Net Income", latest] = statements["income"].loc["Total Revenue", latest] * 2
    statements["balance"].loc["Stockholders Equity", latest] = -1.0
    provider.statements_override["WIPRO.NS"] = statements
    result = agent.run("WIPRO", Market.NSE)
    codes = {i.code for i in result.data_issues}
    assert {"net_income_above_revenue", "negative_equity", "balance_sheet_gap"} <= codes
    assert metric(result, "roe").value is None  # not meaningful with negative equity
    assert "data warning" in result.summary


def test_outdated_statements_are_flagged(agent, provider):
    statements = provider.statements("HCLTECH.NS")
    old = {c: pd.Timestamp(c.year - 4, c.month, c.day) for c in statements["income"].columns}
    provider.statements_override["HCLTECH.NS"] = {k: v.rename(columns=old) for k, v in statements.items()}
    result = agent.run("HCLTECH", Market.NSE)
    assert any(i.code == "outdated_statements" for i in result.data_issues)


def test_loss_making_company_has_no_pe(agent, provider):
    statements = provider.statements("MSFT")
    statements["income"].loc["Net Income"] = -1e8
    statements["income"].loc["Diluted EPS"] = -1.0
    provider.statements_override["MSFT"] = statements
    result = agent.run("MSFT", Market.NASDAQ)
    assert metric(result, "pe").value is None
    assert "not meaningful" in metric(result, "pe").note.lower()
    assert metric(result, "net_margin").signal == "negative"


# ---------- API ----------


def test_endpoint_requires_login(client):
    assert client.get(f"{API}/agents/fundamental/NSE/INFY").status_code == 401


def test_endpoint_returns_analysis(client, auth_headers):
    response = client.get(f"{API}/agents/fundamental/NSE/infy", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["agent"] == "fundamental_analysis"
    assert body["ticker"] == "INFY"
    assert body["status"] == "success"
    assert {m["category"] for m in body["metrics"]} == {"growth", "profitability", "financial_health", "valuation"}
    assert body["sources"] and body["sources"][0]["retrieved_at"]


def test_endpoint_unknown_stock_is_unavailable(client, auth_headers):
    body = client.get(f"{API}/agents/fundamental/NSE/NOSUCHCO", headers=auth_headers).json()
    assert body["status"] == "unavailable"


def test_endpoint_provider_down_is_503(client, auth_headers, fake_market):
    fake_market.unavailable = True
    assert client.get(f"{API}/agents/fundamental/NSE/INFY", headers=auth_headers).status_code == 503
