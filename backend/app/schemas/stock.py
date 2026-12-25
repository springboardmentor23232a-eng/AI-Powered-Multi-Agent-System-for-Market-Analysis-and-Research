"""Pydantic schemas for stock search, quotes, historical OHLCV, and financials."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class StockSearchItem(BaseModel):
    """Single stock search match returned by yfinance."""

    symbol: str
    company_name: str
    exchange: Optional[str] = None
    market: str  # INDIA, US, or OTHER
    quote_type: Optional[str] = None
    sector: Optional[str] = None
    source_url: str


class StockSearchResponse(BaseModel):
    """Response envelope for stock search with provenance metadata."""

    query: str
    market_filter: str
    count: int
    source: str = "yfinance"
    fetched_at: datetime
    results: List[StockSearchItem]


class StockQuoteResponse(BaseModel):
    """Quick quote and company summary for a selected ticker."""

    symbol: str
    company_name: Optional[str] = None
    exchange: Optional[str] = None
    currency: Optional[str] = None
    current_price: Optional[float] = None
    previous_close: Optional[float] = None
    day_high: Optional[float] = None
    day_low: Optional[float] = None
    volume: Optional[int] = None
    market_cap: Optional[float] = None
    sector: Optional[str] = None
    industry: Optional[str] = None
    missing_fields: List[str] = []
    source: str = "yfinance"
    source_url: str
    fetched_at: datetime


class OHLCVPoint(BaseModel):
    """Single validated OHLCV candlestick/bar record."""

    date: str
    open: float
    high: float
    low: float
    close: float
    volume: int


class DataValidationReport(BaseModel):
    """Summary of missing value and duplicate date checks on OHLCV data."""

    raw_rows: int
    clean_rows: int
    duplicate_dates_removed: int
    missing_ohlcv_rows_removed: int
    is_valid: bool
    warnings: List[str] = []


class StockHistoryResponse(BaseModel):
    """Historical OHLCV dataset with validation report and provenance."""

    symbol: str
    period: str
    interval: str
    currency: Optional[str] = None
    validation: DataValidationReport
    data: List[OHLCVPoint]
    source: str = "yfinance"
    source_url: str
    fetched_at: datetime


class CompanyProfile(BaseModel):
    """Company descriptive profile metadata."""

    symbol: str
    company_name: Optional[str] = None
    exchange: Optional[str] = None
    currency: Optional[str] = None
    sector: Optional[str] = None
    industry: Optional[str] = None
    website: Optional[str] = None
    country: Optional[str] = None
    full_time_employees: Optional[int] = None
    business_summary: Optional[str] = None


class FinancialStatementTable(BaseModel):
    """Normalized financial statement table (rows = metrics, columns = reporting dates)."""

    dates: List[str]
    rows: List[Dict[str, Any]]


class StockFinancialsResponse(BaseModel):
    """Company profile plus Income Statement, Balance Sheet, and Cash Flow."""

    symbol: str
    profile: CompanyProfile
    income_statement: FinancialStatementTable
    balance_sheet: FinancialStatementTable
    cash_flow: FinancialStatementTable
    missing_sections: List[str] = []
    source: str = "yfinance"
    source_url: str
    fetched_at: datetime
