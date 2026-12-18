"""Feature 1: understand the user's research request (rule-based, no LLM).

A free-text request such as "Analyse Infosys vs TCS, focus on risk, last 1 year" and the structured form both end up as the
same ParsedRequest. The parser never guesses: if a company matches several listings it returns the choices, and anything it
could not use is listed under `not_understood`.
"""

import math
import re

from app.market_data.base import MarketDataProvider, SearchResult
from app.market_data.markets import AnalysisPeriod, InvalidTickerError, Market, normalize_ticker
from app.supervisor.types import ANALYSES, MAX_COMPANIES, Choice, ParsedRequest, ParseOutcome, PeerRef

MAX_PEERS_IN_REQUEST = MAX_COMPANIES - 1  # a comparison has at most four companies: the subject and three others
MAX_CHOICES = 8
PERIOD_TOLERANCE = 0.15  # a requested length within 15% of a supported period counts as that period
SUPPORTED_MONTHS = {1: AnalysisPeriod.ONE_MONTH, 3: AnalysisPeriod.THREE_MONTHS, 6: AnalysisPeriod.SIX_MONTHS,
                    12: AnalysisPeriod.ONE_YEAR, 60: AnalysisPeriod.FIVE_YEARS}
PERIOD_NAMES = {"1M": "1 month", "3M": "3 months", "6M": "6 months", "1Y": "1 year", "5Y": "5 years"}
DAYS_PER_MONTH = 30.44
US_MARKETS = (Market.NASDAQ, Market.NYSE)

FOCUS_KEYWORDS: dict[str, list[str]] = {
    "technical": [r"technicals?", r"technical analysis", r"rsi", r"macd", r"moving averages?", r"sma", r"ema", r"bollinger",
                  r"momentum", r"charts?", r"trends?", r"indicators?"],
    "fundamental": [r"fundamentals?", r"valuation", r"p/e(?: ratio)?", r"pe ratio", r"debt", r"revenue", r"profit(?:s|ability)?",
                    r"earnings", r"financials?", r"balance sheet", r"margins?", r"roe", r"cash flow", r"dividends?"],
    "news": [r"news", r"sentiment", r"headlines?", r"press releases?", r"announcements?"],
    "risk": [r"risks?", r"risky", r"volatility", r"drawdowns?", r"scenarios?", r"var", r"beta", r"downside"],
}
_FULL_WORDS = re.compile(r"\b(?:full|complete|comprehensive|overall|everything|all[- ]round)(?:\s+(?:analysis|research|picture|report))?\b", re.I)

# words that can sit around a company name in a request but are not part of it (trimmed from both ends only)
_FILLER = set("""please can you could i want to id i'd like would analyse analyze analysis research study look looking at show me tell about
give how is are what check review evaluate assess report on of for the a an stock stocks share shares company over in with and only just
focus focusing focused do does doing performing perform its it s my run full complete detailed quick some info information data latest
current recent vs versus compare comparison against also plus then whats what's hows how's using use during within across last past
previous from by""".split())
_SUFFIX_WORDS = {"inc", "incorporated", "corp", "corporation", "ltd", "limited", "plc", "co", "company", "holdings", "group", "the",
                 "ag", "sa", "nv", "llc", "lp", "com", "pvt", "private"}

_NUM_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "nine": 9, "twelve": 12}
_LEAD = r"(?:\b(?:over|for|in|during|within|across)\s+)?(?:\bthe\s+)?(?:\b(?:last|past|previous)\s+)?"
_PERIOD_LONG = re.compile(_LEAD + r"\b(\d+(?:\.\d+)?|an?|one|two|three|four|five|six|nine|twelve)[\s-]*"
                          r"(days?|weeks?|wks?|months?|mos?|years?|yrs?)\b", re.I)
_PERIOD_SHORT = re.compile(_LEAD + r"\b(\d+)\s?([dwmy])\b", re.I)
_PERIOD_LAST = re.compile(r"(?:\b(?:over|for|in|during)\s+)?(?:\bthe\s+)?\b(?:last|past|previous)\s+(year|quarter|month|week)\b", re.I)
_PERIOD_HALF = re.compile(r"(?:\b(?:over|for|in|during)\s+)?(?:\bthe\s+)?(?:\b(?:last|past)\s+)?\bhalf[\s-]?(?:a[\s-]?)?year\b", re.I)
_PERIOD_QUARTER = re.compile(r"(?:\b(?:over|for|in|during)\s+)?(?:\bthe\s+)?(?:\b(?:last|past)\s+)?\b(?:a\s+)?quarter\b", re.I)

_SYMBOL_SUFFIX = re.compile(r"\b([A-Za-z0-9&\-]{1,15})\.(NS|BO)\b", re.I)
_MARKET_WORD = re.compile(r"(?:\b(?:on|in|at|from|listed on)\s+)?(?:\bthe\s+)?\b(NSE|BSE|NASDAQ|NYSE)\b", re.I)
_INDIA = re.compile(r"(?:\b(?:in|on|from)\s+)?(?:\bthe\s+)?\b(?:india|indian)\b(?:\s+(?:market|markets|stock|stocks|exchange|shares))?", re.I)
_US_UPPER = re.compile(r"(?:\b(?:in|on|from)\s+)?(?:\bthe\s+)?\b(?:US|USA|U\.S\.A?\.?)(?=\W|$)(?:\s+(?:market|markets|stock|stocks|exchange|shares))?")
_US_WORDS = re.compile(r"(?:\b(?:in|on|from)\s+)?(?:\bthe\s+)?\b(?:american|united states|wall street)\b|\bus\s+(?:market|markets|stock|stocks|shares)\b", re.I)

_COMPARE_AB = re.compile(r"\bcompare\s+(?!(?:with|to|against)\b)(.+?)\s+(?:with|to|and|against)\s+", re.I)
_PEER_CLAUSE = re.compile(
    r"(?:,?\s*)\b(?:vs\.?|versus|compared?\s+(?:with|to)|against)\s+(.+?)"
    r"(?=,|;|\.(?:\s|$)|\s+(?:focus(?:ing)?|over|for|during|in|last|past|within|using|please|on|with)\b|$)", re.I)


class ProviderSearchError(Exception):
    """The provider's search failed (network etc.); the router answers 502."""


# ------------------------------------------------------------------ small helpers
def _norm_name(name: str) -> str:
    words = re.sub(r"[^a-z0-9& ]+", " ", name.lower()).split()
    return " ".join(w for w in words if w not in _SUFFIX_WORDS)


def _trim_fillers(text: str) -> str:
    tokens = [t.strip(",;:!?()\"'") for t in text.split()]
    tokens = [t for t in tokens if t and t not in (",", ";")]

    def is_filler(t: str) -> bool:
        return t.lower().strip(".") in _FILLER or t in ("-", "&") or not re.search(r"[A-Za-z0-9]", t)

    while tokens and is_filler(tokens[0]):
        tokens.pop(0)
    while tokens and is_filler(tokens[-1]):
        tokens.pop()
    return " ".join(tokens).strip(" .")


def _closest_period(months: float) -> tuple[AnalysisPeriod, bool]:
    best_m = min(SUPPORTED_MONTHS, key=lambda m: abs(math.log(max(months, 0.05) / m)))
    return SUPPORTED_MONTHS[best_m], abs(months - best_m) / best_m <= PERIOD_TOLERANCE


def _extract_period(work: str) -> tuple[str, AnalysisPeriod | None, str | None, str | None]:
    """(text without the period phrase, period, matched phrase, assumption note)."""
    months: float | None = None
    m = _PERIOD_HALF.search(work)  # first: the general pattern would read "a year" out of "half a year"
    if m:
        months = 6.0
    if months is None:
        m = _PERIOD_LONG.search(work)
        if m:
            raw, unit = m.group(1).lower(), m.group(2).lower()
            n = float(raw) if raw[0].isdigit() else _NUM_WORDS[raw]
            per_unit = 1.0 if unit.startswith("mo") else 12.0 if unit.startswith("y") else 7 / DAYS_PER_MONTH if unit.startswith("w") else 1 / DAYS_PER_MONTH
            months = n * per_unit
    if months is None:
        m = _PERIOD_SHORT.search(work)
        if m:
            months = float(m.group(1)) * {"m": 1.0, "y": 12.0, "w": 7 / DAYS_PER_MONTH, "d": 1 / DAYS_PER_MONTH}[m.group(2).lower()]
    if months is None:
        m = _PERIOD_QUARTER.search(work)
        if m:
            months = 3.0
    if months is None:
        m = _PERIOD_LAST.search(work)
        if m:
            months = {"year": 12.0, "quarter": 3.0, "month": 1.0, "week": 7 / DAYS_PER_MONTH}[m.group(1).lower()]
    if m is None or months is None:
        return work, None, None, None
    period, exact = _closest_period(months)
    phrase = m.group(0).strip()
    note = None if exact else (f"'{phrase.strip(' ,')}' is not a supported length; used the closest supported period, "
                               f"{PERIOD_NAMES[period.value]} ({period.value})")
    return (work[: m.start()] + " " + work[m.end():]), period, phrase, note


def _extract_market(work: str) -> tuple[str, Market | None, bool, str | None]:
    """(text, explicit market, US group requested, note). 'India' means NSE; 'US' means NASDAQ or NYSE."""
    m = _MARKET_WORD.search(work)
    if m:
        return (work[: m.start()] + " " + work[m.end():]), Market(m.group(1).upper()), False, None
    m = _INDIA.search(work)
    if m:
        return (work[: m.start()] + " " + work[m.end():]), Market.NSE, False, "'India' was read as the NSE (say BSE if you meant that)"
    for rx in (_US_UPPER, _US_WORDS):
        m = rx.search(work)
        if m:
            return (work[: m.start()] + " " + work[m.end():]), None, True, None
    return work, None, False, None


def _extract_focus(work: str) -> tuple[str, list[str], bool]:
    """(text without keywords, focus areas in canonical order, user asked for a full analysis explicitly)."""
    found: set[str] = set()
    for area, words in FOCUS_KEYWORDS.items():
        rx = re.compile(r"\b(?:" + "|".join(words) + r")\b", re.I)
        if rx.search(work):
            found.add(area)
            work = rx.sub(" ", work)
    explicit_full = bool(_FULL_WORDS.search(work))
    work = _FULL_WORDS.sub(" ", work)
    work = re.sub(r"\b(?:with\s+(?:a\s+)?)?(?:focus(?:ing|ed)?|especially|mainly|particularly)(?:\s+(?:on|upon))?\b", " ", work, flags=re.I)
    return work, [a for a in ANALYSES if a in found], explicit_full


def _display_period(p: str) -> str:
    return f"{PERIOD_NAMES[p]} ({p})"


# ------------------------------------------------------------------ resolving names
def _search(provider: MarketDataProvider, query: str, market: Market | None) -> list[SearchResult]:
    try:
        results = provider.search(query, market=market, limit=10)
    except Exception as exc:  # network / rate limit
        raise ProviderSearchError(f"Company search failed: {exc}") from exc
    seen, out = set(), []
    for r in results:
        key = (r.ticker, r.market)
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def _pick(results: list[SearchResult], query: str) -> tuple[SearchResult | None, list[SearchResult]]:
    """One result when the match is clear, otherwise None plus the choices to show."""
    if not results:
        return None, []
    sym = re.sub(r"\s+", "", query).upper()
    exact = [r for r in results if r.ticker.upper() == sym]
    if len(exact) == 1:
        return exact[0], []
    if len(exact) > 1:  # the same symbol on several exchanges
        return None, exact
    nq = _norm_name(query)
    named = [r for r in results if _norm_name(r.name) == nq]
    if len(named) == 1:
        return named[0], []
    if len(results) == 1:
        return results[0], []
    return None, results


def _to_choice(r: SearchResult) -> Choice:
    return Choice(ticker=r.ticker, market=r.market.value, name=r.name, exchange=r.exchange)


def _company_key(r: SearchResult) -> tuple[str, str]:
    return r.ticker.upper(), _norm_name(r.name)


def _resolve_company(provider, query: str, market: Market | None, us: bool, pref_market: Market):
    """(picked, choices, note, also_listed). Searches the stated market, else every market (or the US ones for "US").

    The same company listed on several exchanges (Infosys on NSE, BSE and NYSE) is one company: the listing on the user's
    saved market is used (else the first) and the other listings are returned in also_listed. Only different companies
    ("Reliance Industries", "Reliance Power", ...) give choices."""
    note, also = None, []
    if market is not None:
        results = _search(provider, query, market)
        picked, choices = _pick(results, query)
        return picked, [_to_choice(r) for r in choices[:MAX_CHOICES]], note, also
    results = _search(provider, query, None)
    if us:
        results = [r for r in results if r.market in US_MARKETS]
    mine = [r for r in results if r.market == pref_market]
    pool = mine or results  # prefer the user's market; look elsewhere only when it has no match at all
    sym = re.sub(r"\s+", "", query).upper()
    nq = _norm_name(query)
    exact = [r for r in pool if r.ticker.upper() == sym] or [r for r in pool if _norm_name(r.name) == nq]
    exact = exact or (results if len({_company_key(r) for r in results}) == 1 else [])  # all hits are one company
    if exact and len({_company_key(r) for r in exact}) == 1:  # one company, maybe on several exchanges
        picked = next((r for r in exact if r.market == pref_market), exact[0])
        key = _company_key(picked)
        also = sorted((r for r in results if _company_key(r) == key and r.market != picked.market), key=lambda r: r.market.value)
        if picked.market == pref_market and not us:
            note = f"Market not stated: used your saved market ({pref_market.value})"
        elif not us:
            note = f"Market not stated and {picked.name} is not listed on your saved market ({pref_market.value}): used {picked.market.value}"
        return picked, [], note, also
    if len(results) == 1:
        return results[0], [], note, also
    ordered = sorted(results, key=lambda r: r.market != pref_market)
    return None, [_to_choice(r) for r in ordered[:MAX_CHOICES]], None, also


def _name_for(provider, ticker: str, market: Market) -> str | None:
    try:
        for r in _search(provider, ticker, market):
            if r.ticker.upper() == ticker.upper() and r.market == market:
                return r.name
    except ProviderSearchError:
        pass
    return None


_TICKER_LIKE = re.compile(r"^[A-Za-z0-9&\-]{2,15}$")


def _ticker_tokens(text: str) -> list[str]:
    """Words of `text` (fillers dropped) that could be a ticker symbol: 2-15 letters, digits, & or -."""
    out = []
    for t in text.split():
        t = t.strip(",;:!?()\"'.")
        if t.lower() in _FILLER or not _TICKER_LIKE.match(t) or not re.search(r"[A-Za-z]", t):
            continue
        out.append(t)
    return out


def _find_by_ticker_token(provider, text: str, market: Market):
    """Fallback when a whole phrase finds nothing: try each ticker-like word and accept only an EXACT ticker match on `market`."""
    for tok in _ticker_tokens(text):
        for r in _search(provider, tok, market):
            if r.market == market and r.ticker.upper() == tok.upper():
                return r
    return None


def _split_names(text: str) -> list[str]:
    return [p.strip(" .") for p in re.split(r",|&|\band\b|\bor\b|\bplus\b", text, flags=re.I) if p.strip(" .")]


# ------------------------------------------------------------------ public API
def parse_request(text: str, provider: MarketDataProvider, pref_market: str, pref_period: str, experience_level: str = "beginner",
                  override_ticker: str | None = None, override_market: str | None = None) -> ParseOutcome:
    """Understand a free-text request. override_ticker / override_market come from the user picking one of the choices."""
    original = re.sub(r"(?<=\w)[’']s\b", "", " ".join((text or "").split()))  # "Infosys's" -> "Infosys"
    parsed = ParsedRequest(source="text", request_text=original or None, experience_level=experience_level)
    if not original:
        return ParseOutcome(status="not_understood", parsed=parsed, message="The request is empty. Try: \"Analyse Infosys over the last year\".")
    work = original

    # 'compare A with B' -> 'A vs B'
    work = _COMPARE_AB.sub(lambda m: f"{m.group(1)} vs ", work, count=1)

    # peers
    peer_texts: list[str] = []
    peer_period: tuple = (None, None, None)
    m = _PEER_CLAUSE.search(work)
    if m:
        # 'TCS vs INFY 3 months': the period sits inside the peer clause, so take it out before reading peer names
        clause, p_period, p_phrase, p_note = _extract_period(m.group(1))
        peer_period = (p_period, p_phrase, p_note)
        peer_texts = _split_names(clause)
        work = work[: m.start()] + " " + work[m.end():]

    # ticker written with an exchange suffix, e.g. INFY.NS
    suffix_market: Market | None = None
    m = _SYMBOL_SUFFIX.search(work)
    if m:
        suffix_market = Market.NSE if m.group(2).upper() == "NS" else Market.BSE
        work = work[: m.start()] + f" {m.group(1)} " + work[m.end():]

    work, period, period_phrase, period_note = _extract_period(work)
    if period is None and peer_period[0] is not None:
        period, period_phrase, period_note = peer_period
    work, market, us, market_note = _extract_market(work)
    work, focus, explicit_full = _extract_focus(work)
    market = market or suffix_market
    query = _trim_fillers(work)

    # ---- period
    if period is not None:
        parsed.period = period.value
        parsed.understood.append(f"Period: {_display_period(period.value)}")
        if period_note:
            parsed.assumptions.append(period_note)
    else:
        parsed.period = pref_period
        parsed.assumptions.append(f"Period not stated: used your saved period ({_display_period(pref_period)})")

    # ---- focus
    if focus and not explicit_full:
        parsed.focus, parsed.full_analysis = focus, False
        parsed.understood.append("Focus: " + ", ".join(focus) + " (only the agents this needs are run)")
    else:
        parsed.focus, parsed.full_analysis = [], True
        parsed.assumptions.append("No focus area named: running the full analysis (technical, fundamental, news and risk)")

    # ---- company
    pref = Market(pref_market)
    picked, choices, note, also = None, [], None, []
    if override_ticker:
        try:
            mk = Market(override_market) if override_market else (market or pref)
            sym = normalize_ticker(override_ticker, mk)
        except (InvalidTickerError, ValueError) as exc:
            parsed.not_understood.append(f"The selected company could not be used: {exc}")
            return ParseOutcome(status="not_understood", parsed=parsed, message=str(exc))
        parsed.ticker, parsed.market = sym, mk.value
        parsed.company_name = _name_for(provider, sym, mk)
    else:
        if not query:
            parsed.not_understood.append("No company or ticker found in the request")
            return ParseOutcome(status="not_understood", parsed=parsed,
                                message="I could not find a company or ticker in that request. Try a name like \"Infosys\" or a ticker like \"INFY\".")
        picked, choices, note, also = _resolve_company(provider, query, market, us, pref)
        if picked is None and not choices and re.search(r"\s(?:and|&)\s|,", query):  # "Infosys and TCS": first is the subject, the rest peers
            names = _split_names(query)
            if len(names) >= 2:
                picked, choices, note, also = _resolve_company(provider, names[0], market, us, pref)
                if picked or choices:
                    peer_texts = names[1:] + peer_texts
                    parsed.assumptions.append(f"Several companies named without 'vs': '{names[0]}' is the subject and the others are peers")
                    query = names[0]
        if picked is None and not choices:  # "TCS stock please" style leftovers: try each ticker-like word on its own
            work_tokens = query.split()
            for tok in _ticker_tokens(query):
                if tok.upper() == query.upper():
                    continue
                p2, c2, n2, a2 = _resolve_company(provider, tok, market, us, pref)
                if p2 is not None and p2.ticker.upper() == tok.upper():
                    picked, choices, note, also, query = p2, [], n2, a2, tok
                    for other in _ticker_tokens(" ".join(x for x in work_tokens if x != tok)):  # "ACME CO1 CO2": the others are companies too
                        if other.upper() != tok.upper() and _find_by_ticker_token(provider, other, p2.market) is not None:
                            peer_texts.append(other)
                            parsed.assumptions.append(f"Several companies named without 'vs': '{tok}' is the subject and '{other}' is another company")
                    break
        if picked is None:
            if choices:
                parsed.not_understood.append(f"'{query}' matches several listings")
                return ParseOutcome(status="ambiguous", parsed=parsed, choices=choices,
                                    message=f"'{query}' matches more than one listing. Choose the one you mean.")
            parsed.not_understood.append(f"No company found for '{query}'")
            return ParseOutcome(status="not_understood", parsed=parsed,
                                message=f"I could not find a company matching '{query}'. Check the spelling or use the ticker symbol.")
        parsed.ticker, parsed.market, parsed.company_name = picked.ticker, picked.market.value, picked.name
        if note:
            parsed.assumptions.append(note)
        if also:
            parsed.also_listed = [_to_choice(r) for r in also]
            parsed.assumptions.append("Also listed on: " + ", ".join(r.market.value for r in also) + " - change")
    mk_value = parsed.market
    shown = f"{parsed.company_name} ({parsed.ticker})" if parsed.company_name else parsed.ticker
    parsed.understood.insert(0, f"Company: {shown} on {mk_value}")
    if market is None and not us and not override_ticker and not suffix_market:
        pass  # the note above already records the default
    elif market is not None or suffix_market:
        parsed.understood.insert(1, f"Market: {mk_value}")
    if market_note:
        parsed.assumptions.append(market_note)

    # ---- peers (same market as the subject)
    subject_market = Market(mk_value)
    for raw_name in peer_texts[:MAX_PEERS_IN_REQUEST]:
        name = _trim_fillers(raw_name)  # "INFY stocks" -> "INFY"
        if not name:
            continue
        results = _search(provider, name, subject_market)
        peer, pchoices = _pick(results, name)
        if peer is None and not pchoices:
            peer = _find_by_ticker_token(provider, name, subject_market)
        if peer is None:
            parsed.not_understood.append(
                f"Peer '{name}' matches several listings on {mk_value}; add its ticker to use it" if pchoices
                else f"Peer '{name}' was not found on {mk_value} and is left out")
            continue
        if peer.ticker == parsed.ticker or any(p.ticker == peer.ticker for p in parsed.peers):
            continue
        parsed.peers.append(PeerRef(ticker=peer.ticker, name=peer.name))
    if len(peer_texts) > MAX_PEERS_IN_REQUEST:
        parsed.not_understood.append(f"Only the first {MAX_PEERS_IN_REQUEST} other companies are used (a comparison has at most {MAX_COMPANIES} companies)")
    if parsed.peers:
        parsed.comparison = True  # naming other companies turns the request into a comparison
        parsed.understood.append("Compare with: " + ", ".join(p.name or p.ticker for p in parsed.peers))
    parsed.experience_level = experience_level
    parsed.understood.append(f"Experience level: {experience_level} (from your preferences)")
    return ParseOutcome(status="ok", parsed=parsed)


def from_structured(ticker: str, market: Market, period: AnalysisPeriod, peers: list[str] | None, focus: list[str] | None,
                    experience_level: str = "beginner", market_defaulted: bool = False, period_defaulted: bool = False,
                    company_name: str | None = None) -> ParsedRequest:
    """The structured form produces the same ParsedRequest as the text box (no provider calls)."""
    focus = [a for a in ANALYSES if a in (focus or [])]
    parsed = ParsedRequest(
        source="form", ticker=ticker, company_name=company_name, market=market.value, period=period.value, focus=focus,
        full_analysis=not focus, peers=[PeerRef(ticker=p) for p in (peers or [])], experience_level=experience_level)
    parsed.understood = [f"Company: {ticker} on {market.value}", f"Period: {_display_period(period.value)}"]
    if focus:
        parsed.understood.append("Focus: " + ", ".join(focus) + " (only the agents this needs are run)")
    else:
        parsed.assumptions.append("No focus area named: running the full analysis (technical, fundamental, news and risk)")
    if parsed.peers:
        parsed.understood.append("Compare with: " + ", ".join(p.ticker for p in parsed.peers))
    if market_defaulted:
        parsed.assumptions.append(f"Market not given: used your saved market ({market.value})")
    if period_defaulted:
        parsed.assumptions.append(f"Period not given: used your saved period ({_display_period(period.value)})")
    parsed.understood.append(f"Experience level: {experience_level} (from your preferences)")
    return parsed
