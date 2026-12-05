import math
import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.agents.technical_analysis.schemas import (
    TrendClassification,
    TrendAnalysisResponse,
    SMAPoint,
    SMAResponse,
    EMAPoint,
    EMAResponse,
    RSIPoint,
    RSIResponse,
    MACDPoint,
    MACDResponse,
    HistoricalVolatilityPoint,
    HistoricalVolatilityResponse,
    ConditionStatus,
    ConditionCategory,
    TechnicalConditionItem,
    TechnicalConditionsResponse,
)
from app.agents.technical_analysis.agent import (
    MIN_OBSERVATIONS,
    TREND_THRESHOLD_PCT,
    DEFAULT_SMA_WINDOW,
    MIN_SMA_WINDOW,
    DEFAULT_EMA_WINDOW,
    MIN_EMA_WINDOW,
    DEFAULT_RSI_WINDOW,
    MIN_RSI_WINDOW,
    DEFAULT_MACD_FAST_WINDOW,
    DEFAULT_MACD_SLOW_WINDOW,
    DEFAULT_MACD_SIGNAL_WINDOW,
    MIN_MACD_FAST_WINDOW,
    MIN_MACD_SLOW_WINDOW,
    MIN_MACD_SIGNAL_WINDOW,
    DEFAULT_VOLATILITY_WINDOW,
    MIN_VOLATILITY_WINDOW,
    TRADING_DAYS_PER_YEAR,
    clean_price_series,
    calculate_percentage_change,
    calculate_linear_regression,
    classify_trend,
    generate_explanation,
    analyze_price_trend,
    calculate_simple_moving_average,
    calculate_exponential_moving_average,
    generate_ema_explanation,
    calculate_relative_strength_index,
    generate_rsi_explanation,
    compute_rsi_from_averages,
    calculate_macd,
    generate_macd_explanation,
    _calculate_raw_ema_series,
    calculate_log_returns,
    generate_volatility_explanation,
    calculate_historical_volatility,
    evaluate_technical_conditions,
    TechnicalAnalysisAgent,
)
from app.shared.schemas.stock import (
    HistoricalDataResponse,
    OHLCVCandle,
    StockSummaryStats,
    ValidationReport,
)


def make_mock_candles(prices, start_date="2026-01-01"):
    """
    Builds deterministic synthetic OHLCVCandles from a list of closing prices.
    """
    candles = []
    for i, p in enumerate(prices):
        day_str = f"2026-01-{(i + 1):02d}"
        candles.append(
            OHLCVCandle(
                date=day_str,
                open=round(p * 0.99, 2),
                high=round(p * 1.01, 2),
                low=round(p * 0.98, 2),
                close=round(p, 2),
                volume=100000 + i * 1000,
            )
        )
    return candles


def make_mock_historical_response(ticker="INFY.NS", period="6mo", prices=None):
    if prices is None:
        prices = [100.0 + i * 2.0 for i in range(10)]
    candles = make_mock_candles(prices)
    return HistoricalDataResponse(
        ticker=ticker,
        period=period,
        interval="1d",
        count=len(candles),
        data_source="synthetic_test",
        retrieved_at="2026-11-27T00:00:00Z",
        stats=StockSummaryStats(
            start_date=candles[0].date,
            end_date=candles[-1].date,
            highest_price=max(prices),
            lowest_price=min(prices),
            average_volume=105000.0,
            total_trading_days=len(candles),
            period_change_pct=round(((prices[-1] - prices[0]) / prices[0]) * 100, 2),
        ),
        validation=ValidationReport(
            ticker=ticker,
            total_raw_records=len(candles),
            cleaned_records=len(candles),
            validation_status="PASSED",
        ),
        candles=candles,
    )


def register_and_login(client: TestClient, email: str = "tech_analyst@example.com"):
    reg_payload = {
        "fullName": "Technical Analyst",
        "email": email,
        "password": "Password123!",
        "confirmPassword": "Password123!",
    }
    client.post("/api/auth/register", json=reg_payload)
    login_payload = {"email": email, "password": "Password123!"}
    res = client.post("/api/auth/login", json=login_payload)
    assert res.status_code == 200
    return res.json()["data"]


# ── 1. Unit Tests for Mathematical Calculations ──────────────────────────────

def test_linear_regression_perfect_upward_fit():
    """
    Test linear regression with perfect line y = 2x + 10:
    x = [0, 1, 2, 3, 4] -> y = [10, 12, 14, 16, 18]
    Expected: slope = 2.0, intercept = 10.0, R² = 1.0.
    """
    prices = [10.0, 12.0, 14.0, 16.0, 18.0]
    slope, intercept, r2 = calculate_linear_regression(prices)
    assert slope == 2.0
    assert intercept == 10.0
    assert r2 == 1.0


def test_linear_regression_perfect_downward_fit():
    """
    Test linear regression with perfect downward line y = -3x + 100:
    x = [0, 1, 2, 3, 4] -> y = [100, 97, 94, 91, 88]
    Expected: slope = -3.0, intercept = 100.0, R² = 1.0.
    """
    prices = [100.0, 97.0, 94.0, 91.0, 88.0]
    slope, intercept, r2 = calculate_linear_regression(prices)
    assert slope == -3.0
    assert intercept == 100.0
    assert r2 == 1.0


def test_linear_regression_horizontal_flat_series():
    """
    Test linear regression with completely flat horizontal prices:
    y = [50, 50, 50, 50, 50]
    Expected: slope = 0.0, intercept = 50.0, R² = 1.0.
    """
    prices = [50.0, 50.0, 50.0, 50.0, 50.0]
    slope, intercept, r2 = calculate_linear_regression(prices)
    assert slope == 0.0
    assert intercept == 50.0
    assert r2 == 1.0


def test_linear_regression_small_dataset():
    """
    Tests regression behavior with boundary dataset sizes (< 2 observations).
    """
    assert calculate_linear_regression([]) == (0.0, 0.0, 0.0)
    assert calculate_linear_regression([100.0]) == (0.0, 100.0, 0.0)


def test_percentage_change_calculation():
    """
    Verifies price percentage change formula and boundary protection.
    """
    assert calculate_percentage_change(100.0, 120.0) == 20.0
    assert calculate_percentage_change(100.0, 80.0) == -20.0
    assert calculate_percentage_change(100.0, 100.0) == 0.0
    # Zero / negative / invalid starting price
    assert calculate_percentage_change(0.0, 50.0) is None
    assert calculate_percentage_change(-10.0, 50.0) is None
    assert calculate_percentage_change(float("nan"), 50.0) is None


def test_clean_price_series_filtering():
    """
    Verifies that missing, NaN, Inf, non-positive, or non-numeric values are safely dropped.
    """
    raw_prices = [100.0, None, float("nan"), -5.0, 0.0, 105.0, float("inf"), "invalid", 110.0]
    dates = ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04", "2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]
    cleaned_p, cleaned_d = clean_price_series(raw_prices, dates)
    assert cleaned_p == [100.0, 105.0, 110.0]
    assert cleaned_d == ["2026-01-01", "2026-01-06", "2026-01-09"]


# ── 2. Trend Classification Logic Tests ──────────────────────────────────────

def test_classify_clear_upward_trend():
    """
    Verifies clear upward trend classification when pct_change >= 2.0% and slope > 0.
    """
    prices = [100.0, 103.0, 107.0, 110.0, 114.0, 118.0]
    res = analyze_price_trend(prices, ticker="INFY.NS", period="1mo")
    assert res.trend_classification == TrendClassification.UPWARD.value
    assert res.is_sufficient_data is True
    assert res.price_change_pct == 18.0
    assert res.regression_slope > 0
    assert res.r_squared > 0.95
    assert "Upward Trend" in res.explanation
    assert res.task_name == "Historical price trend analysis"


def test_classify_clear_downward_trend():
    """
    Verifies clear downward trend classification when pct_change <= -2.0% and slope < 0.
    """
    prices = [120.0, 115.0, 111.0, 106.0, 102.0, 96.0]
    res = analyze_price_trend(prices, ticker="TCS.NS", period="1mo")
    assert res.trend_classification == TrendClassification.DOWNWARD.value
    assert res.is_sufficient_data is True
    assert res.price_change_pct == -20.0
    assert res.regression_slope < 0
    assert res.r_squared > 0.95
    assert "Downward Trend" in res.explanation


def test_classify_sideways_trend_narrow_range():
    """
    Verifies sideways trend when price fluctuates within a narrow band (< +/- 2.0%).
    """
    prices = [100.0, 100.4, 99.8, 100.3, 100.1, 100.5]
    res = analyze_price_trend(prices, ticker="WIPRO.NS", period="1mo")
    assert res.trend_classification == TrendClassification.SIDEWAYS.value
    assert res.is_sufficient_data is True
    assert abs(res.price_change_pct) < 2.0
    assert "Sideways Trend" in res.explanation


def test_classify_sideways_trend_divergence():
    """
    Verifies sideways trend when net price change and linear regression diverge.
    (e.g., initial rally then sharp decline ending with slight net gain).
    """
    prices = [100.0, 140.0, 130.0, 120.0, 110.0, 101.0]
    # first=100, latest=101 (+1.0%), but regression slope is negative
    res = analyze_price_trend(prices, ticker="RELIANCE.NS", period="1mo")
    assert res.trend_classification == TrendClassification.SIDEWAYS.value
    assert res.is_sufficient_data is True


def test_classify_insufficient_data_under_five_observations():
    """
    Verifies that series with fewer than 5 observations are classified as Insufficient Data.
    """
    short_prices = [100.0, 105.0, 110.0]
    res = analyze_price_trend(short_prices, ticker="AAPL", period="1mo")
    assert res.trend_classification == TrendClassification.INSUFFICIENT_DATA.value
    assert res.is_sufficient_data is False
    assert res.observations_count == 3
    assert "below the statistical minimum" in res.explanation or "minimum" in res.explanation.lower()


def test_classify_insufficient_data_empty_series():
    """
    Verifies that empty price series return Insufficient Data safely.
    """
    res = analyze_price_trend([], ticker="AAPL", period="1mo")
    assert res.trend_classification == TrendClassification.INSUFFICIENT_DATA.value
    assert res.is_sufficient_data is False
    assert res.observations_count == 0


def test_custom_configurable_thresholds():
    """
    Verifies that custom thresholds (min_observations, trend_threshold_pct) are respected.
    """
    prices = [100.0, 101.5, 102.5]
    # With min_observations=3 and threshold=1.0%, 3 observations with +2.5% becomes Upward Trend
    res = analyze_price_trend(
        prices,
        ticker="TEST",
        period="1mo",
        min_observations=3,
        trend_threshold_pct=1.0,
    )
    assert res.is_sufficient_data is True
    assert res.trend_classification == TrendClassification.UPWARD.value


def test_technical_analysis_agent_class():
    """
    Verifies TechnicalAnalysisAgent wrapper class and historical data forwarding.
    """
    agent = TechnicalAnalysisAgent()
    mock_history = make_mock_historical_response(
        ticker="AAPL",
        period="3mo",
        prices=[150.0, 155.0, 160.0, 168.0, 175.0, 180.0],
    )
    res = agent.analyze_historical_price_trend(ticker="AAPL", period="3mo", historical_data=mock_history)
    assert isinstance(res, TrendAnalysisResponse)
    assert res.ticker == "AAPL"
    assert res.trend_classification == "Upward Trend"
    assert res.observations_count == 6
    assert res.first_close == 150.0
    assert res.latest_close == 180.0


# ── 3. API Route & Integration Tests ─────────────────────────────────────────

def test_api_trend_endpoint_authenticated_upward(client: TestClient):
    """
    End-to-end test: Authenticated user requests 6mo trend for INFY.NS.
    """
    register_and_login(client, "trend_tester_1@example.com")

    upward_prices = [100.0 + i * 3.0 for i in range(15)]
    mock_hist = make_mock_historical_response(ticker="INFY.NS", period="6mo", prices=upward_prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/INFY.NS/trend?period=6mo")
        assert res.status_code == 200
        data = res.json()

        assert data["task_name"] == "Historical price trend analysis"
        assert data["ticker"] == "INFY.NS"
        assert data["period"] == "6mo"
        assert data["observations_count"] == 15
        assert data["trend_classification"] == "Upward Trend"
        assert data["is_sufficient_data"] is True
        assert data["first_close"] == 100.0
        assert data["latest_close"] == 142.0
        assert data["price_change_pct"] == 42.0
        assert data["regression_slope"] == 3.0
        assert data["r_squared"] == 1.0
        assert len(data["explanation"]) > 20


def test_api_trend_endpoint_authenticated_downward(client: TestClient):
    """
    End-to-end test: Authenticated user requests 1mo trend with downward movement.
    """
    register_and_login(client, "trend_tester_2@example.com")

    downward_prices = [200.0 - i * 4.0 for i in range(10)]
    mock_hist = make_mock_historical_response(ticker="TCS.NS", period="1mo", prices=downward_prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/TCS.NS/trend?period=1mo")
        assert res.status_code == 200
        data = res.json()

        assert data["ticker"] == "TCS.NS"
        assert data["trend_classification"] == "Downward Trend"
        assert data["regression_slope"] < 0
        assert data["price_change_pct"] < 0


def test_api_trend_endpoint_authenticated_sideways(client: TestClient):
    """
    End-to-end test: Authenticated user requests trend with sideways movement.
    """
    register_and_login(client, "trend_tester_3@example.com")

    sideways_prices = [100.0, 100.3, 99.7, 100.2, 100.1, 100.4, 99.9]
    mock_hist = make_mock_historical_response(ticker="WIPRO.NS", period="1mo", prices=sideways_prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/WIPRO.NS/trend?period=1mo")
        assert res.status_code == 200
        data = res.json()

        assert data["ticker"] == "WIPRO.NS"
        assert data["trend_classification"] == "Sideways Trend"
        assert abs(data["price_change_pct"]) < 2.0


def test_api_trend_endpoint_insufficient_data(client: TestClient):
    """
    End-to-end test: Stock with fewer than 5 observations returns 200 with 'Insufficient Data'.
    """
    register_and_login(client, "trend_tester_4@example.com")

    short_prices = [100.0, 102.0, 104.0]
    mock_hist = make_mock_historical_response(ticker="AAPL", period="1mo", prices=short_prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/AAPL/trend?period=1mo")
        assert res.status_code == 200
        data = res.json()

        assert data["ticker"] == "AAPL"
        assert data["trend_classification"] == "Insufficient Data"
        assert data["is_sufficient_data"] is False
        assert data["observations_count"] == 3


def test_api_trend_endpoint_unauthenticated_rejected(client: TestClient):
    """
    Verifies that requests without authentication cookie or Bearer token are rejected with 401.
    """
    # Create fresh client without cookies
    unauthed_client = TestClient(client.app)
    res = unauthed_client.get("/api/technical-analysis/INFY.NS/trend")
    assert res.status_code == 401
    assert "Authentication required" in res.json()["detail"]


def test_api_trend_endpoint_invalid_ticker_rejected_400(client: TestClient):
    """
    Verifies that malformed ticker symbols return 400 Bad Request.
    """
    register_and_login(client, "trend_tester_5@example.com")
    res = client.get("/api/technical-analysis/INVALID$$$SYMBOL/trend")
    assert res.status_code == 400
    assert "Invalid stock ticker" in res.json()["detail"]


def test_api_trend_endpoint_invalid_period_rejected_400(client: TestClient):
    """
    Verifies that unsupported periods return 400 Bad Request.
    """
    register_and_login(client, "trend_tester_6@example.com")
    res = client.get("/api/technical-analysis/INFY.NS/trend?period=100years")
    assert res.status_code == 400
    assert "Invalid historical period" in res.json()["detail"]


# ── 4. Module 4 Task 2: Simple Moving Average (SMA) Tests ────────────────────

def test_sma_calculation_known_sample():
    """
    Verifies rolling SMA calculation with known mathematical sample:
    Prices: [10, 20, 30, 40, 50], Window: 3
    Expected SMA: [None, None, 20.0, 30.0, 40.0]
    """
    prices = [10.0, 20.0, 30.0, 40.0, 50.0]
    res = calculate_simple_moving_average(prices, window=3, ticker="INFY.NS", period="1mo")

    assert res.task_name == "Simple Moving Average (SMA)"
    assert res.ticker == "INFY.NS"
    assert res.window == 3
    assert res.observations_count == 5
    assert res.valid_sma_count == 3
    assert res.is_sufficient_data is True
    assert res.sma_values == [None, None, 20.0, 30.0, 40.0]
    assert res.latest_close == 50.0
    assert res.latest_sma == 40.0
    assert res.price_to_sma_pct == 25.0
    assert len(res.series) == 5
    assert res.series[0].sma is None
    assert res.series[2].sma == 20.0
    assert res.series[4].sma == 40.0


def test_sma_calculation_different_windows():
    """
    Verifies SMA calculation across different rolling window sizes (window=2 and window=5).
    """
    prices = [10.0, 20.0, 30.0, 40.0, 50.0]

    # Window = 2: SMA = [None, 15.0, 25.0, 35.0, 45.0]
    res_w2 = calculate_simple_moving_average(prices, window=2)
    assert res_w2.valid_sma_count == 4
    assert res_w2.sma_values == [None, 15.0, 25.0, 35.0, 45.0]
    assert res_w2.latest_sma == 45.0

    # Window = 5: SMA = [None, None, None, None, 30.0]
    res_w5 = calculate_simple_moving_average(prices, window=5)
    assert res_w5.valid_sma_count == 1
    assert res_w5.sma_values == [None, None, None, None, 30.0]
    assert res_w5.latest_sma == 30.0


def test_sma_insufficient_observations():
    """
    Verifies that when observation count is less than window, is_sufficient_data is False.
    """
    prices = [10.0, 20.0, 30.0]
    res = calculate_simple_moving_average(prices, window=5, ticker="TCS.NS")

    assert res.observations_count == 3
    assert res.window == 5
    assert res.is_sufficient_data is False
    assert res.valid_sma_count == 0
    assert res.latest_sma is None
    assert res.price_to_sma_pct is None
    assert res.sma_values == [None, None, None]
    assert "insufficient" in res.explanation.lower()


def test_sma_empty_series():
    """
    Verifies that an empty price list is handled safely without error.
    """
    res = calculate_simple_moving_average([], window=20, ticker="AAPL")
    assert res.observations_count == 0
    assert res.valid_sma_count == 0
    assert res.is_sufficient_data is False
    assert res.latest_close is None
    assert res.latest_sma is None
    assert res.sma_values == []
    assert res.dates == []


def test_sma_missing_and_invalid_values_filtered():
    """
    Verifies that None, NaN, Inf, non-positive values are filtered before SMA calculation.
    """
    raw_prices = [10.0, None, float("nan"), -5.0, 0.0, 20.0, 30.0, 40.0, 50.0]
    res = calculate_simple_moving_average(raw_prices, window=3)

    assert res.observations_count == 5
    assert res.valid_sma_count == 3
    assert res.sma_values == [None, None, 20.0, 30.0, 40.0]
    assert res.latest_sma == 40.0


def test_sma_invalid_window_raises_value_error():
    """
    Verifies that window < 2 raises a ValueError.
    """
    with pytest.raises(ValueError, match="SMA window must be an integer >= 2"):
        calculate_simple_moving_average([10.0, 20.0, 30.0], window=1)

    with pytest.raises(ValueError, match="SMA window must be an integer >= 2"):
        calculate_simple_moving_average([10.0, 20.0, 30.0], window=0)

    with pytest.raises(ValueError, match="SMA window must be an integer >= 2"):
        calculate_simple_moving_average([10.0, 20.0, 30.0], window=-5)


def test_sma_explanation_above_and_below():
    """
    Verifies explanation text accurately reflects above/below moving average positioning.
    """
    # Above SMA: latest 50 > SMA 40
    res_above = calculate_simple_moving_average([10.0, 20.0, 30.0, 40.0, 50.0], window=3, ticker="INFY.NS")
    assert "above" in res_above.explanation
    assert "+25.00%" in res_above.explanation

    # Below SMA: latest 10 < SMA 20
    res_below = calculate_simple_moving_average([50.0, 40.0, 30.0, 20.0, 10.0], window=3, ticker="TCS.NS")
    assert "below" in res_below.explanation
    assert "-50.00%" in res_below.explanation


def test_technical_analysis_agent_calculate_sma():
    """
    Verifies TechnicalAnalysisAgent.calculate_sma OOP method.
    """
    agent = TechnicalAnalysisAgent()
    mock_history = make_mock_historical_response(
        ticker="AAPL",
        period="6mo",
        prices=[100.0, 110.0, 120.0, 130.0, 140.0, 150.0],
    )
    res = agent.calculate_sma(ticker="AAPL", period="6mo", window=3, historical_data=mock_history)
    assert isinstance(res, SMAResponse)
    assert res.ticker == "AAPL"
    assert res.window == 3
    assert res.valid_sma_count == 4
    assert res.latest_close == 150.0
    assert res.latest_sma == 140.0  # (130 + 140 + 150) / 3 = 140.0


# ── 5. API Integration Tests for GET /api/technical-analysis/{ticker}/sma ───

def test_api_sma_endpoint_authenticated_success(client: TestClient):
    """
    End-to-end test: Authenticated user requests 6mo SMA-5 for INFY.NS.
    """
    register_and_login(client, "sma_tester_1@example.com")

    prices = [100.0 + i * 5.0 for i in range(10)]
    mock_hist = make_mock_historical_response(ticker="INFY.NS", period="6mo", prices=prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/INFY.NS/sma?period=6mo&window=5")
        assert res.status_code == 200
        data = res.json()

        assert data["task_name"] == "Simple Moving Average (SMA)"
        assert data["ticker"] == "INFY.NS"
        assert data["period"] == "6mo"
        assert data["window"] == 5
        assert data["observations_count"] == 10
        assert data["valid_sma_count"] == 6
        assert data["is_sufficient_data"] is True
        assert len(data["dates"]) == 10
        assert len(data["sma_values"]) == 10
        assert len(data["series"]) == 10
        assert data["sma_values"][0] is None
        assert data["sma_values"][3] is None
        assert data["sma_values"][4] is not None
        assert data["latest_close"] == 145.0
        assert data["currency"] == "INR"


def test_api_sma_endpoint_unauthenticated_rejected(client: TestClient):
    """
    Verifies that requests without authentication cookie or Bearer token return 401.
    """
    unauthed_client = TestClient(client.app)
    res = unauthed_client.get("/api/technical-analysis/INFY.NS/sma?window=20")
    assert res.status_code == 401
    assert "Authentication required" in res.json()["detail"]


def test_api_sma_endpoint_invalid_window_rejected_400(client: TestClient):
    """
    Verifies that window < 2 returns 400 Bad Request.
    """
    register_and_login(client, "sma_tester_2@example.com")
    res = client.get("/api/technical-analysis/INFY.NS/sma?window=1")
    assert res.status_code == 400
    assert "Window size must be an integer greater than or equal to 2" in res.json()["detail"]


def test_api_sma_endpoint_invalid_period_rejected_400(client: TestClient):
    """
    Verifies that unsupported periods return 400 Bad Request.
    """
    register_and_login(client, "sma_tester_3@example.com")
    res = client.get("/api/technical-analysis/INFY.NS/sma?period=99days")
    assert res.status_code == 400
    assert "Invalid historical period" in res.json()["detail"]


def test_api_sma_endpoint_invalid_ticker_rejected_400(client: TestClient):
    """
    Verifies that malformed tickers return 400 Bad Request.
    """
    register_and_login(client, "sma_tester_4@example.com")
    res = client.get("/api/technical-analysis/INVALID***SYM/sma")
    assert res.status_code == 400
    assert "Invalid stock ticker" in res.json()["detail"]


def test_api_sma_endpoint_insufficient_data(client: TestClient):
    """
    Verifies that a series with fewer observations than window returns 200 with is_sufficient_data: false.
    """
    register_and_login(client, "sma_tester_5@example.com")

    short_prices = [100.0, 105.0, 110.0]
    mock_hist = make_mock_historical_response(ticker="AAPL", period="1mo", prices=short_prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/AAPL/sma?period=1mo&window=10")
        assert res.status_code == 200
        data = res.json()

        assert data["ticker"] == "AAPL"
        assert data["window"] == 10
        assert data["observations_count"] == 3
        assert data["valid_sma_count"] == 0
        assert data["is_sufficient_data"] is False
        assert data["latest_sma"] is None
        assert "insufficient" in data["explanation"].lower()


# ── 5. Module 4 Task 3: Exponential Moving Average (EMA) Tests ────────────────

def test_ema_calculation_known_sample():
    """
    Verifies rolling EMA calculation with known mathematical sample:
    Prices: [10, 20, 30, 40, 50], Window: 3
    Multiplier alpha: 2 / (3 + 1) = 0.5
    i=0: None
    i=1: None
    i=2: Initial EMA = SMA([10, 20, 30]) = 20.0
    i=3: EMA = (40.0 * 0.5) + (20.0 * 0.5) = 30.0
    i=4: EMA = (50.0 * 0.5) + (30.0 * 0.5) = 40.0
    Expected EMA values: [None, None, 20.0, 30.0, 40.0]
    """
    prices = [10.0, 20.0, 30.0, 40.0, 50.0]
    res = calculate_exponential_moving_average(prices, window=3, ticker="INFY.NS", period="1mo")

    assert res.task_name == "Exponential Moving Average (EMA)"
    assert res.ticker == "INFY.NS"
    assert res.window == 3
    assert res.multiplier_alpha == 0.5
    assert res.observations_count == 5
    assert res.valid_ema_count == 3
    assert res.is_sufficient_data is True
    assert res.ema_values == [None, None, 20.0, 30.0, 40.0]
    assert res.latest_close == 50.0
    assert res.latest_ema == 40.0
    assert res.price_to_ema_pct == 25.0
    assert len(res.series) == 5
    assert res.series[0].ema is None
    assert res.series[2].ema == 20.0
    assert res.series[3].ema == 30.0
    assert res.series[4].ema == 40.0


def test_ema_initialization_equals_first_window_sma():
    """
    Verifies that the first calculated EMA (at index window - 1) exactly equals
    the arithmetic mean (SMA) of the first `window` observations.
    """
    prices = [102.5, 104.2, 101.8, 103.0, 106.5, 108.0]
    window = 4
    res = calculate_exponential_moving_average(prices, window=window)

    expected_initial_sma = round(sum(prices[:window]) / float(window), 2)
    assert res.ema_values[window - 1] == expected_initial_sma
    assert res.series[window - 1].ema == expected_initial_sma


def test_ema_recursive_calculation_accuracy():
    """
    Verifies recursive calculation fidelity on a realistic price sequence.
    Formula: EMA_today = (Close_today * alpha) + (EMA_yesterday * (1 - alpha))
    """
    prices = [22.27, 22.19, 22.08, 22.17, 22.18, 22.13, 22.23, 22.43]
    window = 5
    res = calculate_exponential_moving_average(prices, window=window)

    alpha = 2.0 / 6.0
    # Window 5 initial SMA = mean(22.27, 22.19, 22.08, 22.17, 22.18)
    initial_sma = sum(prices[:5]) / 5.0
    running = initial_sma
    assert res.ema_values[4] == round(running, 2)

    # i = 5 (price = 22.13)
    running = (22.13 * alpha) + (running * (1.0 - alpha))
    assert res.ema_values[5] == round(running, 2)

    # i = 6 (price = 22.23)
    running = (22.23 * alpha) + (running * (1.0 - alpha))
    assert res.ema_values[6] == round(running, 2)

    # i = 7 (price = 22.43)
    running = (22.43 * alpha) + (running * (1.0 - alpha))
    assert res.ema_values[7] == round(running, 2)


def test_ema_different_windows():
    """
    Verifies EMA calculations across different window configurations (window=2 and window=5).
    """
    prices = [10.0, 20.0, 30.0, 40.0, 50.0]

    # Window = 2: alpha = 2 / (2 + 1) = 2/3 = 0.666667
    # i=0: None
    # i=1: initial SMA = (10 + 20) / 2 = 15.0
    # i=2: 30 * (2/3) + 15 * (1/3) = 20 + 5 = 25.0
    # i=3: 40 * (2/3) + 25 * (1/3) = 26.6667 + 8.3333 = 35.0
    # i=4: 50 * (2/3) + 35 * (1/3) = 33.3333 + 11.6667 = 45.0
    res_w2 = calculate_exponential_moving_average(prices, window=2)
    assert res_w2.window == 2
    assert res_w2.multiplier_alpha == 0.666667
    assert res_w2.valid_ema_count == 4
    assert res_w2.ema_values == [None, 15.0, 25.0, 35.0, 45.0]
    assert res_w2.latest_ema == 45.0

    # Window = 5: alpha = 2 / 6 = 1/3 = 0.333333
    # i=0..3: None
    # i=4: initial SMA = (10+20+30+40+50) / 5 = 30.0
    res_w5 = calculate_exponential_moving_average(prices, window=5)
    assert res_w5.window == 5
    assert res_w5.multiplier_alpha == 0.333333
    assert res_w5.valid_ema_count == 1
    assert res_w5.ema_values == [None, None, None, None, 30.0]
    assert res_w5.latest_ema == 30.0


def test_ema_insufficient_observations():
    """
    Verifies graceful handling when price observations are fewer than the window size.
    """
    prices = [100.0, 105.0, 102.0]
    res = calculate_exponential_moving_average(prices, window=5, ticker="AAPL", period="1mo")

    assert res.observations_count == 3
    assert res.window == 5
    assert res.valid_ema_count == 0
    assert res.is_sufficient_data is False
    assert res.latest_ema is None
    assert res.price_to_ema_pct is None
    assert res.ema_values == [None, None, None]
    assert "insufficient" in res.explanation.lower()


def test_ema_empty_series():
    """
    Verifies behavior when price series is empty.
    """
    res = calculate_exponential_moving_average([], window=10, ticker="EMPTY")
    assert res.observations_count == 0
    assert res.valid_ema_count == 0
    assert res.is_sufficient_data is False
    assert res.latest_close is None
    assert res.latest_ema is None
    assert res.price_to_ema_pct is None
    assert res.dates == []
    assert res.ema_values == []
    assert res.series == []


def test_ema_missing_and_invalid_values_filtered():
    """
    Verifies that None, non-numeric, zero, and negative values are cleanly filtered out.
    """
    raw_prices = [10.0, None, "invalid", -5.0, 20.0, 0.0, 30.0, 40.0, 50.0]
    raw_dates = ["d1", "d2", "d3", "d4", "d5", "d6", "d7", "d8", "d9"]
    res = calculate_exponential_moving_average(raw_prices, window=3, dates=raw_dates)

    assert res.observations_count == 5
    assert res.dates == ["d1", "d5", "d7", "d8", "d9"]
    assert res.valid_ema_count == 3
    assert res.ema_values == [None, None, 20.0, 30.0, 40.0]


def test_ema_invalid_window_raises_value_error():
    """
    Verifies that window < 2 raises a ValueError.
    """
    with pytest.raises(ValueError, match="EMA window must be an integer >= 2"):
        calculate_exponential_moving_average([10.0, 20.0], window=1)

    with pytest.raises(ValueError, match="EMA window must be an integer >= 2"):
        calculate_exponential_moving_average([10.0, 20.0], window=-5)


def test_ema_explanation_above_and_below():
    """
    Verifies explanation text when latest close is above or below latest EMA.
    """
    exp_above = generate_ema_explanation(
        ticker="INFY.NS",
        period="6mo",
        window=20,
        count=100,
        valid_ema_count=81,
        latest_close=1850.0,
        latest_ema=1800.0,
        price_to_ema_pct=2.78,
        multiplier_alpha=0.095238,
        currency="INR",
    )
    assert "above" in exp_above
    assert "₹1850.00" in exp_above
    assert "₹1800.00" in exp_above
    assert "+2.78%" in exp_above

    exp_below = generate_ema_explanation(
        ticker="TCS.NS",
        period="6mo",
        window=20,
        count=100,
        valid_ema_count=81,
        latest_close=3500.0,
        latest_ema=3600.0,
        price_to_ema_pct=-2.78,
        multiplier_alpha=0.095238,
        currency="INR",
    )
    assert "below" in exp_below
    assert "₹3500.00" in exp_below
    assert "-2.78%" in exp_below


def test_technical_analysis_agent_calculate_ema():
    """
    Verifies TechnicalAnalysisAgent.calculate_ema method with mock historical data.
    """
    agent = TechnicalAnalysisAgent()
    prices = [100.0 + i * 5.0 for i in range(10)]
    mock_hist = make_mock_historical_response(ticker="INFY.NS", period="6mo", prices=prices)

    res = agent.calculate_ema(ticker="INFY.NS", period="6mo", window=5, historical_data=mock_hist)
    assert isinstance(res, EMAResponse)
    assert res.task_name == "Exponential Moving Average (EMA)"
    assert res.ticker == "INFY.NS"
    assert res.currency == "INR"
    assert res.window == 5
    assert res.multiplier_alpha == 0.333333
    assert res.observations_count == 10
    assert res.valid_ema_count == 6


def test_api_ema_endpoint_authenticated_success(client: TestClient):
    """
    End-to-end API test: Authenticated user requests EMA for INFY.NS.
    """
    register_and_login(client, "ema_tester_1@example.com")

    prices = [100.0 + i * 5.0 for i in range(10)]
    mock_hist = make_mock_historical_response(ticker="INFY.NS", period="6mo", prices=prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/INFY.NS/ema?period=6mo&window=5")
        assert res.status_code == 200
        data = res.json()

        assert data["task_name"] == "Exponential Moving Average (EMA)"
        assert data["ticker"] == "INFY.NS"
        assert data["period"] == "6mo"
        assert data["window"] == 5
        assert data["multiplier_alpha"] == 0.333333
        assert data["observations_count"] == 10
        assert data["valid_ema_count"] == 6
        assert data["is_sufficient_data"] is True
        assert len(data["dates"]) == 10
        assert len(data["ema_values"]) == 10
        assert len(data["series"]) == 10
        assert data["ema_values"][0] is None
        assert data["ema_values"][3] is None
        assert data["ema_values"][4] is not None
        assert data["latest_close"] == 145.0
        assert data["currency"] == "INR"


def test_api_ema_endpoint_unauthenticated_rejected(client: TestClient):
    """
    Verifies that requests without authentication return 401 Unauthorized.
    """
    unauthed_client = TestClient(client.app)
    res = unauthed_client.get("/api/technical-analysis/INFY.NS/ema?window=20")
    assert res.status_code == 401
    assert "Authentication required" in res.json()["detail"]


def test_api_ema_endpoint_invalid_window_rejected_400(client: TestClient):
    """
    Verifies that window < 2 returns 400 Bad Request.
    """
    register_and_login(client, "ema_tester_2@example.com")
    res = client.get("/api/technical-analysis/INFY.NS/ema?window=1")
    assert res.status_code == 400
    assert "Window size must be an integer greater than or equal to 2" in res.json()["detail"]


def test_api_ema_endpoint_invalid_period_rejected_400(client: TestClient):
    """
    Verifies that unsupported periods return 400 Bad Request.
    """
    register_and_login(client, "ema_tester_3@example.com")
    res = client.get("/api/technical-analysis/INFY.NS/ema?period=century")
    assert res.status_code == 400
    assert "Invalid historical period" in res.json()["detail"]


def test_api_ema_endpoint_invalid_ticker_rejected_400(client: TestClient):
    """
    Verifies that malformed tickers return 400 Bad Request.
    """
    register_and_login(client, "ema_tester_4@example.com")
    res = client.get("/api/technical-analysis/INVALID***SYM/ema")
    assert res.status_code == 400
    assert "Invalid stock ticker" in res.json()["detail"]


def test_api_ema_endpoint_insufficient_data(client: TestClient):
    """
    Verifies that a series with fewer observations than window returns 200 with is_sufficient_data: false.
    """
    register_and_login(client, "ema_tester_5@example.com")

    short_prices = [100.0, 105.0, 110.0]
    mock_hist = make_mock_historical_response(ticker="AAPL", period="1mo", prices=short_prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/AAPL/ema?period=1mo&window=10")
        assert res.status_code == 200
        data = res.json()

        assert data["ticker"] == "AAPL"
        assert data["window"] == 10
        assert data["observations_count"] == 3
        assert data["valid_ema_count"] == 0
        assert data["is_sufficient_data"] is False
        assert data["latest_ema"] is None
        assert "insufficient" in data["explanation"].lower()


# ── 6. Module 4 Task 4: Relative Strength Index (RSI) Tests ───────────────────

def test_rsi_calculation_known_sample():
    """
    Verifies Wilder's RSI calculation with known mathematical sample:
    Prices: [100.0, 102.0, 101.0, 103.0, 105.0], Window: 2
    Changes:
      k=1 (100->102): +2.0 (gain=2.0, loss=0.0)
      k=2 (102->101): -1.0 (gain=0.0, loss=1.0)
    Initial avg_gain = 2.0 / 2 = 1.0, avg_loss = 1.0 / 2 = 0.5
    RS = 1.0 / 0.5 = 2.0
    RSI at i=2: 100 - (100 / 3) = 66.67
    k=3 (101->103): +2.0 (gain=2.0, loss=0.0)
      avg_gain = ((1.0 * 1) + 2.0) / 2 = 1.5
      avg_loss = ((0.5 * 1) + 0.0) / 2 = 0.25
      RS = 1.5 / 0.25 = 6.0
      RSI at i=3: 100 - (100 / 7) = 85.71
    k=4 (103->105): +2.0 (gain=2.0, loss=0.0)
      avg_gain = ((1.5 * 1) + 2.0) / 2 = 1.75
      avg_loss = ((0.25 * 1) + 0.0) / 2 = 0.125
      RS = 1.75 / 0.125 = 14.0
      RSI at i=4: 100 - (100 / 15) = 93.33
    Expected RSI: [None, None, 66.67, 85.71, 93.33]
    """
    prices = [100.0, 102.0, 101.0, 103.0, 105.0]
    res = calculate_relative_strength_index(prices, window=2, ticker="INFY.NS", period="1mo")

    assert res.task_name == "Relative Strength Index (RSI)"
    assert res.ticker == "INFY.NS"
    assert res.window == 2
    assert res.observations_count == 5
    assert res.valid_rsi_count == 3
    assert res.is_sufficient_data is True
    assert res.rsi_values == [None, None, 66.67, 85.71, 93.33]
    assert res.latest_close == 105.0
    assert res.latest_rsi == 93.33
    assert len(res.series) == 5
    assert res.series[0].rsi is None
    assert res.series[1].rsi is None
    assert res.series[2].rsi == 66.67
    assert res.series[3].rsi == 85.71
    assert res.series[4].rsi == 93.33


def test_rsi_initial_average_gain_calculation():
    """
    Verifies that the initial average gain is the exact arithmetic mean of the first `window` gains.
    """
    prices = [10.0, 12.0, 11.0, 15.0]  # window = 3 changes: (+2, -1, +4), gains: [2, 0, 4]
    window = 3
    # sum of gains = 6.0, window = 3 -> avg_gain = 2.0
    # sum of losses = 1.0, window = 3 -> avg_loss = 1.0 / 3 = 0.333333
    # RS = 2.0 / 0.333333 = 6.0
    # RSI = 100 - (100 / 7) = 85.71
    res = calculate_relative_strength_index(prices, window=window)
    assert res.rsi_values[window] == 85.71


def test_rsi_initial_average_loss_calculation():
    """
    Verifies that the initial average loss is the exact arithmetic mean of the first `window` losses.
    """
    prices = [20.0, 18.0, 19.0, 14.0]  # window = 3 changes: (-2, +1, -5), losses: [2, 0, 5]
    window = 3
    # sum of gains = 1.0 -> avg_gain = 1/3
    # sum of losses = 7.0 -> avg_loss = 7/3
    # RS = (1/3) / (7/3) = 1/7 = 0.142857
    # RSI = 100 - (100 / (1 + 1/7)) = 100 - (100 / (8/7)) = 100 - 87.5 = 12.5
    res = calculate_relative_strength_index(prices, window=window)
    assert res.rsi_values[window] == 12.50


def test_rsi_wilder_smoothing_subsequent_values():
    """
    Verifies subsequent Wilder exponential smoothing:
    avg = ((prev_avg * (window - 1)) + current) / window
    """
    prices = [100.0, 102.0, 101.0, 103.0, 105.0]
    res = calculate_relative_strength_index(prices, window=2)
    # At i=3: RS was 6.0, RSI = 85.71
    # At i=4: RS was 14.0, RSI = 93.33
    assert res.rsi_values[3] == 85.71
    assert res.rsi_values[4] == 93.33


def test_rsi_different_windows():
    """
    Verifies RSI calculations across different window sizes (window=2, window=5, window=14).
    """
    prices = [100.0 + i * 2.0 for i in range(20)]

    res_w2 = calculate_relative_strength_index(prices, window=2)
    assert res_w2.window == 2
    assert res_w2.valid_rsi_count == 18

    res_w5 = calculate_relative_strength_index(prices, window=5)
    assert res_w5.window == 5
    assert res_w5.valid_rsi_count == 15

    res_w14 = calculate_relative_strength_index(prices, window=14)
    assert res_w14.window == 14
    assert res_w14.valid_rsi_count == 6


def test_rsi_insufficient_observations():
    """
    Verifies graceful handling when price observations are fewer than window + 1.
    """
    prices = [100.0, 102.0, 104.0]
    res = calculate_relative_strength_index(prices, window=5, ticker="AAPL", period="1mo")

    assert res.observations_count == 3
    assert res.window == 5
    assert res.valid_rsi_count == 0
    assert res.is_sufficient_data is False
    assert res.latest_rsi is None
    assert res.rsi_values == [None, None, None]
    assert "insufficient" in res.explanation.lower()


def test_rsi_empty_input():
    """
    Verifies behavior when price series is empty.
    """
    res = calculate_relative_strength_index([], window=14, ticker="EMPTY")
    assert res.observations_count == 0
    assert res.valid_rsi_count == 0
    assert res.is_sufficient_data is False
    assert res.latest_close is None
    assert res.latest_rsi is None
    assert res.dates == []
    assert res.rsi_values == []
    assert res.series == []


def test_rsi_constant_prices_rsi_50():
    """
    Verifies that when prices remain completely constant (zero gains and zero losses), RSI = 50.0.
    """
    prices = [100.0, 100.0, 100.0, 100.0, 100.0]
    res = calculate_relative_strength_index(prices, window=2)
    assert res.valid_rsi_count == 3
    assert res.rsi_values == [None, None, 50.0, 50.0, 50.0]
    assert res.latest_rsi == 50.0


def test_rsi_prices_only_increase_rsi_100():
    """
    Verifies that when prices only increase (positive gains, zero losses), RSI = 100.0.
    """
    prices = [10.0, 20.0, 30.0, 40.0, 50.0]
    res = calculate_relative_strength_index(prices, window=2)
    assert res.valid_rsi_count == 3
    assert res.rsi_values == [None, None, 100.0, 100.0, 100.0]
    assert res.latest_rsi == 100.0


def test_rsi_prices_only_decrease_rsi_0():
    """
    Verifies that when prices only decrease (zero gains, positive losses), RSI = 0.0.
    """
    prices = [50.0, 40.0, 30.0, 20.0, 10.0]
    res = calculate_relative_strength_index(prices, window=2)
    assert res.valid_rsi_count == 3
    assert res.rsi_values == [None, None, 0.0, 0.0, 0.0]
    assert res.latest_rsi == 0.0


def test_rsi_mixed_gains_and_losses():
    """
    Verifies that realistic alternating price movements produce intermediate RSI values.
    """
    prices = [100.0, 105.0, 102.0, 108.0, 104.0, 110.0, 107.0]
    res = calculate_relative_strength_index(prices, window=3)
    assert res.valid_rsi_count == 4
    for val in res.rsi_values[3:]:
        assert val is not None
        assert 0.0 <= val <= 100.0


def test_rsi_missing_and_invalid_values_filtered():
    """
    Verifies that None, invalid strings, zero, and negative values are cleanly filtered.
    """
    raw_prices = [100.0, None, "bad_data", -10.0, 102.0, 0.0, 101.0, 103.0, 105.0]
    raw_dates = ["d1", "d2", "d3", "d4", "d5", "d6", "d7", "d8", "d9"]
    res = calculate_relative_strength_index(raw_prices, window=2, dates=raw_dates)

    assert res.observations_count == 5
    assert res.dates == ["d1", "d5", "d7", "d8", "d9"]
    assert res.valid_rsi_count == 3
    assert res.rsi_values == [None, None, 66.67, 85.71, 93.33]


def test_rsi_chronological_date_alignment():
    """
    Verifies that date alignment is strictly preserved across inputs and outputs.
    """
    prices = [50.0, 52.0, 51.0, 53.0]
    dates = ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"]
    res = calculate_relative_strength_index(prices, window=2, dates=dates)

    assert len(res.dates) == 4
    assert len(res.rsi_values) == 4
    assert len(res.series) == 4
    for i in range(4):
        assert res.series[i].date == dates[i]
        assert res.series[i].close == prices[i]
        assert res.series[i].rsi == res.rsi_values[i]


def test_rsi_values_constrained_between_0_and_100():
    """
    Verifies that compute_rsi_from_averages always clamps values strictly within [0.0, 100.0].
    """
    assert compute_rsi_from_averages(0.0, 0.0) == 50.0
    assert compute_rsi_from_averages(10.0, 0.0) == 100.0
    assert compute_rsi_from_averages(0.0, 10.0) == 0.0
    assert compute_rsi_from_averages(1000000.0, 0.0001) <= 100.0
    assert compute_rsi_from_averages(0.0001, 1000000.0) >= 0.0


def test_rsi_explanation_oversold_neutral_overbought():
    """
    Verifies explanation text for oversold (< 30), neutral (30-70), and overbought (> 70) regions.
    Also verifies non-guarantee/disclaimer text.
    """
    exp_overbought = generate_rsi_explanation(
        ticker="INFY.NS",
        period="6mo",
        window=14,
        count=100,
        valid_rsi_count=86,
        latest_close=1850.0,
        latest_rsi=76.50,
        currency="INR",
    )
    assert "Overbought" in exp_overbought
    assert "76.50" in exp_overbought
    assert "not constitute buy or sell signals" in exp_overbought

    exp_oversold = generate_rsi_explanation(
        ticker="INFY.NS",
        period="6mo",
        window=14,
        count=100,
        valid_rsi_count=86,
        latest_close=1100.0,
        latest_rsi=24.20,
        currency="INR",
    )
    assert "Oversold" in exp_oversold
    assert "24.20" in exp_oversold

    exp_neutral = generate_rsi_explanation(
        ticker="INFY.NS",
        period="6mo",
        window=14,
        count=100,
        valid_rsi_count=86,
        latest_close=1450.0,
        latest_rsi=52.30,
        currency="INR",
    )
    assert "Neutral" in exp_neutral
    assert "52.30" in exp_neutral


def test_rsi_invalid_window_raises_value_error():
    """
    Verifies that window < 2 raises a ValueError.
    """
    with pytest.raises(ValueError, match="RSI window must be an integer >= 2"):
        calculate_relative_strength_index([10.0, 20.0, 30.0], window=1)

    with pytest.raises(ValueError, match="RSI window must be an integer >= 2"):
        calculate_relative_strength_index([10.0, 20.0, 30.0], window=-10)


def test_technical_analysis_agent_calculate_rsi():
    """
    Verifies TechnicalAnalysisAgent.calculate_rsi method with mock historical data.
    """
    agent = TechnicalAnalysisAgent()
    prices = [100.0 + i * 2.0 for i in range(20)]
    mock_hist = make_mock_historical_response(ticker="INFY.NS", period="6mo", prices=prices)

    res = agent.calculate_rsi(ticker="INFY.NS", period="6mo", window=14, historical_data=mock_hist)
    assert isinstance(res, RSIResponse)
    assert res.task_name == "Relative Strength Index (RSI)"
    assert res.ticker == "INFY.NS"
    assert res.currency == "INR"
    assert res.window == 14
    assert res.observations_count == 20
    assert res.valid_rsi_count == 6
    assert res.is_sufficient_data is True


def test_api_rsi_endpoint_authenticated_success(client: TestClient):
    """
    End-to-end API test: Authenticated user requests RSI for INFY.NS.
    """
    register_and_login(client, "rsi_tester_1@example.com")

    prices = [100.0 + i * 3.0 for i in range(20)]
    mock_hist = make_mock_historical_response(ticker="INFY.NS", period="6mo", prices=prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/INFY.NS/rsi?period=6mo&window=14")
        assert res.status_code == 200
        data = res.json()

        assert data["task_name"] == "Relative Strength Index (RSI)"
        assert data["ticker"] == "INFY.NS"
        assert data["period"] == "6mo"
        assert data["window"] == 14
        assert data["observations_count"] == 20
        assert data["valid_rsi_count"] == 6
        assert data["is_sufficient_data"] is True
        assert len(data["dates"]) == 20
        assert len(data["rsi_values"]) == 20
        assert len(data["series"]) == 20
        assert data["rsi_values"][0] is None
        assert data["rsi_values"][13] is None
        assert data["rsi_values"][14] is not None
        assert data["currency"] == "INR"


def test_api_rsi_endpoint_unauthenticated_rejected(client: TestClient):
    """
    Verifies that requests without authentication return 401 Unauthorized.
    """
    unauthed_client = TestClient(client.app)
    res = unauthed_client.get("/api/technical-analysis/INFY.NS/rsi?window=14")
    assert res.status_code == 401
    assert "Authentication required" in res.json()["detail"]


def test_api_rsi_endpoint_invalid_params_rejected_400(client: TestClient):
    """
    Verifies that invalid ticker, invalid period, and window < 2 return 400 Bad Request.
    """
    register_and_login(client, "rsi_tester_2@example.com")

    # Invalid ticker
    res1 = client.get("/api/technical-analysis/INVALID$$$SYM/rsi")
    assert res1.status_code == 400
    assert "Invalid stock ticker" in res1.json()["detail"]

    # Invalid period
    res2 = client.get("/api/technical-analysis/INFY.NS/rsi?period=millennium")
    assert res2.status_code == 400
    assert "Invalid historical period" in res2.json()["detail"]

    # Invalid window
    res3 = client.get("/api/technical-analysis/INFY.NS/rsi?window=1")
    assert res3.status_code == 400
    assert "Window size must be an integer greater than or equal to 2" in res3.json()["detail"]


def test_api_rsi_endpoint_insufficient_data(client: TestClient):
    """
    Verifies that a series with fewer observations than window + 1 returns 200 with is_sufficient_data: false.
    """
    register_and_login(client, "rsi_tester_3@example.com")

    short_prices = [100.0, 105.0, 102.0]
    mock_hist = make_mock_historical_response(ticker="AAPL", period="1mo", prices=short_prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/AAPL/rsi?period=1mo&window=14")
        assert res.status_code == 200
        data = res.json()

        assert data["ticker"] == "AAPL"
        assert data["window"] == 14
        assert data["observations_count"] == 3
        assert data["valid_rsi_count"] == 0
        assert data["is_sufficient_data"] is False
        assert data["latest_rsi"] is None
        assert "insufficient" in data["explanation"].lower()


# ── 7. Module 4 Task 5: Moving Average Convergence Divergence (MACD) Tests ───

def test_macd_fast_and_slow_ema_calculation():
    """
    Verifies that fast and slow EMAs inside MACD use the Task 3 standard SMA-seeded EMA calculation.
    """
    prices = [10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0]
    fast_series = _calculate_raw_ema_series(prices, window=2)
    slow_series = _calculate_raw_ema_series(prices, window=4)

    assert fast_series[0] is None
    assert fast_series[1] == 10.5  # (10 + 11) / 2
    assert fast_series[2] == 11.5  # 12 * (2/3) + 10.5 * (1/3) = 8 + 3.5 = 11.5

    assert slow_series[0] is None
    assert slow_series[1] is None
    assert slow_series[2] is None
    assert slow_series[3] == 11.5  # (10 + 11 + 12 + 13) / 4 = 11.5
    assert round(slow_series[4], 4) == 12.5000  # 14 * 0.4 + 11.5 * 0.6 = 5.6 + 6.9 = 12.5


def test_macd_line_calculation():
    """
    Verifies MACD Line = Fast EMA - Slow EMA.
    Pre-slow-window positions are None.
    """
    prices = [10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0]
    res = calculate_macd(prices, fast_window=2, slow_window=4, signal_window=2)

    assert res.macd_values[0] is None
    assert res.macd_values[1] is None
    assert res.macd_values[2] is None
    assert res.macd_values[3] == 1.0  # Fast(12.5) - Slow(11.5) = 1.0
    assert res.macd_values[4] == 1.0  # Fast(13.5) - Slow(12.5) = 1.0
    assert res.macd_values[5] == 1.0  # Fast(14.5) - Slow(13.5) = 1.0
    assert res.macd_values[6] == 1.0  # Fast(15.5) - Slow(14.5) = 1.0


def test_macd_signal_line_initialization_and_recursive_calculation():
    """
    Verifies:
    1. Signal Line is seeded with the SMA of the first `signal_window` valid MACD values.
    2. Subsequent Signal Line values use recursive EMA smoothing with alpha = 2 / (signal_window + 1).
    """
    prices = [10.0, 15.0, 12.0, 20.0, 18.0, 25.0]
    res = calculate_macd(prices, fast_window=2, slow_window=4, signal_window=2)

    # Slow window 4 starts at i=3. Valid MACDs at i=3, 4, 5.
    # Signal window 2:
    # First valid signal at i=4: initial SMA of MACD[3] and MACD[4]
    assert res.signal_values[0] is None
    assert res.signal_values[1] is None
    assert res.signal_values[2] is None
    assert res.signal_values[3] is None
    assert res.signal_values[4] == 2.59
    assert res.signal_values[5] == 2.96


def test_macd_histogram_calculation():
    """
    Verifies MACD Histogram = MACD Line - Signal Line.
    Histogram is available only when both MACD line and Signal line are non-None.
    """
    prices = [10.0, 15.0, 12.0, 20.0, 18.0, 25.0]
    res = calculate_macd(prices, fast_window=2, slow_window=4, signal_window=2)

    assert res.histogram_values[0] is None
    assert res.histogram_values[1] is None
    assert res.histogram_values[2] is None
    assert res.histogram_values[3] is None
    assert res.histogram_values[4] == -0.55  # 2.05 - 2.59 = -0.54... -> -0.55
    assert res.histogram_values[5] == 0.19   # 3.15 - 2.96 = +0.185... -> +0.19


def test_macd_different_window_combinations():
    """
    Verifies MACD calculation with custom window configurations (fast=3, slow=6, signal=3).
    """
    prices = [100.0 + i * 2.0 for i in range(25)]
    res = calculate_macd(prices, fast_window=3, slow_window=6, signal_window=3)

    assert res.fast_window == 3
    assert res.slow_window == 6
    assert res.signal_window == 3
    assert res.observations_count == 25
    # Valid MACD begins at index slow - 1 = 5 (20 valid MACD values)
    assert res.valid_macd_count == 20
    # Valid Signal begins at index (slow - 1) + (signal - 1) = 5 + 2 = 7 (18 valid signal values)
    assert res.valid_signal_count == 18
    assert res.valid_histogram_count == 18
    assert res.is_sufficient_data is True


def test_macd_fast_window_must_be_smaller_than_slow():
    """
    Verifies ValueError when fast_window >= slow_window.
    """
    prices = [10.0, 12.0, 14.0, 16.0]
    with pytest.raises(ValueError, match="must be strictly less than slow window"):
        calculate_macd(prices, fast_window=10, slow_window=10)

    with pytest.raises(ValueError, match="must be strictly less than slow window"):
        calculate_macd(prices, fast_window=15, slow_window=10)


def test_macd_invalid_window_values():
    """
    Verifies ValueError when fast < 2, slow < 3, or signal < 2.
    """
    prices = [10.0, 12.0, 14.0, 16.0]
    with pytest.raises(ValueError, match="Fast window must be an integer >= 2"):
        calculate_macd(prices, fast_window=1, slow_window=10, signal_window=5)

    with pytest.raises(ValueError, match="Slow window must be an integer >= 3"):
        calculate_macd(prices, fast_window=2, slow_window=2, signal_window=5)

    with pytest.raises(ValueError, match="Signal window must be an integer >= 2"):
        calculate_macd(prices, fast_window=2, slow_window=5, signal_window=1)


def test_macd_insufficient_observations():
    """
    Verifies handling when observations are fewer than slow_window + signal_window - 1.
    """
    prices = [100.0, 102.0, 104.0, 106.0]
    res = calculate_macd(prices, fast_window=12, slow_window=26, signal_window=9, ticker="AAPL", period="1mo")

    assert res.observations_count == 4
    assert res.valid_macd_count == 0
    assert res.valid_signal_count == 0
    assert res.valid_histogram_count == 0
    assert res.is_sufficient_data is False
    assert res.latest_macd is None
    assert res.latest_signal is None
    assert res.latest_histogram is None
    assert "insufficient" in res.explanation.lower()


def test_macd_empty_input():
    """
    Verifies behavior when price series is empty.
    """
    res = calculate_macd([], fast_window=12, slow_window=26, signal_window=9, ticker="EMPTY")
    assert res.observations_count == 0
    assert res.valid_macd_count == 0
    assert res.valid_signal_count == 0
    assert res.valid_histogram_count == 0
    assert res.is_sufficient_data is False
    assert res.latest_close is None
    assert res.latest_macd is None
    assert res.latest_signal is None
    assert res.latest_histogram is None
    assert res.dates == []
    assert res.macd_values == []
    assert res.signal_values == []
    assert res.histogram_values == []
    assert res.series == []


def test_macd_missing_and_invalid_price_values():
    """
    Verifies that None, invalid strings, zero, and negative values are cleanly filtered.
    """
    raw_prices = [10.0, None, "bad", -5.0, 11.0, 0.0, 12.0, 13.0, 14.0, 15.0, 16.0]
    raw_dates = ["d1", "d2", "d3", "d4", "d5", "d6", "d7", "d8", "d9", "d10", "d11"]
    res = calculate_macd(raw_prices, fast_window=2, slow_window=4, signal_window=2, dates=raw_dates)

    assert res.observations_count == 7
    assert res.dates == ["d1", "d5", "d7", "d8", "d9", "d10", "d11"]
    assert res.valid_macd_count == 4
    assert res.valid_signal_count == 3
    assert res.valid_histogram_count == 3


def test_macd_chronological_date_alignment():
    """
    Verifies that date alignment is strictly preserved across all arrays and series points.
    """
    prices = [10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0]
    dates = [f"2026-01-0{i+1}" for i in range(7)]
    res = calculate_macd(prices, fast_window=2, slow_window=4, signal_window=2, dates=dates)

    assert len(res.dates) == 7
    assert len(res.macd_values) == 7
    assert len(res.signal_values) == 7
    assert len(res.histogram_values) == 7
    assert len(res.series) == 7

    for i in range(7):
        assert res.dates[i] == dates[i]
        assert res.series[i].date == dates[i]
        assert res.series[i].close == prices[i]
        assert res.series[i].macd == res.macd_values[i]
        assert res.series[i].signal == res.signal_values[i]
        assert res.series[i].histogram == res.histogram_values[i]


def test_macd_correct_null_warmup_positions():
    """
    Verifies that null warm-up positions are exact:
    - MACD Line is None for indices 0 .. slow_window - 2
    - Signal Line is None for indices 0 .. (slow_window + signal_window - 3)
    - Histogram is None for indices 0 .. (slow_window + signal_window - 3)
    """
    prices = [100.0 + i for i in range(40)]
    fast = 12
    slow = 26
    signal = 9
    res = calculate_macd(prices, fast_window=fast, slow_window=slow, signal_window=signal)

    # First valid MACD is at index slow - 1 = 25
    for i in range(25):
        assert res.macd_values[i] is None
    assert res.macd_values[25] is not None

    # First valid Signal and Histogram is at index 26 + 9 - 2 = 33
    for i in range(33):
        assert res.signal_values[i] is None
        assert res.histogram_values[i] is None
    assert res.signal_values[33] is not None
    assert res.histogram_values[33] is not None


def test_macd_equal_length_response_arrays():
    """
    Verifies every output list has identical length equal to observations_count.
    """
    prices = [50.0 + i * 1.5 for i in range(50)]
    res = calculate_macd(prices, fast_window=12, slow_window=26, signal_window=9)

    n = res.observations_count
    assert len(res.dates) == n
    assert len(res.macd_values) == n
    assert len(res.signal_values) == n
    assert len(res.histogram_values) == n
    assert len(res.series) == n


def test_macd_positive_negative_zero_histogram():
    """
    Verifies positive, negative, and zero histogram values on known patterns.
    """
    # Monotonically increasing prices produce constant positive MACD and zero histogram
    flat_gain = [10.0 + i * 2.0 for i in range(10)]
    res_flat = calculate_macd(flat_gain, fast_window=2, slow_window=4, signal_window=2)
    assert res_flat.histogram_values[-1] == 0.0

    # Accelerating price growth produces positive histogram
    accel = [10.0, 11.0, 12.0, 13.0, 15.0, 18.0, 25.0]
    res_accel = calculate_macd(accel, fast_window=2, slow_window=4, signal_window=2)
    assert res_accel.histogram_values[-1] > 0.0

    # Decelerating/falling price produces negative histogram
    decel = [25.0, 24.0, 23.0, 22.0, 20.0, 16.0, 10.0]
    res_decel = calculate_macd(decel, fast_window=2, slow_window=4, signal_window=2)
    assert res_decel.histogram_values[-1] < 0.0


def test_macd_explanation_above_below_equal():
    """
    Verifies explanation text for MACD above, below, and equal to Signal line, and non-predictive disclaimer.
    """
    exp_above = generate_macd_explanation(
        ticker="INFY.NS",
        period="6mo",
        fast_window=12,
        slow_window=26,
        signal_window=9,
        count=100,
        valid_histogram_count=66,
        latest_close=1850.0,
        latest_macd=15.20,
        latest_signal=12.10,
        latest_histogram=3.10,
        currency="INR",
    )
    assert "above" in exp_above
    assert "+15.20" in exp_above
    assert "+12.10" in exp_above
    assert "+3.10" in exp_above
    assert "positive upward momentum divergence" in exp_above
    assert "do not guarantee future price trends or constitute buy/sell signals" in exp_above

    exp_below = generate_macd_explanation(
        ticker="INFY.NS",
        period="6mo",
        fast_window=12,
        slow_window=26,
        signal_window=9,
        count=100,
        valid_histogram_count=66,
        latest_close=1850.0,
        latest_macd=10.00,
        latest_signal=14.50,
        latest_histogram=-4.50,
        currency="INR",
    )
    assert "below" in exp_below
    assert "negative downward momentum divergence" in exp_below

    exp_equal = generate_macd_explanation(
        ticker="INFY.NS",
        period="6mo",
        fast_window=12,
        slow_window=26,
        signal_window=9,
        count=100,
        valid_histogram_count=66,
        latest_close=1850.0,
        latest_macd=12.00,
        latest_signal=12.00,
        latest_histogram=0.00,
        currency="INR",
    )
    assert "equal to" in exp_equal
    assert "neutral convergence at parity" in exp_equal


def test_technical_analysis_agent_calculate_macd():
    """
    Verifies TechnicalAnalysisAgent.calculate_macd method with mock historical data.
    """
    agent = TechnicalAnalysisAgent()
    prices = [100.0 + i * 2.0 for i in range(40)]
    mock_hist = make_mock_historical_response(ticker="INFY.NS", period="6mo", prices=prices)

    res = agent.calculate_macd(
        ticker="INFY.NS",
        period="6mo",
        fast_window=12,
        slow_window=26,
        signal_window=9,
        historical_data=mock_hist,
    )
    assert isinstance(res, MACDResponse)
    assert res.task_name == "Moving Average Convergence Divergence (MACD)"
    assert res.ticker == "INFY.NS"
    assert res.currency == "INR"
    assert res.fast_window == 12
    assert res.slow_window == 26
    assert res.signal_window == 9
    assert res.observations_count == 40
    assert res.valid_macd_count == 15
    assert res.valid_signal_count == 7
    assert res.valid_histogram_count == 7
    assert res.is_sufficient_data is True


def test_api_macd_endpoint_authenticated_success(client: TestClient):
    """
    End-to-end API test: Authenticated user requests MACD for INFY.NS.
    """
    register_and_login(client, "macd_tester_1@example.com")

    prices = [100.0 + i * 2.0 for i in range(40)]
    mock_hist = make_mock_historical_response(ticker="INFY.NS", period="6mo", prices=prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/INFY.NS/macd?period=6mo&fast_window=12&slow_window=26&signal_window=9")
        assert res.status_code == 200
        data = res.json()

        assert data["task_name"] == "Moving Average Convergence Divergence (MACD)"
        assert data["ticker"] == "INFY.NS"
        assert data["period"] == "6mo"
        assert data["fast_window"] == 12
        assert data["slow_window"] == 26
        assert data["signal_window"] == 9
        assert data["observations_count"] == 40
        assert data["valid_macd_count"] == 15
        assert data["valid_signal_count"] == 7
        assert data["valid_histogram_count"] == 7
        assert data["is_sufficient_data"] is True
        assert len(data["dates"]) == 40
        assert len(data["macd_values"]) == 40
        assert len(data["signal_values"]) == 40
        assert len(data["histogram_values"]) == 40
        assert len(data["series"]) == 40
        assert data["currency"] == "INR"


def test_api_macd_endpoint_unauthenticated_rejected(client: TestClient):
    """
    Verifies that requests without authentication return 401 Unauthorized.
    """
    unauthed_client = TestClient(client.app)
    res = unauthed_client.get("/api/technical-analysis/INFY.NS/macd")
    assert res.status_code == 401
    assert "Authentication required" in res.json()["detail"]


def test_api_macd_endpoint_invalid_params_rejected_400(client: TestClient):
    """
    Verifies that invalid ticker, invalid period, fast >= slow, and windows below minimum return 400 Bad Request.
    """
    register_and_login(client, "macd_tester_2@example.com")

    # Invalid ticker
    res1 = client.get("/api/technical-analysis/BAD$$$SYM/macd")
    assert res1.status_code == 400
    assert "Invalid stock ticker" in res1.json()["detail"]

    # Invalid period
    res2 = client.get("/api/technical-analysis/INFY.NS/macd?period=eternity")
    assert res2.status_code == 400
    assert "Invalid historical period" in res2.json()["detail"]

    # Fast >= Slow
    res3 = client.get("/api/technical-analysis/INFY.NS/macd?fast_window=26&slow_window=26")
    assert res3.status_code == 400
    assert "must be strictly less than slow window" in res3.json()["detail"]

    # Fast < 2
    res4 = client.get("/api/technical-analysis/INFY.NS/macd?fast_window=1&slow_window=26")
    assert res4.status_code == 400
    assert "Fast window size must be an integer greater than or equal to 2" in res4.json()["detail"]

    # Slow < 3
    res5 = client.get("/api/technical-analysis/INFY.NS/macd?fast_window=2&slow_window=2")
    assert res5.status_code == 400
    assert "Slow window size must be an integer greater than or equal to 3" in res5.json()["detail"]

    # Signal < 2
    res6 = client.get("/api/technical-analysis/INFY.NS/macd?fast_window=12&slow_window=26&signal_window=1")
    assert res6.status_code == 400
    assert "Signal window size must be an integer greater than or equal to 2" in res6.json()["detail"]


def test_api_macd_endpoint_insufficient_data(client: TestClient):
    """
    Verifies that a series with fewer observations than slow + signal - 1 returns 200 with is_sufficient_data: false.
    """
    register_and_login(client, "macd_tester_3@example.com")

    short_prices = [100.0 + i for i in range(10)]
    mock_hist = make_mock_historical_response(ticker="AAPL", period="1mo", prices=short_prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/AAPL/macd?period=1mo&fast_window=12&slow_window=26&signal_window=9")
        assert res.status_code == 200
        data = res.json()

        assert data["ticker"] == "AAPL"
        assert data["observations_count"] == 10
        assert data["valid_macd_count"] == 0
        assert data["valid_signal_count"] == 0
        assert data["valid_histogram_count"] == 0
        assert data["is_sufficient_data"] is False
        assert data["latest_macd"] is None
        assert data["latest_signal"] is None
        assert data["latest_histogram"] is None
        assert "insufficient" in data["explanation"].lower()


# ── 8. Module 4 Task 6: Historical Volatility Tests ───────────────────────────

def test_volatility_log_returns_calculation():
    """
    Verifies daily logarithmic return calculation: r_t = ln(P_t / P_{t-1}).
    """
    prices = [100.0, 105.0, 95.0]
    returns = calculate_log_returns(prices)

    assert len(returns) == 2
    assert round(returns[0], 6) == round(math.log(105.0 / 100.0), 6)
    assert round(returns[1], 6) == round(math.log(95.0 / 105.0), 6)


def test_volatility_sample_standard_deviation_ddof1():
    """
    Verifies that sample standard deviation uses ddof=1 (dividing by N - 1).
    """
    prices = [100.0, 102.0, 101.0, 103.0]
    returns = calculate_log_returns(prices)
    mean_r = sum(returns) / len(returns)
    var = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1)
    expected_std = math.sqrt(var)

    res = calculate_historical_volatility(prices, rolling_window=2)
    assert res.daily_volatility == round(expected_std * 100.0, 2)


def test_volatility_annualization_sqrt_252():
    """
    Verifies standard annualization scaling: daily_std * sqrt(252) * 100.
    """
    prices = [100.0, 102.0, 101.0, 103.0]
    res = calculate_historical_volatility(prices, rolling_window=2)

    returns = calculate_log_returns(prices)
    mean_r = sum(returns) / len(returns)
    var = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1)
    daily_std = math.sqrt(var)
    expected_ann = round(daily_std * math.sqrt(252) * 100.0, 2)

    assert res.annualized_volatility == expected_ann


def test_volatility_known_sample_calculation():
    """
    Verifies exact calculations against hand-computed sample:
    Prices: [100.0, 102.0, 101.0, 103.0], rolling_window: 2
    Expected:
      daily_volatility = 1.71%
      annualized_volatility = 27.09%
      rolling_volatility_values = [None, None, 33.29, 33.07]
      latest_rolling_volatility = 33.07%
    """
    prices = [100.0, 102.0, 101.0, 103.0]
    res = calculate_historical_volatility(prices, rolling_window=2, ticker="INFY.NS", period="1mo")

    assert res.task_name == "Historical volatility calculation"
    assert res.ticker == "INFY.NS"
    assert res.observations_count == 4
    assert res.valid_returns_count == 3
    assert res.rolling_window == 2
    assert res.daily_volatility == 1.71
    assert res.annualized_volatility == 27.09
    assert res.rolling_volatility_values == [None, None, 33.29, 33.07]
    assert res.latest_rolling_volatility == 33.07
    assert res.is_sufficient_data is True


def test_volatility_daily_and_annualized_metrics():
    """
    Verifies that daily volatility and annualized volatility are clearly distinguished.
    Annualized volatility must equal daily_volatility * sqrt(252) within rounding tolerance.
    """
    prices = [100.0, 103.0, 98.0, 104.0, 99.0, 105.0, 101.0, 106.0, 102.0, 107.0, 103.0, 108.0]
    res = calculate_historical_volatility(prices, rolling_window=5)

    assert res.daily_volatility is not None
    assert res.annualized_volatility is not None
    assert res.annualized_volatility > res.daily_volatility
    ratio = res.annualized_volatility / res.daily_volatility
    assert abs(ratio - math.sqrt(252)) < 0.2


def test_volatility_rolling_calculation_and_alignment():
    """
    Verifies rolling volatility series length, warm-up None values, and first valid value alignment.
    For rolling_window=3, first valid value is at index 3 (4th price observation).
    """
    prices = [100.0, 101.0, 99.0, 102.0, 104.0, 103.0]
    res = calculate_historical_volatility(prices, rolling_window=3)

    assert len(res.rolling_volatility_values) == 6
    assert res.rolling_volatility_values[0] is None
    assert res.rolling_volatility_values[1] is None
    assert res.rolling_volatility_values[2] is None
    assert res.rolling_volatility_values[3] is not None
    assert res.rolling_volatility_values[4] is not None
    assert res.rolling_volatility_values[5] is not None


def test_volatility_rolling_window_configurations():
    """
    Verifies calculations across different rolling windows (window=2, window=5, window=20).
    """
    prices = [100.0 + i for i in range(30)]

    res_w2 = calculate_historical_volatility(prices, rolling_window=2)
    assert res_w2.rolling_window == 2
    assert sum(1 for v in res_w2.rolling_volatility_values if v is not None) == 28

    res_w5 = calculate_historical_volatility(prices, rolling_window=5)
    assert res_w5.rolling_window == 5
    assert sum(1 for v in res_w5.rolling_volatility_values if v is not None) == 25

    res_w20 = calculate_historical_volatility(prices, rolling_window=20)
    assert res_w20.rolling_window == 20
    assert sum(1 for v in res_w20.rolling_volatility_values if v is not None) == 10


def test_volatility_rolling_warmup_null_positions():
    """
    Verifies that for window=20, exactly the first 20 observations have None for rolling volatility,
    and index 20 (21st price) has the first valid value.
    """
    prices = [100.0 + i * 0.5 for i in range(25)]
    res = calculate_historical_volatility(prices, rolling_window=20)

    for i in range(20):
        assert res.rolling_volatility_values[i] is None
        assert res.series[i].rolling_volatility is None

    assert res.rolling_volatility_values[20] is not None
    assert res.series[20].rolling_volatility is not None


def test_volatility_insufficient_historical_observations():
    """
    Verifies behavior when price observations are fewer than rolling_window + 1.
    is_sufficient_data must be False and latest_rolling_volatility must be None.
    """
    prices = [100.0, 102.0, 104.0, 106.0]
    res = calculate_historical_volatility(prices, rolling_window=20, ticker="AAPL", period="1mo")

    assert res.observations_count == 4
    assert res.valid_returns_count == 3
    assert res.rolling_window == 20
    assert res.is_sufficient_data is False
    assert res.latest_rolling_volatility is None
    # Overall volatility can still be computed if n >= 3
    assert res.annualized_volatility is not None
    assert all(v is None for v in res.rolling_volatility_values)
    assert "warm-up" in res.explanation.lower() or "insufficient" in res.explanation.lower()


def test_volatility_empty_input():
    """
    Verifies behavior when input prices list is empty.
    """
    res = calculate_historical_volatility([], rolling_window=20, ticker="EMPTY")

    assert res.observations_count == 0
    assert res.valid_returns_count == 0
    assert res.daily_volatility is None
    assert res.annualized_volatility is None
    assert res.latest_rolling_volatility is None
    assert res.is_sufficient_data is False
    assert res.dates == []
    assert res.rolling_volatility_values == []
    assert res.series == []


def test_volatility_deterministic_missing_observation_example():
    """
    Required deterministic test:
    Prices: [100, 102, None, 105, 106]
    Expected return alignment:
    - First observation: null.
    - Second observation: ln(102 / 100).
    - Third observation: null.
    - Fourth observation: null because the previous original observation was invalid.
    - Fifth observation: ln(106 / 105).
    Expected valid daily returns: 2.
    """
    prices = [100.0, 102.0, None, 105.0, 106.0]
    dates = ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04", "2026-01-05"]
    res = calculate_historical_volatility(prices, rolling_window=2, dates=dates)

    # Observations count preserves full input sequence length
    assert res.observations_count == 5
    assert res.valid_returns_count == 2
    assert res.dates == dates
    assert len(res.series) == 5
    assert len(res.rolling_volatility_values) == 5

    # Series alignment checks
    # 1st observation: close=100.0, log_return=None
    assert res.series[0].close == 100.0
    assert res.series[0].log_return is None
    assert res.series[0].rolling_volatility is None

    # 2nd observation: close=102.0, log_return=ln(102 / 100)
    expected_r1 = round(math.log(102.0 / 100.0) * 100.0, 4)
    assert res.series[1].close == 102.0
    assert res.series[1].log_return == expected_r1
    assert res.series[1].rolling_volatility is None  # window=2 warm-up

    # 3rd observation: close=None, log_return=None
    assert res.series[2].close is None
    assert res.series[2].log_return is None
    assert res.series[2].rolling_volatility is None

    # 4th observation: close=105.0, log_return=None (previous was invalid/None, reset continuity)
    assert res.series[3].close == 105.0
    assert res.series[3].log_return is None
    assert res.series[3].rolling_volatility is None

    # 5th observation: close=106.0, log_return=ln(106 / 105) (previous 105 was valid)
    expected_r2 = round(math.log(106.0 / 105.0) * 100.0, 4)
    assert res.series[4].close == 106.0
    assert res.series[4].log_return == expected_r2
    assert res.series[4].rolling_volatility is None  # only 1 consecutive return, needs 2

    # Overall volatility computed from the 2 valid returns with ddof=1
    r1_raw = math.log(102.0 / 100.0)
    r2_raw = math.log(106.0 / 105.0)
    mean_r = (r1_raw + r2_raw) / 2.0
    var_r = ((r1_raw - mean_r) ** 2 + (r2_raw - mean_r) ** 2) / (2 - 1)
    expected_daily_vol = round(math.sqrt(var_r) * 100.0, 2)
    expected_ann_vol = round(math.sqrt(var_r) * math.sqrt(252) * 100.0, 2)

    assert res.daily_volatility == expected_daily_vol
    assert res.annualized_volatility == expected_ann_vol
    assert all(v is None for v in res.rolling_volatility_values)
    assert res.is_sufficient_data is False


def test_volatility_nan_between_valid_prices():
    """
    Verifies that NaN between valid prices resets continuity and is not bridged.
    """
    prices = [100.0, 102.0, float("nan"), 105.0, 106.0]
    res = calculate_historical_volatility(prices, rolling_window=2)

    assert res.observations_count == 5
    assert res.valid_returns_count == 2
    assert res.series[0].log_return is None
    assert res.series[1].log_return == round(math.log(102.0 / 100.0) * 100.0, 4)
    assert res.series[2].close is None and res.series[2].log_return is None
    assert res.series[3].close == 105.0 and res.series[3].log_return is None  # no bridged return
    assert res.series[4].close == 106.0 and res.series[4].log_return == round(math.log(106.0 / 105.0) * 100.0, 4)


def test_volatility_zero_between_valid_prices():
    """
    Verifies that zero price between valid prices resets continuity and is not bridged.
    """
    prices = [100.0, 102.0, 0.0, 105.0, 106.0]
    res = calculate_historical_volatility(prices, rolling_window=2)

    assert res.observations_count == 5
    assert res.valid_returns_count == 2
    assert res.series[1].log_return is not None
    assert res.series[2].close is None and res.series[2].log_return is None
    assert res.series[3].close == 105.0 and res.series[3].log_return is None  # no bridged return
    assert res.series[4].log_return is not None


def test_volatility_negative_price_between_valid_prices():
    """
    Verifies that negative price between valid prices resets continuity and is not bridged.
    """
    prices = [100.0, 102.0, -50.0, 105.0, 106.0]
    res = calculate_historical_volatility(prices, rolling_window=2)

    assert res.observations_count == 5
    assert res.valid_returns_count == 2
    assert res.series[1].log_return is not None
    assert res.series[2].close is None and res.series[2].log_return is None
    assert res.series[3].close == 105.0 and res.series[3].log_return is None  # no bridged return
    assert res.series[4].log_return is not None


def test_volatility_invalid_non_numeric_between_valid_prices():
    """
    Verifies that corrupt non-numeric value between valid prices resets continuity.
    """
    prices = [100.0, 102.0, "bad_input", 105.0, 106.0]
    res = calculate_historical_volatility(prices, rolling_window=2)

    assert res.observations_count == 5
    assert res.valid_returns_count == 2
    assert res.series[2].close is None and res.series[2].log_return is None
    assert res.series[3].log_return is None
    assert res.series[4].log_return is not None


def test_volatility_rolling_window_reset_and_recovery():
    """
    Verifies that a missing observation resets the rolling return window to null,
    and rolling volatility becomes available again only after a complete consecutive valid-return window.
    """
    # Prices: [100, 102, 104, None, 105, 106, 108] with window=2
    # Returns:
    # i=0 (100): None, consecutive=0 -> rolling=None
    # i=1 (102): r1, consecutive=1 -> rolling=None (warm-up)
    # i=2 (104): r2, consecutive=2 -> rolling=valid!
    # i=3 (None): None, consecutive=0 -> rolling=None (RESET!)
    # i=4 (105): None, consecutive=0 -> rolling=None
    # i=5 (106): r4, consecutive=1 -> rolling=None (warm-up again)
    # i=6 (108): r5, consecutive=2 -> rolling=valid!
    prices = [100.0, 102.0, 104.0, None, 105.0, 106.0, 108.0]
    res = calculate_historical_volatility(prices, rolling_window=2)

    assert res.observations_count == 7
    assert res.valid_returns_count == 4  # r1, r2, r4, r5

    # Check rolling values
    assert res.rolling_volatility_values[0] is None
    assert res.rolling_volatility_values[1] is None
    assert res.rolling_volatility_values[2] is not None  # Available

    # Broken continuity by missing observation at index 3
    assert res.rolling_volatility_values[3] is None  # Reset
    assert res.rolling_volatility_values[4] is None  # Reset
    assert res.rolling_volatility_values[5] is None  # Warm-up (1 consecutive return)

    # Recovered after 2 consecutive returns at index 6
    assert res.rolling_volatility_values[6] is not None  # Available again!
    assert res.latest_rolling_volatility == res.rolling_volatility_values[6]
    assert res.is_sufficient_data is True


def test_volatility_missing_and_invalid_closing_prices():
    """
    Verifies that None, invalid strings, zero, and negative closing prices preserve date alignment
    without bridging across missing observations.
    """
    raw_prices = [100.0, None, "bad_data", -10.0, 102.0, 0.0, 101.0, 103.0]
    raw_dates = ["d1", "d2", "d3", "d4", "d5", "d6", "d7", "d8"]
    res = calculate_historical_volatility(raw_prices, rolling_window=2, dates=raw_dates)

    assert res.observations_count == 8
    assert res.dates == raw_dates
    assert len(res.series) == 8
    for i in range(8):
        assert res.series[i].date == raw_dates[i]

    # Only d7 -> d8 is a valid consecutive pair (both 101.0 and 103.0 are valid positive prices)
    assert res.valid_returns_count == 1
    assert res.series[7].log_return == round(math.log(103.0 / 101.0) * 100.0, 4)
    # All other 7 observations have log_return = None
    for i in range(7):
        assert res.series[i].log_return is None


def test_volatility_zero_and_negative_prices_rejected():
    """
    Verifies that series containing only negative or zero prices returns safe result without errors.
    """
    res = calculate_historical_volatility([-10.0, 0.0, -5.0], rolling_window=2)
    assert res.observations_count == 3
    assert res.valid_returns_count == 0
    assert res.is_sufficient_data is False
    assert res.daily_volatility is None
    assert res.annualized_volatility is None


def test_volatility_chronological_date_alignment():
    """
    Verifies that date alignment is strictly preserved across all returned lists.
    """
    prices = [100.0, 102.0, 101.0, 103.0]
    dates = ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"]
    res = calculate_historical_volatility(prices, rolling_window=2, dates=dates)

    assert len(res.dates) == 4
    assert len(res.rolling_volatility_values) == 4
    assert len(res.series) == 4

    for i in range(4):
        assert res.dates[i] == dates[i]
        assert res.series[i].date == dates[i]
        assert res.series[i].close == prices[i]
        assert res.series[i].rolling_volatility == res.rolling_volatility_values[i]

    assert res.series[0].log_return is None
    assert res.series[1].log_return is not None


def test_volatility_equal_response_array_lengths():
    """
    Verifies that dates, rolling_volatility_values, and series have identical lengths.
    """
    prices = [100.0 + i for i in range(35)]
    res = calculate_historical_volatility(prices, rolling_window=20)

    n = res.observations_count
    assert len(res.dates) == n
    assert len(res.rolling_volatility_values) == n
    assert len(res.series) == n


def test_volatility_correct_response_schema():
    """
    Verifies that HistoricalVolatilityResponse schema validation succeeds.
    """
    prices = [100.0, 102.0, 101.0, 103.0, 105.0]
    res = calculate_historical_volatility(prices, rolling_window=2, ticker="INFY.NS", period="6mo", currency="INR")

    assert isinstance(res, HistoricalVolatilityResponse)
    assert res.task_name == "Historical volatility calculation"
    assert res.ticker == "INFY.NS"
    assert res.period == "6mo"
    assert res.currency == "INR"
    assert res.count == res.observations_count


def test_volatility_explanation_tiers_and_disclaimer():
    """
    Verifies explanation generation across lower (<15%), moderate (15-35%), and higher (>35%) tiers,
    and checks that non-predictive disclaimers are present.
    """
    exp_lower = generate_volatility_explanation(
        ticker="INFY.NS",
        period="6mo",
        rolling_window=20,
        count=100,
        valid_returns_count=99,
        daily_volatility=0.65,
        annualized_volatility=10.32,
        latest_rolling_volatility=9.85,
    )
    assert "Lower historical volatility" in exp_lower
    assert "10.32%" in exp_lower
    assert "do not predict future volatility" in exp_lower

    exp_mod = generate_volatility_explanation(
        ticker="INFY.NS",
        period="6mo",
        rolling_window=20,
        count=100,
        valid_returns_count=99,
        daily_volatility=1.45,
        annualized_volatility=23.02,
        latest_rolling_volatility=22.40,
    )
    assert "Moderate historical volatility" in exp_mod
    assert "23.02%" in exp_mod

    exp_high = generate_volatility_explanation(
        ticker="INFY.NS",
        period="6mo",
        rolling_window=20,
        count=100,
        valid_returns_count=99,
        daily_volatility=3.10,
        annualized_volatility=49.21,
        latest_rolling_volatility=48.50,
    )
    assert "Higher historical volatility" in exp_high
    assert "49.21%" in exp_high


def test_volatility_invalid_window_raises_value_error():
    """
    Verifies that rolling_window < 2 raises a ValueError.
    """
    with pytest.raises(ValueError, match="Rolling window must be an integer >= 2"):
        calculate_historical_volatility([10.0, 11.0, 12.0], rolling_window=1)

    with pytest.raises(ValueError, match="Rolling window must be an integer >= 2"):
        calculate_historical_volatility([10.0, 11.0, 12.0], rolling_window=-5)


def test_technical_analysis_agent_calculate_historical_volatility():
    """
    Verifies TechnicalAnalysisAgent.calculate_historical_volatility method with mock historical data.
    """
    agent = TechnicalAnalysisAgent()
    prices = [100.0 + i * 2.0 for i in range(25)]
    mock_hist = make_mock_historical_response(ticker="INFY.NS", period="6mo", prices=prices)

    res = agent.calculate_historical_volatility(
        ticker="INFY.NS",
        period="6mo",
        window=20,
        historical_data=mock_hist,
    )
    assert isinstance(res, HistoricalVolatilityResponse)
    assert res.task_name == "Historical volatility calculation"
    assert res.ticker == "INFY.NS"
    assert res.currency == "INR"
    assert res.rolling_window == 20
    assert res.observations_count == 25
    assert res.valid_returns_count == 24
    assert res.is_sufficient_data is True


def test_api_volatility_endpoint_authenticated_success(client: TestClient):
    """
    End-to-end API test: Authenticated user requests volatility for INFY.NS.
    """
    register_and_login(client, "vol_tester_1@example.com")

    prices = [100.0 + i * 1.5 for i in range(25)]
    mock_hist = make_mock_historical_response(ticker="INFY.NS", period="6mo", prices=prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/INFY.NS/volatility?period=6mo&window=20")
        assert res.status_code == 200
        data = res.json()

        assert data["task_name"] == "Historical volatility calculation"
        assert data["ticker"] == "INFY.NS"
        assert data["period"] == "6mo"
        assert data["rolling_window"] == 20
        assert data["observations_count"] == 25
        assert data["valid_returns_count"] == 24
        assert data["is_sufficient_data"] is True
        assert data["daily_volatility"] is not None
        assert data["annualized_volatility"] is not None
        assert data["latest_rolling_volatility"] is not None
        assert len(data["dates"]) == 25
        assert len(data["rolling_volatility_values"]) == 25
        assert len(data["series"]) == 25
        assert data["currency"] == "INR"


def test_api_volatility_endpoint_unauthenticated_rejected(client: TestClient):
    """
    Verifies that requests without authentication return 401 Unauthorized.
    """
    unauthed_client = TestClient(client.app)
    res = unauthed_client.get("/api/technical-analysis/INFY.NS/volatility")
    assert res.status_code == 401
    assert "Authentication required" in res.json()["detail"]


def test_api_volatility_endpoint_invalid_params_rejected_400(client: TestClient):
    """
    Verifies that invalid ticker, invalid period, and window < 2 return 400 Bad Request.
    """
    register_and_login(client, "vol_tester_2@example.com")

    # Invalid ticker
    res1 = client.get("/api/technical-analysis/BAD$$$SYM/volatility")
    assert res1.status_code == 400
    assert "Invalid stock ticker" in res1.json()["detail"]

    # Invalid period
    res2 = client.get("/api/technical-analysis/INFY.NS/volatility?period=infinity")
    assert res2.status_code == 400
    assert "Invalid historical period" in res2.json()["detail"]

    # Window < 2
    res3 = client.get("/api/technical-analysis/INFY.NS/volatility?window=1")
    assert res3.status_code == 400
    assert "Window size must be an integer greater than or equal to 2" in res3.json()["detail"]


def test_api_volatility_endpoint_insufficient_data(client: TestClient):
    """
    Verifies that a series with fewer observations than rolling_window + 1 returns 200 with is_sufficient_data: false.
    """
    register_and_login(client, "vol_tester_3@example.com")

    short_prices = [100.0, 102.0, 101.0, 103.0]
    mock_hist = make_mock_historical_response(ticker="AAPL", period="1mo", prices=short_prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/AAPL/volatility?period=1mo&window=20")
        assert res.status_code == 200
        data = res.json()

        assert data["ticker"] == "AAPL"
        assert data["observations_count"] == 4
        assert data["valid_returns_count"] == 3
        assert data["rolling_window"] == 20
        assert data["is_sufficient_data"] is False
        assert data["latest_rolling_volatility"] is None
        assert "insufficient" in data["explanation"].lower() or "warm-up" in data["explanation"].lower()


# ── 10. Module 4 Task 8: Identification of Predefined Technical Conditions Tests ──

def make_mock_indicator_suite(
    ticker="INFY.NS",
    period="6mo",
    trend_class=TrendClassification.UPWARD.value,
    trend_sufficient=True,
    latest_close=1100.0,
    latest_sma=1080.0,
    latest_ema=1070.0,
    sma_series_tuples=None,  # [(date, sma, ema)]
    latest_rsi=55.0,
    rsi_sufficient=True,
    latest_hist=1.5,
    macd_series_tuples=None,  # [(date, macd, signal)]
    macd_sufficient=True,
    latest_vol=22.5,
    vol_sufficient=True,
):
    """
    Constructs a synchronized suite of Tasks 1-6 responses for deterministic testing of evaluate_technical_conditions.
    """
    from app.agents.technical_analysis.schemas import (
        TrendAnalysisResponse,
        SMAResponse,
        SMAPoint,
        EMAResponse,
        EMAPoint,
        RSIResponse,
        RSIPoint,
        MACDResponse,
        MACDPoint,
        HistoricalVolatilityResponse,
        HistoricalVolatilityPoint,
    )

    dates = ["2026-01-01", "2026-01-02", "2026-01-03"]

    trend_res = TrendAnalysisResponse(
        ticker=ticker,
        period=period,
        observations_count=len(dates),
        first_close=1000.0,
        latest_close=latest_close,
        price_change_pct=10.0 if trend_class == TrendClassification.UPWARD.value else (-10.0 if trend_class == TrendClassification.DOWNWARD.value else 0.5),
        regression_slope=2.0 if trend_class == TrendClassification.UPWARD.value else (-2.0 if trend_class == TrendClassification.DOWNWARD.value else 0.05),
        r_squared=0.95,
        trend_classification=trend_class,
        explanation=f"Mock trend classification: {trend_class}",
        is_sufficient_data=trend_sufficient,
        start_date=dates[0],
        end_date=dates[-1],
        currency="INR" if ticker.endswith(".NS") else "USD",
    )

    sma_pts = []
    ema_pts = []
    if sma_series_tuples:
        for d, s, e in sma_series_tuples:
            sma_pts.append(SMAPoint(date=d, close=latest_close, sma=s))
            ema_pts.append(EMAPoint(date=d, close=latest_close, ema=e))
    else:
        for d in dates:
            sma_pts.append(SMAPoint(date=d, close=latest_close, sma=latest_sma))
            ema_pts.append(EMAPoint(date=d, close=latest_close, ema=latest_ema))

    sma_res = SMAResponse(
        ticker=ticker,
        period=period,
        window=20,
        observations_count=len(sma_pts),
        valid_sma_count=sum(1 for p in sma_pts if p.sma is not None),
        is_sufficient_data=any(p.sma is not None for p in sma_pts),
        latest_close=latest_close,
        latest_sma=sma_pts[-1].sma if sma_pts else latest_sma,
        currency="INR" if ticker.endswith(".NS") else "USD",
        dates=[p.date for p in sma_pts],
        sma_values=[p.sma for p in sma_pts],
        series=sma_pts,
        explanation="Mock SMA explanation",
    )

    ema_res = EMAResponse(
        ticker=ticker,
        period=period,
        window=20,
        multiplier_alpha=round(2.0 / 21.0, 4),
        observations_count=len(ema_pts),
        valid_ema_count=sum(1 for p in ema_pts if p.ema is not None),
        is_sufficient_data=any(p.ema is not None for p in ema_pts),
        latest_close=latest_close,
        latest_ema=ema_pts[-1].ema if ema_pts else latest_ema,
        currency="INR" if ticker.endswith(".NS") else "USD",
        dates=[p.date for p in ema_pts],
        ema_values=[p.ema for p in ema_pts],
        series=ema_pts,
        explanation="Mock EMA explanation",
    )

    rsi_pts = [RSIPoint(date=d, close=latest_close, rsi=latest_rsi if rsi_sufficient else None) for d in dates]
    rsi_res = RSIResponse(
        ticker=ticker,
        period=period,
        window=14,
        observations_count=len(rsi_pts),
        valid_rsi_count=len(rsi_pts) if rsi_sufficient else 0,
        is_sufficient_data=rsi_sufficient,
        latest_close=latest_close,
        latest_rsi=latest_rsi if rsi_sufficient else None,
        dates=dates,
        rsi_values=[p.rsi for p in rsi_pts],
        series=rsi_pts,
        explanation="Mock RSI explanation",
    )

    macd_pts = []
    if macd_series_tuples:
        for d, m, s in macd_series_tuples:
            h = (m - s) if (m is not None and s is not None) else None
            macd_pts.append(MACDPoint(date=d, close=latest_close, macd=m, signal=s, histogram=h))
    else:
        for d in dates:
            m = 2.0 if macd_sufficient else None
            s = 0.5 if macd_sufficient else None
            h = latest_hist if macd_sufficient else None
            macd_pts.append(MACDPoint(date=d, close=latest_close, macd=m, signal=s, histogram=h))

    macd_res = MACDResponse(
        ticker=ticker,
        period=period,
        fast_window=12,
        slow_window=26,
        signal_window=9,
        observations_count=len(macd_pts),
        valid_macd_count=sum(1 for p in macd_pts if p.macd is not None),
        valid_signal_count=sum(1 for p in macd_pts if p.signal is not None),
        valid_histogram_count=sum(1 for p in macd_pts if p.histogram is not None),
        is_sufficient_data=macd_sufficient,
        latest_close=latest_close,
        latest_macd=macd_pts[-1].macd if macd_pts else None,
        latest_signal=macd_pts[-1].signal if macd_pts else None,
        latest_histogram=macd_pts[-1].histogram if macd_pts else latest_hist,
        dates=[p.date for p in macd_pts],
        macd_values=[p.macd for p in macd_pts],
        signal_values=[p.signal for p in macd_pts],
        histogram_values=[p.histogram for p in macd_pts],
        series=macd_pts,
        explanation="Mock MACD explanation",
    )

    vol_pts = [
        HistoricalVolatilityPoint(
            date=d,
            close=latest_close,
            log_return=0.01 if vol_sufficient else None,
            rolling_volatility=latest_vol if vol_sufficient else None,
        )
        for d in dates
    ]
    vol_res = HistoricalVolatilityResponse(
        ticker=ticker,
        period=period,
        observations_count=len(vol_pts),
        valid_returns_count=len(vol_pts) if vol_sufficient else 0,
        rolling_window=20,
        daily_volatility=0.014 if vol_sufficient else None,
        annualized_volatility=latest_vol if vol_sufficient else None,
        latest_rolling_volatility=latest_vol if vol_sufficient else None,
        is_sufficient_data=vol_sufficient,
        currency="INR" if ticker.endswith(".NS") else "USD",
        dates=dates,
        rolling_volatility_values=[p.rolling_volatility for p in vol_pts],
        series=vol_pts,
        explanation="Mock Volatility explanation",
    )

    return trend_res, sma_res, ema_res, rsi_res, macd_res, vol_res


def test_task8_evaluate_all_25_conditions_structure_and_counts():
    """
    Verifies that evaluate_technical_conditions returns exactly 25 conditions
    covering all 5 predefined categories, correct counts, and non-predictive governance disclaimer.
    """
    trend_r, sma_r, ema_r, rsi_r, macd_r, vol_r = make_mock_indicator_suite()
    res = evaluate_technical_conditions(
        ticker="INFY.NS",
        period="6mo",
        trend_res=trend_r,
        sma_res=sma_r,
        ema_res=ema_r,
        rsi_res=rsi_r,
        macd_res=macd_r,
        volatility_res=vol_r,
    )

    assert isinstance(res, TechnicalConditionsResponse)
    assert res.task_name == "Identification of predefined technical conditions"
    assert res.ticker == "INFY.NS"
    assert res.period == "6mo"
    assert res.total_conditions == 25
    assert len(res.conditions) == 25

    # Check category distribution: 4 trend, 6 moving_average, 4 rsi, 6 macd, 5 volatility
    cat_counts = {}
    for c in res.conditions:
        cat_counts[c.category] = cat_counts.get(c.category, 0) + 1

    assert cat_counts[ConditionCategory.TREND] == 4
    assert cat_counts[ConditionCategory.MOVING_AVERAGE] == 6
    assert cat_counts[ConditionCategory.RSI] == 4
    assert cat_counts[ConditionCategory.MACD] == 6
    assert cat_counts[ConditionCategory.VOLATILITY] == 5

    # Counts integrity
    assert res.detected_count + res.not_detected_count + res.insufficient_data_count == 25
    assert res.disclaimer is not None
    assert "do not predict future price trends" in res.disclaimer.lower()


def test_task8_trend_conditions_detection():
    """
    Verifies detection of Upward, Downward, Sideways, and Insufficient Data trend conditions.
    """
    # 1. Upward Trend
    t_up, sma_r, ema_r, rsi_r, macd_r, vol_r = make_mock_indicator_suite(trend_class=TrendClassification.UPWARD.value)
    res_up = evaluate_technical_conditions("INFY.NS", "6mo", t_up, sma_r, ema_r, rsi_r, macd_r, vol_r)
    c_map_up = {c.condition_id: c for c in res_up.conditions}
    assert c_map_up["upward_trend"].status == ConditionStatus.DETECTED
    assert c_map_up["upward_trend"].is_detected is True
    assert c_map_up["downward_trend"].status == ConditionStatus.NOT_DETECTED
    assert c_map_up["sideways_trend"].status == ConditionStatus.NOT_DETECTED
    assert c_map_up["trend_insufficient_data"].status == ConditionStatus.NOT_DETECTED

    # 2. Downward Trend
    t_down, sma_r, ema_r, rsi_r, macd_r, vol_r = make_mock_indicator_suite(trend_class=TrendClassification.DOWNWARD.value)
    res_down = evaluate_technical_conditions("INFY.NS", "6mo", t_down, sma_r, ema_r, rsi_r, macd_r, vol_r)
    c_map_down = {c.condition_id: c for c in res_down.conditions}
    assert c_map_down["upward_trend"].status == ConditionStatus.NOT_DETECTED
    assert c_map_down["downward_trend"].status == ConditionStatus.DETECTED
    assert c_map_down["downward_trend"].is_detected is True
    assert c_map_down["sideways_trend"].status == ConditionStatus.NOT_DETECTED

    # 3. Sideways Trend
    t_side, sma_r, ema_r, rsi_r, macd_r, vol_r = make_mock_indicator_suite(trend_class=TrendClassification.SIDEWAYS.value)
    res_side = evaluate_technical_conditions("INFY.NS", "6mo", t_side, sma_r, ema_r, rsi_r, macd_r, vol_r)
    c_map_side = {c.condition_id: c for c in res_side.conditions}
    assert c_map_side["sideways_trend"].status == ConditionStatus.DETECTED
    assert c_map_side["upward_trend"].status == ConditionStatus.NOT_DETECTED
    assert c_map_side["downward_trend"].status == ConditionStatus.NOT_DETECTED

    # 4. Insufficient Data
    t_insuf, sma_r, ema_r, rsi_r, macd_r, vol_r = make_mock_indicator_suite(
        trend_class=TrendClassification.INSUFFICIENT_DATA.value, trend_sufficient=False
    )
    res_insuf = evaluate_technical_conditions("INFY.NS", "6mo", t_insuf, sma_r, ema_r, rsi_r, macd_r, vol_r)
    c_map_insuf = {c.condition_id: c for c in res_insuf.conditions}
    assert c_map_insuf["trend_insufficient_data"].status == ConditionStatus.DETECTED
    assert c_map_insuf["upward_trend"].status == ConditionStatus.INSUFFICIENT_DATA
    assert c_map_insuf["downward_trend"].status == ConditionStatus.INSUFFICIENT_DATA
    assert c_map_insuf["sideways_trend"].status == ConditionStatus.INSUFFICIENT_DATA


def test_task8_moving_average_conditions_above_below():
    """
    Verifies Price Above/Below SMA and Price Above/Below EMA conditions.
    """
    # Price (1100) > SMA (1080) and Price (1100) > EMA (1070)
    t_r, sma_r, ema_r, rsi_r, macd_r, vol_r = make_mock_indicator_suite(
        latest_close=1100.0, latest_sma=1080.0, latest_ema=1070.0
    )
    res = evaluate_technical_conditions("AAPL", "6mo", t_r, sma_r, ema_r, rsi_r, macd_r, vol_r)
    c_map = {c.condition_id: c for c in res.conditions}
    assert c_map["price_above_sma"].status == ConditionStatus.DETECTED
    assert c_map["price_below_sma"].status == ConditionStatus.NOT_DETECTED
    assert c_map["price_above_ema"].status == ConditionStatus.DETECTED
    assert c_map["price_below_ema"].status == ConditionStatus.NOT_DETECTED

    # Price (1000) < SMA (1080) and Price (1000) < EMA (1070)
    t_r2, sma_r2, ema_r2, rsi_r2, macd_r2, vol_r2 = make_mock_indicator_suite(
        latest_close=1000.0, latest_sma=1080.0, latest_ema=1070.0
    )
    res2 = evaluate_technical_conditions("AAPL", "6mo", t_r2, sma_r2, ema_r2, rsi_r2, macd_r2, vol_r2)
    c_map2 = {c.condition_id: c for c in res2.conditions}
    assert c_map2["price_above_sma"].status == ConditionStatus.NOT_DETECTED
    assert c_map2["price_below_sma"].status == ConditionStatus.DETECTED
    assert c_map2["price_above_ema"].status == ConditionStatus.NOT_DETECTED
    assert c_map2["price_below_ema"].status == ConditionStatus.DETECTED


def test_task8_moving_average_crossovers_and_gap_handling():
    """
    Verifies Bullish SMA crossover, Bearish SMA crossover, and strict gap protection (no crossover across missing data).
    """
    # 1. Bullish crossover on consecutive sessions (day 1: SMA 99 <= EMA 100, day 2: SMA 102 > EMA 101)
    bull_ma = [
        ("2026-01-01", 99.0, 100.0),
        ("2026-01-02", 102.0, 101.0),
    ]
    t_r, sma_r, ema_r, rsi_r, macd_r, vol_r = make_mock_indicator_suite(sma_series_tuples=bull_ma)
    res_bull = evaluate_technical_conditions("AAPL", "6mo", t_r, sma_r, ema_r, rsi_r, macd_r, vol_r)
    c_map_bull = {c.condition_id: c for c in res_bull.conditions}
    assert c_map_bull["sma_bullish_crossover"].status == ConditionStatus.DETECTED
    assert c_map_bull["sma_bearish_crossover"].status == ConditionStatus.NOT_DETECTED

    # 2. Bearish crossover on consecutive sessions (day 1: SMA 102 >= EMA 101, day 2: SMA 99 < EMA 100)
    bear_ma = [
        ("2026-01-01", 102.0, 101.0),
        ("2026-01-02", 99.0, 100.0),
    ]
    t_r2, sma_r2, ema_r2, rsi_r2, macd_r2, vol_r2 = make_mock_indicator_suite(sma_series_tuples=bear_ma)
    res_bear = evaluate_technical_conditions("AAPL", "6mo", t_r2, sma_r2, ema_r2, rsi_r2, macd_r2, vol_r2)
    c_map_bear = {c.condition_id: c for c in res_bear.conditions}
    assert c_map_bear["sma_bullish_crossover"].status == ConditionStatus.NOT_DETECTED
    assert c_map_bear["sma_bearish_crossover"].status == ConditionStatus.DETECTED

    # 3. Missing observation gap in between: t0 is index 0, t1 is index 2, with index 1 missing (None)
    gap_ma = [
        ("2026-01-01", 99.0, 100.0),
        ("2026-01-02", None, None),     # gap!
        ("2026-01-03", 102.0, 101.0),
    ]
    t_r3, sma_r3, ema_r3, rsi_r3, macd_r3, vol_r3 = make_mock_indicator_suite(sma_series_tuples=gap_ma)
    res_gap = evaluate_technical_conditions("AAPL", "6mo", t_r3, sma_r3, ema_r3, rsi_r3, macd_r3, vol_r3)
    c_map_gap = {c.condition_id: c for c in res_gap.conditions}
    assert c_map_gap["sma_bullish_crossover"].status == ConditionStatus.INSUFFICIENT_DATA
    assert c_map_gap["sma_bearish_crossover"].status == ConditionStatus.INSUFFICIENT_DATA
    assert "cannot be evaluated across non-consecutive or missing observations" in c_map_gap["sma_bullish_crossover"].explanation


def test_task8_rsi_conditions():
    """
    Verifies Overbought (>= 70), Oversold (<= 30), Neutral (30 < RSI < 70), and Insufficient Data RSI conditions.
    """
    # 1. Overbought (75.0)
    t_r, sma_r, ema_r, rsi_ob, macd_r, vol_r = make_mock_indicator_suite(latest_rsi=75.0)
    res_ob = evaluate_technical_conditions("MSFT", "6mo", t_r, sma_r, ema_r, rsi_ob, macd_r, vol_r)
    c_map_ob = {c.condition_id: c for c in res_ob.conditions}
    assert c_map_ob["rsi_overbought"].status == ConditionStatus.DETECTED
    assert c_map_ob["rsi_oversold"].status == ConditionStatus.NOT_DETECTED
    assert c_map_ob["rsi_neutral"].status == ConditionStatus.NOT_DETECTED
    assert c_map_ob["rsi_insufficient_data"].status == ConditionStatus.NOT_DETECTED

    # 2. Oversold (24.0)
    t_r, sma_r, ema_r, rsi_os, macd_r, vol_r = make_mock_indicator_suite(latest_rsi=24.0)
    res_os = evaluate_technical_conditions("MSFT", "6mo", t_r, sma_r, ema_r, rsi_os, macd_r, vol_r)
    c_map_os = {c.condition_id: c for c in res_os.conditions}
    assert c_map_os["rsi_overbought"].status == ConditionStatus.NOT_DETECTED
    assert c_map_os["rsi_oversold"].status == ConditionStatus.DETECTED
    assert c_map_os["rsi_neutral"].status == ConditionStatus.NOT_DETECTED

    # 3. Neutral (52.0)
    t_r, sma_r, ema_r, rsi_n, macd_r, vol_r = make_mock_indicator_suite(latest_rsi=52.0)
    res_n = evaluate_technical_conditions("MSFT", "6mo", t_r, sma_r, ema_r, rsi_n, macd_r, vol_r)
    c_map_n = {c.condition_id: c for c in res_n.conditions}
    assert c_map_n["rsi_overbought"].status == ConditionStatus.NOT_DETECTED
    assert c_map_n["rsi_oversold"].status == ConditionStatus.NOT_DETECTED
    assert c_map_n["rsi_neutral"].status == ConditionStatus.DETECTED

    # 4. Insufficient Data
    t_r, sma_r, ema_r, rsi_ins, macd_r, vol_r = make_mock_indicator_suite(latest_rsi=None, rsi_sufficient=False)
    res_ins = evaluate_technical_conditions("MSFT", "6mo", t_r, sma_r, ema_r, rsi_ins, macd_r, vol_r)
    c_map_ins = {c.condition_id: c for c in res_ins.conditions}
    assert c_map_ins["rsi_insufficient_data"].status == ConditionStatus.DETECTED
    assert c_map_ins["rsi_overbought"].status == ConditionStatus.INSUFFICIENT_DATA
    assert c_map_ins["rsi_oversold"].status == ConditionStatus.INSUFFICIENT_DATA
    assert c_map_ins["rsi_neutral"].status == ConditionStatus.INSUFFICIENT_DATA


def test_task8_macd_conditions():
    """
    Verifies Bullish/Bearish MACD crossovers, Positive/Negative/Neutral histogram, gap handling, and Insufficient Data.
    """
    # 1. Bullish MACD crossover (day 1: MACD -0.5 <= Signal 0.0, day 2: MACD +1.0 > Signal 0.2)
    bull_macd = [
        ("2026-01-01", -0.5, 0.0),
        ("2026-01-02", 1.0, 0.2),
    ]
    t_r, sma_r, ema_r, rsi_r, macd_r, vol_r = make_mock_indicator_suite(
        macd_series_tuples=bull_macd, latest_hist=0.8
    )
    res_bull = evaluate_technical_conditions("GOOGL", "6mo", t_r, sma_r, ema_r, rsi_r, macd_r, vol_r)
    c_map_bull = {c.condition_id: c for c in res_bull.conditions}
    assert c_map_bull["macd_bullish_crossover"].status == ConditionStatus.DETECTED
    assert c_map_bull["macd_bearish_crossover"].status == ConditionStatus.NOT_DETECTED
    assert c_map_bull["macd_positive_histogram"].status == ConditionStatus.DETECTED
    assert c_map_bull["macd_negative_histogram"].status == ConditionStatus.NOT_DETECTED
    assert c_map_bull["macd_neutral_histogram"].status == ConditionStatus.NOT_DETECTED

    # 2. Bearish MACD crossover (day 1: MACD 1.0 >= Signal 0.5, day 2: MACD -0.2 < Signal 0.3)
    bear_macd = [
        ("2026-01-01", 1.0, 0.5),
        ("2026-01-02", -0.2, 0.3),
    ]
    t_r2, sma_r2, ema_r2, rsi_r2, macd_r2, vol_r2 = make_mock_indicator_suite(
        macd_series_tuples=bear_macd, latest_hist=-0.5
    )
    res_bear = evaluate_technical_conditions("GOOGL", "6mo", t_r2, sma_r2, ema_r2, rsi_r2, macd_r2, vol_r2)
    c_map_bear = {c.condition_id: c for c in res_bear.conditions}
    assert c_map_bear["macd_bullish_crossover"].status == ConditionStatus.NOT_DETECTED
    assert c_map_bear["macd_bearish_crossover"].status == ConditionStatus.DETECTED
    assert c_map_bear["macd_positive_histogram"].status == ConditionStatus.NOT_DETECTED
    assert c_map_bear["macd_negative_histogram"].status == ConditionStatus.DETECTED

    # 3. Neutral Histogram (hist == 0.0)
    neut_macd = [
        ("2026-01-01", 1.0, 1.0),
        ("2026-01-02", 1.5, 1.5),
    ]
    t_r3, sma_r3, ema_r3, rsi_r3, macd_r3, vol_r3 = make_mock_indicator_suite(
        macd_series_tuples=neut_macd, latest_hist=0.0
    )
    res_neut = evaluate_technical_conditions("GOOGL", "6mo", t_r3, sma_r3, ema_r3, rsi_r3, macd_r3, vol_r3)
    c_map_neut = {c.condition_id: c for c in res_neut.conditions}
    assert c_map_neut["macd_neutral_histogram"].status == ConditionStatus.DETECTED

    # 4. Gap handling: missing observation between sessions
    gap_macd = [
        ("2026-01-01", -0.5, 0.0),
        ("2026-01-02", None, None),
        ("2026-01-03", 1.0, 0.2),
    ]
    t_r4, sma_r4, ema_r4, rsi_r4, macd_r4, vol_r4 = make_mock_indicator_suite(
        macd_series_tuples=gap_macd, latest_hist=0.8
    )
    res_gap = evaluate_technical_conditions("GOOGL", "6mo", t_r4, sma_r4, ema_r4, rsi_r4, macd_r4, vol_r4)
    c_map_gap = {c.condition_id: c for c in res_gap.conditions}
    assert c_map_gap["macd_bullish_crossover"].status == ConditionStatus.INSUFFICIENT_DATA
    assert c_map_gap["macd_bearish_crossover"].status == ConditionStatus.INSUFFICIENT_DATA

    # 5. Insufficient Data
    t_r5, sma_r5, ema_r5, rsi_r5, macd_ins, vol_r5 = make_mock_indicator_suite(macd_sufficient=False)
    res_ins = evaluate_technical_conditions("GOOGL", "6mo", t_r5, sma_r5, ema_r5, rsi_r5, macd_ins, vol_r5)
    c_map_ins = {c.condition_id: c for c in res_ins.conditions}
    assert c_map_ins["macd_insufficient_data"].status == ConditionStatus.DETECTED
    assert c_map_ins["macd_bullish_crossover"].status == ConditionStatus.INSUFFICIENT_DATA
    assert c_map_ins["macd_positive_histogram"].status == ConditionStatus.INSUFFICIENT_DATA


def test_task8_volatility_conditions():
    """
    Verifies Low (< 15%), Moderate (15% to < 30%), High (30% to 50%), Extreme (> 50%), and Insufficient Data volatility conditions.
    """
    # 1. Low Volatility (12.0%)
    t_r, sma_r, ema_r, rsi_r, macd_r, vol_low = make_mock_indicator_suite(latest_vol=12.0)
    res_low = evaluate_technical_conditions("INFY.NS", "6mo", t_r, sma_r, ema_r, rsi_r, macd_r, vol_low)
    c_map_low = {c.condition_id: c for c in res_low.conditions}
    assert c_map_low["volatility_low"].status == ConditionStatus.DETECTED
    assert c_map_low["volatility_moderate"].status == ConditionStatus.NOT_DETECTED
    assert c_map_low["volatility_high"].status == ConditionStatus.NOT_DETECTED
    assert c_map_low["volatility_extreme"].status == ConditionStatus.NOT_DETECTED
    assert c_map_low["volatility_insufficient_data"].status == ConditionStatus.NOT_DETECTED

    # 2. Moderate Volatility (22.5%)
    t_r, sma_r, ema_r, rsi_r, macd_r, vol_mod = make_mock_indicator_suite(latest_vol=22.5)
    res_mod = evaluate_technical_conditions("INFY.NS", "6mo", t_r, sma_r, ema_r, rsi_r, macd_r, vol_mod)
    c_map_mod = {c.condition_id: c for c in res_mod.conditions}
    assert c_map_mod["volatility_low"].status == ConditionStatus.NOT_DETECTED
    assert c_map_mod["volatility_moderate"].status == ConditionStatus.DETECTED
    assert c_map_mod["volatility_high"].status == ConditionStatus.NOT_DETECTED

    # 3. High Volatility (42.0%)
    t_r, sma_r, ema_r, rsi_r, macd_r, vol_high = make_mock_indicator_suite(latest_vol=42.0)
    res_high = evaluate_technical_conditions("INFY.NS", "6mo", t_r, sma_r, ema_r, rsi_r, macd_r, vol_high)
    c_map_high = {c.condition_id: c for c in res_high.conditions}
    assert c_map_high["volatility_high"].status == ConditionStatus.DETECTED
    assert c_map_high["volatility_moderate"].status == ConditionStatus.NOT_DETECTED

    # 4. Extreme Volatility (65.0%)
    t_r, sma_r, ema_r, rsi_r, macd_r, vol_ext = make_mock_indicator_suite(latest_vol=65.0)
    res_ext = evaluate_technical_conditions("INFY.NS", "6mo", t_r, sma_r, ema_r, rsi_r, macd_r, vol_ext)
    c_map_ext = {c.condition_id: c for c in res_ext.conditions}
    assert c_map_ext["volatility_extreme"].status == ConditionStatus.DETECTED
    assert c_map_ext["volatility_high"].status == ConditionStatus.NOT_DETECTED

    # 5. Insufficient Data
    t_r, sma_r, ema_r, rsi_r, macd_r, vol_ins = make_mock_indicator_suite(latest_vol=None, vol_sufficient=False)
    res_ins = evaluate_technical_conditions("INFY.NS", "6mo", t_r, sma_r, ema_r, rsi_r, macd_r, vol_ins)
    c_map_ins = {c.condition_id: c for c in res_ins.conditions}
    assert c_map_ins["volatility_insufficient_data"].status == ConditionStatus.DETECTED
    assert c_map_ins["volatility_low"].status == ConditionStatus.INSUFFICIENT_DATA
    assert c_map_ins["volatility_moderate"].status == ConditionStatus.INSUFFICIENT_DATA
    assert c_map_ins["volatility_high"].status == ConditionStatus.INSUFFICIENT_DATA
    assert c_map_ins["volatility_extreme"].status == ConditionStatus.INSUFFICIENT_DATA


def test_task8_agent_identify_technical_conditions_end_to_end():
    """
    Verifies TechnicalAnalysisAgent.identify_technical_conditions method end-to-end with mock historical data.
    """
    agent = TechnicalAnalysisAgent()
    prices = [100.0 + i * 1.5 for i in range(35)]
    mock_hist = make_mock_historical_response(ticker="INFY.NS", period="6mo", prices=prices)

    res = agent.identify_technical_conditions(
        ticker="INFY.NS",
        period="6mo",
        historical_data=mock_hist,
    )
    assert isinstance(res, TechnicalConditionsResponse)
    assert res.task_name == "Identification of predefined technical conditions"
    assert res.ticker == "INFY.NS"
    assert res.period == "6mo"
    assert res.total_conditions == 25
    assert len(res.conditions) == 25
    assert res.detected_count > 0
    assert res.summary_explanation is not None
    assert "do not predict" in res.disclaimer.lower()


def test_task8_api_conditions_endpoint_authenticated_success(client: TestClient):
    """
    End-to-end API test: Authenticated user requests conditions for INFY.NS.
    """
    register_and_login(client, "conditions_tester_1@example.com")

    prices = [100.0 + i * 1.5 for i in range(35)]
    mock_hist = make_mock_historical_response(ticker="INFY.NS", period="6mo", prices=prices)

    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res = client.get("/api/technical-analysis/INFY.NS/conditions?period=6mo")
        assert res.status_code == 200
        data = res.json()

        assert data["task_name"] == "Identification of predefined technical conditions"
        assert data["ticker"] == "INFY.NS"
        assert data["period"] == "6mo"
        assert data["total_conditions"] == 25
        assert len(data["conditions"]) == 25
        assert data["detected_count"] + data["not_detected_count"] + data["insufficient_data_count"] == 25
        assert "disclaimer" in data
        assert "summary_explanation" in data


def test_task8_api_conditions_endpoint_unauthenticated_rejected(client: TestClient):
    """
    Verifies that requests without authentication return 401 Unauthorized.
    """
    unauthed_client = TestClient(client.app)
    res = unauthed_client.get("/api/technical-analysis/INFY.NS/conditions")
    assert res.status_code == 401
    assert "Authentication required" in res.json()["detail"]


def test_task8_api_conditions_endpoint_invalid_params_rejected_400(client: TestClient):
    """
    Verifies that invalid ticker, invalid period, and invalid window constraints return 400 Bad Request.
    """
    register_and_login(client, "conditions_tester_2@example.com")

    # Invalid ticker
    res1 = client.get("/api/technical-analysis/BAD$$$SYM/conditions")
    assert res1.status_code == 400
    assert "Invalid stock ticker" in res1.json()["detail"]

    # Invalid period
    res2 = client.get("/api/technical-analysis/INFY.NS/conditions?period=100yr")
    assert res2.status_code == 400
    assert "Invalid historical period" in res2.json()["detail"]

    # Invalid MACD windows: fast_window >= slow_window
    res3 = client.get("/api/technical-analysis/INFY.NS/conditions?fast_window=26&slow_window=26")
    assert res3.status_code == 400
    assert "Fast EMA window (26) must be strictly less than slow EMA window (26)" in res3.json()["detail"]



# ── Module 4 Machine Learning Layer Tests ─────────────────────────────────────

def _make_synthetic_ohlcv(n_days: int = 350, seed: int = 42):
    import math
    import random
    from datetime import date, timedelta
    from app.shared.schemas.stock import HistoricalDataResponse, OHLCVCandle, StockSummaryStats, ValidationReport

    rng = random.Random(seed)
    start = date(2024, 1, 1)
    candles = []
    price = 100.0
    for i in range(n_days):
        d = (start + timedelta(days=i)).isoformat()
        drift = 0.0005 * math.sin(i / 18.0)
        shock = rng.gauss(0.0, 0.015)
        price = max(10.0, price * math.exp(drift + shock))
        high = round(price * (1.0 + abs(rng.gauss(0.0, 0.008))), 2)
        low = round(price * (1.0 - abs(rng.gauss(0.0, 0.008))), 2)
        open_p = round((high + low) / 2.0, 2)
        close_p = round(price, 2)
        vol = int(1_000_000 * (1.0 + abs(rng.gauss(0.0, 0.4))))
        candles.append(OHLCVCandle(date=d, open=open_p, high=max(high, close_p, open_p), low=min(low, close_p, open_p), close=close_p, volume=vol))

    return HistoricalDataResponse(
        ticker="SYNTH.NS",
        period="2y",
        interval="1d",
        count=len(candles),
        data_source="synthetic",
        retrieved_at="2026-01-01T00:00:00Z",
        stats=StockSummaryStats(
            start_date=candles[0].date,
            end_date=candles[-1].date,
            highest_price=max(c.high for c in candles),
            lowest_price=min(c.low for c in candles),
            average_volume=1_000_000.0,
            total_trading_days=len(candles),
            period_change_pct=round(((candles[-1].close - candles[0].close) / candles[0].close) * 100.0, 2),
        ),
        validation=ValidationReport(ticker="SYNTH.NS", total_raw_records=len(candles), cleaned_records=len(candles)),
        candles=candles,
    )


def test_ml_purged_chronological_split_embargo():
    from app.agents.technical_analysis.ml_evaluation import purged_chronological_split

    split = purged_chronological_split(n_samples=300, horizon=10, train_ratio=0.70, val_ratio=0.15)
    assert len(split.train_idx) > 0
    assert len(split.val_idx) > 0
    assert len(split.test_idx) > 0
    # Strict chronological ordering with embargo >= horizon
    assert split.val_idx[0] - split.train_idx[-1] >= 10 + 1
    assert split.test_idx[0] - split.val_idx[-1] >= 10 + 1


def test_ml_insufficient_data_returns_honest_status():
    from app.agents.technical_analysis.ml_pipeline import run_ml_task

    short_hist = _make_synthetic_ohlcv(n_days=30)
    res = run_ml_task("task1_trend", "SYNTH.NS", "1mo", short_hist, use_cache=False)
    assert res["is_sufficient_data"] is False
    assert res["model_status"] == "insufficient_data"
    assert res["prediction"] is None
    assert res["evaluation_metrics"] is None


def test_ml_volatility_unbridged_target_excludes_gap():
    from app.agents.technical_analysis.ml_features import build_task6_volatility_dataset

    hist = _make_synthetic_ohlcv(n_days=120)
    # Inject invalid close=0.0 at index 80
    hist.candles[80].close = 0.0
    ds = build_task6_volatility_dataset(hist, horizon=20)
    # Rows whose future 20-day window crosses index 80 must be excluded from valid_target_rows
    assert ds.valid_target_rows < ds.valid_feature_rows


def test_ml_all_tasks_end_to_end_on_synthetic_2y():
    from app.agents.technical_analysis.ml_pipeline import run_ml_summary

    hist = _make_synthetic_ohlcv(n_days=360)
    summary = run_ml_summary("SYNTH.NS", "2y", hist, use_cache=False)

    assert summary["ticker"] == "SYNTH.NS"
    tasks = summary["tasks"]
    for key in ("trend", "sma", "ema", "rsi", "macd", "volatility"):
        t = tasks[key]
        assert t["is_sufficient_data"] is True
        assert t["model_status"] in ("trained_and_evaluated", "no_predictive_edge_over_baseline")
        assert t["train_sample_count"] >= 60
        assert t["test_sample_count"] >= 12
        assert t["prediction"] is not None
        assert t["evaluation_metrics"] is not None
        assert t["baseline_comparison"] is not None
        assert len(t["feature_importance"]) > 0

    # Classification tasks must have confusion matrix; regression task6 must not
    assert tasks["trend"]["confusion_matrix"] is not None
    assert tasks["sma"]["confusion_matrix"] is not None
    assert tasks["volatility"]["confusion_matrix"] is None
    assert "rmse" in tasks["volatility"]["evaluation_metrics"]

    # Task 8 conditions
    conds = summary["conditions"]
    assert conds["total_supported_conditions"] == 7
    assert len(conds["conditions"]) == 7


def test_api_ml_endpoints_authenticated_and_validation(client):
    from unittest.mock import patch

    # Unauthenticated rejected first
    res_unauth = client.get("/api/technical-analysis/SYNTH.NS/ml/trend?period=2y")
    assert res_unauth.status_code == 401

    register_and_login(client, "ml_tester@example.com")
    mock_hist = _make_synthetic_ohlcv(n_days=350)
    with patch("app.shared.services.stock_data_service.get_historical_ohlcv", return_value=mock_hist):
        res_trend = client.get("/api/technical-analysis/SYNTH.NS/ml/trend?period=2y")
        assert res_trend.status_code == 200
        body = res_trend.json()
        assert body["task_id"] == "task1_trend"
        assert body["is_sufficient_data"] is True

        res_vol = client.get("/api/technical-analysis/SYNTH.NS/ml/volatility?period=2y")
        assert res_vol.status_code == 200
        assert res_vol.json()["confusion_matrix"] is None

        res_cond = client.get("/api/technical-analysis/SYNTH.NS/ml/conditions?period=2y")
        assert res_cond.status_code == 200
        assert res_cond.json()["total_supported_conditions"] == 7

    # Invalid period rejected
    res_bad = client.get("/api/technical-analysis/SYNTH.NS/ml/trend?period=invalid")
    assert res_bad.status_code == 400
