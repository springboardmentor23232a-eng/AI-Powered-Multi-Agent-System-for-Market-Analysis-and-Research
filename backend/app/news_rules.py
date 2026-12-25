"""Module 5 (News & Sentiment) rules. Pure Python, no network and no database, so every rule is unit-testable.

What is rule-based here, and what is not:
* event category  -> keyword / SEC form-and-item rules (the matched words are returned as "cues")
* sentiment       -> a finance word list with negation handling (see news_sentiment.py for the optional FinBERT model)
* "why it matters"-> fixed sentences per event category. They are templates, not generated analysis.
* conflicts       -> counted from the classified items (opposite sentiment, hedged wording, no matching official filing)
Nothing is invented: an item without a date or link keeps that field empty and the page says so.
"""
import hashlib
import re
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional

GENERAL = "General Market News"
EARNINGS = "Earnings & Guidance"
MA = "Acquisition / M&A"
REG = "Regulatory / Legal"
MGMT = "Management & Governance"
DIV = "Dividends & Buybacks"
ANALYST = "Analyst Ratings"
FIN = "Financing & Restructuring"
PRODUCT = "Products & Partnerships"
OTHER_FILING = "Other Company Disclosure"

CATEGORIES = [EARNINGS, MA, REG, MGMT, DIV, FIN, PRODUCT, ANALYST, OTHER_FILING, GENERAL]

WHY = {
    EARNINGS: "Earnings and forward guidance directly drive valuation multiples, margin expectations and institutional sentiment.",
    MA: "Acquisitions, disposals and changes of control can alter a company's size, debt, growth outlook and share count. The final terms and regulatory approvals decide the real impact.",
    REG: "Regulatory or legal developments can affect operating costs, compliance requirements and long-term risk exposure.",
    MGMT: "Leadership and governance changes can signal strategic shifts and affect confidence in how the company is run.",
    DIV: "Dividends and buybacks change how much cash is returned to shareholders and can signal management's view of the company's finances.",
    FIN: "Financing, restructuring and impairment events can change debt levels, cash flow and future earnings.",
    PRODUCT: "New products, contracts and partnerships may affect future revenue, though the size of the effect is often unclear when first announced.",
    ANALYST: "Analyst rating changes can move short-term sentiment, but they are opinions and not company disclosures.",
    OTHER_FILING: "A company filing is an official record. Read the filing itself to see whether it contains anything material.",
    GENERAL: "Broad market or sector news can move the stock without any change in the company itself.",
}
SENTIMENT_TAIL = {
    "positive": " Positive coverage may support sentiment, but it does not guarantee a price gain.",
    "negative": " Negative coverage highlights possible headwinds that investors monitor for risk.",
    "neutral": "",
}

# ------------------------------------------------------------------ SEC forms and 8-K items
SEC_ITEMS = {
    "1.01": ("Entry into a Material Definitive Agreement", PRODUCT),
    "1.02": ("Termination of a Material Definitive Agreement", PRODUCT),
    "1.03": ("Bankruptcy or Receivership", FIN),
    "2.01": ("Completion of Acquisition or Disposition of Assets", MA),
    "2.02": ("Results of Operations and Financial Condition", EARNINGS),
    "2.03": ("Creation of a Direct Financial Obligation", FIN),
    "2.04": ("Triggering Events That Accelerate a Financial Obligation", FIN),
    "2.05": ("Costs Associated with Exit or Disposal Activities", FIN),
    "2.06": ("Material Impairments", FIN),
    "3.01": ("Notice of Delisting or Failure to Satisfy a Listing Rule", REG),
    "3.02": ("Unregistered Sales of Equity Securities", FIN),
    "3.03": ("Material Modification to Rights of Security Holders", FIN),
    "4.01": ("Changes in Registrant's Certifying Accountant", REG),
    "4.02": ("Non-Reliance on Previously Issued Financial Statements", REG),
    "5.01": ("Changes in Control of Registrant", MA),
    "5.02": ("Departure or Appointment of Directors or Officers", MGMT),
    "5.03": ("Amendments to Articles of Incorporation or Bylaws", MGMT),
    "5.07": ("Submission of Matters to a Vote of Security Holders", MGMT),
    "7.01": ("Regulation FD Disclosure", OTHER_FILING),
    "8.01": ("Other Events", OTHER_FILING),
    "9.01": ("Financial Statements and Exhibits", None),   # exhibits only: never decides the category
}
# Items whose type alone indicates a negative development (the filing text itself is NOT read).
NEGATIVE_ITEMS = {"1.03", "2.04", "2.06", "3.01", "4.02"}
FORM_INFO = {
    "10-K": ("Annual report", EARNINGS, "an annual report with audited financial statements and management's discussion"),
    "10-K/A": ("Annual report (amended)", EARNINGS, "an amended annual report"),
    "10-Q": ("Quarterly report", EARNINGS, "a quarterly report with unaudited financial statements"),
    "10-Q/A": ("Quarterly report (amended)", EARNINGS, "an amended quarterly report"),
    "20-F": ("Annual report (foreign issuer)", EARNINGS, "an annual report of a foreign private issuer"),
    "40-F": ("Annual report (foreign issuer)", EARNINGS, "an annual report of a foreign private issuer"),
    "6-K": ("Current report (foreign issuer)", OTHER_FILING, "a current report of a foreign private issuer"),
    "8-K": ("Current report", OTHER_FILING, "a current report on a material event"),
    "8-K/A": ("Current report (amended)", OTHER_FILING, "an amended current report"),
    "DEF 14A": ("Proxy statement", MGMT, "a proxy statement for a shareholder meeting"),
    "425": ("Business-combination communication", MA, "a communication about a proposed business combination"),
    "SC TO-T": ("Tender offer", MA, "a third-party tender offer statement"),
    "SC 13D": ("Beneficial ownership report", MA, "a report of a large ownership stake"),
    "SC 13D/A": ("Beneficial ownership report (amended)", MA, "an amended report of a large ownership stake"),
    "S-1": ("Registration statement", FIN, "a registration statement for a securities offering"),
    "S-3": ("Registration statement", FIN, "a registration statement for a securities offering"),
}
OFFICIAL_FORMS = set(FORM_INFO)

# ------------------------------------------------------------------ event keyword rules (first match wins)
_P = lambda s: re.compile(s, re.I)
EVENT_RULES = [
    (MA, _P(r"\b(acquir\w*|acquisitions?|mergers?|merges|merged|takeovers?|buyouts?|divest\w*|spin-?offs?|tender offers?|definitive agreement|agrees? to (buy|acquire|sell)|stake in)\b")),
    (REG, _P(r"\b(sec|ftc|doj|fda|antitrust|lawsuits?|sues|sued|suing|probes?|investigat\w+|subpoenas?|fines?|fined|penalt\w+|settle\w*|regulators?|regulations?|regulatory|compliance|delist\w*|class[- ]action|court|rulings?|indict\w*|sanctions?|export (controls?|curbs?|restrictions?)|tariffs?|bans?|banned|recalls?|approvals?|approves?|approved)\b")),
    (EARNINGS, _P(r"\b(earnings|eps|revenues?|quarterly results?|results|guidance|outlook|forecasts?|profits?|profit-taking|q[1-4]|fiscal|10-?q|10-?k)\b")),
    (MGMT, _P(r"(\bresign\w*|\bsteps? down|\bstepping down|\bappoint\w*|\bnames? [^.]{0,30}\b(ceo|cfo|coo|cto|chair\w*|president|chief)\b|\bnew (ceo|cfo|coo|chief)\b|\bsuccession\b|\bretire\w*|\bousted|\bdeparture\b)")),
    (DIV, _P(r"\b(dividends?|buybacks?|share repurchases?|repurchase\w*|stock splits?)\b")),
    (ANALYST, _P(r"\b(upgrad\w+|downgrad\w+|price targets?|initiates coverage|reiterat\w+|outperform|underperform|overweight|underweight)\b")),
    (FIN, _P(r"\b(offering|notes due|bonds?|convertible|layoffs?|job cuts|restructur\w+|impairment|bankruptcy|chapter 11|credit facility|loans?|debt)\b")),
    (PRODUCT, _P(r"\b(launch\w*|unveil\w*|introduc\w+|partner\w*|collaborat\w+|contracts?|customers?|rollout|expands?|expansion)\b")),
]


def classify_event(title: str, summary: str = "", form: Optional[str] = None, item_codes: Optional[List[str]] = None) -> Dict:
    """-> {category, cues, basis}. Official SEC items/forms are classified by type; everything else by keywords."""
    if form:
        codes = [c for c in (item_codes or []) if c in SEC_ITEMS and SEC_ITEMS[c][1]]
        for pref in (EARNINGS, MA, REG, MGMT, FIN, PRODUCT, OTHER_FILING):      # most newsworthy item decides
            for c in codes:
                if SEC_ITEMS[c][1] == pref:
                    return {"category": pref, "cues": [f"Item {c}"], "basis": "sec_item"}
        if form in FORM_INFO and form not in ("8-K", "8-K/A", "6-K"):
            return {"category": FORM_INFO[form][1], "cues": [f"Form {form}"], "basis": "sec_form"}
    text = f"{title}. {summary[:200]}" if summary else title
    for category, rx in EVENT_RULES:
        m = rx.search(title) or rx.search(text)
        if m:
            return {"category": category, "cues": [m.group(0).lower()], "basis": "keywords"}
    return {"category": OTHER_FILING if form else GENERAL, "cues": [], "basis": "default"}


# ------------------------------------------------------------------ sentiment (finance word list)
_W = {}
for w in ("beat beats beating surge surges surged soar soars soared jump jumps jumped rally rallies rallied record "
          "growth grows grew profit profits profitable upgrade upgraded upgrades outperform outperforms raises raised "
          "strong stronger gain gains gained rise rises rose boost boosts boosted win wins won approval approved approves "
          "expands expansion partnership buyback breakthrough tops topped exceeds exceeded exceed optimistic bullish rebound "
          "rebounds recovery milestone accelerates upbeat outpaces best success successful").split():
    _W[w] = 1.0
for w in "soar soars soared surge surges surged beats breakthrough record upgrade upgraded".split():
    _W[w] = 1.5
for w in ("miss misses missed fall falls fell plunge plunges plunged drop drops dropped slump slumps tumble tumbles tumbled "
          "loss losses downgrade downgraded downgrades lawsuit lawsuits sues sued probe investigation investigate fraud recall "
          "recalls delay delays delayed warning warns warned weak weaker decline declines declined bankruptcy default layoffs "
          "resigns resign penalty fine fined ban banned halt halts shortfall worse worst slides slid sinks sank crash crashes "
          "plummet plummets slashes slashed").split():
    _W[w] = -1.0
for w in "plunge plunges plunged fraud bankruptcy default lawsuit probe investigation downgrade downgraded recall crash miss misses".split():
    _W[w] = -1.5
for w in "risk risks concern concerns volatile uncertainty uncertain".split():
    _W[w] = -0.5
PHRASES = {
    "raises guidance": 2.0, "raises outlook": 2.0, "raises forecast": 2.0, "beats estimates": 2.0, "beats expectations": 2.0,
    "record revenue": 2.0, "record profit": 2.0, "all-time high": 2.0, "increases dividend": 1.5, "dividend increase": 1.5,
    "cuts guidance": -2.0, "cuts forecast": -2.0, "cuts outlook": -2.0, "lowers guidance": -2.0, "misses estimates": -2.0,
    "misses expectations": -2.0, "job cuts": -1.5, "cuts jobs": -1.5, "cuts dividend": -1.5, "warning label": -1.0,
    "profit warning": -2.0, "going concern": -2.0, "delayed 10-q": -1.0, "delayed 10-k": -1.0,
}
NEGATORS = {"not", "no", "never", "without", "fails", "failed", "fail", "unable", "denies", "denied", "avoids", "avoided"}
_TOK = re.compile(r"[a-z0-9'’\-]+")


def lexicon_cues(text: str):
    """-> (positive_weight, negative_weight, cues). Negators in the three preceding words flip a cue."""
    low = text.lower()
    pos = neg = 0.0
    cues: List[str] = []
    taken = []
    for phrase, w in PHRASES.items():
        if phrase in low:
            (pos, neg) = (pos + w, neg) if w > 0 else (pos, neg - w)
            cues.append(phrase)
            taken.append(phrase)
    for p in taken:                       # do not count the words of a matched phrase a second time
        low = low.replace(p, " ")
    toks = _TOK.findall(low)
    for i, t in enumerate(toks):
        w = _W.get(t)
        if w is None:
            continue
        if any(x in NEGATORS for x in toks[max(0, i - 3):i]):
            w = -w
            cues.append(f"not {t}")
        else:
            cues.append(t)
        if w > 0:
            pos += w
        else:
            neg += -w
    return pos, neg, cues


def lexicon_sentiment(title: str, summary: str = "") -> Dict:
    """Finance word-list sentiment. 'confidence' is the strength of the word evidence, NOT a probability."""
    pos, neg, cues = lexicon_cues(title)
    if not cues and summary:
        pos, neg, cues = lexicon_cues(summary[:300])
    total = pos + neg
    if total == 0:
        return {"label": "neutral", "score": 0.0, "confidence": 0.0, "confidence_kind": "lexicon_strength",
                "engine": "lexicon", "basis": "text", "cues": [], "mixed": False}
    net = (pos - neg) / total
    label = "positive" if net >= 0.25 else "negative" if net <= -0.25 else "neutral"
    strength = min(1.0, total / 3.0) * abs(net)
    return {"label": label, "score": round(net * min(1.0, total / 2.0), 3), "confidence": round(strength, 3),
            "confidence_kind": "lexicon_strength", "engine": "lexicon", "basis": "text", "cues": cues[:6],
            "mixed": pos > 0 and neg > 0}


def official_sentiment(item_codes: List[str], form: Optional[str]) -> Dict:
    """Filings: the text is not read, so sentiment comes from the filing type only (and is labelled that way)."""
    bad = [c for c in (item_codes or []) if c in NEGATIVE_ITEMS]
    if bad:
        return {"label": "negative", "score": -0.5, "confidence": None, "confidence_kind": "not_assessed",
                "engine": "filing-type", "basis": "filing_type", "cues": [f"Item {c}" for c in bad], "mixed": False}
    return {"label": "neutral", "score": 0.0, "confidence": None, "confidence_kind": "not_assessed",
            "engine": "filing-type", "basis": "filing_type", "cues": [], "mixed": False}


# ------------------------------------------------------------------ uncertainty
_UNCERTAIN = re.compile(
    r"\b(reportedly|rumou?rs?|rumou?red|unconfirmed|allegedly|alleged|speculat\w+|according to (sources|people)|people familiar|"
    r"sources (say|said|familiar)|said to|in talks|exploring|considering|weighs|weighing|eyes|eyeing|could|might|"
    r"set to|poised to|may)\b|\?\s*$")


def uncertainty(title: str, summary: str = "") -> List[str]:
    """Hedging words that mean the report is not a confirmed fact. ('may' only counts in lower case, not the month.)"""
    found = []
    for m in _UNCERTAIN.finditer(title):
        w = m.group(0).strip().lower()
        if w == "may" and m.group(0) != "may":
            continue
        found.append("question headline" if w == "?" else w)
    return list(dict.fromkeys(found))[:4]


# ------------------------------------------------------------------ names and de-duplication
_SUFFIX = {"inc", "inc.", "corp", "corp.", "corporation", "ltd", "ltd.", "limited", "plc", "co", "co.", "company", "holdings",
           "group", "sa", "nv", "ag", "class", "a", "b", "the", "&", "de", "cv", "ordinary", "shares", "limited."}
_GENERIC_FIRST = {"bank", "united", "general", "american", "national", "first", "new", "international", "global", "state"}
_STOP = {"the", "a", "an", "of", "to", "in", "on", "for", "and", "as", "at", "by", "is", "its", "with", "from", "after", "over", "amid"}


def core_name(company: str) -> str:
    words = [w for w in re.sub(r"[^\w&.\- ]", " ", company or "").split() if w.lower() not in _SUFFIX]
    if not words:
        return ""
    if words[0].lower() in _GENERIC_FIRST and len(words) > 1:
        return f"{words[0]} {words[1]}"
    return words[0]


def mentions_company(text: str, company: str, symbol: str) -> bool:
    name = core_name(company).lower()
    if name and len(name) >= 3 and re.search(r"\b" + re.escape(name) + r"\b", text.lower()):
        return True
    base = re.sub(r"\.(NS|BO)$", "", symbol)
    return len(base) >= 3 and re.search(r"(?<![A-Za-z])" + re.escape(base) + r"(?![A-Za-z])", text) is not None


def _norm_tokens(title: str) -> frozenset:
    t = re.sub(r"\s[-–|]\s[^-–|]{2,40}$", "", title)          # drop a trailing " - Publisher"
    return frozenset(w for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in _STOP and len(w) > 1)


def item_id(title: str, url: Optional[str]) -> str:
    return hashlib.sha1(f"{url or ''}|{title}".encode("utf-8")).hexdigest()[:12]


SOURCE_PRIORITY = {"sec_edgar": 0, "yahoo_finance": 1, "google_news": 2}


def dedupe(items: List[Dict], threshold: float = 0.8):
    """Merge near-identical headlines (same story from several outlets). -> (kept, removed_count)."""
    ordered = sorted(items, key=lambda i: (SOURCE_PRIORITY.get(i["origin"], 9), -(i["published_at"].timestamp() if i.get("published_at") else 0)))
    kept: List[Dict] = []
    removed = 0
    for it in ordered:
        toks = _norm_tokens(it["title"])
        match = None
        for k in kept:
            if k["origin"] == "sec_edgar" or it["origin"] == "sec_edgar":
                if k["url"] and k["url"] == it["url"]:
                    match = k
                    break
                continue                                      # filings are never merged with media
            kt = k["_tok"]
            if toks and kt and len(toks & kt) / len(toks | kt) >= threshold:
                match = k
                break
        if match is None:
            it["_tok"] = toks
            it["also_reported_by"] = []
            kept.append(it)
        else:
            removed += 1
            if it["source_name"] and it["source_name"] != match["source_name"] and it["source_name"] not in match["also_reported_by"]:
                match["also_reported_by"].append(it["source_name"])
            if not match.get("summary") and it.get("summary"):
                match["summary"] = it["summary"]
    for k in kept:
        k.pop("_tok", None)
    return kept, removed


# ------------------------------------------------------------------ the report
def iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def one_line(text: str, n: int = 220) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def _overall(pos: int, neu: int, neg: int):
    n = pos + neu + neg
    if n == 0:
        return None, "No news"
    score = round(50 + 50 * (pos - neg) / n)             # 50 = balanced; 100 = all positive; 0 = all negative
    if n < 3:
        return score, "Insufficient data"
    if score >= 60:
        return score, "Positive"
    if score <= 40:
        return score, "Negative"
    return score, "Mixed" if pos and neg else "Neutral"


def conflict_analysis(items: List[Dict], official_available: bool) -> Dict:
    pos = sum(1 for i in items if i["sentiment"]["label"] == "positive")
    neg = sum(1 for i in items if i["sentiment"]["label"] == "negative")
    media = [i for i in items if i["source_type"] == "media"]
    uncertain = [i for i in media if i["status"] in ("uncertain",)]
    emerging = [i for i in media if i["status"] == "emerging"]
    share = min(pos, neg) / (pos + neg) if pos + neg else 0.0

    event_conflicts = []
    for cat in (EARNINGS, MA, REG, MGMT, FIN, PRODUCT, DIV):
        grp = [i for i in media if i["event"]["category"] == cat]
        ups = [i for i in grp if i["sentiment"]["label"] == "positive"]
        downs = [i for i in grp if i["sentiment"]["label"] == "negative"]
        close = [(u, d) for u in ups for d in downs
                 if not (u["published_at"] and d["published_at"]) or abs(_dt(u) - _dt(d)) <= timedelta(days=7)]
        if close:
            event_conflicts.append({"category": cat, "positive_ids": sorted({u["id"] for u, _ in close}),
                                    "negative_ids": sorted({d["id"] for _, d in close}),
                                    "note": f"Reports on {cat.lower()} disagree: some are positive and some negative within 7 days."})
    unmatched = [i for i in media if i.get("official_match") is False]

    if min(pos, neg) >= 3 and share >= 0.30:
        level = "High"
    elif (min(pos, neg) >= 2 and share >= 0.15) or event_conflicts:
        level = "Medium"
    else:
        level = "Low"
    if media and len(media) >= 5 and len(uncertain) / len(media) >= 0.4 and level == "Low":
        level = "Medium"

    conf_parts, notes = [], []
    if min(pos, neg) >= 2 and share >= 0.15:
        conf_parts.append(f"Conflicting sentiment detected ({pos} positive vs {neg} negative reports)")
    if event_conflicts:
        conf_parts.append("reports disagree on " + ", ".join(c["category"] for c in event_conflicts))
    if uncertain:
        notes.append(f"{len(uncertain)} uncertain/unconfirmed headline(s)")
    if emerging:
        notes.append(f"{len(emerging)} single-source report(s) from the last 24 hours")
    if unmatched:
        notes.append(f"{len(unmatched)} corporate-event report(s) with no matching official filing in the retrieved set")
    verify = " Verify important items against primary filings."
    if conf_parts:
        text = "; ".join(conf_parts) + (", alongside " + " and ".join(notes) if notes else "")
        message = text[0].upper() + text[1:] + "." + verify
    elif notes:
        message = "No conflicting sentiment was found, but there are " + "; ".join(notes) + "." + verify
    else:
        message = "No significant conflicts or uncertain reports were found among the retrieved items. This does not guarantee that the reports are correct."
    return {"level": level, "message": message, "positive": pos, "negative": neg, "minority_share": round(share, 3),
            "uncertain_count": len(uncertain), "emerging_count": len(emerging), "unmatched_count": len(unmatched),
            "event_conflicts": event_conflicts, "official_checked": official_available}


def _dt(item: Dict) -> datetime:
    return item["published_at"]


def build_report(raw_items: List[Dict], scorer: Callable[[List[Dict]], List[Dict]], *, company: str, symbol: str,
                 market: str, window_days: int, now: Optional[datetime] = None, official_available: bool = False,
                 max_items: int = 40) -> Dict:
    """raw_items: dicts with title, summary, url, published_at (aware datetime or None), source_name, source_type
    ('official'|'media'), origin, form, item_codes, direct (bool: names the company).
    scorer: takes the media items and returns one sentiment dict per item (lexicon or FinBERT)."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=window_days)
    dropped = {"outside_window": 0, "duplicates": 0, "missing_date": 0}

    kept = []
    for it in raw_items:
        if it.get("published_at") and it["published_at"] < cutoff:
            dropped["outside_window"] += 1
            continue
        if it.get("published_at") and it["published_at"] > now + timedelta(days=1):
            it = {**it, "published_at": None}                   # a date in the future is not trustworthy
        kept.append(it)
    kept, dropped["duplicates"] = dedupe(kept)
    kept.sort(key=lambda i: (i["published_at"] is None, -(i["published_at"].timestamp() if i["published_at"] else 0)))
    kept = kept[:max_items]

    media = [i for i in kept if i["source_type"] == "media"]
    scores = scorer(media) if media else []
    for it, s in zip(media, scores):
        it["sentiment"] = s
    for it in kept:
        it["id"] = item_id(it["title"], it.get("url"))
        official = it["source_type"] == "official"
        it["event"] = classify_event(it["title"], it.get("summary", ""), it.get("form"), it.get("item_codes"))
        if official:
            it["sentiment"] = official_sentiment(it.get("item_codes") or [], it.get("form"))
        cues = [] if official else uncertainty(it["title"], it.get("summary", ""))
        age_h = (now - it["published_at"]).total_seconds() / 3600 if it["published_at"] else None
        n_src = 1 + len(it.get("also_reported_by", []))
        if official:
            it["status"], it["status_cues"] = "confirmed", ["Official filing"]
        elif cues:
            it["status"], it["status_cues"] = "uncertain", cues
        elif age_h is not None and age_h <= 24 and n_src == 1 and it["event"]["category"] not in (GENERAL, ANALYST):
            it["status"], it["status_cues"] = "emerging", ["single source in the last 24 hours"]
        else:
            it["status"], it["status_cues"] = "reported", []
        base = WHY[it["event"]["category"]]
        it["why_it_matters"] = base + SENTIMENT_TAIL[it["sentiment"]["label"]]
        it["summary"] = one_line(it.get("summary") or "", 260)
        it["published_at_iso"] = iso(it["published_at"])
        if not it["published_at"]:
            dropped["missing_date"] += 1

    # match media reports of filing-type events to an official filing (only when the official source worked)
    if official_available:
        offs = [i for i in kept if i["source_type"] == "official"]
        for it in kept:
            if it["source_type"] == "media" and it["event"]["category"] in (EARNINGS, MA, MGMT):
                near = [o for o in offs if o["event"]["category"] == it["event"]["category"]
                        and (not o["published_at"] or not it["published_at"] or abs(_dt(o) - _dt(it)) <= timedelta(days=7))]
                it["official_match"] = bool(near)
            else:
                it["official_match"] = None
    else:
        for it in kept:
            it["official_match"] = None

    scored = [i for i in kept if i.get("direct", True)]          # market-wide stories are listed but not counted
    pos = sum(1 for i in scored if i["sentiment"]["label"] == "positive")
    neg = sum(1 for i in scored if i["sentiment"]["label"] == "negative")
    neu = len(scored) - pos - neg
    score, label = _overall(pos, neu, neg)
    conflicts = conflict_analysis(scored, official_available)

    counts = []
    for cat in CATEGORIES:
        grp = [i for i in kept if i["event"]["category"] == cat]
        if grp:
            counts.append({"category": cat, "count": len(grp),
                           "positive": sum(1 for i in grp if i["sentiment"]["label"] == "positive"),
                           "neutral": sum(1 for i in grp if i["sentiment"]["label"] == "neutral"),
                           "negative": sum(1 for i in grp if i["sentiment"]["label"] == "negative")})
    counts.sort(key=lambda c: -c["count"])

    events = [i for i in kept if i["event"]["category"] not in (GENERAL, OTHER_FILING, ANALYST)]
    events.sort(key=lambda i: (i["source_type"] != "official", i["published_at"] is None,
                               -(i["published_at"].timestamp() if i["published_at"] else 0)))
    key_events = [{"id": i["id"], "category": i["event"]["category"], "title": i["title"], "date": i["published_at_iso"],
                   "source_name": i["source_name"], "source_type": i["source_type"], "url": i.get("url"),
                   "sentiment": i["sentiment"]["label"], "summary": i["summary"] or i["title"],
                   "why_it_matters": i["why_it_matters"]} for i in events[:6]]

    n_off = sum(1 for i in kept if i["source_type"] == "official")
    if not kept:
        text = f"No recent news or announcements were found for {company or symbol} ({symbol}) in the last {window_days} days from the sources that responded."
    else:
        lead = events[0] if events else kept[0]
        text = (f"Retrieved {len(kept)} recent news item(s) for {company or symbol} ({symbol}), including {n_off} official announcement(s). "
                f"Lead story ({lead['event']['category']}) via {lead['source_name']}: “{lead['title']}”. "
                f"Overall sentiment is {label} ({pos} Positive, {neu} Neutral, {neg} Negative"
                + (f"; {len(kept) - len(scored)} market-wide item(s) are listed but not counted" if len(kept) > len(scored) else "") + ").")
    categories_found = len([c for c in counts if c["category"] not in (GENERAL, OTHER_FILING)])
    return {
        "items": kept, "key_events": key_events, "event_counts": counts, "conflicts": conflicts, "summary_text": text,
        "overall": {"label": label, "score": score, "positive": pos, "neutral": neu, "negative": neg, "total": len(scored),
                    "limited_data": len(scored) < 5},
        "stats": {"total": len(kept), "official": n_off, "media": len(kept) - n_off, "event_categories": categories_found,
                  "conflict_level": conflicts["level"]},
        "dropped": dropped,
    }
