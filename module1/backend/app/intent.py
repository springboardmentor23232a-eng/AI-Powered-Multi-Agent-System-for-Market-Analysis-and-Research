"""Understands a free-text research request ("analyse Reliance risk over 1 year") - the first duty of the Supervisor.

Deliberately RULE-BASED (no LLM): it only recognises the supported stocks, markets and periods, and it tells the user exactly what it
understood and what it assumed. When it cannot decide (unknown company, two companies, an ambiguous name) it says so and asks - it
never guesses a stock. The result only fills the form; the user still confirms before any research starts.
"""
import re

from . import catalog

PERIODS = [  # most specific first
    ("5Y", r"\b(5\s*(y|yr|yrs|year|years)|five\s+years?|long[- ]term)\b"),
    ("1Y", r"\b(1\s*(y|yr|year)|one\s+year|12\s*(m|months?)|last\s+year|past\s+year|annual|yearly)\b"),
    ("6M", r"\b(6\s*(m|mo|months?)|six\s+months?|half[- ]year)\b"),
    ("3M", r"\b(3\s*(m|mo|months?)|three\s+months?|quarter|quarterly)\b"),
    ("1M", r"\b(1\s*(m|mo|month)|one\s+month|30\s*days?|last\s+month|past\s+month|short[- ]term)\b"),
]
MARKETS = [
    ("NASDAQ", r"\bnasdaq\b"), ("NYSE", r"\b(nyse|new\s+york\s+stock\s+exchange)\b"),
    ("NSE", r"\b(nse|national\s+stock\s+exchange|indian?|india)\b"), ("BSE", r"\b(bse|bombay)\b"),
]
FOCUS = {"fundamental": r"\b(fundamental|financials?|profit|revenue|earnings|debt|ratio)", "technical": r"\b(technical|chart|trend|rsi|macd|support|resistance)",
         "news": r"\b(news|sentiment|headline|announcement)", "risk": r"\b(risk|volatility|drawdown)"}
STOP = {"analyse", "analyze", "analysis", "research", "report", "stock", "share", "shares", "of", "for", "the", "on", "about", "me", "give", "show",
        "please", "and", "with", "over", "in", "last", "past", "a", "an", "to", "company", "its", "is", "how", "risky", "risk", "what",
        "news", "chart", "trend", "financials", "fundamental", "technical", "sentiment", "year", "years", "month", "months", "quarter"}
NAME_NOISE = {"inc", "inc.", "corporation", "corp", "ltd", "ltd.", "limited", "co", "company", "the", "of", "and", "&", "plc", "class", "(class", "a)",
              "industries", "india", "group", "systems", "technologies", "bank", "motors"}


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9&]+", s.lower())


def _name_keys(name: str) -> list[str]:
    ws = [w for w in _words(name) if w not in NAME_NOISE and len(w) >= 3]
    return ws or _words(name)


def _pick_period(low: str):
    for code, pat in PERIODS:
        if re.search(pat, low):
            return code
    return None


def _pick_market(low: str):
    hits = [code for code, pat in MARKETS if re.search(pat, low)]
    return hits[0] if len(hits) == 1 else None


def _candidates(text: str, low: str) -> list[catalog.Stock]:
    """Distinct (ticker) matches by ticker symbol first, then by company name."""
    found: dict[str, list[catalog.Stock]] = {}
    tokens = re.findall(r"[A-Za-z0-9&\-\.]+", text)
    for tok in tokens:
        up = tok.upper().strip(".-")
        lw = tok.lower()
        if not up or lw in STOP or (len(up) < 2 and tok != up):          # 'a', 'v' are words; 'V' typed in capitals may be Visa
            continue
        if len(up) <= 2 and tok != up:                                      # 2-letter tickers (LT) must be typed in capitals
            continue
        hits = [s for s in catalog.CATALOG if s.ticker == up]
        if hits:
            found.setdefault(up, []).extend(hits)
    if not found:                                                           # company names ("reliance", "apple", "state bank")
        wset = set(_words(text))
        for s in catalog.CATALOG:
            keys = _name_keys(s.name)
            if keys and all(k in wset for k in keys[:2]) or (keys and keys[0] in wset and len(keys[0]) >= 4 and keys[0] not in STOP):
                found.setdefault(s.ticker, []).append(s)
    out = []
    for ticker, stocks in found.items():
        out.append(stocks)
    return out


def understand(text: str, default_market: str | None = None, default_period: str | None = None) -> dict:
    text = (text or "").strip()[:300]
    low = text.lower()
    res = {"text": text, "understood": False, "ticker": None, "company": None, "market": None, "period": None, "focus": [],
           "assumptions": [], "message": "", "candidates": []}
    if not text:
        res["message"] = "Type what you want researched, e.g. 'analyse Reliance risk over 1 year' or 'AAPL 6 months'."
        return res
    res["focus"] = [k for k, pat in FOCUS.items() if re.search(pat, low)]
    groups = _candidates(text, low)
    market_hint = _pick_market(low)
    if not groups:
        res["message"] = ("I could not find a supported company or ticker in that. Name a company from the list (search box) or type its ticker, "
                          "for example 'TCS' or 'Apple'.")
        return res
    if len(groups) > 1:
        res["candidates"] = [{"ticker": g[0].ticker, "company": g[0].name, "markets": sorted({s.market for s in g})} for g in groups[:6]]
        res["message"] = ("That mentions more than one company (" + ", ".join(c["company"] for c in res["candidates"][:4]) +
                          "). One research task covers one stock - tell me which one.")
        return res
    stocks = groups[0]
    markets = sorted({s.market for s in stocks})
    market = market_hint if market_hint in markets else None
    if market is None:
        if len(markets) == 1:
            market = markets[0]
        else:                                                   # same company on NSE and BSE
            pref = default_market if default_market in markets else ("NSE" if "NSE" in markets else markets[0])
            market = pref
            res["assumptions"].append(f"{stocks[0].name} is listed on {' and '.join(markets)}; I assumed {market}.")
    elif market_hint and market_hint not in markets:
        res["assumptions"].append(f"{stocks[0].name} is not listed on {market_hint} in the supported list; I used {markets[0]}.")
        market = markets[0]
    stock = next(s for s in stocks if s.market == market)
    period = _pick_period(low)
    if period is None:
        period = default_period or "1Y"
        res["assumptions"].append(f"No period was given; I assumed {catalog.PERIOD_INFO[period]['label']}.")
    res.update(understood=True, ticker=stock.ticker, company=stock.name, market=stock.market, period=period)
    focus = res["focus"]
    res["message"] = (f"I understood: research {stock.name} ({stock.ticker}, {stock.market}) over {catalog.PERIOD_INFO[period]['label']}."
                      + (f" You mentioned {', '.join(focus)}; the report always covers all four analyses, so those sections are in it." if focus else ""))
    return res
