"""Market-wide context for the Risk agent (the spec's "other sources: sector/industry data, economic indicators").

Fetches the market's fear gauge (CBOE VIX for US stocks, India VIX for NSE/BSE) from Yahoo Finance. It is CONTEXT only: it is
shown next to the stock's own risk metrics and never changes the risk level. If it cannot be fetched the Risk agent says so;
nothing is estimated. Not used with MARKET_DATA_PROVIDER=demo (there is no real market to describe).
"""
from datetime import datetime, timezone

import httpx

from .config import settings
from .market_data import YAHOO_CHART, _HEADERS

INDEX = {"NASDAQ": ("^VIX", "CBOE VIX"), "NYSE": ("^VIX", "CBOE VIX"), "NSE": ("^INDIAVIX", "India VIX"), "BSE": ("^INDIAVIX", "India VIX")}


class MarketContextError(Exception):
    pass


def regime(value: float) -> str:
    return "calm" if value < 15 else "normal" if value < 25 else "elevated" if value < 35 else "very high"


def fetch_market_context(market: str) -> dict | None:
    """None when not applicable (demo mode / unknown market). Raises MarketContextError when the live fetch fails."""
    if settings.market_data_provider == "demo" or market not in INDEX:
        return None
    symbol, name = INDEX[market]
    try:
        r = httpx.get(YAHOO_CHART.format(symbol=symbol), params={"range": "3mo", "interval": "1d"}, headers=_HEADERS, timeout=10)
        r.raise_for_status()
        res = r.json()["chart"]["result"][0]
        closes = [c for c in res["indicators"]["quote"][0]["close"] if c is not None]
        stamps = [t for t, c in zip(res["timestamp"], res["indicators"]["quote"][0]["close"]) if c is not None]
        if len(closes) < 5:
            raise ValueError("too few readings")
    except Exception as exc:
        raise MarketContextError(f"{name} could not be fetched ({exc.__class__.__name__}).") from exc
    last = closes[-1]
    avg = sum(closes) / len(closes)
    return {"index": name, "symbol": symbol, "value": round(last, 2), "average_3m": round(avg, 2), "regime": regime(last),
            "as_of": datetime.fromtimestamp(stamps[-1], timezone.utc).date().isoformat(),
            "url": f"https://finance.yahoo.com/quote/{symbol}"}
