import logging
from typing import Set
from fastapi import APIRouter, Depends, Query, HTTPException, status

from app.core.dependencies import get_current_user
from app.models.user import User
from app.shared.services.validation_service import validate_ticker_symbol
from app.agents.technical_analysis.schemas import (
    TrendAnalysisResponse,
    SMAResponse,
    EMAResponse,
    RSIResponse,
    MACDResponse,
    HistoricalVolatilityResponse,
    TechnicalConditionsResponse,
    MLTaskResponse,
    MLConditionsResponse,
    MLSummaryResponse,
)
from app.agents.technical_analysis.agent import (
    TechnicalAnalysisAgent,
    DEFAULT_SMA_WINDOW,
    DEFAULT_EMA_WINDOW,
    DEFAULT_RSI_WINDOW,
    DEFAULT_MACD_FAST_WINDOW,
    DEFAULT_MACD_SLOW_WINDOW,
    DEFAULT_MACD_SIGNAL_WINDOW,
    DEFAULT_VOLATILITY_WINDOW,
)

logger = logging.getLogger("uvicorn.error")

VALID_PERIODS: Set[str] = {"1mo", "3mo", "6mo", "1y", "2y", "5y", "max"}

router = APIRouter(
    prefix="/technical-analysis",
    tags=["Module 4 - Technical Analysis Agent"],
    dependencies=[Depends(get_current_user)],
)

technical_agent = TechnicalAnalysisAgent()


@router.get(
    "/{ticker}/trend",
    response_model=TrendAnalysisResponse,
    summary="Analyze historical price trend",
    description=(
        "Module 4 Task 1: Historical price trend analysis. "
        "Calculates ordinary least squares (OLS) regression slope, R² goodness of fit, "
        "and net price change to classify the trend as Upward, Downward, Sideways, or Insufficient Data."
    ),
)
def get_historical_price_trend(
    ticker: str,
    period: str = Query("6mo", description="Historical period: 1mo, 3mo, 6mo, 1y, 2y, 5y, max"),
    current_user: User = Depends(get_current_user),
) -> TrendAnalysisResponse:
    """
    Executes historical price trend analysis for the provided ticker and period.
    """
    clean_ticker = validate_ticker_symbol(ticker)
    clean_period = period.strip().lower()

    if clean_period not in VALID_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid historical period '{period}'. "
                f"Supported periods are: {', '.join(sorted(VALID_PERIODS))}."
            ),
        )

    try:
        return technical_agent.analyze_historical_price_trend(
            ticker=clean_ticker,
            period=clean_period,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(
            f"Error executing historical price trend analysis for '{clean_ticker}': {exc}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute historical price trend analysis: {str(exc)}",
        )


@router.get(
    "/{ticker}/sma",
    response_model=SMAResponse,
    summary="Calculate Simple Moving Average (SMA)",
    description=(
        "Module 4 Task 2: Simple Moving Average (SMA). "
        "Calculates the rolling arithmetic mean of historical closing prices over a user-selected window."
    ),
)
def get_simple_moving_average(
    ticker: str,
    period: str = Query("6mo", description="Historical period: 1mo, 3mo, 6mo, 1y, 2y, 5y, max"),
    window: int = Query(20, description="Rolling window size in trading sessions (minimum 2)"),
    current_user: User = Depends(get_current_user),
) -> SMAResponse:
    """
    Executes Simple Moving Average (SMA) calculation for the provided ticker, period, and window.
    """
    clean_ticker = validate_ticker_symbol(ticker)
    clean_period = period.strip().lower()

    if clean_period not in VALID_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid historical period '{period}'. "
                f"Supported periods are: {', '.join(sorted(VALID_PERIODS))}."
            ),
        )

    if window < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Window size must be an integer greater than or equal to 2.",
        )

    try:
        return technical_agent.calculate_sma(
            ticker=clean_ticker,
            period=clean_period,
            window=window,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(
            f"Error calculating SMA for '{clean_ticker}': {exc}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to calculate Simple Moving Average: {str(exc)}",
        )


@router.get(
    "/{ticker}/ema",
    response_model=EMAResponse,
    summary="Calculate Exponential Moving Average (EMA)",
    description=(
        "Module 4 Task 3: Exponential Moving Average (EMA). "
        "Calculates the exponential moving average of historical closing prices with multiplier alpha = 2 / (window + 1)."
    ),
)
def get_exponential_moving_average(
    ticker: str,
    period: str = Query("6mo", description="Historical period: 1mo, 3mo, 6mo, 1y, 2y, 5y, max"),
    window: int = Query(20, description="EMA window size in trading sessions (minimum 2)"),
    current_user: User = Depends(get_current_user),
) -> EMAResponse:
    """
    Executes Exponential Moving Average (EMA) calculation for the provided ticker, period, and window.
    """
    clean_ticker = validate_ticker_symbol(ticker)
    clean_period = period.strip().lower()

    if clean_period not in VALID_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid historical period '{period}'. "
                f"Supported periods are: {', '.join(sorted(VALID_PERIODS))}."
            ),
        )

    if window < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Window size must be an integer greater than or equal to 2.",
        )

    try:
        return technical_agent.calculate_ema(
            ticker=clean_ticker,
            period=clean_period,
            window=window,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(
            f"Error calculating EMA for '{clean_ticker}': {exc}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to calculate Exponential Moving Average: {str(exc)}",
        )


@router.get(
    "/{ticker}/rsi",
    response_model=RSIResponse,
    summary="Calculate Relative Strength Index (RSI)",
    description=(
        "Module 4 Task 4: Relative Strength Index (RSI). "
        "Calculates Wilder's Relative Strength Index using historical closing prices."
    ),
)
def get_relative_strength_index(
    ticker: str,
    period: str = Query("6mo", description="Historical period: 1mo, 3mo, 6mo, 1y, 2y, 5y, max"),
    window: int = Query(14, description="RSI window size in trading sessions (minimum 2)"),
    current_user: User = Depends(get_current_user),
) -> RSIResponse:
    """
    Executes Relative Strength Index (RSI) calculation for the provided ticker, period, and window.
    """
    clean_ticker = validate_ticker_symbol(ticker)
    clean_period = period.strip().lower()

    if clean_period not in VALID_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid historical period '{period}'. "
                f"Supported periods are: {', '.join(sorted(VALID_PERIODS))}."
            ),
        )

    if window < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Window size must be an integer greater than or equal to 2.",
        )

    try:
        return technical_agent.calculate_rsi(
            ticker=clean_ticker,
            period=clean_period,
            window=window,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(
            f"Error calculating RSI for '{clean_ticker}': {exc}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to calculate Relative Strength Index: {str(exc)}",
        )


@router.get(
    "/{ticker}/macd",
    response_model=MACDResponse,
    summary="Calculate Moving Average Convergence Divergence (MACD)",
    description=(
        "Module 4 Task 5: Moving Average Convergence Divergence (MACD). "
        "Calculates MACD Line, Signal Line, and MACD Histogram using configurable EMA periods."
    ),
)
def get_moving_average_convergence_divergence(
    ticker: str,
    period: str = Query("6mo", description="Historical period: 1mo, 3mo, 6mo, 1y, 2y, 5y, max"),
    fast_window: int = Query(12, description="Fast EMA window size in trading sessions (minimum 2)"),
    slow_window: int = Query(26, description="Slow EMA window size in trading sessions (minimum 3)"),
    signal_window: int = Query(9, description="Signal line EMA window size in trading sessions (minimum 2)"),
    current_user: User = Depends(get_current_user),
) -> MACDResponse:
    """
    Executes Moving Average Convergence Divergence (MACD) calculation for the provided ticker, period, and window parameters.
    """
    clean_ticker = validate_ticker_symbol(ticker)
    clean_period = period.strip().lower()

    if clean_period not in VALID_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid historical period '{period}'. "
                f"Supported periods are: {', '.join(sorted(VALID_PERIODS))}."
            ),
        )

    if fast_window < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Fast window size must be an integer greater than or equal to 2.",
        )

    if slow_window < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Slow window size must be an integer greater than or equal to 3.",
        )

    if signal_window < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Signal window size must be an integer greater than or equal to 2.",
        )

    if fast_window >= slow_window:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Fast window ({fast_window}) must be strictly less than slow window ({slow_window}).",
        )

    try:
        return technical_agent.calculate_macd(
            ticker=clean_ticker,
            period=clean_period,
            fast_window=fast_window,
            slow_window=slow_window,
            signal_window=signal_window,
        )
    except HTTPException:
        raise
    except ValueError as val_err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(val_err),
        )
    except Exception as exc:
        logger.error(
            f"Error calculating MACD for '{clean_ticker}': {exc}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to calculate Moving Average Convergence Divergence: {str(exc)}",
        )


@router.get(
    "/{ticker}/volatility",
    response_model=HistoricalVolatilityResponse,
    summary="Calculate Historical Volatility",
    description=(
        "Module 4 Task 6: Historical volatility calculation. "
        "Calculates daily logarithmic returns, sample standard deviation (ddof=1), "
        "annualized historical volatility (scaled by sqrt(252)), and rolling annualized volatility series."
    ),
)
def get_historical_volatility(
    ticker: str,
    period: str = Query("6mo", description="Historical period: 1mo, 3mo, 6mo, 1y, 2y, 5y, max"),
    window: int = Query(20, description="Rolling volatility window in trading sessions (minimum 2)"),
    current_user: User = Depends(get_current_user),
) -> HistoricalVolatilityResponse:
    """
    Executes Historical Volatility calculation for the provided ticker, period, and rolling window.
    """
    clean_ticker = validate_ticker_symbol(ticker)
    clean_period = period.strip().lower()

    if clean_period not in VALID_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid historical period '{period}'. "
                f"Supported periods are: {', '.join(sorted(VALID_PERIODS))}."
            ),
        )

    if window < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Window size must be an integer greater than or equal to 2.",
        )

    try:
        return technical_agent.calculate_historical_volatility(
            ticker=clean_ticker,
            period=clean_period,
            window=window,
        )
    except HTTPException:
        raise
    except ValueError as val_err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(val_err),
        )
    except Exception as exc:
        logger.error(
            f"Error calculating historical volatility for '{clean_ticker}': {exc}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to calculate Historical Volatility: {str(exc)}",
        )


@router.get(
    "/{ticker}/conditions",
    response_model=TechnicalConditionsResponse,
    summary="Identify Predefined Technical Conditions",
    description=(
        "Module 4 Task 8: Identification of predefined technical conditions. "
        "Evaluates 25 deterministic, rule-based technical conditions across historical price trend, "
        "moving averages (SMA/EMA), RSI, MACD, and historical volatility using verified indicator data."
    ),
)
def get_technical_conditions(
    ticker: str,
    period: str = Query("6mo", description="Historical period: 1mo, 3mo, 6mo, 1y, 2y, 5y, max"),
    sma_window: int = Query(DEFAULT_SMA_WINDOW, ge=2, description="SMA window size in trading sessions (minimum 2)"),
    ema_window: int = Query(DEFAULT_EMA_WINDOW, ge=2, description="EMA window size in trading sessions (minimum 2)"),
    rsi_window: int = Query(DEFAULT_RSI_WINDOW, ge=2, description="RSI window size in trading sessions (minimum 2)"),
    fast_window: int = Query(DEFAULT_MACD_FAST_WINDOW, ge=2, description="MACD fast EMA window (minimum 2)"),
    slow_window: int = Query(DEFAULT_MACD_SLOW_WINDOW, ge=3, description="MACD slow EMA window (minimum 3)"),
    signal_window: int = Query(DEFAULT_MACD_SIGNAL_WINDOW, ge=2, description="MACD signal line EMA window (minimum 2)"),
    volatility_window: int = Query(DEFAULT_VOLATILITY_WINDOW, ge=2, description="Rolling volatility window (minimum 2)"),
    current_user: User = Depends(get_current_user),
) -> TechnicalConditionsResponse:
    """
    Executes predefined technical condition evaluations for the provided ticker and configuration parameters.
    """
    clean_ticker = validate_ticker_symbol(ticker)
    clean_period = period.strip().lower()

    if clean_period not in VALID_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid historical period '{period}'. "
                f"Supported periods are: {', '.join(sorted(VALID_PERIODS))}."
            ),
        )

    if fast_window >= slow_window:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Fast EMA window ({fast_window}) must be strictly less than slow EMA window ({slow_window}).",
        )

    try:
        return technical_agent.identify_technical_conditions(
            ticker=clean_ticker,
            period=clean_period,
            sma_window=sma_window,
            ema_window=ema_window,
            rsi_window=rsi_window,
            fast_window=fast_window,
            slow_window=slow_window,
            signal_window=signal_window,
            volatility_window=volatility_window,
        )
    except HTTPException:
        raise
    except ValueError as val_err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(val_err),
        )
    except Exception as exc:
        logger.error(
            f"Error identifying technical conditions for '{clean_ticker}': {exc}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to identify technical conditions: {str(exc)}",
        )


# ── Module 4 Machine Learning Endpoints ──────────────────────────────────────

def _execute_ml_route(ticker: str, period: str, task_key: str) -> MLTaskResponse:
    clean_ticker = validate_ticker_symbol(ticker)
    clean_period = period.strip().lower()
    if clean_period not in VALID_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid historical period '{period}'. Supported periods are: {', '.join(sorted(VALID_PERIODS))}.",
        )
    try:
        raw = technical_agent.predict_ml_task(task_key=task_key, ticker=clean_ticker, period=clean_period)
        return MLTaskResponse(**raw)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Error running ML task '{task_key}' for '{clean_ticker}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to run ML task '{task_key}': {str(exc)}",
        )


@router.get("/{ticker}/ml/trend", response_model=MLTaskResponse, summary="ML Trend Classification (Task 1)")
def get_ml_trend(
    ticker: str,
    period: str = Query("2y", description="Historical period (2y or 5y recommended for ML)"),
    current_user: User = Depends(get_current_user),
) -> MLTaskResponse:
    return _execute_ml_route(ticker, period, "task1_trend")


@router.get("/{ticker}/ml/sma", response_model=MLTaskResponse, summary="ML SMA Position Prediction (Task 2)")
def get_ml_sma(
    ticker: str,
    period: str = Query("2y", description="Historical period (2y or 5y recommended for ML)"),
    current_user: User = Depends(get_current_user),
) -> MLTaskResponse:
    return _execute_ml_route(ticker, period, "task2_sma")


@router.get("/{ticker}/ml/ema", response_model=MLTaskResponse, summary="ML EMA Momentum Prediction (Task 3)")
def get_ml_ema(
    ticker: str,
    period: str = Query("2y", description="Historical period (2y or 5y recommended for ML)"),
    current_user: User = Depends(get_current_user),
) -> MLTaskResponse:
    return _execute_ml_route(ticker, period, "task3_ema")


@router.get("/{ticker}/ml/rsi", response_model=MLTaskResponse, summary="ML RSI Regime Prediction (Task 4)")
def get_ml_rsi(
    ticker: str,
    period: str = Query("2y", description="Historical period (2y or 5y recommended for ML)"),
    current_user: User = Depends(get_current_user),
) -> MLTaskResponse:
    return _execute_ml_route(ticker, period, "task4_rsi")


@router.get("/{ticker}/ml/macd", response_model=MLTaskResponse, summary="ML MACD Momentum Prediction (Task 5)")
def get_ml_macd(
    ticker: str,
    period: str = Query("2y", description="Historical period (2y or 5y recommended for ML)"),
    current_user: User = Depends(get_current_user),
) -> MLTaskResponse:
    return _execute_ml_route(ticker, period, "task5_macd")


@router.get("/{ticker}/ml/volatility", response_model=MLTaskResponse, summary="ML Volatility Forecast (Task 6)")
def get_ml_volatility(
    ticker: str,
    period: str = Query("2y", description="Historical period (2y or 5y recommended for ML)"),
    current_user: User = Depends(get_current_user),
) -> MLTaskResponse:
    return _execute_ml_route(ticker, period, "task6_volatility")


@router.get("/{ticker}/ml/conditions", response_model=MLConditionsResponse, summary="ML Future Conditions Outlook (Task 8)")
def get_ml_conditions(
    ticker: str,
    period: str = Query("2y", description="Historical period (2y or 5y recommended for ML)"),
    current_user: User = Depends(get_current_user),
) -> MLConditionsResponse:
    clean_ticker = validate_ticker_symbol(ticker)
    clean_period = period.strip().lower()
    if clean_period not in VALID_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid historical period '{period}'. Supported periods are: {', '.join(sorted(VALID_PERIODS))}.",
        )
    try:
        raw = technical_agent.predict_ml_conditions(ticker=clean_ticker, period=clean_period)
        return MLConditionsResponse(**raw)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Error running ML conditions for '{clean_ticker}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to run ML conditions: {str(exc)}",
        )


@router.get("/{ticker}/ml/summary", response_model=MLSummaryResponse, summary="Unified ML Summary (Tasks 1–6 & 8)")
def get_ml_summary(
    ticker: str,
    period: str = Query("2y", description="Historical period (2y or 5y recommended for ML)"),
    current_user: User = Depends(get_current_user),
) -> MLSummaryResponse:
    clean_ticker = validate_ticker_symbol(ticker)
    clean_period = period.strip().lower()
    if clean_period not in VALID_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid historical period '{period}'. Supported periods are: {', '.join(sorted(VALID_PERIODS))}.",
        )
    try:
        raw = technical_agent.predict_ml_summary(ticker=clean_ticker, period=clean_period)
        return MLSummaryResponse(**raw)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Error running ML summary for '{clean_ticker}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to run ML summary: {str(exc)}",
        )


@router.get("/{ticker}/ml/price-forecast", summary="ML Actual vs Predicted Stock Price Forecast (+5d / +10d)")
def get_ml_price_forecast(
    ticker: str,
    period: str = Query("2y", description="Historical period (2y or 5y recommended for ML)"),
    current_user: User = Depends(get_current_user),
):
    from app.shared.services.stock_data_service import get_historical_ohlcv
    from app.agents.technical_analysis.ml_pipeline import run_ml_price_forecast

    clean_ticker = validate_ticker_symbol(ticker)
    clean_period = period.strip().lower()
    if clean_period not in VALID_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid historical period '{period}'. Supported periods are: {', '.join(sorted(VALID_PERIODS))}.",
        )
    try:
        hist = get_historical_ohlcv(clean_ticker, period=clean_period)
        return run_ml_price_forecast(ticker=clean_ticker, period=clean_period, historical_data=hist)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Error running ML price forecast for '{clean_ticker}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to run ML price forecast: {str(exc)}",
        )
