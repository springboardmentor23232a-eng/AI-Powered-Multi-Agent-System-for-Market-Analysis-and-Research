"""Yahoo Finance provider via the `yfinance` package.

Notes
- NSE symbols use the ".NS" suffix and BSE symbols ".BO" (RELIANCE.NS, RELIANCE.BO).
- Yahoo data is unofficial and can be incomplete, especially financial statements
  for Indian companies. Everything downstream must handle missing values.
"""

import logging
import math
import threading
import time
from collections.abc import Callable
from typing import Any, TypeVar

import pandas as pd
import yfinance as yf

from app.market_data.base import (
    CompanyProfile,
    FinancialStatements,
    PriceBar,
    PriceHistory,
    ProviderError,
    SearchResult,
    SourceInfo,
    Statement,
    TickerNotFoundError,
    with_content_hash,
)
from app.market_data.markets import (
    YAHOO_EXCHANGES,
    YFINANCE_PERIODS,
    AnalysisPeriod,
    Market,
    from_yahoo_symbol,
    normalize_ticker,
    to_yahoo_symbol,
)

log = logging.getLogger(__name__)
T = TypeVar("T")

PROVIDER_NAME = "Yahoo Finance (yfinance)"


def _clean(value: Any) -> float | None:
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def _frame_to_statement(df: pd.DataFrame | None) -> Statement:
    """yfinance statements: rows are line items, columns are period-end timestamps."""
    if df is None or df.empty:
        return {}
    out: Statement = {}
    for col in df.columns:
        period = pd.Timestamp(col).date().isoformat()
        out[period] = {str(item): _clean(df.at[item, col]) for item in df.index}
    return out


class _TTLCache:
    def __init__(self, ttl_seconds: int):
        self.ttl = ttl_seconds
        self._data: dict[tuple, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get_or_set(self, key: tuple, fn: Callable[[], T]) -> T:
        now = time.monotonic()
        with self._lock:
            hit = self._data.get(key)
            if hit and now - hit[0] < self.ttl:
                return hit[1]
        value = fn()
        with self._lock:
            self._data[key] = (now, value)
        return value


class YFinanceProvider:
    name = PROVIDER_NAME

    def __init__(self, cache_seconds: int = 900):
        self._cache = _TTLCache(cache_seconds)

    # ----- search -----
    def search(self, query: str, market: Market | None = None, limit: int = 10) -> list[SearchResult]:
        query = (query or "").strip()
        if not query:
            return []
        try:
            quotes = self._cache.get_or_set(
                ("search", query.lower()),
                lambda: yf.Search(query, max_results=20, news_count=0, lists_count=0, raise_errors=True).quotes,
            )
        except Exception as exc:  # network / rate limit
            raise ProviderError(f"Search failed: {exc}") from exc

        results: list[SearchResult] = []
        for q in quotes or []:
            if q.get("quoteType") != "EQUITY" or not q.get("symbol"):
                continue
            symbol = q["symbol"]
            base, suffix_market = from_yahoo_symbol(symbol)
            exch = (q.get("exchange") or "").upper()
            detected = suffix_market or next(
                (m for m in (Market.NASDAQ, Market.NYSE) if exch in YAHOO_EXCHANGES[m]), None
            )
            if detected is None or (market and detected != market):
                continue
            if "." in base and detected in (Market.NSE, Market.BSE):
                continue
            results.append(
                SearchResult(
                    ticker=base.replace("-", ".") if detected in (Market.NASDAQ, Market.NYSE) else base,
                    market=detected,
                    name=q.get("longname") or q.get("shortname") or base,
                    exchange=q.get("exchDisp") or exch or None,
                    provider_symbol=symbol,
                )
            )
            if len(results) >= limit:
                break
        return results

    # ----- prices -----
    def get_price_history(self, ticker: str, market: Market, period: AnalysisPeriod) -> PriceHistory:
        symbol = to_yahoo_symbol(ticker, market)

        def fetch() -> pd.DataFrame:
            try:
                return yf.Ticker(symbol).history(
                    period=YFINANCE_PERIODS[period], interval="1d", auto_adjust=False, actions=False
                )
            except Exception as exc:
                raise ProviderError(f"Price download failed for {symbol}: {exc}") from exc

        df = self._cache.get_or_set(("history", symbol, period.value), fetch)
        if df is None or df.empty:
            raise TickerNotFoundError(f"No price data for {symbol} ({market.value})")

        bars = [
            PriceBar(
                date=pd.Timestamp(idx).date().isoformat(),
                open=_clean(row.get("Open")),
                high=_clean(row.get("High")),
                low=_clean(row.get("Low")),
                close=_clean(row.get("Close")),
                adj_close=_clean(row.get("Adj Close")),
                volume=_clean(row.get("Volume")),
            )
            for idx, row in df.iterrows()
        ]
        currency = None
        try:
            currency = (yf.Ticker(symbol).history_metadata or {}).get("currency")
        except Exception:  # metadata is optional
            pass
        return with_content_hash(PriceHistory(
            ticker=normalize_ticker(ticker, market),
            market=market,
            provider_symbol=symbol,
            period=period,
            currency=currency,
            bars=bars,
            source=SourceInfo(
                provider=self.name,
                source_type="price_history",
                title=f"{symbol} daily OHLCV ({period.value})",
                url=f"https://finance.yahoo.com/quote/{symbol}/history",
            ),
        ))

    # ----- profile -----
    def get_profile(self, ticker: str, market: Market) -> CompanyProfile:
        symbol = to_yahoo_symbol(ticker, market)

        def fetch() -> dict:
            try:
                return yf.Ticker(symbol).get_info() or {}
            except Exception as exc:
                raise ProviderError(f"Profile download failed for {symbol}: {exc}") from exc

        info = self._cache.get_or_set(("info", symbol), fetch)
        name = info.get("longName") or info.get("shortName")
        if not name:
            raise TickerNotFoundError(f"No company profile for {symbol} ({market.value})")
        return with_content_hash(CompanyProfile(
            ticker=normalize_ticker(ticker, market),
            market=market,
            provider_symbol=symbol,
            name=name,
            sector=info.get("sector"),
            industry=info.get("industry"),
            country=info.get("country"),
            website=info.get("website"),
            description=info.get("longBusinessSummary"),
            currency=info.get("currency"),
            financial_currency=info.get("financialCurrency"),
            current_price=_clean(info.get("currentPrice") or info.get("regularMarketPrice")),
            market_cap=_clean(info.get("marketCap")),
            shares_outstanding=_clean(info.get("sharesOutstanding")),
            exchange=info.get("exchange"),
            source=SourceInfo(
                provider=self.name,
                source_type="company_profile",
                title=f"{name} ({symbol}) company profile",
                url=f"https://finance.yahoo.com/quote/{symbol}/profile",
            ),
        ))

    # ----- financial statements -----
    def get_financials(self, ticker: str, market: Market) -> FinancialStatements:
        symbol = to_yahoo_symbol(ticker, market)

        def fetch() -> tuple[Statement, Statement, Statement]:
            try:
                t = yf.Ticker(symbol)
                return (
                    _frame_to_statement(t.income_stmt),
                    _frame_to_statement(t.balance_sheet),
                    _frame_to_statement(t.cashflow),
                )
            except Exception as exc:
                raise ProviderError(f"Financial statements download failed for {symbol}: {exc}") from exc

        income, balance, cash = self._cache.get_or_set(("financials", symbol), fetch)
        if not income and not balance:
            raise TickerNotFoundError(f"No financial statements for {symbol} ({market.value})")
        return with_content_hash(FinancialStatements(
            ticker=normalize_ticker(ticker, market),
            market=market,
            provider_symbol=symbol,
            income_statement=income,
            balance_sheet=balance,
            cash_flow=cash,
            source=SourceInfo(
                provider=self.name,
                source_type="financial_statements",
                title=f"{symbol} annual financial statements",
                url=f"https://finance.yahoo.com/quote/{symbol}/financials",
            ),
        ))
