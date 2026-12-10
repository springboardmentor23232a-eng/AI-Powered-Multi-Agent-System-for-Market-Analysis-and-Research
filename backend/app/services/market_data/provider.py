"""Where market data comes from.

`MarketDataProvider` describes what the rest of the app needs. `YahooFinanceProvider`
fills it using the yfinance library (free, no API key, covers NSE, BSE, NYSE and
Nasdaq). Tests use a fake provider with fixed data, so they never touch the network.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

import pandas as pd

logger = logging.getLogger(__name__)

PROVIDER_NAME = "Yahoo Finance (via yfinance)"

# Column names used everywhere after the provider layer.
OHLCV_COLUMNS = ["open", "high", "low", "close", "adj_close", "volume"]


class MarketDataError(Exception):
    """Base class for market data problems."""


class SymbolNotFoundError(MarketDataError):
    """The provider has no data for this symbol."""


class ProviderUnavailableError(MarketDataError):
    """The provider could not be reached or returned something unusable."""


@dataclass(frozen=True)
class SearchMatch:
    symbol: str  # provider symbol, e.g. RELIANCE.NS
    name: str
    exchange_code: str | None
    exchange_name: str | None
    quote_type: str | None


@dataclass(frozen=True)
class NewsItem:
    title: str
    summary: str
    publisher: str
    url: str
    published_at: datetime
    tickers: tuple[str, ...] = ()  # symbols the provider tagged the story with


class MarketDataProvider(Protocol):
    name: str

    def search(self, query: str, limit: int) -> list[SearchMatch]: ...

    def history(self, symbol: str, period: str) -> pd.DataFrame:
        """Daily bars, indexed by date, with the columns in OHLCV_COLUMNS."""
        ...

    def info(self, symbol: str) -> dict:
        """Company profile and provider-reported key statistics."""
        ...

    def statements(self, symbol: str) -> dict[str, pd.DataFrame]:
        """Annual statements: keys 'income', 'balance', 'cashflow'.

        Rows are line items, columns are fiscal year end dates (newest first).
        """
        ...

    def news(self, symbol: str, limit: int) -> list[NewsItem]:
        """Recent news stories about the symbol, newest first (Module 5)."""
        ...


class YahooFinanceProvider:
    name = PROVIDER_NAME

    def search(self, query: str, limit: int) -> list[SearchMatch]:
        import yfinance as yf

        try:
            result = yf.Search(query, max_results=limit, news_count=0, lists_count=0)
            quotes = result.quotes or []
        except Exception as exc:  # yfinance raises many different error types
            logger.warning("Yahoo search failed for %r: %s", query, exc)
            raise ProviderUnavailableError("Stock search is unavailable right now") from exc

        return [
            SearchMatch(
                symbol=q["symbol"],
                name=q.get("longname") or q.get("shortname") or q["symbol"],
                exchange_code=q.get("exchange"),
                exchange_name=q.get("exchDisp"),
                quote_type=q.get("quoteType"),
            )
            for q in quotes
            if q.get("symbol")
        ]

    def history(self, symbol: str, period: str) -> pd.DataFrame:
        import yfinance as yf

        try:
            raw = yf.Ticker(symbol).history(period=period, interval="1d", auto_adjust=False)
        except Exception as exc:
            logger.warning("Yahoo history failed for %s: %s", symbol, exc)
            raise ProviderUnavailableError("Price data is unavailable right now") from exc

        if raw is None or raw.empty:
            raise SymbolNotFoundError(f"No price data found for {symbol}")

        frame = raw.rename(
            columns={
                "Open": "open",
                "High": "high",
                "Low": "low",
                "Close": "close",
                "Adj Close": "adj_close",
                "Volume": "volume",
            }
        )
        for column in OHLCV_COLUMNS:
            if column not in frame.columns:
                frame[column] = pd.NA
        # Keep the trading date only; the exchange's time zone is already applied.
        frame.index = pd.DatetimeIndex(frame.index).tz_localize(None).normalize()
        frame.index.name = "date"
        return frame[OHLCV_COLUMNS]

    def info(self, symbol: str) -> dict:
        import yfinance as yf

        try:
            data = yf.Ticker(symbol).info or {}
        except Exception as exc:
            logger.warning("Yahoo info failed for %s: %s", symbol, exc)
            raise ProviderUnavailableError("Company information is unavailable right now") from exc

        # Yahoo returns a near-empty dict for unknown symbols.
        if not data.get("longName") and not data.get("shortName"):
            raise SymbolNotFoundError(f"No company information found for {symbol}")
        return data

    def statements(self, symbol: str) -> dict[str, pd.DataFrame]:
        import yfinance as yf

        try:
            ticker = yf.Ticker(symbol)
            return {
                "income": ticker.income_stmt,
                "balance": ticker.balance_sheet,
                "cashflow": ticker.cashflow,
            }
        except Exception as exc:
            logger.warning("Yahoo statements failed for %s: %s", symbol, exc)
            raise ProviderUnavailableError("Financial statements are unavailable right now") from exc

    def news(self, symbol: str, limit: int) -> list[NewsItem]:
        import yfinance as yf

        try:
            raw = yf.Ticker(symbol).get_news(count=limit) or []
        except Exception as exc:
            logger.warning("Yahoo news failed for %s: %s", symbol, exc)
            raise ProviderUnavailableError("News is unavailable right now") from exc

        items = []
        for entry in raw:
            content = entry.get("content") or {}
            title = (content.get("title") or "").strip()
            published = content.get("pubDate")
            # The original publisher's page is preferred over Yahoo's copy.
            url = (content.get("canonicalUrl") or {}).get("url") or (content.get("clickThroughUrl") or {}).get("url")
            if not title or not published or not url:
                continue  # an item without a title, date or link cannot be cited
            tickers = tuple(
                t.get("symbol") for t in ((content.get("finance") or {}).get("stockTickers") or []) if t.get("symbol")
            )
            items.append(NewsItem(
                title=title,
                summary=(content.get("summary") or "").strip(),
                publisher=(content.get("provider") or {}).get("displayName") or "Unknown publisher",
                url=url,
                published_at=datetime.fromisoformat(published.replace("Z", "+00:00")),
                tickers=tickers,
            ))
        return items
