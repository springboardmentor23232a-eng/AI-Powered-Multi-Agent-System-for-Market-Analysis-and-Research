"""Provider-independent market data types.

Every piece of data carries a `SourceInfo` so the research workflow can store
where it came from and when it was retrieved.
"""

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

from app.market_data.markets import AnalysisPeriod, Market


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ProviderError(Exception):
    """The data provider failed (network, rate limit, unexpected response)."""


class TickerNotFoundError(ProviderError):
    """The provider has no data for this symbol on this market."""


class SourceInfo(BaseModel):
    provider: str
    source_type: str  # price_history | company_profile | financial_statements | search
    title: str
    url: str | None = None
    retrieved_at: datetime = Field(default_factory=utcnow)
    content_hash: str | None = None  # SHA-256 of the data this source describes
    published_at: datetime | None = None  # when the source itself was published (news, press releases)
    data_as_of: str | None = None  # ISO date the data covers up to: last price bar, latest statement period


class SearchResult(BaseModel):
    ticker: str  # base symbol without exchange suffix
    market: Market
    name: str
    exchange: str | None = None
    provider_symbol: str


class PriceBar(BaseModel):
    date: str  # ISO date (YYYY-MM-DD)
    open: float | None
    high: float | None
    low: float | None
    close: float | None
    adj_close: float | None = None
    volume: float | None


class PriceHistory(BaseModel):
    ticker: str
    market: Market
    provider_symbol: str
    period: AnalysisPeriod
    currency: str | None = None
    bars: list[PriceBar]
    source: SourceInfo


class BenchmarkHistory(BaseModel):
    """Daily closes of the market index a stock is compared with (beta, volatility vs the market)."""

    market: Market
    name: str  # e.g. "NIFTY 50"
    symbol: str
    period: AnalysisPeriod
    bars: list[PriceBar]
    note: str | None = None  # e.g. "equal-weight average of the dataset's stocks, not the official index"
    source: SourceInfo


class CompanyProfile(BaseModel):
    ticker: str
    market: Market
    provider_symbol: str
    name: str
    sector: str | None = None
    industry: str | None = None
    country: str | None = None
    website: str | None = None
    description: str | None = None
    currency: str | None = None  # trading currency
    financial_currency: str | None = None  # currency of the financial statements
    current_price: float | None = None
    market_cap: float | None = None
    shares_outstanding: float | None = None
    exchange: str | None = None
    employees: int | None = None  # full-time employees, as the provider reports them
    high_52w: float | None = None  # provider's 52-week high / low (intraday)
    low_52w: float | None = None
    source: SourceInfo


# statement[period_end ISO date][line item] = value
Statement = dict[str, dict[str, float | None]]


class FinancialStatements(BaseModel):
    ticker: str
    market: Market
    provider_symbol: str
    currency: str | None = None
    income_statement: Statement = {}
    balance_sheet: Statement = {}
    cash_flow: Statement = {}
    source: SourceInfo


class NewsItem(BaseModel):
    """One news article or press release. url and published_at can be missing in Yahoo's data; such items
    are kept (the agent flags them as data gaps) and are never given a made-up link or date."""

    id: str
    title: str
    publisher: str | None = None
    url: str | None = None
    published_at: datetime | None = None  # UTC
    summary: str | None = None
    content_type: Literal["news", "press_release"] = "news"
    related_tickers: list[str] = []
    source: SourceInfo


class MarketDataProvider(Protocol):
    name: str

    def search(self, query: str, market: Market | None = None, limit: int = 10) -> list[SearchResult]: ...

    def get_price_history(self, ticker: str, market: Market, period: AnalysisPeriod) -> PriceHistory: ...

    def get_profile(self, ticker: str, market: Market) -> CompanyProfile: ...

    def get_financials(self, ticker: str, market: Market) -> FinancialStatements: ...

    def get_news(self, ticker: str, market: Market, limit: int = 20) -> list[NewsItem]: ...

    def get_benchmark_history(self, market: Market, period: AnalysisPeriod) -> "BenchmarkHistory": ...


def content_hash(data: Any) -> str:
    """Stable SHA-256 of JSON-serialisable data, used to fingerprint stored sources."""
    if isinstance(data, BaseModel):
        data = data.model_dump(mode="json", exclude={"source"})
    payload = json.dumps(data, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def with_content_hash(model: "PriceHistory | BenchmarkHistory | CompanyProfile | FinancialStatements | NewsItem"):
    """Fingerprint the data (excluding its source metadata) and store the hash on its source."""
    model.source.content_hash = content_hash(model)
    if isinstance(model, (PriceHistory, BenchmarkHistory)) and model.bars:
        model.source.data_as_of = max(b.date for b in model.bars)
    elif isinstance(model, FinancialStatements):
        periods = {*model.income_statement, *model.balance_sheet, *model.cash_flow}
        if periods:
            model.source.data_as_of = max(periods)
    return model
