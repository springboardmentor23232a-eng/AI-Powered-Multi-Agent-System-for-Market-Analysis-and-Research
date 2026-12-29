"""Sector peers from live data (Yahoo Finance).

Yahoo's "similar companies" list gives comparable symbols; each peer's annual financials come from the same provider as the
company's own, so the comparison is like-for-like. Result has the same shape as the dataset peer block used by the Fundamental
and Risk agents: {"category", "year", "count", "company", "median", "members"}.
Failure raises PeerError; the Fundamental agent turns that into a limitation (peers are never estimated).
"""
import statistics
from concurrent.futures import ThreadPoolExecutor

import httpx

from .catalog import MARKET_INFO, Stock, provider_symbol, ticker_format_ok
from .market_data import fetch_financials

YAHOO_SIMILAR = "https://query2.finance.yahoo.com/v6/finance/recommendationsbysymbol/{symbol}"
_HEADERS = {"User-Agent": "Mozilla/5.0"}
MAX_PEERS = 5
MIN_PEERS = 2
KEYS = ("net_margin", "roe", "debt_to_equity")


class PeerError(Exception):
    pass


def latest_stats(fin: dict) -> tuple[dict, str | None]:
    """Net margin, ROE and debt-to-equity for the newest period that has both revenue and net income.

    Yahoo often returns a half-empty newest column (a year that is not reported yet), so the last column is skipped
    when it lacks those two numbers. Ratios that cannot be computed stay None; nothing is estimated."""
    periods = fin.get("periods") or []

    def g(stmt, key, i):
        v = (fin.get(stmt, {}).get(key) or [])
        return v[i] if i < len(v) else None
    for i in range(len(periods) - 1, -1, -1):
        rev, ni = g("income_statement", "total_revenue", i), g("income_statement", "net_income", i)
        if rev is None or ni is None:
            continue
        eq, debt = g("balance_sheet", "stockholders_equity", i), g("balance_sheet", "total_debt", i)
        return ({"net_margin": ni / rev if rev > 0 else None,
                 "roe": ni / eq if eq and eq > 0 else None,
                 "debt_to_equity": debt / eq if eq and eq > 0 and debt is not None else None}, periods[i])
    return {k: None for k in KEYS}, None


def similar_symbols(stock: Stock) -> list[str]:
    symbol = provider_symbol(stock)
    suffix = MARKET_INFO[stock.market]["suffix"]
    try:
        r = httpx.get(YAHOO_SIMILAR.format(symbol=symbol), headers=_HEADERS, timeout=10)
        r.raise_for_status()
        rec = r.json()["finance"]["result"][0]["recommendedSymbols"]
    except Exception as exc:
        raise PeerError(f"Could not get similar companies for {symbol} from Yahoo Finance: {exc}") from exc
    out = []
    for item in rec:
        sym = str(item.get("symbol") or "").upper()
        if suffix and not sym.endswith(suffix):
            continue
        if not suffix and "." in sym:
            continue
        t = sym[: -len(suffix)] if suffix else sym
        if t and t != stock.ticker and ticker_format_ok(stock.market, t) and t not in out:
            out.append(t)
    return out[:MAX_PEERS]


def live_peer_block(stock: Stock, fin: dict) -> dict:
    me, latest = latest_stats(fin)
    if latest is None:
        raise PeerError("The company's own latest financials are missing, so there is nothing to compare.")
    tickers = similar_symbols(stock)
    if not tickers:
        raise PeerError("Yahoo Finance lists no similar companies on this market.")

    def one(t: str):
        try:
            return t, latest_stats(fetch_financials(Stock(t, t, stock.market)).data)[0]
        except Exception:   # one failing peer (network, no statements) must not sink the comparison
            return t, None
    with ThreadPoolExecutor(max_workers=MAX_PEERS) as pool:
        rows = [r for r in pool.map(one, tickers) if r[1] is not None]
    rows = [(t, s) for t, s in rows if any(v is not None for v in s.values())]
    if len(rows) < MIN_PEERS:
        raise PeerError(f"Only {len(rows)} similar company(ies) had usable financials (at least {MIN_PEERS} are needed).")
    median = {k: (statistics.median(v) if (v := [s[k] for _, s in rows if s[k] is not None]) else None) for k in KEYS}
    year = int(latest[:4]) if latest[:4].isdigit() else 0
    return {"category": "Yahoo Finance similar companies", "year": year, "count": len(rows), "company": me, "median": median,
            "members": [{"company": t, **s} for t, s in sorted(rows)]}
