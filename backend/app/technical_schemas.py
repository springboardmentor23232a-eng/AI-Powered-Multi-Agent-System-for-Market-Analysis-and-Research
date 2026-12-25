"""Pydantic response models for Module 4 (Technical Analysis)."""
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel


class SeriesRow(BaseModel):
    date: str
    close: Optional[float] = None
    volume: Optional[float] = None
    sma20: Optional[float] = None
    sma50: Optional[float] = None
    sma200: Optional[float] = None
    ema12: Optional[float] = None
    ema26: Optional[float] = None
    rsi: Optional[float] = None
    macd: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_hist: Optional[float] = None
    hv20: Optional[float] = None


class Condition(BaseModel):
    id: str
    name: str
    category: Literal["trend", "momentum", "volatility", "range"]
    signal: Literal["bullish", "bearish", "neutral", "unavailable"]
    value: Optional[float] = None
    detail: str
    counts_toward_verdict: bool


class Verdict(BaseModel):
    label: str
    score: Optional[float] = None
    bullish: int
    bearish: int
    neutral: int
    evaluated: int


class TrendStats(BaseModel):
    available: bool
    reason: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    start_close: Optional[float] = None
    end_close: Optional[float] = None
    period_return_pct: Optional[float] = None
    annualised_trend_pct: Optional[float] = None
    r_squared: Optional[float] = None
    direction: Optional[str] = None
    strength: Optional[str] = None
    high: Optional[float] = None
    high_date: Optional[str] = None
    low: Optional[float] = None
    low_date: Optional[str] = None
    max_drawdown_pct: Optional[float] = None
    volatility_pct: Optional[float] = None
    sessions: Optional[int] = None


class Explanation(BaseModel):
    category: str
    tone: Literal["positive", "neutral", "caution"]
    text: str


class PriceValidation(BaseModel):
    rows_received: int
    missing_values_dropped: int
    duplicate_dates_dropped: int
    inconsistent_rows_dropped: int
    zero_volume_days: int
    rows_returned: int
    warnings: List[str]


class TechnicalReport(BaseModel):
    symbol: str
    market: str
    period: str
    source: str
    source_url: Optional[str] = None
    retrieved_at: str
    from_cache: bool = False
    content_hash: Optional[str] = None
    snapshot_id: Optional[int] = None
    as_of: str
    history_days: int
    latest_close: float
    verdict: Verdict
    trend: TrendStats
    conditions: List[Condition]
    explanations: List[Explanation]
    series: List[SeriesRow]
    validation: PriceValidation
    warnings: List[str]
    disclaimer: str


class Driver(BaseModel):
    feature: str
    weight: float


class MLModelResult(BaseModel):
    name: str
    probability_up: float
    lean: str
    accuracy: float
    baseline_accuracy: float
    auc: Optional[float] = None
    z_score: float
    folds: int
    demonstrated_edge: bool
    driver_kind: str
    drivers: List[Driver]
    verdict: str


class MLReport(BaseModel):
    status: Literal["ok", "unavailable"]
    reason: Optional[str] = None
    symbol: str
    market: str
    horizon_days: int
    target: Optional[str] = None
    rows_used: Optional[int] = None
    train_start: Optional[str] = None
    train_end: Optional[str] = None
    as_of: Optional[str] = None
    share_of_up_periods: Optional[float] = None
    features: List[str] = []
    models: List[MLModelResult]
    agreement: Optional[str] = None
    any_edge: Optional[bool] = None
    source: str
    from_cache: bool = False
    disclaimer: str


class RecentTechnical(BaseModel):
    analysis_id: int
    symbol: str
    market: str
    period: str
    verdict: str
    as_of: str
    created_at: str
