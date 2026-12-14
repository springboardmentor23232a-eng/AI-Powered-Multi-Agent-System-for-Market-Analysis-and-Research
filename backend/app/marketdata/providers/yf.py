import time
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

from ..providers.base import MarketDataProvider, ProviderError, SymbolNotFound

PERIODS = {"1M": "1mo", "3M": "3mo", "6M": "6mo", "1Y": "1y", "5Y": "5y"}
STATEMENTS = {"income_statement": "income_stmt", "balance_sheet": "balance_sheet", "cash_flow": "cashflow"}


_CACHE: dict = {}
TTL = {"history": 120, "profile": 3600, "financials": 3600, "news": 300, "quote": 15}  # seconds: prices stay near real time, statements change rarely


def _cached(kind, key, fn):
    """Small in-memory cache with retries, so repeated agent runs are fast and a flaky response does not fail a run."""
    hit = _CACHE.get((kind, key))
    if hit and time.time() - hit[0] < TTL[kind]:
        return hit[1]
    last = None
    for attempt in range(3):
        try:
            val = fn()
            _CACHE[(kind, key)] = (time.time(), val)
            return val
        except SymbolNotFound:
            raise
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(0.6 * (attempt + 1))
    raise last


class YFinanceProvider(MarketDataProvider):
    name = "Yahoo Finance (yfinance)"
    kind = "yfinance"

    def history(self, symbol, period):
        try:
            raw = _cached("history", (symbol, period), lambda: yf.Ticker(symbol).history(period=PERIODS[period], auto_adjust=False))
        except Exception as e:
            raise ProviderError("Yahoo Finance could not be reached right now") from e
        if raw.empty:
            raise SymbolNotFound(f"Yahoo Finance has no price data for {symbol}")
        raw = raw.reset_index()
        dates = pd.to_datetime(raw.iloc[:, 0]).dt.tz_localize(None).dt.strftime("%Y-%m-%d")
        return pd.DataFrame({
            "date": dates, "open": raw["Open"], "high": raw["High"],
            "low": raw["Low"], "close": raw["Close"], "volume": raw["Volume"],
        })

    def profile(self, symbol):
        try:
            info = _cached("profile", symbol, lambda: yf.Ticker(symbol).get_info())
        except Exception as e:
            raise ProviderError("Company profile unavailable") from e
        fields = {
            "name": info.get("longName") or info.get("shortName"), "exchange": info.get("fullExchangeName") or info.get("exchange"),
            "currency": info.get("currency"), "country": info.get("country"), "sector": info.get("sector"),
            "industry": info.get("industry"), "website": info.get("website"), "summary": info.get("longBusinessSummary"),
            "employees": info.get("fullTimeEmployees"), "market_cap": info.get("marketCap"),
        }
        fields = {k: v for k, v in fields.items() if v not in (None, "")}
        return fields or None

    def financials(self, symbol):
        return _cached("financials", symbol, lambda: self._financials(symbol))

    def quote(self, symbol):
        """Latest traded price (delayed up to 15 minutes on Yahoo for some exchanges)."""
        def get():
            fi = yf.Ticker(symbol).fast_info
            g = lambda *k: next((fi[x] for x in k if x in fi and fi[x] is not None), None)  # noqa: E731
            price = g("last_price", "lastPrice")
            if price is None:
                raise ProviderError("No live quote")
            return {"price": float(price), "previous_close": g("previous_close", "previousClose"), "currency": g("currency"),
                    "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": "Yahoo Finance (live)"}
        return _cached("quote", symbol, get)

    def news(self, symbol):
        """Recent headlines from Yahoo Finance as dicts: title, url, source, published (UTC), text."""
        out = []
        for it in _cached("news", symbol, lambda: yf.Ticker(symbol).news or []):
            c = it.get("content") or it
            url = ((c.get("canonicalUrl") or c.get("clickThroughUrl") or {}).get("url")) or c.get("link") or ""
            pub = c.get("pubDate") or c.get("displayTime")
            if pub is None and c.get("providerPublishTime"):
                pub = datetime.fromtimestamp(c["providerPublishTime"], timezone.utc).isoformat()
            title = c.get("title")
            if title and pub:
                out.append({"title": title, "url": url, "published": pub, "text": c.get("summary") or c.get("description") or "",
                            "source": (c.get("provider") or {}).get("displayName") or c.get("publisher") or "Yahoo Finance"})
        return out

    def _financials(self, symbol):
        ticker = yf.Ticker(symbol)
        out = {}
        for key, attr in STATEMENTS.items():
            try:
                frame = getattr(ticker, attr)
            except Exception:
                continue
            if frame is None or frame.empty:
                continue
            out[key] = {
                str(col.date()): {str(item): float(v) for item, v in frame[col].items() if pd.notna(v)}
                for col in frame.columns
            }
        return out
