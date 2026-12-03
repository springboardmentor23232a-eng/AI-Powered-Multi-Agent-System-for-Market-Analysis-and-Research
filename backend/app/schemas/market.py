"""Response shapes for stock search and market data (Module 2)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import AnalysisPeriod, Market


class DataSource(BaseModel):
    """Where a piece of data came from and when we fetched it."""

    provider: str
    url: str | None = None
    retrieved_at: datetime
    note: str | None = None


class StockSearchResult(BaseModel):
    ticker: str
    market: Market
    name: str
    exchange: str | None = None


class PriceBar(BaseModel):
    date: date
    open: float
    high: float
    low: float
    close: float
    adj_close: float | None = None
    volume: int


class DataQualityIssue(BaseModel):
    code: str = Field(description="Short machine-readable name, e.g. duplicate_dates")
    severity: Literal["info", "warning", "error"]
    message: str
    affected_rows: int = 0
    examples: list[str] = Field(default_factory=list, description="A few affected dates")


class DataQualityReport(BaseModel):
    rows_received: int
    rows_returned: int
    usable: bool = Field(description="False when no valid rows are left after cleaning")
    issues: list[DataQualityIssue]


class PriceHistory(BaseModel):
    ticker: str
    market: Market
    currency: str
    period: AnalysisPeriod
    bars: list[PriceBar]
    quality: DataQualityReport
    source: DataSource


class CompanyProfile(BaseModel):
    ticker: str
    market: Market
    name: str
    exchange: str | None = None
    sector: str | None = None
    industry: str | None = None
    country: str | None = None
    currency: str | None = None
    website: str | None = None
    description: str | None = None
    employees: int | None = None
    market_cap: float | None = None
    source: DataSource


class StatementItem(BaseModel):
    key: str
    label: str
    values: list[float | None] = Field(description="One value per period, same order as `periods`")


class FinancialStatement(BaseModel):
    periods: list[date] = Field(description="Fiscal year end dates, newest first")
    items: list[StatementItem]


class FinancialStatements(BaseModel):
    ticker: str
    market: Market
    currency: str | None
    income_statement: FinancialStatement
    balance_sheet: FinancialStatement
    cash_flow: FinancialStatement
    missing_items: list[str] = Field(
        description="Standard line items the provider did not report for this company"
    )
    source: DataSource
