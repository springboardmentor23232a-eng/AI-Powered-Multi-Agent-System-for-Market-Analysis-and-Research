from enum import Enum
from typing import Optional, List, Any
from pydantic import BaseModel, Field


class TrendClassification(str, Enum):
    UPWARD = "Upward Trend"
    DOWNWARD = "Downward Trend"
    SIDEWAYS = "Sideways Trend"
    INSUFFICIENT_DATA = "Insufficient Data"


class TrendAnalysisResponse(BaseModel):
    """
    Module 4 - Task 1: Historical price trend analysis response schema.
    Provides deterministic trend classification and linear regression metrics.
    """
    task_name: str = Field(
        default="Historical price trend analysis",
        description="Official Module 4 Task 1 name",
    )
    ticker: str = Field(..., description="Stock ticker symbol (e.g. INFY.NS, AAPL)")
    period: str = Field(..., description="Analyzed historical period (e.g. 1mo, 6mo, 1y)")
    observations_count: int = Field(..., description="Number of historical closing price observations analyzed")
    first_close: Optional[float] = Field(None, description="Starting closing price in the analyzed period")
    latest_close: Optional[float] = Field(None, description="Latest closing price in the analyzed period")
    price_change_pct: Optional[float] = Field(None, description="Percentage change from first to latest close")
    regression_slope: Optional[float] = Field(
        None,
        description="Ordinary least squares linear regression slope (price change per observation/session)",
    )
    r_squared: Optional[float] = Field(
        None,
        description="Coefficient of determination (R²) measuring goodness of fit [0.0 - 1.0]",
    )
    trend_classification: str = Field(
        ...,
        description="Classification: 'Upward Trend', 'Downward Trend', 'Sideways Trend', or 'Insufficient Data'",
    )
    explanation: str = Field(..., description="Human-readable explanation of trend classification")
    is_sufficient_data: bool = Field(..., description="Indicates whether minimum required observations were available")
    start_date: Optional[str] = Field(None, description="Date of first observation (YYYY-MM-DD)")
    end_date: Optional[str] = Field(None, description="Date of latest observation (YYYY-MM-DD)")
    currency: Optional[str] = Field("USD", description="Currency of stock price observations")

    # Additional convenience fields/aliases for robust consumer compatibility
    count: Optional[int] = None
    percentage_price_change: Optional[float] = None
    r2: Optional[float] = None

    def model_post_init(self, __context: Any) -> None:
        if self.count is None:
            self.count = self.observations_count
        if self.percentage_price_change is None:
            self.percentage_price_change = self.price_change_pct
        if self.r2 is None:
            self.r2 = self.r_squared


# ── Module 4 Task 2: Simple Moving Average (SMA) Schemas ─────────────────────

class SMAPoint(BaseModel):
    """
    Individual data point containing the date, actual close, and rolling SMA value.
    """
    date: str = Field(..., description="Trading session date (YYYY-MM-DD)")
    close: float = Field(..., description="Historical closing price")
    sma: Optional[float] = Field(None, description="Rolling Simple Moving Average value (None prior to window completion)")


class SMAResponse(BaseModel):
    """
    Module 4 - Task 2: Simple Moving Average (SMA) response schema.
    Provides rolling arithmetic mean of closing prices across a user-selected window.
    """
    task_name: str = Field(
        default="Simple Moving Average (SMA)",
        description="Official Module 4 Task 2 name",
    )
    ticker: str = Field(..., description="Stock ticker symbol (e.g. INFY.NS, AAPL)")
    period: str = Field(..., description="Analyzed historical period (e.g. 1mo, 6mo, 1y)")
    window: int = Field(..., description="Rolling window size in trading sessions (e.g. 20)")
    observations_count: int = Field(..., description="Total number of cleaned historical observations")
    valid_sma_count: int = Field(..., description="Number of data points where SMA was calculable")
    latest_close: Optional[float] = Field(None, description="Most recent closing price in the series")
    latest_sma: Optional[float] = Field(None, description="Most recent calculated Simple Moving Average value")
    price_to_sma_pct: Optional[float] = Field(
        None,
        description="Percentage difference between latest close and latest SMA: ((latest_close - latest_sma) / latest_sma) * 100",
    )
    is_sufficient_data: bool = Field(..., description="Indicates whether observations_count >= window")
    dates: List[str] = Field(default_factory=list, description="Chronological trading dates")
    sma_values: List[Optional[float]] = Field(
        default_factory=list,
        description="Chronological calculated SMA values (None prior to window completion)",
    )
    series: List[SMAPoint] = Field(
        default_factory=list,
        description="Chronological series with date, close, and calculated rolling SMA",
    )
    explanation: str = Field(..., description="Human-readable explanation of SMA results")
    currency: Optional[str] = Field("USD", description="Currency of stock price observations")

    # Additional convenience fields/aliases
    count: Optional[int] = None

    def model_post_init(self, __context: Any) -> None:
        if self.count is None:
            self.count = self.observations_count


# ── Module 4 Task 3: Exponential Moving Average (EMA) Schemas ────────────────

class EMAPoint(BaseModel):
    """
    Individual data point containing the date, actual close, and rolling EMA value.
    """
    date: str = Field(..., description="Trading session date (YYYY-MM-DD)")
    close: float = Field(..., description="Historical closing price")
    ema: Optional[float] = Field(None, description="Calculated Exponential Moving Average value (None prior to window completion)")


class EMAResponse(BaseModel):
    """
    Module 4 - Task 3: Exponential Moving Average (EMA) response schema.
    Provides exponential weighting of closing prices with smoothing factor alpha = 2 / (window + 1).
    """
    task_name: str = Field(
        default="Exponential Moving Average (EMA)",
        description="Official Module 4 Task 3 name",
    )
    ticker: str = Field(..., description="Stock ticker symbol (e.g. INFY.NS, AAPL)")
    period: str = Field(..., description="Analyzed historical period (e.g. 1mo, 6mo, 1y)")
    window: int = Field(..., description="EMA window size in trading sessions (e.g. 20)")
    multiplier_alpha: float = Field(..., description="Smoothing factor alpha = 2 / (window + 1)")
    observations_count: int = Field(..., description="Total number of cleaned historical observations")
    valid_ema_count: int = Field(..., description="Number of data points where EMA was calculable")
    latest_close: Optional[float] = Field(None, description="Most recent closing price in the series")
    latest_ema: Optional[float] = Field(None, description="Most recent calculated Exponential Moving Average value")
    price_to_ema_pct: Optional[float] = Field(
        None,
        description="Percentage difference between latest close and latest EMA: ((latest_close - latest_ema) / latest_ema) * 100",
    )
    is_sufficient_data: bool = Field(..., description="Indicates whether observations_count >= window")
    dates: List[str] = Field(default_factory=list, description="Chronological trading dates")
    ema_values: List[Optional[float]] = Field(
        default_factory=list,
        description="Chronological calculated EMA values (None prior to window completion)",
    )
    series: List[EMAPoint] = Field(
        default_factory=list,
        description="Chronological series with date, close, and calculated rolling EMA",
    )
    explanation: str = Field(..., description="Human-readable explanation of EMA results")
    currency: Optional[str] = Field("USD", description="Currency of stock price observations")

    # Additional convenience fields/aliases
    count: Optional[int] = None

    def model_post_init(self, __context: Any) -> None:
        if self.count is None:
            self.count = self.observations_count


# ── Module 4 Task 4: Relative Strength Index (RSI) Schemas ─────────────────

class RSIPoint(BaseModel):
    """
    Individual data point containing the date, actual close, and calculated RSI value.
    """
    date: str = Field(..., description="Trading session date (YYYY-MM-DD)")
    close: float = Field(..., description="Historical closing price")
    rsi: Optional[float] = Field(None, description="Calculated Relative Strength Index (None prior to window + 1 observations)")


class RSIResponse(BaseModel):
    """
    Module 4 - Task 4: Relative Strength Index (RSI) response schema.
    Provides Wilder's Relative Strength Index calculation over historical closing prices.
    """
    task_name: str = Field(
        default="Relative Strength Index (RSI)",
        description="Official Module 4 Task 4 name",
    )
    ticker: str = Field(..., description="Stock ticker symbol (e.g. INFY.NS, AAPL)")
    period: str = Field(..., description="Analyzed historical period (e.g. 1mo, 6mo, 1y)")
    window: int = Field(..., description="RSI window size in trading sessions (e.g. 14)")
    observations_count: int = Field(..., description="Total number of cleaned historical observations")
    valid_rsi_count: int = Field(..., description="Number of data points where RSI was calculable")
    latest_close: Optional[float] = Field(None, description="Most recent closing price in the series")
    latest_rsi: Optional[float] = Field(None, description="Most recent calculated Relative Strength Index value (0-100)")
    is_sufficient_data: bool = Field(..., description="Indicates whether observations_count >= window + 1")
    currency: Optional[str] = Field("USD", description="Currency of stock price observations")
    dates: List[str] = Field(default_factory=list, description="Chronological trading dates")
    rsi_values: List[Optional[float]] = Field(
        default_factory=list,
        description="Chronological calculated RSI values (None prior to window + 1 observations)",
    )
    series: List[RSIPoint] = Field(
        default_factory=list,
        description="Chronological series with date, close, and calculated rolling RSI",
    )
    explanation: str = Field(..., description="Human-readable explanation of RSI results")

    # Additional convenience fields/aliases
    count: Optional[int] = None

    def model_post_init(self, __context: Any) -> None:
        if self.count is None:
            self.count = self.observations_count


# ── Module 4 Task 5: Moving Average Convergence Divergence (MACD) Schemas ─────

class MACDPoint(BaseModel):
    """
    Individual data point containing the date, actual close, MACD line, signal line, and histogram values.
    """
    date: str = Field(..., description="Trading session date (YYYY-MM-DD)")
    close: float = Field(..., description="Historical closing price")
    macd: Optional[float] = Field(None, description="Calculated MACD line (Fast EMA - Slow EMA, None prior to slow window completion)")
    signal: Optional[float] = Field(None, description="Calculated Signal line (EMA of MACD line, None prior to signal window completion)")
    histogram: Optional[float] = Field(None, description="Calculated MACD histogram (MACD line - Signal line)")


class MACDResponse(BaseModel):
    """
    Module 4 - Task 5: Moving Average Convergence Divergence (MACD) response schema.
    Provides standard MACD line, Signal line, and Histogram indicators over historical closing prices.
    """
    task_name: str = Field(
        default="Moving Average Convergence Divergence (MACD)",
        description="Official Module 4 Task 5 name",
    )
    ticker: str = Field(..., description="Stock ticker symbol (e.g. INFY.NS, AAPL)")
    period: str = Field(..., description="Analyzed historical period (e.g. 1mo, 6mo, 1y)")
    fast_window: int = Field(..., description="Fast EMA window size in trading sessions (e.g. 12)")
    slow_window: int = Field(..., description="Slow EMA window size in trading sessions (e.g. 26)")
    signal_window: int = Field(..., description="Signal line EMA window size in trading sessions (e.g. 9)")
    observations_count: int = Field(..., description="Total number of cleaned historical observations")
    valid_macd_count: int = Field(..., description="Number of data points where MACD line was calculable")
    valid_signal_count: int = Field(..., description="Number of data points where Signal line was calculable")
    valid_histogram_count: int = Field(..., description="Number of data points where Histogram was calculable")
    latest_close: Optional[float] = Field(None, description="Most recent closing price in the series")
    latest_macd: Optional[float] = Field(None, description="Most recent calculated MACD line value")
    latest_signal: Optional[float] = Field(None, description="Most recent calculated Signal line value")
    latest_histogram: Optional[float] = Field(None, description="Most recent calculated Histogram value")
    is_sufficient_data: bool = Field(..., description="Indicates whether observations_count is sufficient for complete MACD and Signal calculation")
    currency: Optional[str] = Field("USD", description="Currency of stock price observations")
    dates: List[str] = Field(default_factory=list, description="Chronological trading dates")
    macd_values: List[Optional[float]] = Field(
        default_factory=list,
        description="Chronological calculated MACD line values (None during warm-up)",
    )
    signal_values: List[Optional[float]] = Field(
        default_factory=list,
        description="Chronological calculated Signal line values (None during warm-up)",
    )
    histogram_values: List[Optional[float]] = Field(
        default_factory=list,
        description="Chronological calculated Histogram values (None during warm-up)",
    )
    series: List[MACDPoint] = Field(
        default_factory=list,
        description="Chronological series with date, close, MACD line, signal line, and histogram",
    )
    explanation: str = Field(..., description="Human-readable explanation of MACD results")

    # Additional convenience fields/aliases
    count: Optional[int] = None

    def model_post_init(self, __context: Any) -> None:
        if self.count is None:
            self.count = self.observations_count


# ── Module 4 Task 6: Historical Volatility Schemas ───────────────────────────

class HistoricalVolatilityPoint(BaseModel):
    """
    Individual data point containing the date, actual close, daily logarithmic return, and rolling annualized volatility.
    """
    date: str = Field(..., description="Trading session date (YYYY-MM-DD)")
    close: Optional[float] = Field(None, description="Historical closing price (None if missing or invalid)")
    log_return: Optional[float] = Field(None, description="Daily logarithmic return (ln(Pt / Pt-1) * 100 in %, None for initial session or broken continuity)")
    rolling_volatility: Optional[float] = Field(None, description="Rolling annualized historical volatility in % (None during warm-up or reset)")


class HistoricalVolatilityResponse(BaseModel):
    """
    Module 4 - Task 6: Historical Volatility Calculation response schema.
    Provides daily logarithmic returns, overall sample volatility, annualized volatility, and rolling volatility series.
    """
    task_name: str = Field(
        default="Historical volatility calculation",
        description="Official Module 4 Task 6 name",
    )
    ticker: str = Field(..., description="Stock ticker symbol (e.g. INFY.NS, AAPL)")
    period: str = Field(..., description="Analyzed historical period (e.g. 1mo, 6mo, 1y)")
    observations_count: int = Field(..., description="Total number of cleaned historical closing price observations")
    valid_returns_count: int = Field(..., description="Total number of valid daily logarithmic returns (observations_count - 1)")
    rolling_window: int = Field(..., description="Configurable rolling window in trading days for rolling volatility (e.g. 20)")
    daily_volatility: Optional[float] = Field(None, description="Daily volatility as sample standard deviation of daily log returns in percent (%)")
    annualized_volatility: Optional[float] = Field(None, description="Annualized historical volatility in percent (%): daily_std * sqrt(252) * 100")
    latest_rolling_volatility: Optional[float] = Field(None, description="Most recent rolling annualized historical volatility in percent (%)")
    is_sufficient_data: bool = Field(..., description="Indicates whether observations_count >= rolling_window + 1 for rolling volatility")
    currency: Optional[str] = Field("USD", description="Currency of stock price observations")
    dates: List[str] = Field(default_factory=list, description="Chronological trading dates")
    rolling_volatility_values: List[Optional[float]] = Field(
        default_factory=list,
        description="Chronological rolling annualized volatility values in % (None during warm-up)",
    )
    series: List[HistoricalVolatilityPoint] = Field(
        default_factory=list,
        description="Chronological series with date, close, log_return, and rolling_volatility",
    )
    explanation: str = Field(..., description="Human-readable explanation of historical volatility results")

    # Additional convenience fields/aliases
    count: Optional[int] = None

    def model_post_init(self, __context: Any) -> None:
        if self.count is None:
            self.count = self.observations_count


# ── Module 4 Task 8: Technical Condition Identification Schemas ──────────────

class ConditionStatus(str, Enum):
    """Detection status for a predefined technical condition."""
    DETECTED = "detected"
    NOT_DETECTED = "not_detected"
    INSUFFICIENT_DATA = "insufficient_data"


class ConditionCategory(str, Enum):
    """Functional category of technical condition."""
    TREND = "trend"
    MOVING_AVERAGE = "moving_average"
    RSI = "rsi"
    MACD = "macd"
    VOLATILITY = "volatility"


class TechnicalConditionItem(BaseModel):
    """
    Individual technical condition result evaluated against calculated indicators.
    """
    condition_id: str = Field(..., description="Machine-readable identifier (e.g. price_above_sma)")
    category: ConditionCategory = Field(..., description="Condition domain: trend, moving_average, rsi, macd, volatility")
    name: str = Field(..., description="Human-readable title (e.g. Price Above SMA)")
    status: ConditionStatus = Field(..., description="Evaluation status: detected, not_detected, or insufficient_data")
    is_detected: bool = Field(..., description="Boolean flag true if status == 'detected'")
    observed_value: Optional[Any] = Field(None, description="Actual observed metric value (e.g. 1150.25, 74.2, 18.5%)")
    reference_threshold: Optional[str] = Field(None, description="Benchmark threshold (e.g. SMA = 1120.0, 70.0, 0.0)")
    observation_date: Optional[str] = Field(None, description="Session date of observed condition (YYYY-MM-DD)")
    explanation: str = Field(..., description="Non-predictive descriptive explanation of condition state")


class TechnicalConditionsResponse(BaseModel):
    """
    Module 4 - Task 8: Identification of predefined technical conditions response schema.
    Synthesizes rule-based condition evaluations across Tasks 1 through 6.
    """
    task_name: str = Field(
        default="Identification of predefined technical conditions",
        description="Official Module 4 Task 8 name",
    )
    ticker: str = Field(..., description="Stock ticker symbol (e.g. INFY.NS, AAPL)")
    period: str = Field(..., description="Analyzed historical period (e.g. 1mo, 6mo, 1y)")
    analyzed_at: str = Field(..., description="ISO 8601 timestamp of condition analysis")
    observations_count: int = Field(..., description="Number of historical observations analyzed")
    detected_count: int = Field(..., description="Total number of conditions detected")
    not_detected_count: int = Field(..., description="Total number of conditions evaluated but not detected")
    insufficient_data_count: int = Field(..., description="Total number of conditions with insufficient data")
    total_conditions: int = Field(..., description="Total evaluated predefined technical conditions")
    conditions: List[TechnicalConditionItem] = Field(
        default_factory=list,
        description="List of all evaluated technical conditions across all 5 categories",
    )
    summary_explanation: str = Field(..., description="Summary institutional explanation of detected conditions")
    disclaimer: str = Field(
        default=(
            "Technical conditions describe historical, rule-based mathematical characteristics of price, momentum, "
            "and volatility data. They do not predict future price trends, generate trading signals, or constitute "
            "financial or investment advice."
        ),
        description="Educational & regulatory non-predictive governance disclaimer",
    )

    # Additional convenience fields/aliases
    count: Optional[int] = None

    def model_post_init(self, __context: Any) -> None:
        if self.count is None:
            self.count = self.observations_count


# Backwards compatibility placeholder if referenced elsewhere
class TechnicalAnalysisPlaceholder(BaseModel):
    ticker: str
    status: str = "planned"
    message: str = "Technical Analysis Agent Tasks 1 through 8 are active."


# ── Module 4 Machine Learning Layer Schemas ───────────────────────────────────

class MLFeatureImportanceItem(BaseModel):
    feature: str
    importance: float


class MLConfusionMatrix(BaseModel):
    labels: List[str]
    matrix: List[List[int]]


class MLTaskResponse(BaseModel):
    """
    Structured ML response for Module 4 Tasks 1–6 and Task 8 individual conditions.
    """
    ticker: str
    period: str
    task_id: str
    task_name: str
    algorithm_name: str
    baseline_algorithm: str
    model_status: str = Field(
        ...,
        description="trained_and_evaluated | no_predictive_edge_over_baseline | insufficient_data | training_failed | model_unavailable",
    )
    is_sufficient_data: bool
    data_sufficiency_message: str
    total_observations: int
    valid_feature_samples: int
    valid_target_samples: int
    train_sample_count: int
    val_sample_count: int
    test_sample_count: int
    embargo_sessions: int
    forecast_horizon: int
    prediction_timestamp: Optional[str] = None
    input_features: List[str] = Field(default_factory=list)
    target_description: str
    prediction: Optional[Any] = None
    prediction_probabilities: Optional[dict[str, float]] = None
    current_observed_state: Optional[Any] = None
    evaluation_metrics: Optional[dict[str, Any]] = None
    baseline_comparison: Optional[dict[str, Any]] = None
    confusion_matrix: Optional[MLConfusionMatrix] = None
    feature_importance: List[MLFeatureImportanceItem] = Field(default_factory=list)
    test_series: List[dict[str, Any]] = Field(default_factory=list)
    beats_baseline: Optional[bool] = None
    limitation_note: str = ""
    condition_id: Optional[str] = None
    condition_name: Optional[str] = None


class MLConditionsResponse(BaseModel):
    """
    Task 8 ML response predicting future 5-session status of predefined technical conditions.
    """
    ticker: str
    period: str
    task_id: str = "task8_conditions"
    task_name: str
    algorithm_name: str
    baseline_algorithm: str
    forecast_horizon: int = 5
    trained_conditions_count: int
    edge_over_persistence_count: int
    total_supported_conditions: int
    conditions: List[MLTaskResponse] = Field(default_factory=list)
    disclaimer: str


class MLSummaryResponse(BaseModel):
    """
    Unified ML response aggregating Tasks 1–6 and Task 8 for dashboard rendering.
    """
    ticker: str
    period: str
    generated_at: str
    tasks: dict[str, MLTaskResponse]
    conditions: MLConditionsResponse
    visualization_note: str
