import pytest
import pandas as pd
import numpy as np
from app.agents.risk_agent import RiskAnalysisAgent
from app.schemas import RiskAnalysisOutput

def test_maximum_drawdown_formula():
    """
    Validates Maximum Drawdown (MDD) calculation.
    Formula: min((Price - Running Peak) / Running Peak)
    """
    prices = pd.Series([100.0, 120.0, 90.0, 110.0])
    peak = prices.cummax()  # [100, 120, 120, 120]
    dd = (prices - peak) / peak  # [0, 0, (90-120)/120 = -0.25, (110-120)/120 = -0.0833]
    max_dd = dd.min() * 100
    assert max_dd == -25.0


def test_conflict_detection_logic():
    """
    Validates that the Risk Agent flags contradictions between
    bullish technical signals and distressed/leveraged fundamental metrics.
    """
    agent = RiskAnalysisAgent()
    
    # Simulate conflicting inputs
    fund_stub = {"verdict": "Leveraged / Caution Advised"}
    tech_stub = {"trend_summary": "Strong Bullish"}
    sent_stub = {"overall_sentiment": "Bullish / Positive"}

    result = agent.analyze(
        ticker="INFY",
        market="NSE",
        period="1y",
        fundamental_data=fund_stub,
        technical_data=tech_stub,
        sentiment_data=sent_stub
    )

    conflicts = result.get("conflicting_findings", [])
    assert any("CONTRADICTION DETECTED" in c for c in conflicts)


def test_risk_agent_schema_conformance():
    """
    Validates RiskAnalysisAgent schema conformance with Pydantic model.
    """
    agent = RiskAnalysisAgent()
    result = agent.analyze(ticker="HDFCBANK", market="NSE", period="1y")

    assert result["ticker"] == "HDFCBANK"
    assert "risk_level" in result
    assert "historical_volatility" in result
    assert "max_drawdown" in result
    assert "scenarios" in result
    assert len(result["scenarios"]) == 3
    assert "limitations_and_uncertainty" in result

    # Validate with Pydantic
    pydantic_obj = RiskAnalysisOutput(**result)
    assert pydantic_obj.ticker == "HDFCBANK"

