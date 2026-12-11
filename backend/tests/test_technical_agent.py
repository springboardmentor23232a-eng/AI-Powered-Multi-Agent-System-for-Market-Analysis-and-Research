import pytest
import pandas as pd
import numpy as np
from app.agents.technical_agent import TechnicalAnalysisAgent
from app.schemas import TechnicalAnalysisOutput

def test_sma_calculation_accuracy():
    """
    Validates SMA numerical calculation against direct mathematical mean.
    """
    prices = pd.Series([100.0, 102.0, 104.0, 106.0, 108.0])
    expected_sma5 = sum([100.0, 102.0, 104.0, 106.0, 108.0]) / 5
    calculated_sma5 = prices.rolling(window=5).mean().iloc[-1]
    assert calculated_sma5 == expected_sma5
    assert calculated_sma5 == 104.0


def test_rsi_calculation_bounds():
    """
    Validates RSI mathematical boundaries: strictly within [0, 100].
    """
    # Monotonically increasing prices should have RSI close to 100
    up_prices = pd.Series([10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 38])
    delta = up_prices.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / (loss.replace(0, 0.0001))
    rsi = 100 - (100 / (1 + rs)).iloc[-1]
    assert 90 <= rsi <= 100

    # Monotonically decreasing prices should have RSI close to 0
    down_prices = pd.Series([50, 48, 46, 44, 42, 40, 38, 36, 34, 32, 30, 28, 26, 24, 22])
    delta_d = down_prices.diff()
    gain_d = (delta_d.where(delta_d > 0, 0)).rolling(window=14).mean()
    loss_d = (-delta_d.where(delta_d < 0, 0)).rolling(window=14).mean()
    rs_d = gain_d / (loss_d.replace(0, 0.0001))
    rsi_d = 100 - (100 / (1 + rs_d)).iloc[-1]
    assert 0 <= rsi_d <= 10


def test_macd_formula():
    """
    Validates MACD = EMA(12) - EMA(26) calculation.
    """
    prices = pd.Series(np.linspace(100, 150, 50))
    ema12 = prices.ewm(span=12, adjust=False).mean()
    ema26 = prices.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    assert macd.iloc[-1] > 0  # Consistently rising series yields positive MACD


def test_technical_agent_schema_conformance():
    """
    Validates that TechnicalAnalysisAgent returns structured output
    conforming to Pydantic TechnicalAnalysisOutput schema.
    """
    agent = TechnicalAnalysisAgent()
    result = agent.analyze(ticker="INFY", market="NSE", period="1y")
    
    assert "ticker" in result
    assert result["ticker"] == "INFY"
    assert "current_price" in result
    assert "trend_summary" in result
    assert "moving_averages" in result
    assert "momentum" in result
    assert "volatility" in result
    assert "technical_signals" in result
    assert len(result["technical_signals"]) > 0

    # Verify Pydantic schema validation passes
    pydantic_obj = TechnicalAnalysisOutput(**result)
    assert pydantic_obj.ticker == "INFY"

