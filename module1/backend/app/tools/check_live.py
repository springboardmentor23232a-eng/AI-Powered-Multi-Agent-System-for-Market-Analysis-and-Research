"""Check every LIVE data source from YOUR machine:   python -m app.tools.check_live

Prints PASS / FAIL (with the reason) for each source, so you know what works before a demo. It ignores the provider
settings in .env and talks to the real servers: it needs internet, and SEC_USER_AGENT in .env for the SEC EDGAR check.
"""
import sys

from .. import announcements as an, live_search, market_data as md, news_data as nd, peers
from ..catalog import lookup
from ..config import settings
from .. import market_context as mc
from ..oauth import missing_settings


def _run(name, fn):
    try:
        detail = fn()
        print(f"  PASS  {name}: {detail}")
        return True
    except Exception as exc:  # report every failure, keep going
        print(f"  FAIL  {name}: {exc}")
        return False


def _search():
    found = live_search.search_live("reliance", limit=4)
    if found:
        return ", ".join(f"{s.ticker}/{s.market}" for s in found)
    import httpx
    raw = httpx.get(live_search.YAHOO_SEARCH, params={"q": "reliance", "quotesCount": 20, "newsCount": 0}, headers=live_search._HEADERS, timeout=8)
    quotes = raw.json().get("quotes") or []
    seen = "; ".join(f"{q.get('symbol')}/{q.get('exchange')}/{q.get('quoteType')}" for q in quotes[:6]) or "Yahoo returned no quotes"
    raise RuntimeError(f"nothing mapped to NSE/BSE/NASDAQ/NYSE. Yahoo HTTP {raw.status_code}; it returned: {seen}")


def main() -> int:
    settings.market_data_provider = "yahoo"
    aapl, tcs, rel = lookup("AAPL", "NASDAQ"), lookup("TCS", "NSE"), lookup("RELIANCE", "NSE")
    print("Live source check (this talks to the real servers)\n")
    ok = [
        _run("Yahoo prices, US (AAPL)", lambda: f"{len(md._yahoo_ohlcv(aapl, '3M').data)} daily bars"),
        _run("Yahoo prices, India (TCS.NS)", lambda: f"{len(md._yahoo_ohlcv(tcs, '3M').data)} daily bars"),
        _run("Yahoo financial statements (AAPL)", lambda: f"periods {md._yahoo_financials(aapl).data['periods']}"),
        _run("Yahoo news headlines (AAPL)", lambda: f"{len(nd._yahoo(aapl).data)} headlines"),
        _run("Yahoo stock search ('reliance')", _search),
        _run("Yahoo similar companies (AAPL)", lambda: ", ".join(peers.similar_symbols(aapl)) or (_ for _ in ()).throw(RuntimeError("none listed"))),
        _run("Live peer comparison (AAPL)", lambda: f"{(b := peers.live_peer_block(aapl, md._yahoo_financials(aapl).data))['count']} peers, median net margin {b['median']['net_margin']}"),
        _run("Market volatility index (VIX, India VIX)", lambda: "; ".join(f"{m}: {(c := mc.fetch_market_context(m))['index']} {c['value']} ({c['regime']})" for m in ("NASDAQ", "NSE"))),
        _run("SEC EDGAR filings (AAPL)", lambda: f"{len((f := an._edgar(aapl)).data)} filings, latest: {f.data[0].title if f.data else 'none in 180 days'}"),
        _run("BSE announcements (RELIANCE)", lambda: f"{len((f := an._bse(rel)).data)} announcements, latest: {f.data[0].title if f.data else 'none in 90 days'}"),
    ]
    print("\nGoogle login:", "credentials set (the browser round trip must be tried by hand)" if not missing_settings("google")
          else "NOT configured - set GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET in backend/.env")
    print(f"\n{sum(ok)} of {len(ok)} live checks passed.")
    return 0 if all(ok) else 1


if __name__ == "__main__":
    sys.exit(main())
