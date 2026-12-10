"""Structured outputs of the analysis agents (Modules 3 onwards).

Every agent returns a typed object rather than free text. That lets the
Supervisor (Module 7) check results, store them in `agent_results.output_json`
and spot conflicts between agents. Each statement says what kind of claim it is:
a FACT taken from the data, a CALCULATED number, or an INTERPRETATION.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import AgentStatus, AnalysisPeriod, Market
from app.schemas.market import DataSource

ClaimKind = Literal["fact", "calculated", "interpretation"]
Signal = Literal["positive", "neutral", "negative"]


class Finding(BaseModel):
    category: str
    text: str
    kind: ClaimKind
    signal: Signal = "neutral"


class DataIssue(BaseModel):
    code: str
    severity: Literal["info", "warning", "error"]
    message: str


class AgentOutputBase(BaseModel):
    agent: str
    version: str
    ticker: str
    market: Market
    status: AgentStatus
    generated_at: datetime
    summary: str = Field(description="Short plain-language summary (rule-based interpretation)")
    findings: list[Finding]
    data_issues: list[DataIssue]
    limitations: list[str]
    sources: list[DataSource]


# ---------- Fundamental Analysis Agent (Module 3) ----------


class Metric(BaseModel):
    key: str
    label: str
    category: Literal["growth", "profitability", "financial_health", "valuation"]
    value: float | None
    unit: Literal["percent", "times", "currency"]
    formula: str
    inputs: dict[str, float | None] = Field(description="The exact numbers the formula used")
    fiscal_year: int | None = None
    assessment: str | None = Field(default=None, description="e.g. strong / moderate / weak")
    signal: Signal = "neutral"
    provider_value: float | None = Field(
        default=None, description="The same ratio as reported by the data provider, for cross-checking"
    )
    note: str | None = None


class YearlyFigures(BaseModel):
    fiscal_year: int
    period_end: date
    revenue: float | None
    net_income: float | None
    operating_income: float | None
    revenue_growth: float | None
    net_margin: float | None
    operating_margin: float | None
    return_on_equity: float | None
    debt_to_equity: float | None


class PeerRow(BaseModel):
    ticker: str
    name: str
    is_target: bool
    pe: float | None = None
    pb: float | None = None
    roe: float | None = None
    net_margin: float | None = None
    debt_to_equity: float | None = None
    revenue_growth: float | None = None


class PeerComparison(BaseModel):
    group: str | None
    rows: list[PeerRow]
    ranks: dict[str, str] = Field(description="metric -> e.g. '2 of 5' (1 = best)")
    note: str


class FundamentalAnalysis(AgentOutputBase):
    company_name: str | None
    sector: str | None
    currency: str | None
    price: float | None
    price_date: date | None
    overall: Literal["strong", "mixed", "weak", "insufficient_data"]
    metrics: list[Metric]
    history: list[YearlyFigures] = Field(description="Newest year first")
    peers: PeerComparison


# ---------- News and Sentiment Analysis Agent (Module 5) ----------

SentimentLabel = Literal["positive", "neutral", "negative"]


class NewsArticle(BaseModel):
    title: str
    summary: str
    publisher: str
    url: str
    published_at: datetime
    kind: Literal["news", "official"] = Field(description="official = a filing made by the company itself")
    relevance: Literal["headline", "summary", "official"] = Field(
        description="Where the company is named: in the headline (full weight) or only in the summary (half weight)"
    )
    sentiment: SentimentLabel
    sentiment_score: float = Field(description="-1 (very negative) to +1 (very positive)")
    sentiment_reasons: list[str] = Field(description="The words that decided the score")
    events: list[str] = Field(description="Event categories, most important first")
    uncertain: bool
    uncertainty_terms: list[str]
    also_reported_by: list[str] = Field(default_factory=list, description="Other publishers with the same story")


class NewsEvent(BaseModel):
    category: str
    label: str
    date: date
    title: str
    url: str
    kind: Literal["news", "official"]
    sentiment: SentimentLabel
    uncertain: bool


class NewsConflict(BaseModel):
    topic: str
    description: str
    positive_title: str
    positive_url: str
    negative_title: str
    negative_url: str


class SentimentPoint(BaseModel):
    date: date
    average_score: float
    articles: int


class NewsAnalysis(AgentOutputBase):
    lookback_days: int
    overall_sentiment: SentimentLabel | Literal["insufficient_data"]
    average_score: float | None = Field(description="Recency-weighted average sentiment score, -1 to +1")
    counts: dict[str, int] = Field(description="Articles per sentiment label")
    articles_found: int
    articles_used: int
    articles_excluded: int = Field(description="Stories tagged with the stock that do not name the company, or too old")
    official_filings: int
    articles: list[NewsArticle]
    events: list[NewsEvent]
    conflicts: list[NewsConflict]
    timeline: list[SentimentPoint]
    method: str = Field(description="How sentiment was measured and how accurate that method is")


# ---------- Risk Analysis Agent (Module 6) ----------

Severity = Literal["high", "medium", "low"]


class RiskMetric(BaseModel):
    key: str
    label: str
    value: float | None
    unit: Literal["percent", "ratio", "currency", "days"]
    formula: str
    explanation: str


class RiskComponent(BaseModel):
    """One part of the overall risk score, shown so the score can be checked."""

    key: str
    label: str
    shown_value: str
    score: int = Field(ge=0, le=100)
    weight: float
    explanation: str


class DrawdownInfo(BaseModel):
    max_drawdown: float
    peak_date: date | None
    trough_date: date | None
    recovery_date: date | None
    days_peak_to_trough: int | None
    current_drawdown: float


class BenchmarkInfo(BaseModel):
    symbol: str
    name: str
    beta: float | None
    correlation: float | None
    days_compared: int
    stock_return: float | None
    benchmark_return: float | None


class Scenario(BaseModel):
    name: Literal["bear", "base", "bull", "worst_past", "best_past", "repeat_max_drawdown"]
    label: str
    horizon_days: int
    price: float
    change: float
    explanation: str


class RiskFactor(BaseModel):
    category: Literal["market", "financial", "sector", "news", "data"]
    severity: Severity
    title: str
    detail: str
    source_agent: str


class AgentConflict(BaseModel):
    agents: list[str]
    description: str
    evidence: list[str]


class AgentSummary(BaseModel):
    agent: str
    status: AgentStatus
    stance: Literal["bullish", "bearish", "neutral", "unavailable"]
    verdict: str


class RiskChart(BaseModel):
    dates: list[date]
    close: list[float]
    drawdown: list[float]
    daily_returns: list[float] = Field(description="Daily returns for the histogram (first day has none)")


class RiskAnalysis(AgentOutputBase):
    period: AnalysisPeriod
    as_of: date | None
    currency: str
    price: float | None
    risk_score: int | None = Field(description="0 (very low risk) to 100 (very high)")
    risk_level: Literal["low", "moderate", "high", "insufficient_data"]
    components: list[RiskComponent]
    metrics: list[RiskMetric]
    drawdown: DrawdownInfo | None
    benchmark: BenchmarkInfo | None
    scenarios: list[Scenario]
    risk_factors: list[RiskFactor]
    conflicts: list[AgentConflict]
    agents: list[AgentSummary]
    chart: RiskChart


# ---------- Technical Analysis Agent (Module 4) ----------


class IndicatorValue(BaseModel):
    key: str
    label: str
    value: float | None
    description: str


class TechnicalCondition(BaseModel):
    """One predefined rule, e.g. "price is above its 200-day average"."""

    key: str
    name: str
    rule: str = Field(description="The exact rule that was checked")
    triggered: bool
    signal: Literal["bullish", "bearish", "neutral"]
    detail: str = Field(description="The values behind the result")


class ChartSeries(BaseModel):
    """Indicator lines for the chart, aligned with `dates` (None where not yet defined)."""

    dates: list[date]
    close: list[float]
    sma20: list[float | None]
    sma50: list[float | None]
    sma200: list[float | None]
    ema20: list[float | None]
    ema50: list[float | None]
    rsi14: list[float | None]
    macd: list[float | None]
    macd_signal: list[float | None]
    macd_histogram: list[float | None]
    volatility20: list[float | None]


class TechnicalAnalysis(AgentOutputBase):
    period: AnalysisPeriod
    as_of: date | None
    currency: str
    price: float | None
    verdict: Literal["upward", "downward", "mixed", "insufficient_data"]
    period_return: float | None
    trend_slope: float | None = Field(description="Annualised slope of a straight-line fit through log prices")
    trend_r2: float | None = Field(description="How closely prices followed that line (0-1)")
    volatility: float | None = Field(description="Annualised historical volatility over the period")
    period_high: float | None
    period_low: float | None
    indicators: list[IndicatorValue]
    conditions: list[TechnicalCondition]
    chart: ChartSeries
