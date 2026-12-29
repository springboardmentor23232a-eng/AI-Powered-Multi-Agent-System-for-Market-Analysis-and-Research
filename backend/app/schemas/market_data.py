from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class NewsArticle(BaseModel):
    """Structured representation of a financial news headline and summary."""
    title: str
    summary: Optional[str] = None
    publisher: Optional[str] = None
    link: Optional[str] = None
    published_at: Optional[str] = None
    source_type: str = "NEWS"  # NEWS | OFFICIAL_ANNOUNCEMENT


class PriceSummary(BaseModel):
    """Current and historical trading price statistics."""
    current_price: Optional[float] = None
    previous_close: Optional[float] = None
    day_change: Optional[float] = None
    day_change_percent: Optional[float] = None
    day_high: Optional[float] = None
    day_low: Optional[float] = None
    fifty_two_week_high: Optional[float] = None
    fifty_two_week_low: Optional[float] = None
    market_cap: Optional[float] = None
    currency: str = "USD"


class FundamentalMetrics(BaseModel):
    """Valuation, profitability, growth, and leverage metrics."""
    pe_ratio: Optional[float] = None
    forward_pe: Optional[float] = None
    price_to_book: Optional[float] = None
    enterprise_to_ebitda: Optional[float] = None
    return_on_equity: Optional[float] = None
    profit_margins: Optional[float] = None
    operating_margins: Optional[float] = None
    gross_margins: Optional[float] = None
    revenue_growth: Optional[float] = None
    earnings_growth: Optional[float] = None
    total_revenue: Optional[float] = None
    net_income: Optional[float] = None
    stockholders_equity: Optional[float] = None
    shares_outstanding: Optional[float] = None
    eps: Optional[float] = None
    book_value_per_share: Optional[float] = None
    ebitda: Optional[float] = None
    total_debt: Optional[float] = None
    total_cash: Optional[float] = None
    debt_to_equity: Optional[float] = None
    free_cash_flow: Optional[float] = None
    dividend_yield: Optional[float] = None


class FinancialStatementsData(BaseModel):
    """Multi-period Income Statement, Balance Sheet, and Cash Flow records."""
    income_statement: List[Dict[str, Any]] = Field(default_factory=list)
    balance_sheet: List[Dict[str, Any]] = Field(default_factory=list)
    cash_flow: List[Dict[str, Any]] = Field(default_factory=list)
    statement_currency: Optional[str] = None
    periods_available: int = 0


class DataQualityReport(BaseModel):
    """Tracks provenance, historical OHLCV integrity, and missing-data diagnostics."""
    data_source: str = "Yahoo Finance (yfinance)"
    analysis_period: str = "1y"
    duplicate_dates_found: int = 0
    duplicate_dates_removed: int = 0
    inconsistent_ohlc_bars: int = 0
    invalid_price_or_volume_bars: int = 0
    raw_history_bars: int = 0
    validated_history_bars: int = 0
    missing_fields: List[str] = Field(default_factory=list)
    validation_warnings: List[str] = Field(default_factory=list)
    is_valid: bool = True


class TechnicalIndicators(BaseModel):
    """Technical trend momentum and historical pricing indicators."""
    sma_50: Optional[float] = None
    sma_200: Optional[float] = None
    ema_12: Optional[float] = None
    ema_20: Optional[float] = None
    ema_26: Optional[float] = None
    ema_50: Optional[float] = None
    rsi_14: Optional[float] = None
    macd_line: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_histogram: Optional[float] = None
    annualized_volatility_pct: Optional[float] = None
    max_drawdown_pct: Optional[float] = None
    trend_signal: str = "NEUTRAL"  # BULLISH, BEARISH, NEUTRAL
    price_change_30d_pct: Optional[float] = None
    price_change_90d_pct: Optional[float] = None
    support_level: Optional[float] = None
    resistance_level: Optional[float] = None
    recent_history: List[Dict[str, Any]] = Field(default_factory=list)


class CompanyProfile(BaseModel):
    """Core company metadata and industry categorization."""
    ticker: str
    company_name: str
    sector: Optional[str] = None
    industry: Optional[str] = None
    country: Optional[str] = None
    website: Optional[str] = None
    beta: Optional[float] = None
    business_summary: Optional[str] = None


class StockMarketData(BaseModel):
    """
    Consolidated real market data for a stock ticker.
    Supplies the five specialist agents with authentic quantitative & qualitative inputs.
    Never fabricates missing metrics.
    """
    ticker: str
    company_name: str
    data_source: str = "Yahoo Finance (yfinance)"
    analysis_period: str = "1y"
    fetched_at: str
    profile: CompanyProfile
    price: PriceSummary
    fundamentals: FundamentalMetrics
    financial_statements: FinancialStatementsData = Field(default_factory=FinancialStatementsData)
    peer_comparison: List[Dict[str, Any]] = Field(default_factory=list)
    data_quality: DataQualityReport = Field(default_factory=DataQualityReport)
    technicals: TechnicalIndicators
    news: List[NewsArticle] = Field(default_factory=list)
    earnings_calendar: Dict[str, Any] = Field(default_factory=dict)
    official_announcements: List[Dict[str, Any]] = Field(default_factory=list)
    has_full_data: bool = True

    model_config = ConfigDict(
        from_attributes=True,
    )

