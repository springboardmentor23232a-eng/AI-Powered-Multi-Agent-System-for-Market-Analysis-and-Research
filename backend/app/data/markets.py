"""Market registry for supported and planned stock exchanges.

Defines exchange properties, trading hours, news locale, universe, and support status.
"""
from typing import Any

from app.data.universe import SECTOR_BY_TICKER, UNIVERSE

NASDAQ_UNIVERSE: dict[str, str] = {
    "AAPL": "Apple Inc.",
    "MSFT": "Microsoft Corporation",
    "NVDA": "NVIDIA Corporation",
    "AMZN": "Amazon.com, Inc.",
    "GOOGL": "Alphabet Inc.",
    "META": "Meta Platforms, Inc.",
    "TSLA": "Tesla, Inc.",
    "AVGO": "Broadcom Inc.",
    "COST": "Costco Wholesale Corporation",
    "NFLX": "Netflix, Inc.",
}

NASDAQ_SECTORS: dict[str, str] = {
    "AAPL": "Technology",
    "MSFT": "Technology",
    "NVDA": "Technology",
    "AMZN": "Consumer Cyclical",
    "GOOGL": "Communication Services",
    "META": "Communication Services",
    "TSLA": "Consumer Cyclical",
    "AVGO": "Technology",
    "COST": "Consumer Defensive",
    "NFLX": "Communication Services",
}

NYSE_UNIVERSE: dict[str, str] = {
    "JPM": "JPMorgan Chase & Co.",
    "V": "Visa Inc.",
    "JNJ": "Johnson & Johnson",
    "PG": "The Procter & Gamble Company",
    "MA": "Mastercard Incorporated",
    "UNH": "UnitedHealth Group Incorporated",
    "HD": "The Home Depot, Inc.",
    "BAC": "Bank of America Corporation",
    "XOM": "ExxonMobil Holdings Corporation",
}

NYSE_SECTORS: dict[str, str] = {
    "JPM": "Financial Services",
    "V": "Financial Services",
    "JNJ": "Healthcare",
    "PG": "Consumer Defensive",
    "MA": "Financial Services",
    "UNH": "Healthcare",
    "HD": "Consumer Cyclical",
    "BAC": "Financial Services",
    "XOM": "Energy",
}

BSE_UNIVERSE: dict[str, str] = {
    "TATASTEEL": "Tata Steel Limited",
    "HCLTECH": "HCL Technologies Limited",
    "TECHM": "Tech Mahindra Limited",
    "M&M": "Mahindra & Mahindra Limited",
    "BAJAJ-AUTO": "Bajaj Auto Limited",
    "HAL": "Hindustan Aeronautics Limited",
    "BEL": "Bharat Electronics Limited",
    "DMART": "Avenue Supermarts Limited",
    "TRENT": "Trent Limited",
    "JSWSTEEL": "JSW Steel Limited",
    "NTPC": "NTPC Limited",
    "ONGC": "Oil and Natural Gas Corporation Limited",
    "RELIANCE": "Reliance Industries Limited",
    "TCS": "Tata Consultancy Services Limited",
}

BSE_SECTORS: dict[str, str] = {
    "TATASTEEL": "Basic Materials",
    "HCLTECH": "Technology",
    "TECHM": "Technology",
    "M&M": "Consumer Cyclical",
    "BAJAJ-AUTO": "Consumer Cyclical",
    "HAL": "Industrials",
    "BEL": "Industrials",
    "DMART": "Consumer Defensive",
    "TRENT": "Consumer Cyclical",
    "JSWSTEEL": "Basic Materials",
    "NTPC": "Utilities",
    "ONGC": "Energy",
    "RELIANCE": "Energy",
    "TCS": "Technology",
}

MARKET_REGISTRY: dict[str, dict[str, Any]] = {
    "NSE": {
        "code": "NSE",
        "name": "National Stock Exchange of India",
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "close_time": "15:30",
        "close_buffer_minutes": 30,
        "yahoo_suffix": ".NS",
        "status": "supported",
        "tickers_count": len(UNIVERSE),
        "reason": None,
        "news_locale": {"hl": "en-IN", "gl": "IN", "ceid": "IN:en", "query_label": "NSE stock"},
        "universe": UNIVERSE,
        "sector_map": SECTOR_BY_TICKER,
    },
    "BSE": {
        "code": "BSE",
        "name": "Bombay Stock Exchange",
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "close_time": "15:30",
        "close_buffer_minutes": 30,
        "yahoo_suffix": ".BO",
        "status": "supported",
        "tickers_count": len(BSE_UNIVERSE),
        "reason": None,
        "news_locale": {"hl": "en-IN", "gl": "IN", "ceid": "IN:en", "query_label": "BSE stock"},
        "universe": BSE_UNIVERSE,
        "sector_map": BSE_SECTORS,
    },
    "NASDAQ": {
        "code": "NASDAQ",
        "name": "Nasdaq Stock Market",
        "currency": "USD",
        "timezone": "America/New_York",
        "close_time": "16:00",
        "close_buffer_minutes": 30,
        "yahoo_suffix": "",
        "status": "supported",
        "tickers_count": len(NASDAQ_UNIVERSE),
        "reason": None,
        "news_locale": {"hl": "en-US", "gl": "US", "ceid": "US:en", "query_label": "NASDAQ stock"},
        "universe": NASDAQ_UNIVERSE,
        "sector_map": NASDAQ_SECTORS,
    },
    "NYSE": {
        "code": "NYSE",
        "name": "New York Stock Exchange",
        "currency": "USD",
        "timezone": "America/New_York",
        "close_time": "16:00",
        "close_buffer_minutes": 30,
        "yahoo_suffix": "",
        "status": "supported",
        "tickers_count": len(NYSE_UNIVERSE),
        "reason": None,
        "news_locale": {"hl": "en-US", "gl": "US", "ceid": "US:en", "query_label": "NYSE stock"},
        "universe": NYSE_UNIVERSE,
        "sector_map": NYSE_SECTORS,
    },
}

_PUBLIC_FIELDS = (
    "code", "name", "currency", "timezone", "close_time",
    "close_buffer_minutes", "yahoo_suffix", "status", "tickers_count", "reason",
)


def get_all_markets() -> list[dict[str, Any]]:
    return [{k: m[k] for k in _PUBLIC_FIELDS} for m in MARKET_REGISTRY.values()]


def get_market(code: str) -> dict[str, Any] | None:
    return MARKET_REGISTRY.get(code.upper())


def supported_market_codes() -> tuple[str, ...]:
    return tuple(k for k, v in MARKET_REGISTRY.items() if v["status"] == "supported")


def get_market_universe(code: str) -> dict[str, str]:
    m = get_market(code)
    return m["universe"] if m else UNIVERSE


def get_market_sectors(code: str) -> dict[str, str]:
    m = get_market(code)
    return m["sector_map"] if m else SECTOR_BY_TICKER


def search_market_universe(query: str, market: str = "NSE", limit: int = 10) -> list[dict]:
    q = query.strip().lower()
    if not q:
        return []
    m = get_market(market)
    code = m["code"] if m else "NSE"
    univ = get_market_universe(code)
    hits = [
        {"ticker": t, "name": n, "market": code, "exchange": code}
        for t, n in univ.items()
        if q in t.lower() or q in n.lower()
    ]
    hits.sort(key=lambda h: (not h["ticker"].lower().startswith(q), h["ticker"]))
    return hits[:limit]

