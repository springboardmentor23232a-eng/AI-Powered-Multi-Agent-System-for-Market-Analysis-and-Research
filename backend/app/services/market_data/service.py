"""Market data service: the one place the rest of the app asks for market data.

It adds four things on top of the raw provider:
  * translation between (ticker, market) and provider symbols,
  * validation of price data (see validation.py),
  * a source + retrieval timestamp on every response,
  * a short in-memory cache so repeated requests do not hammer the provider.
"""

import threading
import time
from datetime import UTC, datetime, timedelta

import pandas as pd

from app.models.enums import AnalysisPeriod, Market
from app.schemas.market import (
    CompanyProfile,
    DataQualityReport,
    DataSource,
    FinancialStatements,
    PriceBar,
    PriceHistory,
    StockSearchResult,
)
from app.services.market_data import statements as stmt
from app.services.market_data.provider import MarketDataProvider, NewsItem, SymbolNotFoundError
from app.services.market_data.symbols import (
    BENCHMARK,
    MARKET_CURRENCY,
    PERIOD_DAYS,
    YAHOO_PERIOD,
    from_yahoo_symbol,
    market_from_exchange,
    to_yahoo_symbol,
    yahoo_quote_url,
)
from app.services.market_data.validation import validate_ohlcv

SEARCH_RESULT_LIMIT = 10


def expected_trading_days(period: AnalysisPeriod) -> int:
    """About 252 trading days per 365 calendar days on all four exchanges."""
    return int(PERIOD_DAYS[period] * 252 / 365)


def _smallest_period_covering(days: int) -> str:
    """Pick the shortest provider period that contains `days` calendar days."""
    for period, period_days in sorted(PERIOD_DAYS.items(), key=lambda item: item[1]):
        if period_days >= days:
            return YAHOO_PERIOD[period]
    return "10y"


class _TTLCache:
    def __init__(self, seconds: int):
        self.seconds = seconds
        self._data: dict = {}
        self._lock = threading.Lock()

    def get_or_load(self, key, loader):
        if self.seconds <= 0:
            return loader()
        now = time.monotonic()
        with self._lock:
            hit = self._data.get(key)
            if hit and hit[0] > now:
                return hit[1]
        value = loader()  # outside the lock so slow downloads do not block other keys
        with self._lock:
            self._data[key] = (now + self.seconds, value)
        return value

    def clear(self):
        with self._lock:
            self._data.clear()


class MarketDataService:
    def __init__(self, provider: MarketDataProvider, cache_seconds: int = 900):
        self.provider = provider
        self.cache = _TTLCache(cache_seconds)

    # ---------- helpers ----------

    def _source(self, ticker: str, market: Market, retrieved_at: datetime, note: str | None = None) -> DataSource:
        return DataSource(
            provider=self.provider.name,
            url=yahoo_quote_url(ticker, market),
            retrieved_at=retrieved_at,
            note=note,
        )

    def _download(self, kind: str, symbol: str, loader):
        """Cached provider call. Returns (value, time it was actually fetched)."""

        def load():
            return loader(), datetime.now(UTC)

        return self.cache.get_or_load((kind, symbol), load)

    # ---------- search ----------

    def search(self, query: str, market: Market | None = None) -> list[StockSearchResult]:
        query = query.strip()
        if not query:
            return []
        matches, _ = self._download(
            "search", query.lower(), lambda: self.provider.search(query, SEARCH_RESULT_LIMIT * 2)
        )

        results: list[StockSearchResult] = []
        seen = set()
        for match in matches:
            if match.quote_type and match.quote_type.upper() != "EQUITY":
                continue  # skip indices, funds, currencies
            match_market = market_from_exchange(match.exchange_code)
            if match_market is None or (market and match_market != market):
                continue
            ticker = from_yahoo_symbol(match.symbol)
            if (ticker, match_market) in seen:
                continue
            seen.add((ticker, match_market))
            results.append(
                StockSearchResult(
                    ticker=ticker, market=match_market, name=match.name, exchange=match.exchange_name
                )
            )
        return results[:SEARCH_RESULT_LIMIT]

    def symbol_exists(self, ticker: str, market: Market) -> bool:
        try:
            self.get_history_frame(ticker, market, AnalysisPeriod.ONE_MONTH)
        except SymbolNotFoundError:
            return False
        return True

    # ---------- prices ----------

    def get_history_frame(
        self, ticker: str, market: Market, period: AnalysisPeriod, extra_days: int = 0
    ) -> tuple[pd.DataFrame, DataQualityReport, DataSource]:
        """Validated daily prices for `period`, plus `extra_days` of earlier history.

        Agents use `extra_days` to warm up indicators (a 200-day average needs
        200 days of data before the first value exists).
        """
        symbol = to_yahoo_symbol(ticker, market)
        days_needed = PERIOD_DAYS[period] + extra_days
        provider_period = _smallest_period_covering(days_needed)

        raw, retrieved_at = self._download(
            f"history:{provider_period}", symbol, lambda: self.provider.history(symbol, provider_period)
        )
        clean, report = validate_ohlcv(raw, expected_rows=expected_trading_days(period))
        if not report.usable:
            raise SymbolNotFoundError(f"No usable price data for {ticker} on {market}")

        if extra_days and not clean.empty:
            start = clean.index[-1] - timedelta(days=days_needed)
            clean = clean[clean.index >= start]
        return clean, report, self._source(ticker, market, retrieved_at)

    def get_benchmark_frame(self, market: Market, period: AnalysisPeriod) -> tuple[pd.DataFrame, str, str, DataSource]:
        """Validated daily prices of the market index used as the benchmark (Module 6).

        Returns (frame, index symbol, index name, source).
        """
        symbol, name = BENCHMARK[market]
        provider_period = YAHOO_PERIOD[period]
        raw, retrieved_at = self._download(
            f"history:{provider_period}", symbol, lambda: self.provider.history(symbol, provider_period)
        )
        clean, report = validate_ohlcv(raw)
        if not report.usable:
            raise SymbolNotFoundError(f"No usable data for the {name} index")
        source = DataSource(provider=self.provider.name, url=f"https://finance.yahoo.com/quote/{symbol}",
                            retrieved_at=retrieved_at, note=f"{name} index, used as the benchmark")
        return clean, symbol, name, source

    def get_price_history(self, ticker: str, market: Market, period: AnalysisPeriod) -> PriceHistory:
        frame, report, source = self.get_history_frame(ticker, market, period)
        bars = [
            PriceBar(
                date=index.date(),
                open=round(float(row.open), 4),
                high=round(float(row.high), 4),
                low=round(float(row.low), 4),
                close=round(float(row.close), 4),
                adj_close=None if pd.isna(row.adj_close) else round(float(row.adj_close), 4),
                volume=int(row.volume),
            )
            for index, row in frame.iterrows()
        ]
        return PriceHistory(
            ticker=ticker,
            market=market,
            currency=MARKET_CURRENCY[market],
            period=period,
            bars=bars,
            quality=report,
            source=source,
        )

    def get_fx_rate(self, from_currency: str, to_currency: str) -> tuple[float, DataSource]:
        """Latest exchange rate: 1 unit of `from_currency` in `to_currency` (e.g. USD -> INR)."""
        if from_currency == to_currency:
            return 1.0, DataSource(provider=self.provider.name, retrieved_at=datetime.now(UTC), note="same currency")
        symbol = f"{from_currency}{to_currency}=X"  # Yahoo's currency pair symbols, e.g. USDINR=X
        raw, retrieved_at = self._download("history:1mo", symbol, lambda: self.provider.history(symbol, "1mo"))
        closes = pd.to_numeric(raw["close"], errors="coerce").dropna()
        closes = closes[closes > 0]
        if closes.empty:
            raise SymbolNotFoundError(f"No exchange rate found for {from_currency}/{to_currency}")
        source = DataSource(
            provider=self.provider.name,
            url=f"https://finance.yahoo.com/quote/{symbol}",
            retrieved_at=retrieved_at,
            note=f"{from_currency}/{to_currency} exchange rate of {closes.index[-1].date()}",
        )
        return float(closes.iloc[-1]), source

    # ---------- news (Module 5) ----------

    def get_news(self, ticker: str, market: Market, limit: int = 25) -> tuple[list[NewsItem], DataSource]:
        """Recent stories from the provider's news feed for this stock, newest first."""
        symbol = to_yahoo_symbol(ticker, market)
        items, retrieved_at = self._download("news", symbol, lambda: self.provider.news(symbol, limit))
        source = DataSource(
            provider=f"{self.provider.name} news feed",
            url=f"https://finance.yahoo.com/quote/{symbol}/news",
            retrieved_at=retrieved_at,
            note="Each article links to its original publisher",
        )
        return sorted(items, key=lambda item: item.published_at, reverse=True), source

    # ---------- company information ----------

    def get_info(self, ticker: str, market: Market) -> tuple[dict, datetime]:
        symbol = to_yahoo_symbol(ticker, market)
        return self._download("info", symbol, lambda: self.provider.info(symbol))

    def get_profile(self, ticker: str, market: Market) -> CompanyProfile:
        info, retrieved_at = self.get_info(ticker, market)
        employees = info.get("fullTimeEmployees")
        return CompanyProfile(
            ticker=ticker,
            market=market,
            name=info.get("longName") or info.get("shortName") or ticker,
            exchange=info.get("fullExchangeName") or market.value,
            sector=info.get("sector"),
            industry=info.get("industry"),
            country=info.get("country"),
            currency=info.get("currency") or MARKET_CURRENCY[market],
            website=info.get("website"),
            description=info.get("longBusinessSummary"),
            employees=int(employees) if employees else None,
            market_cap=info.get("marketCap"),
            source=self._source(ticker, market, retrieved_at),
        )

    def get_financials(self, ticker: str, market: Market) -> FinancialStatements:
        symbol = to_yahoo_symbol(ticker, market)
        raw, retrieved_at = self._download("statements", symbol, lambda: self.provider.statements(symbol))

        income, missing_income = stmt.normalise_statement(raw.get("income"), stmt.INCOME_ITEMS)
        balance, missing_balance = stmt.normalise_statement(raw.get("balance"), stmt.BALANCE_ITEMS)
        cash_flow, missing_cash = stmt.normalise_statement(raw.get("cashflow"), stmt.CASH_FLOW_ITEMS)
        if not (income.items or balance.items or cash_flow.items):
            raise SymbolNotFoundError(f"No financial statements found for {ticker} on {market}")

        try:
            currency = self.get_info(ticker, market)[0].get("financialCurrency")
        except Exception:  # the statements are still useful without the currency label
            currency = None

        return FinancialStatements(
            ticker=ticker,
            market=market,
            currency=currency or MARKET_CURRENCY[market],
            income_statement=income,
            balance_sheet=balance,
            cash_flow=cash_flow,
            missing_items=missing_income + missing_balance + missing_cash,
            source=self._source(ticker, market, retrieved_at, note="Annual statements as reported to the provider"),
        )
