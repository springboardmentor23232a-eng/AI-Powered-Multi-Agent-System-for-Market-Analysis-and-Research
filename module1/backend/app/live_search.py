"""Live company search (Yahoo Finance) for stocks that are not in the built-in list in catalog.py.

Used only when MARKET_DATA_PROVIDER=yahoo. Search is a convenience: if Yahoo cannot be reached the caller still gets the
built-in matches (errors are logged, not raised). Results are cached in memory for ten minutes.
`resolve()` turns an exact ticker typed by the user into a Stock so research can start for any listed company.
"""
import logging
import time

import httpx

from .catalog import MARKET_INFO, Stock, ticker_format_ok
from .config import settings

log = logging.getLogger(__name__)
YAHOO_SEARCH = "https://query2.finance.yahoo.com/v1/finance/search"
_HEADERS = {"User-Agent": "Mozilla/5.0"}
TTL = 600
# Yahoo exchange codes / display names -> our markets (unlisted exchanges are ignored)
EXCHANGES = {"NSI": "NSE", "NSE": "NSE", "BSE": "BSE", "BOM": "BSE", "NMS": "NASDAQ", "NGM": "NASDAQ", "NCM": "NASDAQ",
             "NASDAQ": "NASDAQ", "NYQ": "NYSE", "NYSE": "NYSE", "BOMBAY": "BSE"}
_cache: dict[tuple, tuple[float, list[Stock]]] = {}


def enabled() -> bool:
    return settings.market_data_provider == "yahoo"


def _to_stock(q: dict) -> Stock | None:
    if (q.get("quoteType") or "").upper() != "EQUITY":
        return None
    symbol = str(q.get("symbol") or "").upper()
    market = ("NSE" if symbol.endswith(".NS") else "BSE" if symbol.endswith(".BO") else
              EXCHANGES.get(str(q.get("exchange") or "").upper()) or EXCHANGES.get(str(q.get("exchDisp") or "").upper()))
    if not market or not symbol:
        return None
    suffix = MARKET_INFO[market]["suffix"]
    if suffix:
        if not symbol.endswith(suffix):
            return None
        symbol = symbol[: -len(suffix)]
    name = (q.get("longname") or q.get("shortname") or symbol).strip()
    return Stock(symbol, name, market) if ticker_format_ok(market, symbol) else None


def search_live(q: str, market: str | None = None, limit: int = 10) -> list[Stock]:
    q = q.strip()
    if not q or not enabled():
        return []
    key = (q.upper(), market)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1][:limit]
    try:
        r = httpx.get(YAHOO_SEARCH, params={"q": q, "quotesCount": 20, "newsCount": 0}, headers=_HEADERS, timeout=8)
        r.raise_for_status()
        quotes = r.json().get("quotes") or []
    except Exception as exc:
        log.warning("Live stock search failed for %r: %s", q, exc)
        return []
    found, seen = [], set()
    for item in quotes:
        s = _to_stock(item)
        if s and (market is None or s.market == market) and (s.ticker, s.market) not in seen:
            seen.add((s.ticker, s.market))
            found.append(s)
    _cache[key] = (time.time(), found)
    return found[:limit]


def resolve(ticker: str, market: str) -> Stock | None:
    """An exact ticker on one market -> Stock, or None if Yahoo does not list it (or cannot be reached)."""
    if not enabled() or market not in MARKET_INFO:
        return None
    ticker = ticker.strip().upper()
    if not ticker_format_ok(market, ticker):
        return None
    return next((s for s in search_live(ticker, market, 20) if s.ticker == ticker), None)
