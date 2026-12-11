import pytest
from app.agents.fundamental_agent import FundamentalAnalysisAgent
from app.schemas import FundamentalAnalysisOutput

def test_financial_ratios_math():
    """
    Validates standard mathematical definitions of financial ratios:
    P/E = Price / EPS
    P/B = Price / Book Value per Share
    ROE = Net Income / Shareholders Equity
    Debt/Equity = Total Debt / Total Equity
    """
    price = 1500.0
    eps = 75.0
    pe = price / eps
    assert pe == 20.0

    book_value = 300.0
    pb = price / book_value
    assert pb == 5.0

    net_income = 25000.0
    equity = 100000.0
    roe = (net_income / equity) * 100
    assert roe == 25.0

    debt = 40000.0
    debt_to_equity = (debt / equity) * 100
    assert debt_to_equity == 40.0


def test_fundamental_agent_schema_conformance():
    """
    Validates FundamentalAnalysisAgent schema conformance against Pydantic model.
    """
    agent = FundamentalAnalysisAgent()
    result = agent.analyze(ticker="TCS", market="NSE", period="1y")

    assert result["ticker"] == "TCS"
    assert "valuation_ratios" in result
    assert "revenue_and_earnings" in result
    assert "profitability_metrics" in result
    assert "balance_sheet_stability" in result
    assert "historical_performance" in result
    assert "peers" in result
    assert "verdict" in result
    assert "data_quality" in result
    assert "data_quality_issues" in result

    # Validate with Pydantic
    pydantic_obj = FundamentalAnalysisOutput(**result)
    assert pydantic_obj.ticker == "TCS"
    assert isinstance(pydantic_obj.historical_performance, list)
    assert isinstance(pydantic_obj.data_quality_issues, list)

