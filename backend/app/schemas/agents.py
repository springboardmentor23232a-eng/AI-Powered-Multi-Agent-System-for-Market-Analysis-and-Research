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


class AnalysisRequest(BaseModel):
    """Query parameters shared by the agent endpoints."""

    period: AnalysisPeriod = AnalysisPeriod.ONE_YEAR
