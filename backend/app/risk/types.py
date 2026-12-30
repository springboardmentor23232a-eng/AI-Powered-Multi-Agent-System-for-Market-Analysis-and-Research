"""Pydantic models for the Risk Agent output (all JSON-serialisable)."""

from typing import Literal

from pydantic import BaseModel

Severity = Literal["low", "medium", "high"]
Stance = Literal["positive", "negative", "neutral", "unavailable"]
CheckStatus = Literal["flagged", "ok", "not_checked", "not_applicable"]


# ---------- 1. volatility ----------
class BenchmarkStats(BaseModel):
    status: Literal["available", "unavailable"]
    name: str | None = None
    symbol: str | None = None
    note: str | None = None  # e.g. the dataset provider's equal-weight stand-in
    reason: str | None = None  # why unavailable
    aligned_days: int = 0
    aligned_start: str | None = None
    aligned_end: str | None = None
    beta: float | None = None
    correlation: float | None = None
    benchmark_vol_1y: float | None = None
    vol_ratio: float | None = None  # stock 1Y volatility / index 1Y volatility ("x times as volatile")


class VolatilityLevelCutoff(BaseModel):
    level: str
    upper: float | None  # annualised volatility below this value (None = no upper bound)


class RollingVolatility(BaseModel):
    dates: list[str]
    stock: list[float | None]
    benchmark: list[float | None]
    window_days: int


class VolatilityAnalysis(BaseModel):
    period_used: str
    trading_days: int
    start: str
    end: str
    vol_20d: float | None
    vol_60d: float | None
    vol_1y: float | None
    level: str  # Low | Moderate | High | Very high | Unavailable
    level_basis: str
    cutoffs: list[VolatilityLevelCutoff]
    downside_deviation_1y: float | None  # annualised
    var_95_1d: float | None  # negative fraction: the 5th-percentile one-day return over the last year
    var_window_days: int
    benchmark: BenchmarkStats
    # The daily returns VaR, downside deviation and the 1-year volatility use (the VaR histogram plots them); empty in older reports
    var_returns: list[float] = []
    var_dates: list[str] = []
    rolling: RollingVolatility


# ---------- 2. drawdown ----------
class DrawdownEpisode(BaseModel):
    depth: float  # negative fraction
    peak_date: str
    peak_price: float
    trough_date: str
    trough_price: float
    recovered: bool
    recovery_date: str | None = None
    days_peak_to_trough: int  # calendar days
    days_to_recover: int | None = None  # calendar days from trough to recovery; None if not yet recovered


class UnderwaterSeries(BaseModel):
    dates: list[str]
    drawdown: list[float]  # fraction below the running peak (<= 0)


class DrawdownAnalysis(BaseModel):
    period_used: str
    window_label: str = ""  # the span measured, in words ("5-year history"); empty in results stored before it existed
    max_drawdown: float | None
    worst: DrawdownEpisode | None
    top: list[DrawdownEpisode]  # the three deepest, by depth
    current_drawdown_from_1y_high: float | None
    high_1y_date: str | None = None
    high_1y_price: float | None = None
    last_close: float | None = None
    last_date: str | None = None
    underwater: UnderwaterSeries


# ---------- 3. financial and sector risk ----------
class RiskCheck(BaseModel):
    id: str
    name: str
    status: CheckStatus
    severity: Severity | None = None  # set when flagged (or "low" when ok)
    value: float | None = None
    value_text: str | None = None
    threshold: str
    explanation: str
    period: str | None = None
    label: Literal["Calculated"] = "Calculated"


class SectorRisk(BaseModel):
    key: str
    sector_label: str
    matched_on: str  # the sector / industry text that was matched
    risks: list[str]
    elevated: bool  # the sector table marks this sector as inherently more cyclical / regulated / volatile
    label: str = "General sector risks - background knowledge, not company-specific data"


class PeerRiskCheck(BaseModel):
    id: str
    metric: str
    company_value: float | None
    peer_median: float | None
    peers_with_data: int
    flagged: bool
    note: str
    label: Literal["Calculated"] = "Calculated"


# ---------- 4. conflicts ----------
class AgentSignal(BaseModel):
    key: str  # technical_indicators | ml_trend | revenue_growth | profitability | stability | news_sentiment | market_risk
    agent: str  # Technical | Fundamental | News | Risk
    stance: Stance
    statement: str  # what the agent said, with its numbers


class Conflict(BaseModel):
    id: str
    kind: Literal["cross_agent", "horizon", "within_agent"]
    first: AgentSignal
    second: AgentSignal | None = None
    summary: str
    why_it_matters: str
    severity: Severity


class ConflictReport(BaseModel):
    signals: list[AgentSignal]
    conflicts: list[Conflict]
    all_agree: bool
    summary: str


# ---------- 5. data quality ----------
class DataIssue(BaseModel):
    id: str
    what: str
    detail: str  # how old it is / what is missing
    effect: str  # effect on the analysis
    severity: Severity
    category: Literal["freshness", "completeness", "coverage", "agent", "source"]


# ---------- 6. scenarios ----------
class ScenarioBand(BaseModel):
    horizon: str  # "1 month" | "3 months"
    trading_days: int
    samples: int
    sample_period: str
    bear_return: float  # 10th percentile
    base_return: float  # median
    bull_return: float  # 90th percentile
    bear_price: float
    base_price: float
    bull_price: float


class StressTest(BaseModel):
    id: str
    name: str
    status: Literal["computed", "not_computed"]
    move: float | None = None  # fraction
    price: float | None = None
    explanation: str


class ScenarioAnalysis(BaseModel):
    available: bool
    last_close: float | None
    last_date: str | None
    currency: str | None
    bands: list[ScenarioBand]
    stress_tests: list[StressTest]
    triggers: list[str]  # "what could change this", each built from another agent's finding
    note: str
    unavailable_reason: str | None = None


# ---------- 7. assessment ----------
class PointsRow(BaseModel):
    factor: str
    points: int
    max_points: int
    reason: str


class RiskAssessment(BaseModel):
    level: Literal["Low", "Moderate", "Elevated", "High"]
    total_points: int
    max_points: int
    rows: list[PointsRow]
    level_table: list[str]  # e.g. "0-3 points: Low"


class Reliability(BaseModel):
    level: Literal["High", "Medium", "Low"]
    penalty: int
    rows: list[PointsRow]  # points here are penalty points
    reasons: list[str]
    level_table: list[str]


class TopRisk(BaseModel):
    title: str
    detail: str
    severity: Severity
    source: str  # which part of the analysis it came from
