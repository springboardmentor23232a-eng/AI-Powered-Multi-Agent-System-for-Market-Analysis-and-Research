"""News and Sentiment Analysis Agent.

Collects recent news about a stock (Yahoo Finance headlines, summaries and links) and official announcements:
company press releases (any market, via Yahoo Finance) and, for US-listed companies, filings from SEC EDGAR. It scores the tone of each news item as positive, negative or
neutral with a fixed word list, detects corporate events (earnings, acquisitions, regulatory developments and
more), points out conflicting and uncertain reports, and always attaches the source link and publication date.

No LLM is used and nothing is invented: if no news can be found, the report says so.
Sentiment describes how reports are worded. It is not a price prediction.
"""
from __future__ import annotations

import hashlib
import html
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from ..services import market_data as md

# ---------- settings ----------
DEFAULT_DAYS = 30
MAX_ITEMS = 40
MAX_FILINGS = 12
MIN_ITEMS_FOR_LABEL = 3
POS_SHARE_MIXED = 0.25          # both positive and negative at least this share -> "mixed"
NET_STRONG = 0.20
CONFLICT_DAYS = 7
SAME_STORY_JACCARD = 0.5
SUMMARY_CHARS = 240
SEC_FORMS = {"8-K", "6-K", "10-K", "10-Q", "20-F"}
US_MARKETS = {"NASDAQ", "NYSE"}
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
DISCLAIMER = ("News sentiment describes how reports are worded. It is not a prediction of the stock price "
              "and not investment advice.")

# ---------- sentiment word lists (our own short lists, fixed and visible) ----------
PHRASES = {
    "beats estimates": 2, "beat estimates": 2, "beats expectations": 2, "tops estimates": 2, "above expectations": 1,
    "misses estimates": -2, "missed estimates": -2, "miss estimates": -2, "below expectations": -1,
    "raises guidance": 2, "raised guidance": 2, "lifts guidance": 2, "cuts guidance": -2, "lowers guidance": -2,
    "cut guidance": -2, "record profit": 2, "record revenue": 2, "record high": 1, "all-time high": 1,
    "record loss": -2, "record low": -1, "52-week high": 1, "52-week low": -1,
    "price target raised": 1, "raises price target": 1, "price target cut": -1, "cuts price target": -1,
    "raises concerns": -1, "raise concerns": -1, "raised concerns": -1,
}
POS_WORDS = {
    "beat", "beats", "gain", "gains", "gained", "rise", "rises", "rose", "growth", "grows", "grew", "record",
    "strong", "stronger", "strength", "upgrade", "upgrades", "upgraded", "outperform", "outperforms", "profit",
    "profits", "profitable", "expands", "expansion", "wins", "win", "boost", "boosts", "boosted", "bullish",
    "optimistic", "improves", "improved", "improvement", "recovery", "rebound", "rebounds", "rally", "rallies",
    "rallied", "jump", "jumps", "jumped", "dividend", "buyback",
}
STRONG_POS = {"surge", "surges", "surged", "soar", "soars", "soared"}
NEG_WORDS = {
    "miss", "misses", "missed", "fall", "falls", "fell", "drop", "drops", "dropped", "slump", "slumps", "slumped",
    "tumble", "tumbles", "tumbled", "decline", "declines", "declined", "loss", "losses", "weak", "weaker",
    "weakness", "downgrade", "downgrades", "downgraded", "underperform", "underperforms", "lawsuit", "sued", "sues",
    "probe", "probes", "investigation", "fine", "fined", "penalty", "penalties", "recall", "recalls", "layoffs",
    "layoff", "cuts", "cut", "warning", "warns", "warned", "concern", "concerns", "resigns", "resigned", "halt",
    "halts", "halted", "breach", "hack", "hacked", "outage", "disappoints", "disappointing", "disappointed",
    "slowdown", "bearish", "pessimistic", "slides", "slid", "sink", "sinks", "sank", "struggles", "struggle",
}
STRONG_NEG = {"plunge", "plunges", "plunged", "fraud", "bankruptcy", "default", "scandal", "crisis", "delisting"}
NEGATORS = {"not", "no", "never", "without", "fails", "failed", "fail", "unable", "hardly"}
LABEL_THRESHOLD = 1

# ---------- uncertainty (hedging) words ----------
HEDGES = ["reportedly", "rumor", "rumors", "rumour", "rumours", "speculation", "sources say", "people familiar",
          "allegedly", "alleged", "unconfirmed", "in talks", "exploring", "considering", "considers", "weighs",
          "weighing", "might", "could", "likely", "expected to", "said to", "eyeing"]

# ---------- event rules ----------
EVENT_LABELS = {
    "earnings": "Earnings", "acquisition": "Acquisition or merger", "regulatory": "Regulatory or legal",
    "capital": "Capital raising", "dividend": "Dividend or buyback", "leadership": "Leadership change",
    "contract": "Contract or partnership", "analyst": "Analyst rating",
}
EVENT_PRIORITY = ["earnings", "acquisition", "regulatory", "capital", "dividend", "leadership", "contract", "analyst"]
EVENT_PATTERNS = {
    "earnings": [r"\bearnings\b", r"\b(quarterly|annual|half-year|first-quarter|second-quarter|third-quarter|fourth-quarter) results\b",
                 r"\bq[1-4]\b", r"\bfiscal (year|quarter)\b", r"\bguidance\b", r"\beps\b", r"\bnet (profit|income)\b",
                 r"\b(quarterly|q[1-4]) (profit|revenue|sales|loss|losses)\b",
                 r"\b(beats?|beat|misses|missed|tops?)\b[^.]{0,25}\b(estimates?|expectations|forecasts?)\b"],
    "acquisition": [r"\bacquir(e|es|ed|ing)\b", r"\bacquisition\b", r"\bmerger\b", r"\bmerges\b", r"\btakeover\b",
                    r"\bbuyout\b", r"\b(to|will|agrees to) buy\b", r"\bdivest(s|ed|iture|ment)?\b",
                    r"\bstake (sale|purchase)\b", r"\bjoint venture\b"],
    "regulatory": [r"\bregulat(or|ors|ory|ion|ions)\b", r"\bantitrust\b", r"\bprobe\b", r"\binvestigat(ion|ed|es|ing)\b",
                   r"\blawsuit\b", r"\bsued?\b", r"\bsettlement\b", r"\bpenalt(y|ies)\b", r"\bfined?\b",
                   r"\bsubpoena\b", r"\bcourt\b", r"\btax (notice|demand|dispute)\b"],
    "capital": [r"\bshare sale\b", r"\bstock offering\b", r"\bpublic offering\b", r"\brights issue\b", r"\bqip\b",
                r"\bipo\b", r"\bfundrais(e|ing)\b", r"\bbond (sale|issue)\b", r"\bdebt offering\b", r"\bconvertible\b"],
    "dividend": [r"\bdividends?\b", r"\bbuybacks?\b", r"\bshare repurchase\b", r"\bstock split\b", r"\bbonus (issue|shares)\b"],
    "analyst": [r"\bupgrade[sd]?\b", r"\bdowngrade[sd]?\b", r"\bprice targets?\b", r"\banalysts?\b", r"\binitiates coverage\b"],
}
REGULATORS_ANY_CASE = ["SEBI", "RBI", "FDA", "FTC", "DOJ", "NCLT", "IRDAI", "CFPB"]   # the press also writes "Sebi", "Rbi"
REGULATORS_UPPER_ONLY = ["SEC", "CCI", "FCA", "CMA"]                                   # also ordinary words, so upper case only
ROLE_RE = re.compile(r"\b(ceo|cfo|chairman|chairperson|managing director|chief executive|chief financial officer)\b", re.I)
CHANGE_RE = re.compile(r"\b(resigns?|resigned|steps? down|quits|retires?|appoints?|appointed|named|succeeds?|exit|exits)\b", re.I)
DEAL_VERB_RE = re.compile(r"\b(wins?|bags?|secures?|lands?|signs?|inks?)\b", re.I)
DEAL_NOUN_RE = re.compile(r"\b(deal|order|contract|partnership|agreement)\b", re.I)

WHY_IT_MATTERS = {
    "earnings": "Earnings show whether the business is growing and profitable. Investors compare them with expectations and with the previous year.",
    "acquisition": "An acquisition can change the company's size, debt and growth outlook. Investors look at the price paid, how it is financed and whether regulators must approve it.",
    "regulatory": "Regulatory or legal actions can lead to fines, restrictions or changes in how the company operates. The financial impact depends on the size and the outcome.",
    "capital": "Raising money can fund growth, but selling new shares can dilute existing owners and new debt must be repaid.",
    "dividend": "Dividends and buybacks return cash to shareholders. They can signal management confidence, but they also use cash that could fund growth.",
    "leadership": "A change in top management can affect strategy and investor confidence, especially when it is sudden.",
    "contract": "New contracts and partnerships can add future revenue. Investors check their size, length and terms.",
    "analyst": "Analyst rating and target changes show how professionals view the stock. They are opinions, not facts about the company.",
}
WHY_NOTE = "General explanation of this type of event. It does not say how the price will move."

# SEC 8-K item codes -> (description, event type)
SEC_ITEMS = {
    "1.01": ("Entry into a material definitive agreement", "contract"),
    "1.02": ("Termination of a material definitive agreement", "contract"),
    "1.03": ("Bankruptcy or receivership", "regulatory"),
    "2.01": ("Completion of acquisition or disposition of assets", "acquisition"),
    "2.02": ("Results of operations and financial condition", "earnings"),
    "2.03": ("Creation of a direct financial obligation", "capital"),
    "2.05": ("Costs associated with exit or disposal activities", None),
    "2.06": ("Material impairments", None),
    "3.01": ("Notice of delisting or failure to satisfy a listing rule", "regulatory"),
    "3.02": ("Unregistered sales of equity securities", "capital"),
    "4.01": ("Change in certifying accountant", None),
    "4.02": ("Non-reliance on previously issued financial statements", "regulatory"),
    "5.01": ("Change in control of the company", "acquisition"),
    "5.02": ("Departure or appointment of directors or officers", "leadership"),
    "5.03": ("Amendment of articles or bylaws", None),
    "5.07": ("Shareholder vote results", None),
    "7.01": ("Regulation FD disclosure", None),
    "8.01": ("Other events", None),
    "9.01": ("Financial statements and exhibits", None),
}
SEC_FORM_INFO = {
    "10-K": ("Annual report", "earnings"), "10-Q": ("Quarterly report", "earnings"),
    "20-F": ("Annual report (foreign issuer)", "earnings"), "6-K": ("Report of a foreign issuer", None),
    "8-K": ("Current report", None),
}
STOPWORDS = {"the", "and", "for", "with", "from", "that", "this", "its", "has", "have", "are", "was", "were", "will",
             "after", "over", "into", "about", "says", "said", "amid", "stock", "stocks", "shares", "share", "inc",
             "corp", "ltd", "limited", "company", "new", "here", "what", "why", "how", "today", "than", "more"}


# ---------- small helpers ----------
def _clean(text) -> str:
    text = html.unescape(str(text or ""))
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _short(text: str, n: int = SUMMARY_CHARS) -> str:
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def _safe_url(url) -> Optional[str]:
    url = str(url or "").strip()
    return url if re.match(r"^https?://", url, re.I) else None


def _parse_time(value) -> Optional[datetime]:
    """ISO text or epoch seconds -> aware UTC datetime, or None. Never guesses a date."""
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        text = str(value).strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None


def _iso(dt: Optional[datetime]) -> Optional[str]:
    return None if dt is None else dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _item_id(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z]+(?:'[a-z]+)?", text.lower())


# ---------- 1. normalise provider data ----------
def normalize_yahoo(raw: dict) -> Optional[dict]:
    """Handles both shapes of yfinance news (newer: raw['content'], older: flat keys)."""
    if not isinstance(raw, dict):
        return None
    c = raw.get("content") if isinstance(raw.get("content"), dict) else None
    if c:
        title = _clean(c.get("title"))
        summary = _clean(c.get("summary") or c.get("description"))
        publisher = _clean((c.get("provider") or {}).get("displayName"))
        url = _safe_url((c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url"))
        when = _parse_time(c.get("pubDate") or c.get("displayTime"))
    else:
        title = _clean(raw.get("title"))
        summary = _clean(raw.get("summary"))
        publisher = _clean(raw.get("publisher"))
        url = _safe_url(raw.get("link"))
        when = _parse_time(raw.get("providerPublishTime"))
    if not title:
        return None
    return {"id": _item_id(url or title), "title": title, "summary": summary, "publisher": publisher or "Unknown source",
            "url": url, "published": when, "source_type": "news"}


def parse_sec_filings(sub: dict, cik: int, since: datetime, limit: int = MAX_FILINGS) -> list[dict]:
    """SEC 'submissions' JSON stores each field as a parallel list. Keeps only the forms we care about."""
    recent = ((sub or {}).get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    out = []
    for i, form in enumerate(forms):
        if form not in SEC_FORMS:
            continue
        def get(key, default=None):
            arr = recent.get(key) or []
            return arr[i] if i < len(arr) else default

        filed = _parse_time(get("acceptanceDateTime") or get("filingDate"))
        if filed is None or filed < since:
            continue
        acc, doc = get("accessionNumber"), get("primaryDocument")
        url = None
        if acc and doc:
            url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{str(acc).replace('-', '')}/{doc}"
        codes = [c.strip() for c in str(get("items") or "").split(",") if c.strip()]
        known = [SEC_ITEMS[c] for c in codes if c in SEC_ITEMS]
        what = SEC_FORM_INFO.get(form, ("Filing", None))
        description = "; ".join(f"Item {c}: {SEC_ITEMS[c][0]}" for c in codes if c in SEC_ITEMS) or what[0]
        event = next((e for _, e in known if e), None) or what[1]
        out.append({"id": _item_id(acc or url or form, filed), "form": form, "items": codes, "title": f"{form}: {what[0]}",
                    "summary": description, "publisher": "SEC EDGAR", "url": _safe_url(url), "published": filed,
                    "source_type": "official", "event": event})
        if len(out) >= limit:
            break
    return out


def parse_press_releases(raw: list, since: datetime, now: datetime, limit: int = MAX_FILINGS) -> list[dict]:
    """Press releases the company issued through a news wire. Same record shape as an SEC filing, so both
    are shown as official announcements. Undated or out-of-window releases are skipped, never guessed."""
    out = []
    for r in raw or []:
        n = normalize_yahoo(r)
        if not n or n["published"] is None or not (since <= n["published"] <= now + timedelta(days=1)):
            continue
        events = detect_events(f"{n['title']}. {n['summary']}")
        out.append({"id": n["id"], "form": "Press release", "items": [], "title": n["title"], "summary": n["title"],
                    "publisher": n["publisher"], "url": n["url"], "published": n["published"],
                    "source_type": "official", "event": events[0] if events else None})
        if len(out) >= limit:
            break
    return out


# ---------- 2. sentiment ----------
def score_sentiment(text: str) -> dict:
    """Word-list sentiment with simple negation. Returns the label and the words that decided it."""
    low = _clean(text).lower()
    hits: list[tuple[str, int]] = []
    for phrase, w in PHRASES.items():
        while True:
            idx = low.find(phrase)
            if idx < 0:
                break
            before = _tokens(low[:idx])[-2:]
            flipped = any(t in NEGATORS or t.endswith("n't") for t in before)
            hits.append((f"not {phrase}" if flipped else phrase, -w if flipped else w))
            low = low[:idx] + " " * len(phrase) + low[idx + len(phrase):]
    toks = _tokens(low)
    for i, tok in enumerate(toks):
        w = 2 if tok in STRONG_POS else -2 if tok in STRONG_NEG else 1 if tok in POS_WORDS else -1 if tok in NEG_WORDS else 0
        if not w:
            continue
        window = toks[max(0, i - 2): i]
        if any(t in NEGATORS or t.endswith("n't") for t in window):
            w = -w
            tok = f"not {tok}"
        hits.append((tok, w))
    score = sum(w for _, w in hits)
    label = "positive" if score >= LABEL_THRESHOLD else "negative" if score <= -LABEL_THRESHOLD else "neutral"
    return {"label": label, "score": score, "mixed_tone": any(w > 0 for _, w in hits) and any(w < 0 for _, w in hits),
            "reasons": [f"{t} ({'+' if w > 0 else ''}{w})" for t, w in hits[:6]]}


# ---------- 3. events and uncertainty ----------
def detect_events(text: str) -> list[str]:
    clean = _clean(text)
    low = clean.lower()
    found = {e for e, pats in EVENT_PATTERNS.items() if any(re.search(p, low) for p in pats)}
    if any(re.search(rf"\b{a}\b", clean, re.I) for a in REGULATORS_ANY_CASE) or \
       any(re.search(rf"\b{a}\b", clean) for a in REGULATORS_UPPER_ONLY):
        found.add("regulatory")
    if ROLE_RE.search(clean) and CHANGE_RE.search(clean):
        found.add("leadership")
    if DEAL_VERB_RE.search(clean) and DEAL_NOUN_RE.search(clean):
        found.add("contract")
    return [e for e in EVENT_PRIORITY if e in found]


def detect_uncertainty(text: str) -> list[str]:
    clean = _clean(text)
    low = clean.lower()
    reasons = [f"uses hedging language ('{h}')" for h in HEDGES if re.search(rf"\b{re.escape(h)}\b", low)]
    if re.search(r"\bmay\b", clean):                      # lower-case only, so the month "May" is not counted
        reasons.append("uses hedging language ('may')")
    return reasons[:3]


def _company_patterns(ticker: str, company_name: Optional[str]) -> list[re.Pattern]:
    base = re.sub(r"\.(NS|BO)$", "", ticker.upper())
    pats = [re.compile(rf"\b{re.escape(base)}\b", re.I)] if len(base) >= 2 else []
    name = re.sub(r"\b(limited|ltd|inc|corp|corporation|company|co|plc|incorporated|holdings?)\b\.?", " ", company_name or "", flags=re.I)
    words = re.findall(r"[A-Za-z0-9&]+", name)
    if words:
        pats.append(re.compile(rf"\b{re.escape(' '.join(words))}\b", re.I))
        if len(words) >= 2:
            pats.append(re.compile(rf"\b{re.escape(' '.join(words[:2]))}\b", re.I))
    return pats


# ---------- 4. group the same story ----------
def _story_tokens(title: str) -> set[str]:
    return {t for t in _tokens(title) if len(t) >= 3 and t not in STOPWORDS}


def group_stories(items: list[dict]) -> list[dict]:
    """Same story from several publishers is counted once. The newest item represents the story."""
    stories: list[dict] = []
    for it in sorted(items, key=lambda x: x["published"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True):
        toks = _story_tokens(it["title"])
        for s in stories:
            union = toks | s["_tokens"]
            if union and len(toks & s["_tokens"]) / len(union) >= SAME_STORY_JACCARD:
                if it["publisher"] not in s["publishers"]:
                    s["publishers"].append(it["publisher"])
                break
        else:
            s = dict(it)
            s["_tokens"] = toks
            s["publishers"] = [it["publisher"]]
            stories.append(s)
    for s in stories:
        s.pop("_tokens", None)
        s["also_reported_by"] = [p for p in s["publishers"] if p != s["publisher"]]
        s["sources_count"] = len(s["publishers"])
    return stories


# ---------- 5. conflicts ----------
def find_conflicts(stories: list[dict]) -> list[dict]:
    out = []
    for event in EVENT_PRIORITY:
        pool = [s for s in stories if event in s["events"] and s["published"]]
        pos = [s for s in pool if s["sentiment"]["label"] == "positive"]
        neg = [s for s in pool if s["sentiment"]["label"] == "negative"]
        pair = next(((p, n) for p in pos for n in neg if abs((p["published"] - n["published"]).days) <= CONFLICT_DAYS), None)
        if pair:
            p, n = pair
            out.append({"event": event, "label": EVENT_LABELS[event],
                        "positive": _ref(p), "negative": _ref(n),
                        "message": f"Reports about {EVENT_LABELS[event].lower()} disagree in tone within {CONFLICT_DAYS} days. "
                                   "Read both before drawing a conclusion."})
    return out[:3]


def _ref(s: dict) -> dict:
    return {"title": s["title"], "publisher": s["publisher"], "url": s["url"], "published_at": _iso(s["published"])}


# ---------- 6. report ----------
def _public(s: dict) -> dict:
    return {"id": s["id"], "title": s["title"], "summary": _short(s["summary"]) if s["summary"] else "",
            "publisher": s["publisher"], "url": s["url"], "published_at": _iso(s["published"]),
            "source_type": s["source_type"], "sentiment": s["sentiment"], "events": s["events"],
            "uncertain": bool(s["uncertain_reasons"]), "uncertain_reasons": s["uncertain_reasons"],
            "mentions_company": s["mentions_company"], "also_reported_by": s["also_reported_by"],
            "sources_count": s["sources_count"]}


def _label(counts: dict) -> tuple[str, str]:
    total = counts["total_relevant"]
    if total < MIN_ITEMS_FOR_LABEL:
        return "insufficient", "Not enough news"
    pos, neg = counts["positive"] / total, counts["negative"] / total
    if pos >= POS_SHARE_MIXED and neg >= POS_SHARE_MIXED:
        return "mixed", "Mixed"
    net = pos - neg
    if net >= NET_STRONG and counts["positive"] >= 2:           # one story alone is not an overall tone
        return "positive", "Positive"
    if net <= -NET_STRONG and counts["negative"] >= 2:
        return "negative", "Negative"
    return "neutral", "Neutral"


def build_report(ticker, market, company_name, news: list[dict], filings: list[dict], sources: list[dict],
                 days: int = DEFAULT_DAYS, now: Optional[datetime] = None) -> dict:
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    notes: list[str] = []

    dated = [n for n in news if n["published"] is not None]
    if len(dated) < len(news):
        notes.append(f"{len(news) - len(dated)} news item(s) had no publication date and were left out, not guessed.")
    future = [n for n in dated if n["published"] > now + timedelta(days=1)]
    if future:
        notes.append(f"{len(future)} item(s) were dated in the future and were left out.")
    in_window = [n for n in dated if since <= n["published"] <= now + timedelta(days=1)]
    older = len(dated) - len(future) - len(in_window)
    if older:
        notes.append(f"{older} older item(s) were outside the last {days} days.")
    no_link = sum(1 for n in in_window if not n["url"])
    if no_link:
        notes.append(f"{no_link} item(s) had no link.")

    pats = _company_patterns(ticker, company_name)
    for n in in_window:
        text = f"{n['title']}. {n['summary']}"
        n["sentiment"] = score_sentiment(text)
        n["events"] = detect_events(text)
        n["uncertain_reasons"] = detect_uncertainty(text)
        n["mentions_company"] = any(p.search(text) for p in pats)
    stories = group_stories(in_window)
    relevant = [s for s in stories if s["mentions_company"]]
    other = len(stories) - len(relevant)
    if other:
        notes.append(f"{other} item(s) do not name the company in the headline or summary. They are listed but not counted in the sentiment.")

    counts = {k: sum(1 for s in relevant if s["sentiment"]["label"] == k) for k in ("positive", "neutral", "negative")}
    counts["total_relevant"] = len(relevant)
    key, label = _label(counts)
    net = round((counts["positive"] - counts["negative"]) / len(relevant), 3) if relevant else None

    # key events: news first (relevant only), then official filings
    events = []
    for ev in EVENT_PRIORITY:
        pool = [s for s in relevant if ev in s["events"]]
        official = [f for f in filings if f["event"] == ev]
        for s in pool[:2]:
            confirmed = bool(official)
            single = s["sources_count"] == 1
            events.append({"type": ev, "label": EVENT_LABELS[ev], "headline": s["title"], "summary": _short(s["summary"] or s["title"]),
                           "published_at": _iso(s["published"]), "source": s["publisher"], "url": s["url"],
                           "sentiment": s["sentiment"]["label"], "source_type": "news",
                           "uncertain": bool(s["uncertain_reasons"]), "sources_count": s["sources_count"],
                           "confirmed_by_filing": confirmed,
                           "why_it_matters": WHY_IT_MATTERS[ev]})
            if ev in ("acquisition", "regulatory", "leadership") and single and not confirmed:
                s["uncertain_reasons"] = s["uncertain_reasons"] + ["only one source reports this and no official announcement was found"]
                events[-1]["uncertain"] = True
        for f in official[:1]:
            events.append({"type": ev, "label": EVENT_LABELS[ev], "headline": f["title"], "summary": f["summary"],
                           "published_at": _iso(f["published"]), "source": f["publisher"], "url": f["url"],
                           "sentiment": "not scored", "source_type": "official", "uncertain": False, "sources_count": 1,
                           "confirmed_by_filing": True, "why_it_matters": WHY_IT_MATTERS[ev]})

    conflicts = find_conflicts(relevant)
    uncertain = [_ref(s) | {"reasons": s["uncertain_reasons"]} for s in relevant if s["uncertain_reasons"]][:8]
    announcements = [{"form": f["form"], "title": f["title"], "summary": f["summary"], "items": f["items"],
                      "publisher": f["publisher"], "event": f["event"], "published_at": _iso(f["published"]),
                      "url": f["url"]} for f in sorted(filings, key=lambda x: x["published"], reverse=True)][:15]

    status = "ok"
    attempted = [s for s in sources if s["status"] != "not_available"]
    failed = [s for s in attempted if s["status"] == "failed"]
    if attempted and len(failed) == len(attempted):
        status = "unavailable"
    elif not relevant and not stories and not filings:
        status = "empty"
    elif failed or any(s["status"] == "not_available" for s in sources):
        status = "partial"

    ev_counts = {}
    for e in events:
        ev_counts[e["label"]] = ev_counts.get(e["label"], 0) + 1
    if status == "unavailable":
        summary = ("News could not be retrieved right now, so there is no news analysis. Nothing was made up. "
                   "Try Refresh in a few minutes.")
    elif status == "empty":
        summary = f"No news about {ticker} was found in the last {days} days from the connected sources. Nothing was made up."
    else:
        parts = [f"In the last {days} days, {len(relevant)} news stor{'y' if len(relevant) == 1 else 'ies'} name{'s' if len(relevant) == 1 else ''} the company: "
                 f"{counts['positive']} positive, {counts['neutral']} neutral and {counts['negative']} negative."]
        if key == "insufficient":
            parts.append("That is too few to give an overall sentiment label.")
        else:
            parts.append(f"Overall sentiment: {label.lower()}.")
        if ev_counts:
            parts.append("Events found: " + ", ".join(f"{k.lower()} ({v})" for k, v in ev_counts.items()) + ".")
        if conflicts:
            parts.append(f"{len(conflicts)} conflicting set(s) of reports were found.")
        if uncertain:
            parts.append(f"{len(uncertain)} report(s) are uncertain or unconfirmed.")
        parts.append("Sentiment comes from headlines and short summaries, so treat it as a rough signal.")
        summary = " ".join(parts)

    for s in sources:
        if s["status"] == "failed":
            notes.append(f"{s['name']} could not be reached: {s['detail']}")
    return {
        "agent": "news", "ticker": ticker, "market": market, "company_name": company_name, "days": days,
        "as_of": _iso(now), "status": status,
        "assessment": {"key": key, "label": label, "summary": summary, "counts": counts, "net_score": net},
        "events": events, "conflicts": conflicts, "uncertain": uncertain, "announcements": announcements,
        "items": [_public(s) for s in stories][:MAX_ITEMS], "sources": sources, "data_notes": notes,
        "limitations": [
            "Sentiment is based on headlines and short summaries and uses a fixed word list. It cannot understand context, sarcasm or numbers.",
            "News comes from Yahoo Finance (headlines, summaries and links). Full articles are not read.",
            "Official announcements are company press releases issued through news wires (any market) and, for US-listed companies, SEC filings. For SEC filings only the form type and item codes are used, not the document text. Filings published only on the NSE or BSE websites are not connected yet.",
            "The 'why it may matter' lines are general explanations of each type of event. They do not say how the price will move.",
            "If no news is found the agent says so. It never makes up news to fill a gap.",
            DISCLAIMER,
        ],
        "disclaimer": DISCLAIMER,
        "meta": {"retrieved_at": _iso(now), "window_start": _iso(since),
                 "content_hash": md.sha256_of(sorted(s["id"] for s in stories))},
    }


# ---------- 7. fetching (network) ----------
def _fetch_yahoo(ticker: str, count: int = MAX_ITEMS) -> list:
    import yfinance as yf
    t = yf.Ticker(ticker)
    try:
        return t.get_news(count=count) or []
    except TypeError:
        return t.get_news() or []
    except AttributeError:
        return t.news or []


def _fetch_yahoo_press(ticker: str, count: int = 20) -> list:
    import yfinance as yf
    try:
        return yf.Ticker(ticker).get_news(count=count, tab="press releases") or []
    except (TypeError, AttributeError) as e:                   # older yfinance without the tab option
        raise md.ProviderError("This yfinance version cannot fetch press releases. Update yfinance to use them.") from e


def _sec_get(url: str):
    import requests
    ua = os.environ.get("SEC_USER_AGENT") or "EquityLens student project (set SEC_USER_AGENT with your name and email)"
    r = requests.get(url, headers={"User-Agent": ua, "Accept-Encoding": "gzip, deflate"}, timeout=10)
    if r.status_code in (403, 429):
        raise md.ProviderError("SEC EDGAR refused the request. Set the SEC_USER_AGENT variable to your name and email.")
    r.raise_for_status()
    return r.json()


def _sec_cik(ticker: str) -> Optional[int]:
    data = md._cached(("sec-tickers",), 86400, lambda: _sec_get(SEC_TICKERS_URL))
    for v in data.values():
        if str(v.get("ticker", "")).upper() == ticker.upper():
            return int(v["cik_str"])
    return None


def _fetch_filings(ticker: str, since: datetime) -> tuple[list[dict], bool]:
    """Returns (filings, found). found is False when the SEC has no company with this ticker."""
    cik = _sec_cik(ticker)
    if cik is None:
        return [], False
    sub = md._cached(("sec-sub", cik), 900, lambda: _sec_get(SEC_SUBMISSIONS_URL.format(cik=cik)))
    return parse_sec_filings(sub, cik, since), True


def analyze(ticker: str, market: str, days: int = DEFAULT_DAYS) -> dict:
    """Never raises for missing news: the report carries a status instead. Only the company name lookup
    is optional. Sources that fail are listed under `sources` and in `data_notes`."""
    now = datetime.now(timezone.utc)
    try:
        company_name = md.get_profile(ticker)["profile"].get("company_name")
    except md.MarketDataError:
        company_name = None

    sources, news, filings = [], [], []
    try:
        raw = md._cached(("yahoo-news", ticker), 600, lambda: _fetch_yahoo(ticker))
        news = [n for n in (normalize_yahoo(r) for r in raw) if n]
        sources.append({"name": "Yahoo Finance news", "kind": "news", "status": "ok", "count": len(news),
                        "detail": "Headlines, summaries and links via yfinance."})
    except Exception as e:                                   # network, provider or version problems
        sources.append({"name": "Yahoo Finance news", "kind": "news", "status": "failed", "count": 0, "detail": str(e)[:160]})

    base = ticker.upper()
    if market in US_MARKETS and "." not in base:
        try:
            filings, found = _fetch_filings(base, now - timedelta(days=days))
            detail = "Official filings: 8-K, 6-K, 10-K, 10-Q, 20-F." if found else "No SEC company found for this ticker."
            sources.append({"name": "SEC EDGAR filings", "kind": "official", "status": "ok", "count": len(filings), "detail": detail})
        except Exception as e:
            sources.append({"name": "SEC EDGAR filings", "kind": "official", "status": "failed", "count": 0, "detail": str(e)[:160]})
    else:
        sources.append({"name": "Exchange filings (NSE, BSE)", "kind": "official", "status": "not_available", "count": 0,
                        "detail": "SEC filings cover US-listed companies only. Filings published only on the NSE or BSE websites are not connected yet."})

    press: list[dict] = []
    try:
        raw_press = md._cached(("yahoo-press", ticker), 600, lambda: _fetch_yahoo_press(ticker))
        press = parse_press_releases(raw_press, now - timedelta(days=days), now)
        sources.append({"name": "Company press releases", "kind": "official", "status": "ok", "count": len(press),
                        "detail": "Releases the company issued through news wires, via Yahoo Finance."})
    except Exception as e:
        sources.append({"name": "Company press releases", "kind": "official", "status": "failed", "count": 0, "detail": str(e)[:160]})
    press_ids = {p["id"] for p in press}
    news = [n for n in news if n["id"] not in press_ids]          # a press release is not counted as news as well
    return build_report(ticker, market, company_name, news, filings + press, sources, days, now)
