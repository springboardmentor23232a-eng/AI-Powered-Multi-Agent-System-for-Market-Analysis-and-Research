"""Market data, stock search, OHLCV history, and financial statement schemas."""

from typing import Any, Literal
from pydantic import BaseModel, Field


MarketType = Literal["US", "NYSE", "NASDAQ", "NSE", "BSE"]


class StockSearchItem(BaseModel):
    ticker: str
    name: str
    exchange: str | None = None
    market: str
    currency: str | None = None
    sector: str | None = None
    quote_type: str | None = None


class StockSearchResponse(BaseModel):
    query: str
    market: str
    results: list[StockSearchItem]
    provider: str
    retrieved_at: str


class StockQuoteResponse(BaseModel):
    ticker: str
    company_name: str | None = None
    exchange: str | None = None
    market: str
    currency: str | None = None
    sector: str | None = None
    industry: str | None = None
    website: str | None = None
    summary: str | None = None
    current_price: float | None = None
    previous_close: float | None = None
    price_change: float | None = None
    price_change_percent: float | None = None
    day_high: float | None = None
    day_low: float | None = None
    volume: int | None = None
    market_cap: float | None = None
    market_data_timestamp: str | None = None
    is_delayed_or_historical: bool = True
    data_freshness_note: str
    provider: str
    retrieved_at: str
    source_url: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    validation_notes: list[str] = Field(default_factory=list)
    staleness: dict[str, Any] | None = None


class OHLCVPoint(BaseModel):
    date: str
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    volume: int | None = None


class TechnicalSeriesPoint(BaseModel):
    date: str
    close: float | None = None
    sma_20: float | None = None
    sma_50: float | None = None
    sma_200: float | None = None
    ema_12: float | None = None
    ema_26: float | None = None
    rsi_14: float | None = None
    macd: float | None = None
    macd_signal: float | None = None
    macd_histogram: float | None = None
    volume: int | None = None


class StockHistoryResponse(BaseModel):
    ticker: str
    period: str
    interval: str
    currency: str | None = None
    record_count: int
    ohlcv: list[OHLCVPoint]
    indicators: list[TechnicalSeriesPoint]
    provider: str
    retrieved_at: str
    market_data_timestamp: str | None = None
    source_url: str | None = None
    limitations: list[str] = Field(default_factory=list)
    validation_notes: list[str] = Field(default_factory=list)
    staleness: dict[str, Any] | None = None
    session_gap_analysis: dict[str, Any] | None = None


class FinancialPeriodRecord(BaseModel):
    period_end: str
    revenue: float | None = None
    net_income: float | None = None
    operating_income: float | None = None
    total_assets: float | None = None
    total_debt: float | None = None
    total_equity: float | None = None


class StockFinancialsResponse(BaseModel):
    ticker: str
    company_name: str | None = None
    currency: str | None = None
    market_cap: float | None = None
    pe_ratio: float | None = None
    pb_ratio: float | None = None
    roe: float | None = None
    roa: float | None = None
    profit_margin: float | None = None
    debt_to_equity: float | None = None
    current_ratio: float | None = None
    revenue: float | None = None
    net_income: float | None = None
    operating_cash_flow: float | None = None
    free_cash_flow: float | None = None
    total_debt: float | None = None
    total_assets: float | None = None
    total_equity: float | None = None
    revenue_growth_yoy: float | None = None
    net_income_growth_yoy: float | None = None
    earnings_per_share: float | None = None
    historical_periods: list[FinancialPeriodRecord] = Field(default_factory=list)
    peer_comparison: list[dict[str, Any]] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)
    provider: str
    retrieved_at: str
    source_url: str | None = None
