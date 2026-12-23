"""The structured research report (Module 8).

The report is data first: the web page, the Markdown file and the PDF are three
views of this one object. Every claim and table says what kind of statement it
is (fact, calculated or interpretation) and which numbered sources support it.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import AnalysisPeriod, Market
from app.schemas.agents import ClaimKind, Signal

SectionStatus = Literal["complete", "unavailable"]


class ReportSource(BaseModel):
    id: int
    kind: Literal["market_data", "news", "filing"]
    title: str
    url: str | None
    published_at: datetime | None = None
    retrieved_at: datetime


class ReportClaim(BaseModel):
    text: str
    kind: ClaimKind
    signal: Signal = "neutral"
    sources: list[int] = Field(default_factory=list)


class ReportTable(BaseModel):
    title: str
    kind: ClaimKind
    columns: list[str]
    rows: list[list[str]]
    sources: list[int] = Field(default_factory=list)


class ReportSection(BaseModel):
    key: Literal["overview", "fundamental", "technical", "news", "risk", "conflicts"]
    title: str
    status: SectionStatus
    claims: list[ReportClaim] = Field(default_factory=list)
    tables: list[ReportTable] = Field(default_factory=list)


class PriceChart(BaseModel):
    dates: list[date]
    close: list[float]
    sma50: list[float | None]
    sma200: list[float | None]


class ReportQuality(BaseModel):
    """Two of the PDF's evaluation metrics, measured on every report."""

    sections_required: int
    sections_complete: int
    statements_to_cite: int = Field(description="Facts and calculations (claims and tables)")
    statements_cited: int
    citation_coverage: float


class ReportSummary(BaseModel):
    text: str
    method: Literal["rules", "language_model"]
    model: str | None = None
    note: str = Field(description="How the summary was written and checked")


class ResearchReportDocument(BaseModel):
    title: str
    company_name: str
    ticker: str
    market: Market
    period: AnalysisPeriod
    currency: str | None
    generated_at: datetime
    summary: ReportSummary
    sections: list[ReportSection]
    chart: PriceChart | None
    gaps: list[str] = Field(description="What is missing or uncertain in this run")
    limitations: list[str] = Field(description="General limits of the methods used")
    sources: list[ReportSource]
    quality: ReportQuality
    disclaimer: str
