"""Yahoo Finance provider via the `yfinance` package.

Notes
- NSE symbols use the ".NS" suffix and BSE symbols ".BO" (RELIANCE.NS, RELIANCE.BO).
- Yahoo data is unofficial and can be incomplete, especially financial statements
  for Indian companies. Everything downstream must handle missing values.
"""

import hashlib
import inspect
import logging
import math
import re
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any, TypeVar

import pandas as pd
import yfinance as yf

from app.market_data.base import (
    BenchmarkHistory,
    CompanyProfile,
    FinancialStatements,
    NewsItem,
    PriceBar,
    PriceHistory,
    ProviderError,
    SearchResult,
    SourceInfo,
    Statement,
    TickerNotFoundError,
    content_hash,
    with_content_hash,
)
from app.market_data.fx import FxRate
from app.market_data.usage import count_cache_hit, count_external
from app.market_data.markets import (
    BENCHMARKS,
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


_TAG_RE = re.compile(r"<[^>]+>")
SUMMARY_MAX_CHARS = 600
# yfinance >= 0.2.5x accepts tab="news" | "press releases"; older versions only have Ticker.news
_NEWS_TABS = (("press releases", "press_release"), ("news", "news"))


def _parse_time(value: Any) -> datetime | None:
    """Yahoo gives ISO strings ("2026-12-08T15:42:46Z") or epoch seconds; returns UTC or None."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, OSError, OverflowError):
        return None
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = re.sub(r"\s+", " ", _TAG_RE.sub(" ", value)).strip()
    return cleaned or None


def parse_yahoo_news_item(
    raw: dict, content_type: str = "news", provider_name: str = PROVIDER_NAME
) -> NewsItem | None:
    """Parse one Yahoo news item in either format; None only if it has no title.
    A missing link or date stays None (flagged later as a data gap, never invented).

    New: {"id", "content": {"title", "summary", "pubDate", "provider": {"displayName"},
          "canonicalUrl": {"url"}, "clickThroughUrl": {"url"}, "contentType",
          "finance": {"stockTickers": [{"symbol"}]}}}
    Old: {"uuid", "title", "publisher", "link", "providerPublishTime", "relatedTickers"}
    """
    if not isinstance(raw, dict):
        return None
    content = raw.get("content")
    if isinstance(content, dict):
        if str(content.get("contentType", "")).upper() == "VIDEO":
            return None
        title = _text(content.get("title"))
        summary = _text(content.get("summary") or content.get("description"))
        published = _parse_time(content.get("pubDate") or content.get("displayTime"))
        provider = content.get("provider") or {}
        publisher = provider.get("displayName") if isinstance(provider, dict) else None
        url = next(
            (u["url"] for key in ("canonicalUrl", "clickThroughUrl")
             if isinstance(u := content.get(key), dict) and u.get("url")),
            None,
        )
        tickers = [t.get("symbol") for t in (content.get("finance") or {}).get("stockTickers") or [] if isinstance(t, dict)]
        raw_id = raw.get("id") or content.get("id")
    else:
        title = _text(raw.get("title"))
        summary = _text(raw.get("summary"))
        published = _parse_time(raw.get("providerPublishTime"))
        publisher = raw.get("publisher")
        url = raw.get("link")
        tickers = list(raw.get("relatedTickers") or [])
        raw_id = raw.get("uuid") or raw.get("id")
    if not title:
        return None
    item = NewsItem(
        id=str(raw_id or hashlib.sha1(f"{title}|{url}".encode("utf-8")).hexdigest()[:16]),
        title=title,
        publisher=publisher or None,
        url=url,
        published_at=published,
        summary=summary[:SUMMARY_MAX_CHARS] if summary else None,
        content_type=content_type,
        related_tickers=[str(t) for t in tickers if t],
        source=SourceInfo(
            provider=provider_name,
            source_type="press_release" if content_type == "press_release" else "news",
            title=title,
            url=url,
            published_at=published,
        ),
    )
    return with_content_hash(item)


INDEX_CACHE_SECONDS = 300  # market strip on the dashboard: about five minutes


class _TTLCache:
    def __init__(self, ttl_seconds: int):
        self.ttl = ttl_seconds
        self._data: dict[tuple, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def drop(self, key: tuple) -> None:
        with self._lock:
            self._data.pop(key, None)

    def get_or_set(self, key: tuple, fn: Callable[[], T], calls: int = 1) -> T:
        """`calls` = how many requests to Yahoo one miss makes (counted per research task, see app.market_data.usage)."""
        now = time.monotonic()
        with self._lock:
            hit = self._data.get(key)
            if hit and now - hit[0] < self.ttl:
                count_cache_hit()
                return hit[1]
        count_external(str(key[0]), calls)  # counted before the call: a failed request is still a request
        value = fn()
        with self._lock:
            self._data[key] = (now, value)
        return value


class YFinanceProvider:
    name = PROVIDER_NAME

    def __init__(self, cache_seconds: int = 900):
        self._cache = _TTLCache(cache_seconds)
        self._index_cache = _TTLCache(INDEX_CACHE_SECONDS)  # the dashboard's market strip: refreshed more often

    # ----- market indices (dashboard strip) -----
    def get_index_history(self, symbol: str, name: str, period: AnalysisPeriod) -> BenchmarkHistory:
        """Daily closes of a market index such as ^NSEI or ^BSESN (not a stock ticker, so no normalize_ticker)."""

        def fetch() -> pd.DataFrame:
            try:
                return yf.Ticker(symbol).history(period=YFINANCE_PERIODS[period], interval="1d", auto_adjust=False, actions=False)
            except Exception as exc:
                raise ProviderError(f"Index download failed for {symbol}: {exc}") from exc

        df = self._index_cache.get_or_set(("index", symbol, period.value), fetch)
        if df is None or df.empty:
            self._index_cache.drop(("index", symbol, period.value))  # do not keep an empty answer
            raise TickerNotFoundError(f"No price data for the {name} index ({symbol})")
        bars = [PriceBar(date=pd.Timestamp(idx).date().isoformat(), open=_clean(row.get("Open")), high=_clean(row.get("High")),
                         low=_clean(row.get("Low")), close=_clean(row.get("Close")), adj_close=_clean(row.get("Adj Close")),
                         volume=_clean(row.get("Volume")))
                for idx, row in df.iterrows()]
        market = Market.NSE if symbol in ("^NSEI", "^BSESN") else Market.NASDAQ
        return with_content_hash(BenchmarkHistory(
            market=market, name=name, symbol=symbol, period=period, bars=bars,
            source=SourceInfo(provider=self.name, source_type="benchmark_history", title=f"{name} index ({symbol}) daily prices ({period.value})",
                              url=f"https://finance.yahoo.com/quote/{symbol}/history"),
        ))

    # ----- search -----
    def search(self, query: str, market: Market | None = None, limit: int = 10) -> list[SearchResult]:
        query = (query or "").strip()
        if not query:
            return []
        try:
            def fetch():
                for attempt in (1, 2):  # Yahoo sometimes answers a search with nothing when it is busy: ask once more
                    found = yf.Search(query, max_results=20, news_count=0, lists_count=0, raise_errors=True).quotes
                    if found or attempt == 2:
                        return found
                    time.sleep(0.6)

            key = ("search", query.lower())
            quotes = self._cache.get_or_set(key, fetch)
            if not quotes:
                self._cache.drop(key)  # an empty answer is not remembered, so a later search can succeed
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

    # ----- benchmark index -----
    def get_benchmark_history(self, market: Market, period: AnalysisPeriod) -> BenchmarkHistory:
        symbol, name = BENCHMARKS[market]  # index symbols such as ^NSEI are not stock tickers, so no normalize_ticker

        def fetch() -> pd.DataFrame:
            try:
                return yf.Ticker(symbol).history(
                    period=YFINANCE_PERIODS[period], interval="1d", auto_adjust=False, actions=False
                )
            except Exception as exc:
                raise ProviderError(f"Index download failed for {symbol}: {exc}") from exc

        df = self._cache.get_or_set(("history", symbol, period.value), fetch)
        if df is None or df.empty:
            raise TickerNotFoundError(f"No price data for the {name} index ({symbol})")
        bars = [
            PriceBar(date=pd.Timestamp(idx).date().isoformat(), open=_clean(row.get("Open")), high=_clean(row.get("High")),
                     low=_clean(row.get("Low")), close=_clean(row.get("Close")), adj_close=_clean(row.get("Adj Close")),
                     volume=_clean(row.get("Volume")))
            for idx, row in df.iterrows()
        ]
        return with_content_hash(BenchmarkHistory(
            market=market, name=name, symbol=symbol, period=period, bars=bars,
            source=SourceInfo(provider=self.name, source_type="benchmark_history",
                              title=f"{name} index ({symbol}) daily prices ({period.value})",
                              url=f"https://finance.yahoo.com/quote/{symbol}/history"),
        ))

    # ----- exchange rates -----
    def get_fx_rate(self, base: str, quote: str, on: str | None = None) -> FxRate:
        """1 base = rate quote: Yahoo's daily close of the currency pair (e.g. USDINR=X) on the trading day `on`
        (ISO date), or the latest close when `on` is not given or has no rate yet."""
        base, quote = base.upper(), quote.upper()
        symbol = f"{base}{quote}=X"

        def fetch() -> pd.DataFrame:
            try:
                return yf.Ticker(symbol).history(period="1mo", interval="1d", auto_adjust=False, actions=False)
            except Exception as exc:
                raise ProviderError(f"Exchange rate download failed for {symbol}: {exc}") from exc

        df = self._cache.get_or_set(("fx", symbol), fetch)
        if df is None or df.empty:
            raise TickerNotFoundError(f"No exchange rate data for {symbol}")
        rows = [(pd.Timestamp(idx).date().isoformat(), _clean(row.get("Close"))) for idx, row in df.iterrows()]
        rows = [(d, v) for d, v in rows if v is not None and v > 0]
        if not rows:
            raise ProviderError(f"No valid closing rate for {symbol} in the last month")
        on_or_before = [r for r in rows if on is None or r[0] <= on]
        day, rate = (on_or_before or rows)[-1]
        return FxRate(base=base, quote=quote, rate=rate, date=day, symbol=symbol, provider="Yahoo Finance",
                      source=SourceInfo(provider=self.name, source_type="fx_rate",
                                        title=f"Exchange rate {base}/{quote} ({symbol}), daily close {day}",
                                        url=f"https://finance.yahoo.com/quote/{symbol}/history", data_as_of=day,
                                        content_hash=content_hash({"symbol": symbol, "date": day, "rate": rate})))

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
            count_external("history_metadata")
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
            exchange=info.get("fullExchangeName") or info.get("exchange"),
            employees=int(info["fullTimeEmployees"]) if isinstance(info.get("fullTimeEmployees"), (int, float)) else None,
            high_52w=_clean(info.get("fiftyTwoWeekHigh")),
            low_52w=_clean(info.get("fiftyTwoWeekLow")),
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

        income, balance, cash = self._cache.get_or_set(("financials", symbol), fetch, calls=3)  # three statements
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

    # ----- news and press releases -----
    MIN_TICKER_NEWS = 3  # fewer items than this (common for NSE/BSE) triggers the company-name search

    def _company_query(self, symbol: str, ticker: str) -> str:
        try:
            info = self._cache.get_or_set(("info", symbol), lambda: yf.Ticker(symbol).get_info() or {})
            return info.get("longName") or info.get("shortName") or ticker
        except Exception:
            return ticker

    def get_news(self, ticker: str, market: Market, limit: int = 20) -> list[NewsItem]:
        symbol = to_yahoo_symbol(ticker, market)
        limit = max(1, min(limit, 50))

        def fetch(tab: str) -> list[dict]:
            t = yf.Ticker(symbol)
            if "tab" in inspect.signature(t.get_news).parameters:
                return t.get_news(count=limit, tab=tab) or []
            return (t.news or [])[:limit] if tab == "news" else []

        items: list[NewsItem] = []
        errors: list[str] = []
        attempts = len(_NEWS_TABS)
        for tab, content_type in _NEWS_TABS:
            try:
                raw = self._cache.get_or_set(("news", symbol, tab, limit), lambda tab=tab: fetch(tab))
            except Exception as exc:  # network / rate limit / Yahoo format change
                errors.append(f"{tab}: {exc}")
                continue
            items += [i for r in raw if (i := parse_yahoo_news_item(r, content_type, self.name))]

        if len(items) < self.MIN_TICKER_NEWS:
            # Yahoo often has little under the ticker itself for Indian stocks; search by company name.
            # These items are only kept if the relevance filter finds them to be about the stock.
            query = self._company_query(symbol, ticker)
            attempts += 1
            try:
                raw = self._cache.get_or_set(
                    ("news-search", query.lower(), limit),
                    lambda: yf.Search(query, max_results=1, news_count=20, lists_count=0, raise_errors=True).news,
                )
                items += [i for r in raw or [] if (i := parse_yahoo_news_item(r, "news", self.name))]
            except Exception as exc:
                errors.append(f"search: {exc}")
        if len(errors) == attempts:  # every source failed, so this is an outage, not an empty result
            raise ProviderError(f"News download failed for {symbol}: {'; '.join(errors)}")

        seen: set[str] = set()
        unique: list[NewsItem] = []
        oldest = datetime.min.replace(tzinfo=timezone.utc)
        for i in sorted(items, key=lambda x: x.published_at or oldest, reverse=True):
            keys = {i.id, *([i.url] if i.url else [])}
            if not keys & seen:
                seen |= keys
                unique.append(i)
        return unique[:limit]
