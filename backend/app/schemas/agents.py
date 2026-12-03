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
