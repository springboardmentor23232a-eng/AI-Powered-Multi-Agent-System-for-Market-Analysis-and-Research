"""
Module 4: Technical Analysis Agent
Task 1: Historical price trend analysis

Deterministic, reproducible historical closing price trend analysis:
- Linear regression slope calculation via Ordinary Least Squares (OLS)
- Coefficient of determination (R²) goodness of fit calculation
- Net percentage price change calculation
- Documented configurable classification thresholds (Upward Trend, Downward Trend, Sideways Trend, Insufficient Data)
- Clear mathematical explanations
"""

import math
from datetime import datetime, timezone
from typing import List, Tuple, Optional, Any
import numpy as np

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
from app.shared.schemas.stock import HistoricalDataResponse

# Documented configurable thresholds
MIN_OBSERVATIONS: int = 5
TREND_THRESHOLD_PCT: float = 2.0  # Threshold (+/- 2.0%) for directional trend classification
SLOPE_TOLERANCE: float = 1e-4

# Module 4 Task 2 defaults (SMA)
DEFAULT_SMA_WINDOW: int = 20
MIN_SMA_WINDOW: int = 2

# Module 4 Task 3 defaults (EMA)
DEFAULT_EMA_WINDOW: int = 20
MIN_EMA_WINDOW: int = 2

# Module 4 Task 4 defaults (RSI)
DEFAULT_RSI_WINDOW: int = 14
MIN_RSI_WINDOW: int = 2

# Module 4 Task 5 defaults (MACD)
DEFAULT_MACD_FAST_WINDOW: int = 12
DEFAULT_MACD_SLOW_WINDOW: int = 26
DEFAULT_MACD_SIGNAL_WINDOW: int = 9
MIN_MACD_FAST_WINDOW: int = 2
MIN_MACD_SLOW_WINDOW: int = 3
MIN_MACD_SIGNAL_WINDOW: int = 2

# Module 4 Task 6 defaults (Historical Volatility)
DEFAULT_VOLATILITY_WINDOW: int = 20
MIN_VOLATILITY_WINDOW: int = 2
TRADING_DAYS_PER_YEAR: int = 252


def clean_price_series(
    prices: List[Any],
    dates: Optional[List[str]] = None,
) -> Tuple[List[float], List[str]]:
    """
    Cleans raw price input by removing None, NaN, Infinite, and non-positive values.
    Maintains synchronization with corresponding date strings.
    """
    cleaned_prices: List[float] = []
    cleaned_dates: List[str] = []

    has_dates = bool(dates and len(dates) == len(prices))

    for idx, p in enumerate(prices):
        if p is None:
            continue
        try:
            val = float(p)
            if math.isnan(val) or math.isinf(val) or val <= 0:
                continue
            cleaned_prices.append(val)
            if has_dates and dates is not None:
                cleaned_dates.append(str(dates[idx]))
            else:
                cleaned_dates.append(f"Day-{len(cleaned_prices)}")
        except (ValueError, TypeError):
            continue

    return cleaned_prices, cleaned_dates


def calculate_percentage_change(first_close: float, latest_close: float) -> Optional[float]:
    """
    Calculates percentage price change from first observation to latest observation.
    Returns None if first_close is non-positive or invalid.
    """
    if first_close is None or latest_close is None:
        return None
    try:
        f = float(first_close)
        l = float(latest_close)
        if f <= 0 or math.isnan(f) or math.isinf(f) or math.isnan(l) or math.isinf(l):
            return None
        pct = ((l - f) / f) * 100.0
        return round(pct, 2)
    except (ZeroDivisionError, ValueError, TypeError):
        return None


def calculate_linear_regression(prices: List[float]) -> Tuple[float, float, float]:
    """
    Computes Ordinary Least Squares (OLS) linear regression on historical price series.
    Returns:
        (slope, intercept, r_squared)
    Where:
        - slope: change in closing price per trading session (m)
        - intercept: estimated starting price at index 0 (c)
        - r_squared: coefficient of determination [0.0, 1.0] measuring goodness of linear fit
    """
    n = len(prices)
    if n < 2:
        default_y = prices[0] if n == 1 else 0.0
        return 0.0, default_y, 0.0

    # x = 0, 1, 2, ..., n-1
    # Mean of x is (n-1)/2
    x_mean = (n - 1) / 2.0
    y_mean = sum(prices) / float(n)

    # Sum of squares
    # SS_xx = n*(n^2 - 1) / 12
    ss_xx = (n * (n * n - 1)) / 12.0
    ss_xy = sum((i - x_mean) * (prices[i] - y_mean) for i in range(n))
    ss_yy = sum((y - y_mean) ** 2 for y in prices)

    if ss_xx == 0.0:
        return 0.0, y_mean, 0.0

    slope = ss_xy / ss_xx
    intercept = y_mean - (slope * x_mean)

    if ss_yy <= 1e-12:
        # All prices are identical (perfect horizontal line, zero variance)
        r_squared = 1.0
    else:
        # Residual sum of squares
        ss_res = sum((prices[i] - (slope * i + intercept)) ** 2 for i in range(n))
        r2_raw = 1.0 - (ss_res / ss_yy)
        r_squared = max(0.0, min(1.0, r2_raw))

    return round(slope, 4), round(intercept, 4), round(r_squared, 4)


def classify_trend(
    pct_change: Optional[float],
    slope: float,
    r_squared: float,
    count: int,
    min_observations: int = MIN_OBSERVATIONS,
    trend_threshold_pct: float = TREND_THRESHOLD_PCT,
) -> Tuple[TrendClassification, str]:
    """
    Applies deterministic, documented thresholds to classify historical price trend.
    Classification logic:
    - Insufficient Data: count < min_observations or pct_change is None
    - Upward Trend: pct_change >= trend_threshold_pct AND slope > 0
    - Downward Trend: pct_change <= -trend_threshold_pct AND slope < 0
    - Sideways Trend: |pct_change| < trend_threshold_pct OR conflicting slope/percentage direction
    """
    if count < min_observations or pct_change is None:
        reason = (
            f"Insufficient historical closing price data ({count} valid observations). "
            f"A minimum of {min_observations} observations is required for reliable trend analysis."
        )
        return TrendClassification.INSUFFICIENT_DATA, reason

    if pct_change >= trend_threshold_pct and slope > 0:
        reason = (
            f"Price increased by +{pct_change:.2f}% with a positive linear regression slope "
            f"(+{slope:.4f}/session, R² = {r_squared:.4f}), confirming an Upward Trend."
        )
        return TrendClassification.UPWARD, reason

    if pct_change <= -trend_threshold_pct and slope < 0:
        reason = (
            f"Price decreased by {pct_change:.2f}% with a negative linear regression slope "
            f"({slope:.4f}/session, R² = {r_squared:.4f}), confirming a Downward Trend."
        )
        return TrendClassification.DOWNWARD, reason

    # Sideways trend rationale
    if abs(pct_change) < trend_threshold_pct:
        reason = (
            f"Price fluctuated within a narrow consolidation band ({pct_change:+.2f}%), "
            f"remaining below the {trend_threshold_pct:.1f}% directional threshold, indicating a Sideways Trend."
        )
    else:
        reason = (
            f"Price change ({pct_change:+.2f}%) and linear regression slope ({slope:+.4f}) "
            f"exhibit divergence or lack directional persistence, indicating a Sideways / Consolidating Trend."
        )
    return TrendClassification.SIDEWAYS, reason


def generate_explanation(
    ticker: str,
    period: str,
    count: int,
    first_close: Optional[float],
    latest_close: Optional[float],
    pct_change: Optional[float],
    slope: Optional[float],
    r_squared: Optional[float],
    classification: TrendClassification,
    currency: str = "USD",
) -> str:
    """
    Synthesizes a clear, human-readable institutional explanation of the trend findings.
    """
    clean_ticker = ticker.strip().upper()
    curr_sym = "₹" if currency == "INR" else ("$" if currency == "USD" else "")

    if classification == TrendClassification.INSUFFICIENT_DATA or count < MIN_OBSERVATIONS:
        return (
            f"Historical price analysis for {clean_ticker} ({period}) could not be determined. "
            f"Only {count} valid closing price observations were available, which is below the "
            f"statistical minimum requirement of {MIN_OBSERVATIONS} trading sessions."
        )

    f_str = f"{curr_sym}{first_close:.2f}" if first_close is not None else "N/A"
    l_str = f"{curr_sym}{latest_close:.2f}" if latest_close is not None else "N/A"
    pct_str = f"{pct_change:+.2f}%" if pct_change is not None else "0.00%"
    slope_str = f"{slope:+.4f}" if slope is not None else "0.0000"
    r2_str = f"{r_squared:.4f}" if r_squared is not None else "0.0000"

    fit_strength = "high" if (r_squared or 0) >= 0.70 else ("moderate" if (r_squared or 0) >= 0.40 else "low")

    if classification == TrendClassification.UPWARD:
        return (
            f"Over the {period} period ({count} trading sessions), {clean_ticker} exhibited an Upward Trend. "
            f"The closing price rose from {f_str} to {l_str} ({pct_str}), with a positive regression "
            f"slope of {slope_str} per session and a {fit_strength} linear fit (R² = {r2_str})."
        )
    elif classification == TrendClassification.DOWNWARD:
        return (
            f"Over the {period} period ({count} trading sessions), {clean_ticker} exhibited a Downward Trend. "
            f"The closing price declined from {f_str} to {l_str} ({pct_str}), with a negative regression "
            f"slope of {slope_str} per session and a {fit_strength} linear fit (R² = {r2_str})."
        )
    else:
        return (
            f"Over the {period} period ({count} trading sessions), {clean_ticker} exhibited a Sideways Trend. "
            f"The price moved from {f_str} to {l_str} ({pct_str}) with a regression slope of {slope_str} "
            f"per session (R² = {r2_str}), reflecting price consolidation without clear directional persistence."
        )


def analyze_price_trend(
    prices: List[float],
    ticker: str = "UNKNOWN",
    period: str = "1mo",
    dates: Optional[List[str]] = None,
    currency: str = "USD",
    min_observations: int = MIN_OBSERVATIONS,
    trend_threshold_pct: float = TREND_THRESHOLD_PCT,
) -> TrendAnalysisResponse:
    """
    Core deterministic historical price trend analyzer.
    Receives historical closing prices and computes linear regression, percentage change, and trend classification.
    """
    cleaned_prices, cleaned_dates = clean_price_series(prices, dates)
    n = len(cleaned_prices)

    start_date = cleaned_dates[0] if cleaned_dates else None
    end_date = cleaned_dates[-1] if cleaned_dates else None

    if n < min_observations:
        first_c = cleaned_prices[0] if n > 0 else None
        latest_c = cleaned_prices[-1] if n > 0 else None
        pct_chg = calculate_percentage_change(first_c, latest_c) if (first_c and latest_c) else None
        slope, intercept, r2 = calculate_linear_regression(cleaned_prices) if n >= 2 else (None, None, None)

        classification, _ = classify_trend(
            pct_change=pct_chg,
            slope=slope or 0.0,
            r_squared=r2 or 0.0,
            count=n,
            min_observations=min_observations,
            trend_threshold_pct=trend_threshold_pct,
        )

        explanation = generate_explanation(
            ticker=ticker,
            period=period,
            count=n,
            first_close=first_c,
            latest_close=latest_c,
            pct_change=pct_chg,
            slope=slope,
            r_squared=r2,
            classification=classification,
            currency=currency,
        )

        return TrendAnalysisResponse(
            ticker=ticker.strip().upper(),
            period=period,
            observations_count=n,
            first_close=first_c,
            latest_close=latest_c,
            price_change_pct=pct_chg,
            regression_slope=slope,
            r_squared=r2,
            trend_classification=classification.value,
            explanation=explanation,
            is_sufficient_data=False,
            start_date=start_date,
            end_date=end_date,
            currency=currency,
        )

    first_c = cleaned_prices[0]
    latest_c = cleaned_prices[-1]
    pct_chg = calculate_percentage_change(first_c, latest_c)
    slope, intercept, r2 = calculate_linear_regression(cleaned_prices)

    classification, _ = classify_trend(
        pct_change=pct_chg,
        slope=slope,
        r_squared=r2,
        count=n,
        min_observations=min_observations,
        trend_threshold_pct=trend_threshold_pct,
    )

    explanation = generate_explanation(
        ticker=ticker,
        period=period,
        count=n,
        first_close=first_c,
        latest_close=latest_c,
        pct_change=pct_chg,
        slope=slope,
        r_squared=r2,
        classification=classification,
        currency=currency,
    )

    return TrendAnalysisResponse(
        ticker=ticker.strip().upper(),
        period=period,
        observations_count=n,
        first_close=first_c,
        latest_close=latest_c,
        price_change_pct=pct_chg,
        regression_slope=slope,
        r_squared=r2,
        trend_classification=classification.value,
        explanation=explanation,
        is_sufficient_data=True,
        start_date=start_date,
        end_date=end_date,
        currency=currency,
    )


class TechnicalAnalysisAgent:
    """
    Module 4: Technical Analysis Agent.
    Task 1: Historical price trend analysis.
    Coordinates historical data ingestion and deterministic trend evaluation.
    """
    def __init__(
        self,
        min_observations: int = MIN_OBSERVATIONS,
        trend_threshold_pct: float = TREND_THRESHOLD_PCT,
    ):
        self.min_observations = min_observations
        self.trend_threshold_pct = trend_threshold_pct

    def analyze_historical_price_trend(
        self,
        ticker: str,
        period: str = "1mo",
        historical_data: Optional[HistoricalDataResponse] = None,
    ) -> TrendAnalysisResponse:
        """
        Executes historical price trend analysis for the specified ticker and period.
        Reuses shared historical OHLCV service if historical_data is not explicitly provided.
        """
        clean_ticker = ticker.strip().upper()

        if historical_data is None:
            from app.shared.services.stock_data_service import get_historical_ohlcv
            historical_data = get_historical_ohlcv(clean_ticker, period=period)

        candles = historical_data.candles or []
        prices = [c.close for c in candles]
        dates = [c.date for c in candles]

        # Infer currency from universe or overview if available
        currency = "USD"
        if clean_ticker.endswith(".NS") or clean_ticker.endswith(".BO"):
            currency = "INR"

        return analyze_price_trend(
            prices=prices,
            ticker=clean_ticker,
            period=period,
            dates=dates,
            currency=currency,
            min_observations=self.min_observations,
            trend_threshold_pct=self.trend_threshold_pct,
        )

    def calculate_sma(
        self,
        ticker: str,
        period: str = "6mo",
        window: int = DEFAULT_SMA_WINDOW,
        historical_data: Optional[HistoricalDataResponse] = None,
    ) -> SMAResponse:
        """
        Executes Module 4 Task 2: Simple Moving Average (SMA) calculation for the specified ticker, period, and window.
        Reuses shared historical OHLCV data service if historical_data is not explicitly provided.
        """
        clean_ticker = ticker.strip().upper()

        if historical_data is None:
            from app.shared.services.stock_data_service import get_historical_ohlcv
            historical_data = get_historical_ohlcv(clean_ticker, period=period)

        candles = historical_data.candles or []
        prices = [c.close for c in candles]
        dates = [c.date for c in candles]

        currency = "USD"
        if clean_ticker.endswith(".NS") or clean_ticker.endswith(".BO"):
            currency = "INR"

        return calculate_simple_moving_average(
            prices=prices,
            window=window,
            dates=dates,
            ticker=clean_ticker,
            period=period,
            currency=currency,
        )

    def calculate_ema(
        self,
        ticker: str,
        period: str = "6mo",
        window: int = DEFAULT_EMA_WINDOW,
        historical_data: Optional[HistoricalDataResponse] = None,
    ) -> EMAResponse:
        """
        Executes Module 4 Task 3: Exponential Moving Average (EMA) calculation for the specified ticker, period, and window.
        Reuses shared historical OHLCV data service if historical_data is not explicitly provided.
        """
        clean_ticker = ticker.strip().upper()

        if historical_data is None:
            from app.shared.services.stock_data_service import get_historical_ohlcv
            historical_data = get_historical_ohlcv(clean_ticker, period=period)

        candles = historical_data.candles or []
        prices = [c.close for c in candles]
        dates = [c.date for c in candles]

        currency = "USD"
        if clean_ticker.endswith(".NS") or clean_ticker.endswith(".BO"):
            currency = "INR"

        return calculate_exponential_moving_average(
            prices=prices,
            window=window,
            dates=dates,
            ticker=clean_ticker,
            period=period,
            currency=currency,
        )

    def calculate_rsi(
        self,
        ticker: str,
        period: str = "6mo",
        window: int = DEFAULT_RSI_WINDOW,
        historical_data: Optional[HistoricalDataResponse] = None,
    ) -> RSIResponse:
        """
        Executes Module 4 Task 4: Relative Strength Index (RSI) calculation for the specified ticker, period, and window.
        Reuses shared historical OHLCV data service if historical_data is not explicitly provided.
        """
        clean_ticker = ticker.strip().upper()

        if historical_data is None:
            from app.shared.services.stock_data_service import get_historical_ohlcv
            historical_data = get_historical_ohlcv(clean_ticker, period=period)

        candles = historical_data.candles or []
        prices = [c.close for c in candles]
        dates = [c.date for c in candles]

        currency = "USD"
        if clean_ticker.endswith(".NS") or clean_ticker.endswith(".BO"):
            currency = "INR"

        return calculate_relative_strength_index(
            prices=prices,
            window=window,
            dates=dates,
            ticker=clean_ticker,
            period=period,
            currency=currency,
        )

    def calculate_macd(
        self,
        ticker: str,
        period: str = "6mo",
        fast_window: int = DEFAULT_MACD_FAST_WINDOW,
        slow_window: int = DEFAULT_MACD_SLOW_WINDOW,
        signal_window: int = DEFAULT_MACD_SIGNAL_WINDOW,
        historical_data: Optional[HistoricalDataResponse] = None,
    ) -> MACDResponse:
        """
        Executes Module 4 Task 5: Moving Average Convergence Divergence (MACD) calculation.
        Reuses shared historical OHLCV data service if historical_data is not explicitly provided.
        """
        clean_ticker = ticker.strip().upper()

        if historical_data is None:
            from app.shared.services.stock_data_service import get_historical_ohlcv
            historical_data = get_historical_ohlcv(clean_ticker, period=period)

        candles = historical_data.candles or []
        prices = [c.close for c in candles]
        dates = [c.date for c in candles]

        currency = "USD"
        if clean_ticker.endswith(".NS") or clean_ticker.endswith(".BO"):
            currency = "INR"

        return calculate_macd(
            prices=prices,
            fast_window=fast_window,
            slow_window=slow_window,
            signal_window=signal_window,
            dates=dates,
            ticker=clean_ticker,
            period=period,
            currency=currency,
        )

    def calculate_historical_volatility(
        self,
        ticker: str,
        period: str = "6mo",
        window: int = DEFAULT_VOLATILITY_WINDOW,
        historical_data: Optional[HistoricalDataResponse] = None,
    ) -> HistoricalVolatilityResponse:
        """
        Executes Module 4 Task 6: Historical volatility calculation.
        Reuses shared historical OHLCV data service if historical_data is not explicitly provided.
        """
        clean_ticker = ticker.strip().upper()

        if historical_data is None:
            from app.shared.services.stock_data_service import get_historical_ohlcv
            historical_data = get_historical_ohlcv(clean_ticker, period=period)

        candles = historical_data.candles or []
        prices = [c.close for c in candles]
        dates = [c.date for c in candles]

        currency = "USD"
        if clean_ticker.endswith(".NS") or clean_ticker.endswith(".BO"):
            currency = "INR"

        return calculate_historical_volatility(
            prices=prices,
            rolling_window=window,
            dates=dates,
            ticker=clean_ticker,
            period=period,
            currency=currency,
        )

    def identify_technical_conditions(
        self,
        ticker: str,
        period: str = "6mo",
        sma_window: int = DEFAULT_SMA_WINDOW,
        ema_window: int = DEFAULT_EMA_WINDOW,
        rsi_window: int = DEFAULT_RSI_WINDOW,
        fast_window: int = DEFAULT_MACD_FAST_WINDOW,
        slow_window: int = DEFAULT_MACD_SLOW_WINDOW,
        signal_window: int = DEFAULT_MACD_SIGNAL_WINDOW,
        volatility_window: int = DEFAULT_VOLATILITY_WINDOW,
        historical_data: Optional[HistoricalDataResponse] = None,
    ) -> TechnicalConditionsResponse:
        """
        Executes Module 4 Task 8: Identification of predefined technical conditions.
        Evaluates rule-based conditions across Tasks 1 through 6 using verified calculated indicator data.
        """
        clean_ticker = ticker.strip().upper()

        if historical_data is None:
            from app.shared.services.stock_data_service import get_historical_ohlcv
            historical_data = get_historical_ohlcv(clean_ticker, period=period)

        trend_res = self.analyze_historical_price_trend(
            ticker=clean_ticker,
            period=period,
            historical_data=historical_data,
        )
        sma_res = self.calculate_sma(
            ticker=clean_ticker,
            period=period,
            window=sma_window,
            historical_data=historical_data,
        )
        ema_res = self.calculate_ema(
            ticker=clean_ticker,
            period=period,
            window=ema_window,
            historical_data=historical_data,
        )
        rsi_res = self.calculate_rsi(
            ticker=clean_ticker,
            period=period,
            window=rsi_window,
            historical_data=historical_data,
        )
        macd_res = self.calculate_macd(
            ticker=clean_ticker,
            period=period,
            fast_window=fast_window,
            slow_window=slow_window,
            signal_window=signal_window,
            historical_data=historical_data,
        )
        vol_res = self.calculate_historical_volatility(
            ticker=clean_ticker,
            period=period,
            window=volatility_window,
            historical_data=historical_data,
        )

        return evaluate_technical_conditions(
            ticker=clean_ticker,
            period=period,
            trend_res=trend_res,
            sma_res=sma_res,
            ema_res=ema_res,
            rsi_res=rsi_res,
            macd_res=macd_res,
            volatility_res=vol_res,
        )

    def predict_ml_task(
        self,
        task_key: str,
        ticker: str,
        period: str = "2y",
        historical_data: Optional[HistoricalDataResponse] = None,
        use_cache: bool = True,
    ) -> dict:
        """
        Executes Module 4 ML pipeline for an individual task (task1_trend .. task6_volatility).
        """
        from app.agents.technical_analysis.ml_pipeline import run_ml_task

        clean_ticker = ticker.strip().upper()
        if historical_data is None:
            from app.shared.services.stock_data_service import get_historical_ohlcv
            historical_data = get_historical_ohlcv(clean_ticker, period=period)

        return run_ml_task(
            task_key=task_key,
            ticker=clean_ticker,
            period=period,
            historical_data=historical_data,
            use_cache=use_cache,
        )

    def predict_ml_conditions(
        self,
        ticker: str,
        period: str = "2y",
        historical_data: Optional[HistoricalDataResponse] = None,
        use_cache: bool = True,
    ) -> dict:
        """
        Executes Module 4 Task 8 ML forward-condition pipeline.
        """
        from app.agents.technical_analysis.ml_pipeline import run_ml_conditions_task

        clean_ticker = ticker.strip().upper()
        if historical_data is None:
            from app.shared.services.stock_data_service import get_historical_ohlcv
            historical_data = get_historical_ohlcv(clean_ticker, period=period)

        return run_ml_conditions_task(
            ticker=clean_ticker,
            period=period,
            historical_data=historical_data,
            use_cache=use_cache,
        )

    def predict_ml_summary(
        self,
        ticker: str,
        period: str = "2y",
        historical_data: Optional[HistoricalDataResponse] = None,
        use_cache: bool = True,
    ) -> dict:
        """
        Executes unified Module 4 ML summary across Tasks 1–6 and Task 8.
        """
        from app.agents.technical_analysis.ml_pipeline import run_ml_summary

        clean_ticker = ticker.strip().upper()
        if historical_data is None:
            from app.shared.services.stock_data_service import get_historical_ohlcv
            historical_data = get_historical_ohlcv(clean_ticker, period=period)

        return run_ml_summary(
            ticker=clean_ticker,
            period=period,
            historical_data=historical_data,
            use_cache=use_cache,
        )


def generate_sma_explanation(
    ticker: str,
    period: str,
    window: int,
    count: int,
    valid_sma_count: int,
    latest_close: Optional[float],
    latest_sma: Optional[float],
    price_to_sma_pct: Optional[float],
    currency: str = "USD",
) -> str:
    """
    Synthesizes an institutional, human-readable explanation of Simple Moving Average results.
    """
    clean_ticker = ticker.strip().upper()
    curr_sym = "₹" if currency == "INR" else ("$" if currency == "USD" else "")

    if count < window or latest_sma is None:
        return (
            f"Historical price series for {clean_ticker} ({period}) contains {count} valid "
            f"closing price observations, which is insufficient to compute a {window}-period "
            f"Simple Moving Average (SMA-{window}). A minimum of {window} trading sessions is required."
        )

    close_str = f"{curr_sym}{latest_close:.2f}" if latest_close is not None else "N/A"
    sma_str = f"{curr_sym}{latest_sma:.2f}" if latest_sma is not None else "N/A"
    pct_str = f"{price_to_sma_pct:+.2f}%" if price_to_sma_pct is not None else "0.00%"

    if (price_to_sma_pct or 0) > 0:
        position_rel = "above"
    elif (price_to_sma_pct or 0) < 0:
        position_rel = "below"
    else:
        position_rel = "at parity with"

    return (
        f"Over the {period} period ({count} trading sessions), the {window}-period Simple Moving Average "
        f"(SMA-{window}) for {clean_ticker} is {sma_str}. The latest closing price of {close_str} is "
        f"trading {position_rel} its {window}-session average ({pct_str}). The rolling series contains "
        f"{valid_sma_count} computed SMA observations."
    )


def calculate_simple_moving_average(
    prices: List[Any],
    window: int = DEFAULT_SMA_WINDOW,
    dates: Optional[List[str]] = None,
    ticker: str = "UNKNOWN",
    period: str = "6mo",
    currency: str = "USD",
) -> SMAResponse:
    """
    Calculates Simple Moving Average (SMA) over a rolling arithmetic window of historical closing prices.
    Deterministic and reproducible:
    - Cleans raw prices and preserves chronological order.
    - Each position i >= window - 1 has SMA_i = mean(prices[i - window + 1 : i + 1]).
    - Positions prior to window - 1 are None.
    - Returns structured SMAResponse with dates, sma_values, and series points.
    """
    if window < MIN_SMA_WINDOW:
        raise ValueError(f"SMA window must be an integer >= {MIN_SMA_WINDOW}, got {window}.")

    cleaned_prices, cleaned_dates = clean_price_series(prices, dates)
    n = len(cleaned_prices)

    sma_values: List[Optional[float]] = []
    series_points: List[SMAPoint] = []

    for i in range(n):
        date_str = cleaned_dates[i]
        close_val = cleaned_prices[i]
        if i < window - 1:
            sma_values.append(None)
            series_points.append(SMAPoint(date=date_str, close=close_val, sma=None))
        else:
            window_slice = cleaned_prices[i - window + 1 : i + 1]
            sma_val = round(sum(window_slice) / float(window), 2)
            sma_values.append(sma_val)
            series_points.append(SMAPoint(date=date_str, close=close_val, sma=sma_val))

    valid_sma_count = max(0, n - window + 1) if n >= window else 0
    is_sufficient = n >= window

    latest_close = cleaned_prices[-1] if n > 0 else None
    latest_sma = sma_values[-1] if (n > 0 and is_sufficient) else None

    price_to_sma_pct = None
    if latest_close is not None and latest_sma is not None and latest_sma > 0:
        price_to_sma_pct = round(((latest_close - latest_sma) / latest_sma) * 100.0, 2)

    explanation = generate_sma_explanation(
        ticker=ticker,
        period=period,
        window=window,
        count=n,
        valid_sma_count=valid_sma_count,
        latest_close=latest_close,
        latest_sma=latest_sma,
        price_to_sma_pct=price_to_sma_pct,
        currency=currency,
    )

    return SMAResponse(
        ticker=ticker.strip().upper(),
        period=period,
        window=window,
        observations_count=n,
        valid_sma_count=valid_sma_count,
        latest_close=latest_close,
        latest_sma=latest_sma,
        price_to_sma_pct=price_to_sma_pct,
        is_sufficient_data=is_sufficient,
        dates=cleaned_dates,
        sma_values=sma_values,
        series=series_points,
        explanation=explanation,
        currency=currency,
    )


# ── Module 4 Task 3: Exponential Moving Average (EMA) Functions ──────────────

def generate_ema_explanation(
    ticker: str,
    period: str,
    window: int,
    count: int,
    valid_ema_count: int,
    latest_close: Optional[float],
    latest_ema: Optional[float],
    price_to_ema_pct: Optional[float],
    multiplier_alpha: float,
    currency: str = "USD",
) -> str:
    """
    Synthesizes an institutional, human-readable explanation of Exponential Moving Average results.
    """
    clean_ticker = ticker.strip().upper()
    curr_sym = "₹" if currency == "INR" else ("$" if currency == "USD" else "")

    if count < window or latest_ema is None:
        return (
            f"Historical price series for {clean_ticker} ({period}) contains {count} valid "
            f"closing price observations, which is insufficient to compute a {window}-period "
            f"Exponential Moving Average (EMA-{window}). A minimum of {window} trading sessions is required."
        )

    close_str = f"{curr_sym}{latest_close:.2f}" if latest_close is not None else "N/A"
    ema_str = f"{curr_sym}{latest_ema:.2f}" if latest_ema is not None else "N/A"
    pct_str = f"{price_to_ema_pct:+.2f}%" if price_to_ema_pct is not None else "0.00%"

    if (price_to_ema_pct or 0) > 0:
        position_rel = "above"
    elif (price_to_ema_pct or 0) < 0:
        position_rel = "below"
    else:
        position_rel = "at parity with"

    return (
        f"Over the {period} period ({count} trading sessions), the {window}-period Exponential Moving Average "
        f"(EMA-{window}, α = {multiplier_alpha:.4f}) for {clean_ticker} is {ema_str}. The latest closing price of "
        f"{close_str} is trading {position_rel} its exponential average ({pct_str}). The rolling series contains "
        f"{valid_ema_count} computed EMA observations."
    )


def calculate_exponential_moving_average(
    prices: List[Any],
    window: int = DEFAULT_EMA_WINDOW,
    dates: Optional[List[str]] = None,
    ticker: str = "UNKNOWN",
    period: str = "6mo",
    currency: str = "USD",
) -> EMAResponse:
    """
    Calculates Exponential Moving Average (EMA) using historical closing prices.
    Standard formula:
      Multiplier alpha = 2 / (window + 1)
      Initial EMA = SMA of the first complete window (first `window` observations)
      EMA_today = (Price_today * alpha) + (EMA_yesterday * (1 - alpha))
    Returns structured EMAResponse with dates, ema_values, series, and multiplier_alpha.
    """
    if window < MIN_EMA_WINDOW:
        raise ValueError(f"EMA window must be an integer >= {MIN_EMA_WINDOW}, got {window}.")

    cleaned_prices, cleaned_dates = clean_price_series(prices, dates)
    n = len(cleaned_prices)

    alpha = 2.0 / float(window + 1)
    multiplier_alpha = round(alpha, 6)

    ema_values: List[Optional[float]] = []
    series_points: List[EMAPoint] = []

    running_ema: Optional[float] = None

    for i in range(n):
        date_str = cleaned_dates[i]
        close_val = cleaned_prices[i]

        if i < window - 1:
            ema_values.append(None)
            series_points.append(EMAPoint(date=date_str, close=close_val, ema=None))
        elif i == window - 1:
            # First EMA is the SMA of the first complete window
            initial_sma = sum(cleaned_prices[:window]) / float(window)
            running_ema = initial_sma
            ema_val = round(running_ema, 2)
            ema_values.append(ema_val)
            series_points.append(EMAPoint(date=date_str, close=close_val, ema=ema_val))
        else:
            # Recursive EMA calculation
            running_ema = (close_val * alpha) + (running_ema * (1.0 - alpha))
            ema_val = round(running_ema, 2)
            ema_values.append(ema_val)
            series_points.append(EMAPoint(date=date_str, close=close_val, ema=ema_val))

    valid_ema_count = max(0, n - window + 1) if n >= window else 0
    is_sufficient = n >= window

    latest_close = cleaned_prices[-1] if n > 0 else None
    latest_ema = ema_values[-1] if (n > 0 and is_sufficient) else None

    price_to_ema_pct = None
    if latest_close is not None and latest_ema is not None and latest_ema > 0:
        price_to_ema_pct = round(((latest_close - latest_ema) / latest_ema) * 100.0, 2)

    explanation = generate_ema_explanation(
        ticker=ticker,
        period=period,
        window=window,
        count=n,
        valid_ema_count=valid_ema_count,
        latest_close=latest_close,
        latest_ema=latest_ema,
        price_to_ema_pct=price_to_ema_pct,
        multiplier_alpha=multiplier_alpha,
        currency=currency,
    )

    return EMAResponse(
        ticker=ticker.strip().upper(),
        period=period,
        window=window,
        multiplier_alpha=multiplier_alpha,
        observations_count=n,
        valid_ema_count=valid_ema_count,
        latest_close=latest_close,
        latest_ema=latest_ema,
        price_to_ema_pct=price_to_ema_pct,
        is_sufficient_data=is_sufficient,
        dates=cleaned_dates,
        ema_values=ema_values,
        series=series_points,
        explanation=explanation,
        currency=currency,
    )


# ── Module 4 Task 4: Relative Strength Index (RSI) Functions ─────────────────

def compute_rsi_from_averages(avg_gain: float, avg_loss: float) -> float:
    """
    Calculates Wilder's RSI value from smoothed average gain and loss.
    Safely handles zero gains/losses:
    - avg_loss == 0 and avg_gain > 0 -> 100.0
    - avg_loss == 0 and avg_gain == 0 -> 50.0 (constant prices)
    - avg_gain == 0 and avg_loss > 0 -> 0.0
    - otherwise -> 100 - (100 / (1 + (avg_gain / avg_loss)))
    Returns float clamped to [0.0, 100.0].
    """
    if avg_loss <= 0.0:
        if avg_gain > 0.0:
            return 100.0
        return 50.0
    if avg_gain <= 0.0:
        return 0.0

    rs = avg_gain / avg_loss
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return max(0.0, min(100.0, rsi))


def generate_rsi_explanation(
    ticker: str,
    period: str,
    window: int,
    count: int,
    valid_rsi_count: int,
    latest_close: Optional[float],
    latest_rsi: Optional[float],
    currency: str = "USD",
) -> str:
    """
    Synthesizes an institutional, human-readable explanation of Relative Strength Index (RSI) results.
    Provides descriptive interpretation using conventional thresholds (Oversold < 30, Neutral 30-70, Overbought > 70)
    without generating predictive or trading advice.
    """
    clean_ticker = ticker.strip().upper()
    curr_sym = "₹" if currency == "INR" else ("$" if currency == "USD" else "")

    if count < window + 1 or latest_rsi is None:
        return (
            f"Historical price series for {clean_ticker} ({period}) contains {count} valid "
            f"closing price observations, which is insufficient to compute a {window}-period "
            f"Relative Strength Index (RSI-{window}). A minimum of {window + 1} trading sessions is required "
            f"to calculate {window} consecutive price changes."
        )

    close_str = f"{curr_sym}{latest_close:.2f}" if latest_close is not None else "N/A"

    if latest_rsi > 70.0:
        zone_desc = (
            f"is in the Overbought region (> 70.0), indicating strong recent upward price momentum"
        )
    elif latest_rsi < 30.0:
        zone_desc = (
            f"is in the Oversold region (< 30.0), indicating strong recent downward price pressure"
        )
    else:
        zone_desc = (
            f"is in the Neutral region (30.0 to 70.0), reflecting a balanced distribution between recent gains and losses"
        )

    return (
        f"Over the {period} period ({count} trading sessions), the {window}-period Wilder's Relative Strength "
        f"Index (RSI-{window}) for {clean_ticker} is {latest_rsi:.2f} (latest close: {close_str}). "
        f"The current momentum {zone_desc}. "
        f"Conventional technical analysis interprets RSI below 30 as oversold, above 70 as overbought, and 30 to 70 as neutral. "
        f"These benchmarks represent historical momentum context and do not constitute buy or sell signals or predict future price action."
    )


def calculate_relative_strength_index(
    prices: List[Any],
    window: int = DEFAULT_RSI_WINDOW,
    dates: Optional[List[str]] = None,
    ticker: str = "UNKNOWN",
    period: str = "6mo",
    currency: str = "USD",
) -> RSIResponse:
    """
    Calculates Wilder's Relative Strength Index (RSI) using historical closing prices.
    - Preserves chronological order and date alignment.
    - Requires at least window + 1 closing price observations to compute window price changes.
    - Initial Average Gain/Loss = arithmetic mean of the first window changes.
    - Subsequent values use Wilder's exponential smoothing:
        avg_gain = ((prev_avg_gain * (window - 1)) + current_gain) / window
        avg_loss = ((prev_avg_loss * (window - 1)) + current_loss) / window
    - Returns structured RSIResponse with dates, rsi_values, and series points.
    """
    if window < MIN_RSI_WINDOW:
        raise ValueError(f"RSI window must be an integer >= {MIN_RSI_WINDOW}, got {window}.")

    cleaned_prices, cleaned_dates = clean_price_series(prices, dates)
    n = len(cleaned_prices)

    rsi_values: List[Optional[float]] = []
    series_points: List[RSIPoint] = []

    if n < window + 1:
        for i in range(n):
            rsi_values.append(None)
            series_points.append(RSIPoint(date=cleaned_dates[i], close=cleaned_prices[i], rsi=None))

        latest_close = cleaned_prices[-1] if n > 0 else None
        explanation = generate_rsi_explanation(
            ticker=ticker,
            period=period,
            window=window,
            count=n,
            valid_rsi_count=0,
            latest_close=latest_close,
            latest_rsi=None,
            currency=currency,
        )

        return RSIResponse(
            ticker=ticker.strip().upper(),
            period=period,
            window=window,
            observations_count=n,
            valid_rsi_count=0,
            latest_close=latest_close,
            latest_rsi=None,
            is_sufficient_data=False,
            currency=currency,
            dates=cleaned_dates,
            rsi_values=rsi_values,
            series=series_points,
            explanation=explanation,
        )

    # Pre-window observations have no complete window of price changes
    for i in range(window):
        rsi_values.append(None)
        series_points.append(RSIPoint(date=cleaned_dates[i], close=cleaned_prices[i], rsi=None))

    # Initial average gain and loss over the first `window` changes (from index 0 to index window)
    initial_gains = []
    initial_losses = []
    for k in range(1, window + 1):
        diff = cleaned_prices[k] - cleaned_prices[k - 1]
        if diff > 0.0:
            initial_gains.append(diff)
            initial_losses.append(0.0)
        elif diff < 0.0:
            initial_gains.append(0.0)
            initial_losses.append(abs(diff))
        else:
            initial_gains.append(0.0)
            initial_losses.append(0.0)

    avg_gain = sum(initial_gains) / float(window)
    avg_loss = sum(initial_losses) / float(window)

    first_rsi = round(compute_rsi_from_averages(avg_gain, avg_loss), 2)
    rsi_values.append(first_rsi)
    series_points.append(RSIPoint(date=cleaned_dates[window], close=cleaned_prices[window], rsi=first_rsi))

    # Subsequent Wilder smoothing
    for i in range(window + 1, n):
        diff = cleaned_prices[i] - cleaned_prices[i - 1]
        gain = diff if diff > 0.0 else 0.0
        loss = abs(diff) if diff < 0.0 else 0.0

        avg_gain = ((avg_gain * float(window - 1)) + gain) / float(window)
        avg_loss = ((avg_loss * float(window - 1)) + loss) / float(window)

        rsi_val = round(compute_rsi_from_averages(avg_gain, avg_loss), 2)
        rsi_values.append(rsi_val)
        series_points.append(RSIPoint(date=cleaned_dates[i], close=cleaned_prices[i], rsi=rsi_val))

    valid_rsi_count = n - window
    latest_close = cleaned_prices[-1] if n > 0 else None
    latest_rsi = rsi_values[-1] if rsi_values else None

    explanation = generate_rsi_explanation(
        ticker=ticker,
        period=period,
        window=window,
        count=n,
        valid_rsi_count=valid_rsi_count,
        latest_close=latest_close,
        latest_rsi=latest_rsi,
        currency=currency,
    )

    return RSIResponse(
        ticker=ticker.strip().upper(),
        period=period,
        window=window,
        observations_count=n,
        valid_rsi_count=valid_rsi_count,
        latest_close=latest_close,
        latest_rsi=latest_rsi,
        is_sufficient_data=True,
        currency=currency,
        dates=cleaned_dates,
        rsi_values=rsi_values,
        series=series_points,
        explanation=explanation,
    )


# ── Module 4 Task 5: Moving Average Convergence Divergence (MACD) Functions ──

def _calculate_raw_ema_series(prices: List[float], window: int) -> List[Optional[float]]:
    """
    Calculates unrounded raw EMA series at full floating-point precision.
    Uses the Task 3 SMA-seeded initialization at index window - 1, and alpha = 2 / (window + 1).
    Pre-window positions are None.
    """
    n = len(prices)
    if n < window:
        return [None] * n

    alpha = 2.0 / float(window + 1)
    series: List[Optional[float]] = []
    running_ema: Optional[float] = None

    for i in range(n):
        if i < window - 1:
            series.append(None)
        elif i == window - 1:
            running_ema = sum(prices[:window]) / float(window)
            series.append(running_ema)
        else:
            running_ema = (prices[i] * alpha) + (running_ema * (1.0 - alpha))
            series.append(running_ema)

    return series


def generate_macd_explanation(
    ticker: str,
    period: str,
    fast_window: int,
    slow_window: int,
    signal_window: int,
    count: int,
    valid_histogram_count: int,
    latest_close: Optional[float],
    latest_macd: Optional[float],
    latest_signal: Optional[float],
    latest_histogram: Optional[float],
    currency: str = "USD",
) -> str:
    """
    Synthesizes an institutional, human-readable explanation of MACD results.
    Explains latest MACD line, signal line, histogram, and relative position without future prediction claims.
    """
    clean_ticker = ticker.strip().upper()
    curr_sym = "₹" if currency == "INR" else ("$" if currency == "USD" else "")
    min_required = slow_window + signal_window - 1

    if count < min_required or latest_histogram is None:
        return (
            f"Historical price series for {clean_ticker} ({period}) contains {count} valid "
            f"closing price observations, which is insufficient to compute a complete MACD ({fast_window}, "
            f"{slow_window}, {signal_window}) indicator. A minimum of {min_required} trading sessions is required "
            f"to establish the slow EMA ({slow_window}) and signal EMA ({signal_window})."
        )

    close_str = f"{curr_sym}{latest_close:.2f}" if latest_close is not None else "N/A"
    macd_str = f"{latest_macd:+.2f}" if latest_macd is not None else "N/A"
    sig_str = f"{latest_signal:+.2f}" if latest_signal is not None else "N/A"
    hist_str = f"{latest_histogram:+.2f}" if latest_histogram is not None else "N/A"

    if (latest_histogram or 0.0) > 0.0:
        relation = "above"
        momentum = "positive upward momentum divergence"
    elif (latest_histogram or 0.0) < 0.0:
        relation = "below"
        momentum = "negative downward momentum divergence"
    else:
        relation = "equal to"
        momentum = "neutral convergence at parity"

    return (
        f"Over the {period} period ({count} trading sessions), the Moving Average Convergence Divergence "
        f"(MACD {fast_window}/{slow_window}/{signal_window}) for {clean_ticker} shows a MACD Line of {macd_str} "
        f"and a Signal Line of {sig_str} (latest close: {close_str}). The MACD Line is currently trading "
        f"{relation} the Signal Line with a histogram of {hist_str}, reflecting {momentum}. "
        f"Conventional technical analysis observes MACD crossovers and histogram divergence as indicators of "
        f"historical momentum shifts, which do not guarantee future price trends or constitute buy/sell signals."
    )


def calculate_macd(
    prices: List[Any],
    fast_window: int = DEFAULT_MACD_FAST_WINDOW,
    slow_window: int = DEFAULT_MACD_SLOW_WINDOW,
    signal_window: int = DEFAULT_MACD_SIGNAL_WINDOW,
    dates: Optional[List[str]] = None,
    ticker: str = "UNKNOWN",
    period: str = "6mo",
    currency: str = "USD",
) -> MACDResponse:
    """
    Calculates Moving Average Convergence Divergence (MACD) using historical closing prices.
    - Fast EMA and Slow EMA are calculated using Task 3 standard EMA logic (SMA-seeded).
    - MACD Line = Fast EMA - Slow EMA (available from index slow_window - 1).
    - Signal Line = EMA of valid MACD Line values (seeded by SMA of first signal_window valid MACD values).
    - Histogram = MACD Line - Signal Line.
    - Returns structured MACDResponse with dates, macd_values, signal_values, histogram_values, and series.
    """
    if fast_window < MIN_MACD_FAST_WINDOW:
        raise ValueError(f"Fast window must be an integer >= {MIN_MACD_FAST_WINDOW}, got {fast_window}.")
    if slow_window < MIN_MACD_SLOW_WINDOW:
        raise ValueError(f"Slow window must be an integer >= {MIN_MACD_SLOW_WINDOW}, got {slow_window}.")
    if signal_window < MIN_MACD_SIGNAL_WINDOW:
        raise ValueError(f"Signal window must be an integer >= {MIN_MACD_SIGNAL_WINDOW}, got {signal_window}.")
    if fast_window >= slow_window:
        raise ValueError(
            f"Fast window ({fast_window}) must be strictly less than slow window ({slow_window})."
        )

    cleaned_prices, cleaned_dates = clean_price_series(prices, dates)
    n = len(cleaned_prices)

    raw_fast_ema = _calculate_raw_ema_series(cleaned_prices, fast_window)
    raw_slow_ema = _calculate_raw_ema_series(cleaned_prices, slow_window)

    raw_macd_values: List[Optional[float]] = []
    for i in range(n):
        f_val = raw_fast_ema[i]
        s_val = raw_slow_ema[i]
        if f_val is not None and s_val is not None:
            raw_macd_values.append(f_val - s_val)
        else:
            raw_macd_values.append(None)

    # Calculate Signal Line from valid MACD-line values only
    raw_signal_values: List[Optional[float]] = [None] * n
    valid_macd_indices = [i for i, v in enumerate(raw_macd_values) if v is not None]
    valid_macd_floats = [raw_macd_values[i] for i in valid_macd_indices]  # type: ignore

    m = len(valid_macd_floats)
    if m >= signal_window:
        alpha_sig = 2.0 / float(signal_window + 1)
        running_signal: Optional[float] = None
        for j in range(m):
            orig_idx = valid_macd_indices[j]
            if j < signal_window - 1:
                raw_signal_values[orig_idx] = None
            elif j == signal_window - 1:
                running_signal = sum(valid_macd_floats[:signal_window]) / float(signal_window)
                raw_signal_values[orig_idx] = running_signal
            else:
                running_signal = (valid_macd_floats[j] * alpha_sig) + (running_signal * (1.0 - alpha_sig))
                raw_signal_values[orig_idx] = running_signal

    # Calculate Histogram
    raw_histogram_values: List[Optional[float]] = [None] * n
    for i in range(n):
        m_val = raw_macd_values[i]
        sig_val = raw_signal_values[i]
        if m_val is not None and sig_val is not None:
            raw_histogram_values[i] = m_val - sig_val
        else:
            raw_histogram_values[i] = None

    # Build rounded display lists and series points
    macd_values: List[Optional[float]] = [round(v, 2) if v is not None else None for v in raw_macd_values]
    signal_values: List[Optional[float]] = [round(v, 2) if v is not None else None for v in raw_signal_values]
    histogram_values: List[Optional[float]] = [round(v, 2) if v is not None else None for v in raw_histogram_values]

    series_points: List[MACDPoint] = [
        MACDPoint(
            date=cleaned_dates[i],
            close=cleaned_prices[i],
            macd=macd_values[i],
            signal=signal_values[i],
            histogram=histogram_values[i],
        )
        for i in range(n)
    ]

    valid_macd_count = sum(1 for v in macd_values if v is not None)
    valid_signal_count = sum(1 for v in signal_values if v is not None)
    valid_histogram_count = sum(1 for v in histogram_values if v is not None)

    min_required = slow_window + signal_window - 1
    is_sufficient = (n >= min_required) and (valid_histogram_count > 0)

    latest_close = cleaned_prices[-1] if n > 0 else None
    latest_macd = macd_values[-1] if (n > 0 and macd_values[-1] is not None) else None
    latest_signal = signal_values[-1] if (n > 0 and signal_values[-1] is not None) else None
    latest_histogram = histogram_values[-1] if (n > 0 and histogram_values[-1] is not None) else None

    explanation = generate_macd_explanation(
        ticker=ticker,
        period=period,
        fast_window=fast_window,
        slow_window=slow_window,
        signal_window=signal_window,
        count=n,
        valid_histogram_count=valid_histogram_count,
        latest_close=latest_close,
        latest_macd=latest_macd,
        latest_signal=latest_signal,
        latest_histogram=latest_histogram,
        currency=currency,
    )

    return MACDResponse(
        ticker=ticker.strip().upper(),
        period=period,
        fast_window=fast_window,
        slow_window=slow_window,
        signal_window=signal_window,
        observations_count=n,
        valid_macd_count=valid_macd_count,
        valid_signal_count=valid_signal_count,
        valid_histogram_count=valid_histogram_count,
        latest_close=latest_close,
        latest_macd=latest_macd,
        latest_signal=latest_signal,
        latest_histogram=latest_histogram,
        is_sufficient_data=is_sufficient,
        currency=currency,
        dates=cleaned_dates,
        macd_values=macd_values,
        signal_values=signal_values,
        histogram_values=histogram_values,
        series=series_points,
        explanation=explanation,
    )


# ── Module 4 Task 6: Historical Volatility Functions ─────────────────────────

def is_valid_price(p: Any) -> Optional[float]:
    """
    Checks if a price value is a valid positive finite float.
    Returns float value if valid, None otherwise.
    """
    if p is None:
        return None
    try:
        val = float(p)
        if math.isnan(val) or math.isinf(val) or val <= 0:
            return None
        return val
    except (ValueError, TypeError):
        return None


def calculate_log_returns(
    prices: List[Any],
    include_initial: bool = False,
) -> List[Optional[float]]:
    """
    Calculates consecutive daily logarithmic returns: r_t = ln(P_t / P_{t-1}).

    Rules for valid returns:
    - Calculates a return only when the current (P_t) and immediately preceding (P_{t-1})
      original observations both have valid positive closing prices.
    - If an observation has None, NaN, Infinity, zero, a negative value, or an invalid price,
      no return is calculated across that observation (r_t = None).
    - Continuity is reset after an invalid observation.
    - Return calculation resumes only after two consecutive valid observations are encountered.
    - Never calculates a return between the nearest valid prices across an invalid observation.

    If include_initial=True: returns list of length len(prices) with index 0 as None.
    If include_initial=False (default): returns list of length max(0, len(prices) - 1) representing transitions t=1..N-1.
    """
    if not prices or len(prices) < 2:
        return [None] if (prices and include_initial) else []

    sanitized = [is_valid_price(p) for p in prices]
    returns: List[Optional[float]] = [None] if include_initial else []

    for t in range(1, len(sanitized)):
        p_prev = sanitized[t - 1]
        p_curr = sanitized[t]
        if p_prev is not None and p_curr is not None:
            returns.append(math.log(p_curr / p_prev))
        else:
            returns.append(None)

    return returns


def generate_volatility_explanation(
    ticker: str,
    period: str,
    rolling_window: int,
    count: int,
    valid_returns_count: int,
    daily_volatility: Optional[float],
    annualized_volatility: Optional[float],
    latest_rolling_volatility: Optional[float],
    currency: str = "USD",
) -> str:
    """
    Synthesizes an institutional, human-readable explanation of historical volatility results.
    Explains daily volatility, annualized historical volatility, and rolling volatility
    with descriptive tiers (lower < 15%, moderate 15-35%, higher > 35%) and non-predictive disclaimer.
    """
    clean_ticker = ticker.strip().upper()

    if valid_returns_count < 2 or daily_volatility is None or annualized_volatility is None:
        return (
            f"Historical price series for {clean_ticker} ({period}) contains {count} observations "
            f"({valid_returns_count} valid daily returns), which is insufficient "
            f"to calculate sample standard deviation (ddof=1). A minimum of 2 valid daily returns "
            f"is required for sample volatility."
        )

    if annualized_volatility < 15.0:
        tier_desc = "Lower historical volatility (relatively calm price fluctuation)"
    elif annualized_volatility <= 35.0:
        tier_desc = "Moderate historical volatility (typical equity price dispersion)"
    else:
        tier_desc = "Higher historical volatility (pronounced price dispersion and wide price swings)"

    rolling_info = ""
    if latest_rolling_volatility is not None:
        rolling_info = (
            f" The latest {rolling_window}-day rolling annualized volatility stands at "
            f"{latest_rolling_volatility:.2f}%."
        )
    else:
        rolling_info = (
            f" Note that {rolling_window} consecutive valid daily returns are required to compute a "
            f"{rolling_window}-day rolling volatility window; rolling metrics are currently in warm-up or reset."
        )

    return (
        f"Over the {period} period ({count} trading sessions, {valid_returns_count} valid daily returns), "
        f"{clean_ticker} recorded an annualized historical volatility of {annualized_volatility:.2f}% "
        f"based on a daily sample standard deviation of {daily_volatility:.2f}%. "
        f"This places the asset in the {tier_desc}.{rolling_info} "
        f"Historical volatility is calculated using daily logarithmic returns annualized by sqrt(252). "
        f"Descriptive volatility tiers are historical benchmarks reflecting past price fluctuations and do not "
        f"predict future volatility, guarantee price direction, or constitute financial advice."
    )


def calculate_historical_volatility(
    prices: List[Any],
    rolling_window: int = DEFAULT_VOLATILITY_WINDOW,
    dates: Optional[List[str]] = None,
    ticker: str = "UNKNOWN",
    period: str = "6mo",
    currency: str = "USD",
) -> HistoricalVolatilityResponse:
    """
    Calculates historical volatility using daily logarithmic returns:
    - Calculates daily log returns without bridging missing/invalid observations:
      r_t = ln(P_t / P_{t-1}) only when P_t and P_{t-1} are both valid positive numbers.
    - Preserves original date alignment and full observation count across all observations.
    - Overall sample standard deviation with ddof=1 across all valid daily returns:
      annualized_volatility = s * sqrt(252) * 100.
    - Rolling window requires exactly rolling_window consecutive valid daily returns.
      Resets rolling return window when an invalid observation breaks continuity.
      Returns None until a complete valid rolling window is available again.
    """
    if rolling_window < MIN_VOLATILITY_WINDOW:
        raise ValueError(f"Rolling window must be an integer >= {MIN_VOLATILITY_WINDOW}, got {rolling_window}.")

    raw_prices = list(prices) if prices is not None else []
    n = len(raw_prices)

    # Synchronize dates with original observation indices
    if dates and len(dates) == n:
        aligned_dates = [str(d) for d in dates]
    else:
        aligned_dates = [f"Day-{i + 1}" for i in range(n)]

    if n == 0:
        explanation = generate_volatility_explanation(
            ticker=ticker,
            period=period,
            rolling_window=rolling_window,
            count=0,
            valid_returns_count=0,
            daily_volatility=None,
            annualized_volatility=None,
            latest_rolling_volatility=None,
            currency=currency,
        )
        return HistoricalVolatilityResponse(
            ticker=ticker.strip().upper(),
            period=period,
            observations_count=0,
            valid_returns_count=0,
            rolling_window=rolling_window,
            daily_volatility=None,
            annualized_volatility=None,
            latest_rolling_volatility=None,
            is_sufficient_data=False,
            currency=currency,
            dates=[],
            rolling_volatility_values=[],
            series=[],
            explanation=explanation,
        )

    # Sanitize prices preserving original indices
    sanitized_prices = [is_valid_price(p) for p in raw_prices]

    # Calculate aligned returns (length n, index 0 is None)
    aligned_returns = calculate_log_returns(raw_prices, include_initial=True)
    # Extract valid daily returns for overall volatility
    valid_daily_returns = [r for r in aligned_returns if r is not None]
    valid_returns_count = len(valid_daily_returns)

    # Overall volatility across all valid daily returns in period (requires at least 2 returns for ddof=1)
    if valid_returns_count >= 2:
        mean_r = sum(valid_daily_returns) / float(valid_returns_count)
        variance = sum((r - mean_r) ** 2 for r in valid_daily_returns) / float(valid_returns_count - 1)
        daily_std = math.sqrt(max(0.0, variance))
        overall_daily_vol = round(daily_std * 100.0, 2)
        overall_ann_vol = round(daily_std * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0, 2)
    else:
        overall_daily_vol = None
        overall_ann_vol = None

    # Rolling volatility calculation with strict continuity tracking
    rolling_vol_values: List[Optional[float]] = [None] * n
    series_points: List[HistoricalVolatilityPoint] = []
    sqrt_252 = math.sqrt(TRADING_DAYS_PER_YEAR)

    consecutive_valid_returns = 0

    for i in range(n):
        curr_price = sanitized_prices[i]
        curr_ret = aligned_returns[i]
        curr_ret_pct = round(curr_ret * 100.0, 4) if curr_ret is not None else None

        if curr_ret is not None:
            consecutive_valid_returns += 1
        else:
            consecutive_valid_returns = 0

        if consecutive_valid_returns >= rolling_window:
            # Slices exactly the last rolling_window consecutive valid returns
            window_slice = [r for r in aligned_returns[i - rolling_window + 1 : i + 1] if r is not None]
            if len(window_slice) == rolling_window:
                mean_w = sum(window_slice) / float(rolling_window)
                var_w = sum((r - mean_w) ** 2 for r in window_slice) / float(rolling_window - 1)
                std_w = math.sqrt(max(0.0, var_w))
                ann_w = round(std_w * sqrt_252 * 100.0, 2)
                rolling_vol_values[i] = ann_w
            else:
                rolling_vol_values[i] = None
        else:
            rolling_vol_values[i] = None

        series_points.append(
            HistoricalVolatilityPoint(
                date=aligned_dates[i],
                close=curr_price,
                log_return=curr_ret_pct,
                rolling_volatility=rolling_vol_values[i],
            )
        )

    # Check sufficiency: True if at least one complete rolling window was formed
    is_sufficient = any(v is not None for v in rolling_vol_values)
    latest_rolling = rolling_vol_values[-1] if (n > 0 and rolling_vol_values[-1] is not None) else (
        next((v for v in reversed(rolling_vol_values) if v is not None), None) if is_sufficient else None
    )

    explanation = generate_volatility_explanation(
        ticker=ticker,
        period=period,
        rolling_window=rolling_window,
        count=n,
        valid_returns_count=valid_returns_count,
        daily_volatility=overall_daily_vol,
        annualized_volatility=overall_ann_vol,
        latest_rolling_volatility=latest_rolling,
        currency=currency,
    )

    return HistoricalVolatilityResponse(
        ticker=ticker.strip().upper(),
        period=period,
        observations_count=n,
        valid_returns_count=valid_returns_count,
        rolling_window=rolling_window,
        daily_volatility=overall_daily_vol,
        annualized_volatility=overall_ann_vol,
        latest_rolling_volatility=latest_rolling,
        is_sufficient_data=is_sufficient,
        currency=currency,
        dates=aligned_dates,
        rolling_volatility_values=rolling_vol_values,
        series=series_points,
        explanation=explanation,
    )


# ── Module 4 Task 8: Technical Condition Identification Functions ────────────

def evaluate_technical_conditions(
    ticker: str,
    period: str,
    trend_res: TrendAnalysisResponse,
    sma_res: SMAResponse,
    ema_res: EMAResponse,
    rsi_res: RSIResponse,
    macd_res: MACDResponse,
    volatility_res: HistoricalVolatilityResponse,
) -> TechnicalConditionsResponse:
    """
    Evaluates 25 predefined technical conditions across Tasks 1 through 6.
    Deterministic, rule-based, non-predictive evaluation using verified indicator data.
    """
    conditions: List[TechnicalConditionItem] = []
    end_date = trend_res.end_date or (sma_res.dates[-1] if sma_res.dates else None)
    curr_sym = "₹" if trend_res.currency == "INR" else ("$" if trend_res.currency == "USD" else "")

    # ─────────────────────────────────────────────────────────────────────────
    # A. Historical Price Trend Conditions (4)
    # ─────────────────────────────────────────────────────────────────────────
    trend_sufficient = trend_res.is_sufficient_data
    trend_class = trend_res.trend_classification

    # 1. Upward Trend
    if not trend_sufficient:
        up_status = ConditionStatus.INSUFFICIENT_DATA
        up_exp = "Insufficient historical observations to establish trend classification."
    elif trend_class == TrendClassification.UPWARD.value:
        up_status = ConditionStatus.DETECTED
        up_exp = f"Price exhibited an Upward Trend (slope: {trend_res.regression_slope:+.4f}, change: {trend_res.price_change_pct:+.2f}%, R²: {trend_res.r_squared:.4f})."
    else:
        up_status = ConditionStatus.NOT_DETECTED
        up_exp = f"Asset does not exhibit an Upward Trend; current classification is '{trend_class}'."

    conditions.append(TechnicalConditionItem(
        condition_id="upward_trend",
        category=ConditionCategory.TREND,
        name="Upward Trend",
        status=up_status,
        is_detected=(up_status == ConditionStatus.DETECTED),
        observed_value=trend_class if trend_sufficient else None,
        reference_threshold=f"{TrendClassification.UPWARD.value} (slope > 0, price change >= +{TREND_THRESHOLD_PCT:.1f}%)",
        observation_date=end_date,
        explanation=up_exp,
    ))

    # 2. Downward Trend
    if not trend_sufficient:
        down_status = ConditionStatus.INSUFFICIENT_DATA
        down_exp = "Insufficient historical observations to establish trend classification."
    elif trend_class == TrendClassification.DOWNWARD.value:
        down_status = ConditionStatus.DETECTED
        down_exp = f"Price exhibited a Downward Trend (slope: {trend_res.regression_slope:+.4f}, change: {trend_res.price_change_pct:+.2f}%, R²: {trend_res.r_squared:.4f})."
    else:
        down_status = ConditionStatus.NOT_DETECTED
        down_exp = f"Asset does not exhibit a Downward Trend; current classification is '{trend_class}'."

    conditions.append(TechnicalConditionItem(
        condition_id="downward_trend",
        category=ConditionCategory.TREND,
        name="Downward Trend",
        status=down_status,
        is_detected=(down_status == ConditionStatus.DETECTED),
        observed_value=trend_class if trend_sufficient else None,
        reference_threshold=f"{TrendClassification.DOWNWARD.value} (slope < 0, price change <= -{TREND_THRESHOLD_PCT:.1f}%)",
        observation_date=end_date,
        explanation=down_exp,
    ))

    # 3. Sideways Trend
    if not trend_sufficient:
        side_status = ConditionStatus.INSUFFICIENT_DATA
        side_exp = "Insufficient historical observations to establish trend classification."
    elif trend_class == TrendClassification.SIDEWAYS.value:
        side_status = ConditionStatus.DETECTED
        side_exp = f"Price fluctuated within a consolidation band (change: {trend_res.price_change_pct:+.2f}%), indicating a Sideways Trend."
    else:
        side_status = ConditionStatus.NOT_DETECTED
        side_exp = f"Asset does not exhibit a Sideways Trend; current classification is '{trend_class}'."

    conditions.append(TechnicalConditionItem(
        condition_id="sideways_trend",
        category=ConditionCategory.TREND,
        name="Sideways Trend",
        status=side_status,
        is_detected=(side_status == ConditionStatus.DETECTED),
        observed_value=trend_class if trend_sufficient else None,
        reference_threshold=f"{TrendClassification.SIDEWAYS.value} (|price change| < {TREND_THRESHOLD_PCT:.1f}%)",
        observation_date=end_date,
        explanation=side_exp,
    ))

    # 4. Trend Insufficient Data
    if not trend_sufficient or trend_class == TrendClassification.INSUFFICIENT_DATA.value:
        t_insuf_status = ConditionStatus.DETECTED
        t_insuf_exp = f"Observations ({trend_res.observations_count}) are below the minimum requirement ({MIN_OBSERVATIONS})."
    else:
        t_insuf_status = ConditionStatus.NOT_DETECTED
        t_insuf_exp = f"Sufficient observations ({trend_res.observations_count}) were available for robust trend analysis."

    conditions.append(TechnicalConditionItem(
        condition_id="trend_insufficient_data",
        category=ConditionCategory.TREND,
        name="Trend Insufficient Data",
        status=t_insuf_status,
        is_detected=(t_insuf_status == ConditionStatus.DETECTED),
        observed_value=f"{trend_res.observations_count} observations",
        reference_threshold=f"Minimum {MIN_OBSERVATIONS} observations required",
        observation_date=end_date,
        explanation=t_insuf_exp,
    ))

    # ─────────────────────────────────────────────────────────────────────────
    # B. Moving Average Conditions (6)
    # ─────────────────────────────────────────────────────────────────────────
    latest_close = sma_res.latest_close
    latest_sma = sma_res.latest_sma
    latest_ema = ema_res.latest_ema

    sma_diff_pct = sma_res.price_to_sma_pct if sma_res.price_to_sma_pct is not None else (
        round(((latest_close - latest_sma) / latest_sma) * 100.0, 2)
        if (latest_close is not None and latest_sma is not None and latest_sma != 0)
        else None
    )
    sma_diff_str = f" ({sma_diff_pct:+.2f}%)" if sma_diff_pct is not None else ""

    ema_diff_pct = ema_res.price_to_ema_pct if ema_res.price_to_ema_pct is not None else (
        round(((latest_close - latest_ema) / latest_ema) * 100.0, 2)
        if (latest_close is not None and latest_ema is not None and latest_ema != 0)
        else None
    )
    ema_diff_str = f" ({ema_diff_pct:+.2f}%)" if ema_diff_pct is not None else ""

    # 5. Price Above SMA
    if latest_close is None or latest_sma is None or not sma_res.is_sufficient_data:
        pa_sma_status = ConditionStatus.INSUFFICIENT_DATA
        pa_sma_exp = f"SMA({sma_res.window}) is unavailable due to insufficient data or warm-up."
    elif latest_close > latest_sma:
        pa_sma_status = ConditionStatus.DETECTED
        pa_sma_exp = f"Latest close ({curr_sym}{latest_close:.2f}) is trading above SMA({sma_res.window}) of {curr_sym}{latest_sma:.2f}{sma_diff_str}."
    else:
        pa_sma_status = ConditionStatus.NOT_DETECTED
        pa_sma_exp = f"Latest close ({curr_sym}{latest_close:.2f}) is not above SMA({sma_res.window}) of {curr_sym}{latest_sma:.2f}."

    conditions.append(TechnicalConditionItem(
        condition_id="price_above_sma",
        category=ConditionCategory.MOVING_AVERAGE,
        name="Price Above SMA",
        status=pa_sma_status,
        is_detected=(pa_sma_status == ConditionStatus.DETECTED),
        observed_value=latest_close if latest_close is not None else None,
        reference_threshold=f"SMA({sma_res.window}) = {curr_sym}{latest_sma:.2f}" if latest_sma is not None else None,
        observation_date=end_date,
        explanation=pa_sma_exp,
    ))

    # 6. Price Below SMA
    if latest_close is None or latest_sma is None or not sma_res.is_sufficient_data:
        pb_sma_status = ConditionStatus.INSUFFICIENT_DATA
        pb_sma_exp = f"SMA({sma_res.window}) is unavailable due to insufficient data or warm-up."
    elif latest_close < latest_sma:
        pb_sma_status = ConditionStatus.DETECTED
        pb_sma_exp = f"Latest close ({curr_sym}{latest_close:.2f}) is trading below SMA({sma_res.window}) of {curr_sym}{latest_sma:.2f}{sma_diff_str}."
    else:
        pb_sma_status = ConditionStatus.NOT_DETECTED
        pb_sma_exp = f"Latest close ({curr_sym}{latest_close:.2f}) is not below SMA({sma_res.window}) of {curr_sym}{latest_sma:.2f}."

    conditions.append(TechnicalConditionItem(
        condition_id="price_below_sma",
        category=ConditionCategory.MOVING_AVERAGE,
        name="Price Below SMA",
        status=pb_sma_status,
        is_detected=(pb_sma_status == ConditionStatus.DETECTED),
        observed_value=latest_close if latest_close is not None else None,
        reference_threshold=f"SMA({sma_res.window}) = {curr_sym}{latest_sma:.2f}" if latest_sma is not None else None,
        observation_date=end_date,
        explanation=pb_sma_exp,
    ))

    # 7. Price Above EMA
    if latest_close is None or latest_ema is None or not ema_res.is_sufficient_data:
        pa_ema_status = ConditionStatus.INSUFFICIENT_DATA
        pa_ema_exp = f"EMA({ema_res.window}) is unavailable due to insufficient data or warm-up."
    elif latest_close > latest_ema:
        pa_ema_status = ConditionStatus.DETECTED
        pa_ema_exp = f"Latest close ({curr_sym}{latest_close:.2f}) is trading above EMA({ema_res.window}) of {curr_sym}{latest_ema:.2f}{ema_diff_str}."
    else:
        pa_ema_status = ConditionStatus.NOT_DETECTED
        pa_ema_exp = f"Latest close ({curr_sym}{latest_close:.2f}) is not above EMA({ema_res.window}) of {curr_sym}{latest_ema:.2f}."

    conditions.append(TechnicalConditionItem(
        condition_id="price_above_ema",
        category=ConditionCategory.MOVING_AVERAGE,
        name="Price Above EMA",
        status=pa_ema_status,
        is_detected=(pa_ema_status == ConditionStatus.DETECTED),
        observed_value=latest_close if latest_close is not None else None,
        reference_threshold=f"EMA({ema_res.window}) = {curr_sym}{latest_ema:.2f}" if latest_ema is not None else None,
        observation_date=end_date,
        explanation=pa_ema_exp,
    ))

    # 8. Price Below EMA
    if latest_close is None or latest_ema is None or not ema_res.is_sufficient_data:
        pb_ema_status = ConditionStatus.INSUFFICIENT_DATA
        pb_ema_exp = f"EMA({ema_res.window}) is unavailable due to insufficient data or warm-up."
    elif latest_close < latest_ema:
        pb_ema_status = ConditionStatus.DETECTED
        pb_ema_exp = f"Latest close ({curr_sym}{latest_close:.2f}) is trading below EMA({ema_res.window}) of {curr_sym}{latest_ema:.2f}{ema_diff_str}."
    else:
        pb_ema_status = ConditionStatus.NOT_DETECTED
        pb_ema_exp = f"Latest close ({curr_sym}{latest_close:.2f}) is not below EMA({ema_res.window}) of {curr_sym}{latest_ema:.2f}."

    conditions.append(TechnicalConditionItem(
        condition_id="price_below_ema",
        category=ConditionCategory.MOVING_AVERAGE,
        name="Price Below EMA",
        status=pb_ema_status,
        is_detected=(pb_ema_status == ConditionStatus.DETECTED),
        observed_value=latest_close if latest_close is not None else None,
        reference_threshold=f"EMA({ema_res.window}) = {curr_sym}{latest_ema:.2f}" if latest_ema is not None else None,
        observation_date=end_date,
        explanation=pb_ema_exp,
    ))

    # SMA vs EMA Crossover evaluation
    n_sma = len(sma_res.series)
    n_ema = len(ema_res.series)
    common_n = min(n_sma, n_ema)
    valid_ma_indices = [
        i for i in range(common_n)
        if sma_res.series[i].sma is not None and ema_res.series[i].ema is not None
    ]

    sma_bullish = False
    sma_bearish = False
    ma_crossover_status = ConditionStatus.NOT_DETECTED
    ma_obs_value = None
    crossover_date = end_date

    if len(valid_ma_indices) < 2:
        ma_crossover_status = ConditionStatus.INSUFFICIENT_DATA
        sma_cross_exp = "Insufficient concurrent SMA and EMA observations to evaluate crossover."
    else:
        t1 = valid_ma_indices[-1]
        t0 = valid_ma_indices[-2]
        if t1 != t0 + 1:
            ma_crossover_status = ConditionStatus.INSUFFICIENT_DATA
            sma_cross_exp = "SMA/EMA crossover cannot be evaluated across non-consecutive or missing observations."
        else:
            prev_sma = sma_res.series[t0].sma
            prev_ema = ema_res.series[t0].ema
            curr_sma = sma_res.series[t1].sma
            curr_ema = ema_res.series[t1].ema
            crossover_date = sma_res.series[t1].date
            ma_obs_value = f"Curr: SMA {curr_sma:.2f} vs EMA {curr_ema:.2f} (Prev: SMA {prev_sma:.2f} vs EMA {prev_ema:.2f})"

            if prev_sma <= prev_ema and curr_sma > curr_ema:
                sma_bullish = True
            if prev_sma >= prev_ema and curr_sma < curr_ema:
                sma_bearish = True

    # 9. SMA Bullish Crossover
    if ma_crossover_status == ConditionStatus.INSUFFICIENT_DATA:
        s_bull_status = ConditionStatus.INSUFFICIENT_DATA
        s_bull_exp = sma_cross_exp
    elif sma_bullish:
        s_bull_status = ConditionStatus.DETECTED
        s_bull_exp = f"SMA({sma_res.window}) crossed above EMA({ema_res.window}) between consecutive sessions."
    else:
        s_bull_status = ConditionStatus.NOT_DETECTED
        s_bull_exp = f"No bullish SMA({sma_res.window}) crossover above EMA({ema_res.window}) detected on consecutive sessions."

    conditions.append(TechnicalConditionItem(
        condition_id="sma_bullish_crossover",
        category=ConditionCategory.MOVING_AVERAGE,
        name="SMA Bullish Crossover",
        status=s_bull_status,
        is_detected=(s_bull_status == ConditionStatus.DETECTED),
        observed_value=ma_obs_value,
        reference_threshold=f"SMA({sma_res.window}) > EMA({ema_res.window}) crossing from SMA <= EMA",
        observation_date=crossover_date,
        explanation=s_bull_exp,
    ))

    # 10. SMA Bearish Crossover
    if ma_crossover_status == ConditionStatus.INSUFFICIENT_DATA:
        s_bear_status = ConditionStatus.INSUFFICIENT_DATA
        s_bear_exp = sma_cross_exp
    elif sma_bearish:
        s_bear_status = ConditionStatus.DETECTED
        s_bear_exp = f"SMA({sma_res.window}) crossed below EMA({ema_res.window}) between consecutive sessions."
    else:
        s_bear_status = ConditionStatus.NOT_DETECTED
        s_bear_exp = f"No bearish SMA({sma_res.window}) crossover below EMA({ema_res.window}) detected on consecutive sessions."

    conditions.append(TechnicalConditionItem(
        condition_id="sma_bearish_crossover",
        category=ConditionCategory.MOVING_AVERAGE,
        name="SMA Bearish Crossover",
        status=s_bear_status,
        is_detected=(s_bear_status == ConditionStatus.DETECTED),
        observed_value=ma_obs_value,
        reference_threshold=f"SMA({sma_res.window}) < EMA({ema_res.window}) crossing from SMA >= EMA",
        observation_date=crossover_date,
        explanation=s_bear_exp,
    ))

    # ─────────────────────────────────────────────────────────────────────────
    # C. RSI Conditions (4)
    # ─────────────────────────────────────────────────────────────────────────
    latest_rsi = rsi_res.latest_rsi
    rsi_sufficient = rsi_res.is_sufficient_data and (latest_rsi is not None)

    # 11. RSI Overbought
    if not rsi_sufficient:
        r_ob_status = ConditionStatus.INSUFFICIENT_DATA
        r_ob_exp = f"RSI({rsi_res.window}) is unavailable due to insufficient data or warm-up."
    elif latest_rsi >= 70.0:
        r_ob_status = ConditionStatus.DETECTED
        r_ob_exp = f"RSI({rsi_res.window}) is in the Overbought region at {latest_rsi:.2f} (>= 70.0)."
    else:
        r_ob_status = ConditionStatus.NOT_DETECTED
        r_ob_exp = f"RSI({rsi_res.window}) at {latest_rsi:.2f} is not overbought (< 70.0)."

    conditions.append(TechnicalConditionItem(
        condition_id="rsi_overbought",
        category=ConditionCategory.RSI,
        name="RSI Overbought",
        status=r_ob_status,
        is_detected=(r_ob_status == ConditionStatus.DETECTED),
        observed_value=latest_rsi if latest_rsi is not None else None,
        reference_threshold=">= 70.0",
        observation_date=end_date,
        explanation=r_ob_exp,
    ))

    # 12. RSI Oversold
    if not rsi_sufficient:
        r_os_status = ConditionStatus.INSUFFICIENT_DATA
        r_os_exp = f"RSI({rsi_res.window}) is unavailable due to insufficient data or warm-up."
    elif latest_rsi <= 30.0:
        r_os_status = ConditionStatus.DETECTED
        r_os_exp = f"RSI({rsi_res.window}) is in the Oversold region at {latest_rsi:.2f} (<= 30.0)."
    else:
        r_os_status = ConditionStatus.NOT_DETECTED
        r_os_exp = f"RSI({rsi_res.window}) at {latest_rsi:.2f} is not oversold (> 30.0)."

    conditions.append(TechnicalConditionItem(
        condition_id="rsi_oversold",
        category=ConditionCategory.RSI,
        name="RSI Oversold",
        status=r_os_status,
        is_detected=(r_os_status == ConditionStatus.DETECTED),
        observed_value=latest_rsi if latest_rsi is not None else None,
        reference_threshold="<= 30.0",
        observation_date=end_date,
        explanation=r_os_exp,
    ))

    # 13. RSI Neutral
    if not rsi_sufficient:
        r_neut_status = ConditionStatus.INSUFFICIENT_DATA
        r_neut_exp = f"RSI({rsi_res.window}) is unavailable due to insufficient data or warm-up."
    elif 30.0 < latest_rsi < 70.0:
        r_neut_status = ConditionStatus.DETECTED
        r_neut_exp = f"RSI({rsi_res.window}) is in the Neutral momentum zone at {latest_rsi:.2f} (30.0 to 70.0)."
    else:
        r_neut_status = ConditionStatus.NOT_DETECTED
        r_neut_exp = f"RSI({rsi_res.window}) at {latest_rsi:.2f} is outside the neutral band (30.0 to 70.0)."

    conditions.append(TechnicalConditionItem(
        condition_id="rsi_neutral",
        category=ConditionCategory.RSI,
        name="RSI Neutral",
        status=r_neut_status,
        is_detected=(r_neut_status == ConditionStatus.DETECTED),
        observed_value=latest_rsi if latest_rsi is not None else None,
        reference_threshold="30.0 < RSI < 70.0",
        observation_date=end_date,
        explanation=r_neut_exp,
    ))

    # 14. RSI Insufficient Data
    if not rsi_sufficient:
        r_insuf_status = ConditionStatus.DETECTED
        r_insuf_exp = f"RSI({rsi_res.window}) could not be calculated; observations ({rsi_res.observations_count}) < {rsi_res.window + 1}."
    else:
        r_insuf_status = ConditionStatus.NOT_DETECTED
        r_insuf_exp = f"Valid RSI({rsi_res.window}) calculation exists ({rsi_res.valid_rsi_count} sessions)."

    conditions.append(TechnicalConditionItem(
        condition_id="rsi_insufficient_data",
        category=ConditionCategory.RSI,
        name="RSI Insufficient Data",
        status=r_insuf_status,
        is_detected=(r_insuf_status == ConditionStatus.DETECTED),
        observed_value=latest_rsi if latest_rsi is not None else "None",
        reference_threshold=f"Minimum {rsi_res.window + 1} observations required",
        observation_date=end_date,
        explanation=r_insuf_exp,
    ))

    # ─────────────────────────────────────────────────────────────────────────
    # D. MACD Conditions (6)
    # ─────────────────────────────────────────────────────────────────────────
    latest_hist = macd_res.latest_histogram
    macd_series = macd_res.series
    n_macd = len(macd_series)

    valid_macd_indices = [
        i for i in range(n_macd)
        if macd_series[i].macd is not None and macd_series[i].signal is not None
    ]

    macd_bullish = False
    macd_bearish = False
    macd_cross_status = ConditionStatus.NOT_DETECTED
    macd_cross_val = None
    macd_cross_date = end_date

    if len(valid_macd_indices) < 2:
        macd_cross_status = ConditionStatus.INSUFFICIENT_DATA
        macd_cross_exp = "Insufficient valid MACD and Signal observations to evaluate crossover."
    else:
        t1 = valid_macd_indices[-1]
        t0 = valid_macd_indices[-2]
        if t1 != t0 + 1:
            macd_cross_status = ConditionStatus.INSUFFICIENT_DATA
            macd_cross_exp = "MACD crossover cannot be evaluated across non-consecutive or missing observations."
        else:
            prev_m = macd_series[t0].macd
            prev_s = macd_series[t0].signal
            curr_m = macd_series[t1].macd
            curr_s = macd_series[t1].signal
            macd_cross_date = macd_series[t1].date
            macd_cross_val = f"Curr: MACD {curr_m:+.2f} vs Signal {curr_s:+.2f} (Prev: MACD {prev_m:+.2f} vs Signal {prev_s:+.2f})"

            if prev_m <= prev_s and curr_m > curr_s:
                macd_bullish = True
            if prev_m >= prev_s and curr_m < curr_s:
                macd_bearish = True

    # 15. Bullish MACD Crossover
    if macd_cross_status == ConditionStatus.INSUFFICIENT_DATA:
        m_bull_status = ConditionStatus.INSUFFICIENT_DATA
        m_bull_exp = macd_cross_exp
    elif macd_bullish:
        m_bull_status = ConditionStatus.DETECTED
        m_bull_exp = "MACD Line crossed above the Signal Line between consecutive sessions."
    else:
        m_bull_status = ConditionStatus.NOT_DETECTED
        m_bull_exp = "No bullish MACD Line crossover above the Signal Line detected on consecutive sessions."

    conditions.append(TechnicalConditionItem(
        condition_id="macd_bullish_crossover",
        category=ConditionCategory.MACD,
        name="Bullish MACD Crossover",
        status=m_bull_status,
        is_detected=(m_bull_status == ConditionStatus.DETECTED),
        observed_value=macd_cross_val,
        reference_threshold="MACD Line crosses above Signal Line",
        observation_date=macd_cross_date,
        explanation=m_bull_exp,
    ))

    # 16. Bearish MACD Crossover
    if macd_cross_status == ConditionStatus.INSUFFICIENT_DATA:
        m_bear_status = ConditionStatus.INSUFFICIENT_DATA
        m_bear_exp = macd_cross_exp
    elif macd_bearish:
        m_bear_status = ConditionStatus.DETECTED
        m_bear_exp = "MACD Line crossed below the Signal Line between consecutive sessions."
    else:
        m_bear_status = ConditionStatus.NOT_DETECTED
        m_bear_exp = "No bearish MACD Line crossover below the Signal Line detected on consecutive sessions."

    conditions.append(TechnicalConditionItem(
        condition_id="macd_bearish_crossover",
        category=ConditionCategory.MACD,
        name="Bearish MACD Crossover",
        status=m_bear_status,
        is_detected=(m_bear_status == ConditionStatus.DETECTED),
        observed_value=macd_cross_val,
        reference_threshold="MACD Line crosses below Signal Line",
        observation_date=macd_cross_date,
        explanation=m_bear_exp,
    ))

    # 17. Positive MACD Histogram
    if latest_hist is None or not macd_res.is_sufficient_data:
        m_pos_status = ConditionStatus.INSUFFICIENT_DATA
        m_pos_exp = "MACD Histogram is unavailable due to warm-up or insufficient data."
    elif latest_hist > 0.0:
        m_pos_status = ConditionStatus.DETECTED
        m_pos_exp = f"MACD Histogram is positive (+{latest_hist:.2f} > 0.0), indicating upward momentum divergence."
    else:
        m_pos_status = ConditionStatus.NOT_DETECTED
        m_pos_exp = f"MACD Histogram ({latest_hist:+.2f}) is not positive."

    conditions.append(TechnicalConditionItem(
        condition_id="macd_positive_histogram",
        category=ConditionCategory.MACD,
        name="Positive MACD Histogram",
        status=m_pos_status,
        is_detected=(m_pos_status == ConditionStatus.DETECTED),
        observed_value=latest_hist if latest_hist is not None else None,
        reference_threshold="> 0.0",
        observation_date=end_date,
        explanation=m_pos_exp,
    ))

    # 18. Negative MACD Histogram
    if latest_hist is None or not macd_res.is_sufficient_data:
        m_neg_status = ConditionStatus.INSUFFICIENT_DATA
        m_neg_exp = "MACD Histogram is unavailable due to warm-up or insufficient data."
    elif latest_hist < 0.0:
        m_neg_status = ConditionStatus.DETECTED
        m_neg_exp = f"MACD Histogram is negative ({latest_hist:.2f} < 0.0), indicating downward momentum divergence."
    else:
        m_neg_status = ConditionStatus.NOT_DETECTED
        m_neg_exp = f"MACD Histogram ({latest_hist:+.2f}) is not negative."

    conditions.append(TechnicalConditionItem(
        condition_id="macd_negative_histogram",
        category=ConditionCategory.MACD,
        name="Negative MACD Histogram",
        status=m_neg_status,
        is_detected=(m_neg_status == ConditionStatus.DETECTED),
        observed_value=latest_hist if latest_hist is not None else None,
        reference_threshold="< 0.0",
        observation_date=end_date,
        explanation=m_neg_exp,
    ))

    # 19. MACD Neutral Histogram
    if latest_hist is None or not macd_res.is_sufficient_data:
        m_zero_status = ConditionStatus.INSUFFICIENT_DATA
        m_zero_exp = "MACD Histogram is unavailable due to warm-up or insufficient data."
    elif latest_hist == 0.0:
        m_zero_status = ConditionStatus.DETECTED
        m_zero_exp = "MACD Histogram is exactly at parity (0.00), indicating convergence."
    else:
        m_zero_status = ConditionStatus.NOT_DETECTED
        m_zero_exp = f"MACD Histogram ({latest_hist:+.2f}) is not at zero baseline."

    conditions.append(TechnicalConditionItem(
        condition_id="macd_neutral_histogram",
        category=ConditionCategory.MACD,
        name="MACD Neutral Histogram",
        status=m_zero_status,
        is_detected=(m_zero_status == ConditionStatus.DETECTED),
        observed_value=latest_hist if latest_hist is not None else None,
        reference_threshold="== 0.0",
        observation_date=end_date,
        explanation=m_zero_exp,
    ))

    # 20. MACD Insufficient Data
    if not macd_res.is_sufficient_data or latest_hist is None:
        m_insuf_status = ConditionStatus.DETECTED
        m_insuf_exp = f"MACD observations ({macd_res.observations_count}) are below minimum required sessions ({macd_res.slow_window + macd_res.signal_window - 1})."
    else:
        m_insuf_status = ConditionStatus.NOT_DETECTED
        m_insuf_exp = f"Sufficient valid MACD values are available ({macd_res.valid_histogram_count} histogram values)."

    conditions.append(TechnicalConditionItem(
        condition_id="macd_insufficient_data",
        category=ConditionCategory.MACD,
        name="MACD Insufficient Data",
        status=m_insuf_status,
        is_detected=(m_insuf_status == ConditionStatus.DETECTED),
        observed_value=f"{macd_res.valid_histogram_count} values",
        reference_threshold=f"Minimum {macd_res.slow_window + macd_res.signal_window - 1} observations required",
        observation_date=end_date,
        explanation=m_insuf_exp,
    ))

    # ─────────────────────────────────────────────────────────────────────────
    # E. Historical Volatility Conditions (5)
    # ─────────────────────────────────────────────────────────────────────────
    latest_vol = volatility_res.latest_rolling_volatility
    vol_sufficient = volatility_res.is_sufficient_data and (latest_vol is not None)

    # 21. Low Volatility (< 15%)
    if not vol_sufficient:
        v_low_status = ConditionStatus.INSUFFICIENT_DATA
        v_low_exp = "Rolling volatility is unavailable due to warm-up or broken return continuity."
    elif latest_vol < 15.0:
        v_low_status = ConditionStatus.DETECTED
        v_low_exp = f"Latest {volatility_res.rolling_window}-day rolling volatility is low at {latest_vol:.2f}% (< 15.0%)."
    else:
        v_low_status = ConditionStatus.NOT_DETECTED
        v_low_exp = f"Rolling volatility ({latest_vol:.2f}%) is not in the low tier (< 15.0%)."

    conditions.append(TechnicalConditionItem(
        condition_id="volatility_low",
        category=ConditionCategory.VOLATILITY,
        name="Low Volatility",
        status=v_low_status,
        is_detected=(v_low_status == ConditionStatus.DETECTED),
        observed_value=f"{latest_vol:.2f}%" if latest_vol is not None else None,
        reference_threshold="< 15.0%",
        observation_date=end_date,
        explanation=v_low_exp,
    ))

    # 22. Moderate Volatility (15% to < 30%)
    if not vol_sufficient:
        v_mod_status = ConditionStatus.INSUFFICIENT_DATA
        v_mod_exp = "Rolling volatility is unavailable due to warm-up or broken return continuity."
    elif 15.0 <= latest_vol < 30.0:
        v_mod_status = ConditionStatus.DETECTED
        v_mod_exp = f"Latest {volatility_res.rolling_window}-day rolling volatility is moderate at {latest_vol:.2f}% (15.0% to < 30.0%)."
    else:
        v_mod_status = ConditionStatus.NOT_DETECTED
        v_mod_exp = f"Rolling volatility ({latest_vol:.2f}%) is not in the moderate tier (15.0% to < 30.0%)."

    conditions.append(TechnicalConditionItem(
        condition_id="volatility_moderate",
        category=ConditionCategory.VOLATILITY,
        name="Moderate Volatility",
        status=v_mod_status,
        is_detected=(v_mod_status == ConditionStatus.DETECTED),
        observed_value=f"{latest_vol:.2f}%" if latest_vol is not None else None,
        reference_threshold="15.0% to < 30.0%",
        observation_date=end_date,
        explanation=v_mod_exp,
    ))

    # 23. High Volatility (30% to 50%)
    if not vol_sufficient:
        v_high_status = ConditionStatus.INSUFFICIENT_DATA
        v_high_exp = "Rolling volatility is unavailable due to warm-up or broken return continuity."
    elif 30.0 <= latest_vol <= 50.0:
        v_high_status = ConditionStatus.DETECTED
        v_high_exp = f"Latest {volatility_res.rolling_window}-day rolling volatility is high at {latest_vol:.2f}% (30.0% to 50.0%)."
    else:
        v_high_status = ConditionStatus.NOT_DETECTED
        v_high_exp = f"Rolling volatility ({latest_vol:.2f}%) is not in the high tier (30.0% to 50.0%)."

    conditions.append(TechnicalConditionItem(
        condition_id="volatility_high",
        category=ConditionCategory.VOLATILITY,
        name="High Volatility",
        status=v_high_status,
        is_detected=(v_high_status == ConditionStatus.DETECTED),
        observed_value=f"{latest_vol:.2f}%" if latest_vol is not None else None,
        reference_threshold="30.0% to 50.0%",
        observation_date=end_date,
        explanation=v_high_exp,
    ))

    # 24. Extreme Volatility (> 50%)
    if not vol_sufficient:
        v_ext_status = ConditionStatus.INSUFFICIENT_DATA
        v_ext_exp = "Rolling volatility is unavailable due to warm-up or broken return continuity."
    elif latest_vol > 50.0:
        v_ext_status = ConditionStatus.DETECTED
        v_ext_exp = f"Latest {volatility_res.rolling_window}-day rolling volatility is extreme at {latest_vol:.2f}% (> 50.0%)."
    else:
        v_ext_status = ConditionStatus.NOT_DETECTED
        v_ext_exp = f"Rolling volatility ({latest_vol:.2f}%) is not in the extreme tier (> 50.0%)."

    conditions.append(TechnicalConditionItem(
        condition_id="volatility_extreme",
        category=ConditionCategory.VOLATILITY,
        name="Extreme Volatility",
        status=v_ext_status,
        is_detected=(v_ext_status == ConditionStatus.DETECTED),
        observed_value=f"{latest_vol:.2f}%" if latest_vol is not None else None,
        reference_threshold="> 50.0%",
        observation_date=end_date,
        explanation=v_ext_exp,
    ))

    # 25. Volatility Insufficient Data
    if not vol_sufficient:
        v_insuf_status = ConditionStatus.DETECTED
        v_insuf_exp = f"Rolling volatility could not be calculated; fewer than {volatility_res.rolling_window} consecutive valid daily returns exist."
    else:
        v_insuf_status = ConditionStatus.NOT_DETECTED
        v_insuf_exp = f"Valid rolling volatility series exists (latest: {latest_vol:.2f}%)."

    conditions.append(TechnicalConditionItem(
        condition_id="volatility_insufficient_data",
        category=ConditionCategory.VOLATILITY,
        name="Volatility Insufficient Data",
        status=v_insuf_status,
        is_detected=(v_insuf_status == ConditionStatus.DETECTED),
        observed_value=f"{latest_vol:.2f}%" if latest_vol is not None else "None",
        reference_threshold=f"Minimum {volatility_res.rolling_window} consecutive daily returns required",
        observation_date=end_date,
        explanation=v_insuf_exp,
    ))

    detected_count = sum(1 for c in conditions if c.status == ConditionStatus.DETECTED)
    not_detected_count = sum(1 for c in conditions if c.status == ConditionStatus.NOT_DETECTED)
    insufficient_data_count = sum(1 for c in conditions if c.status == ConditionStatus.INSUFFICIENT_DATA)
    total_conditions = len(conditions)

    # Synthesis summary
    summary_explanation = (
        f"Evaluated {total_conditions} predefined technical conditions for {ticker.strip().upper()} ({period}): "
        f"{detected_count} detected, {not_detected_count} not detected, and {insufficient_data_count} with insufficient data. "
        f"Observed trend is '{trend_class}', latest close is {curr_sym}{latest_close:.2f} if available, and rolling volatility is {latest_vol:.2f}% if available."
        if (latest_close is not None and latest_vol is not None) else
        f"Evaluated {total_conditions} predefined technical conditions for {ticker.strip().upper()} ({period}): "
        f"{detected_count} detected, {not_detected_count} not detected, and {insufficient_data_count} with insufficient data."
    )

    analyzed_at = datetime.now(timezone.utc).isoformat()

    return TechnicalConditionsResponse(
        ticker=ticker.strip().upper(),
        period=period,
        analyzed_at=analyzed_at,
        observations_count=trend_res.observations_count,
        detected_count=detected_count,
        not_detected_count=not_detected_count,
        insufficient_data_count=insufficient_data_count,
        total_conditions=total_conditions,
        conditions=conditions,
        summary_explanation=summary_explanation,
    )
