import hashlib
import re
from datetime import datetime, timedelta, timezone

import inspect

from app.agents.base import AgentContext, ClaimBuilder
from app.data.markets import get_market, get_market_universe
from app.models import SourceDocument
from app.schemas.agents import AgentResult, AgentStatus, NewsItem, NewsOutput, Signal
from app.services.llm import safe_llm_classify_sentiment, safe_llm_summarize
from app.services.market_data import ProviderError, normalize_ticker
from app.services.sec_edgar import SecEdgarProvider

MAX_AGE_DAYS = 30
EVENT_KEYWORDS = {
    "leadership": ("ceo", "cfo", "chief executive", "chief financial", "managing director", "chairman", "resign", "resignation", "appointed", "appointment"),
    "earnings": ("earnings", "results", "profit", "revenue", "quarter", "q1", "q2", "q3", "q4", "margin", "nii", "income", "10-k", "10-q"),
    "acquisition": ("acquire", "acquisition", "merger", "takeover", "buyout"),
    "ownership_change": ("stake", "stake sale", "stake-sale", "bulk deal", "bulk deals", "block deal", "block deals"),
    "regulatory": ("sebi", "rbi", "sec", "regulator", "penalty", "fine", "probe", "investigation", "ban", "tax notice", "8-k"),
}

# Compiled with word boundaries so "bank" does not match "ban", "refine" does not match "fine", etc.
EVENT_PATTERNS = {
    event: re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words) + r")\b", re.IGNORECASE)
    for event, words in EVENT_KEYWORDS.items()
}

TICKER_ALIASES: dict[str, tuple[str, ...]] = {
    "RELIANCE": ("reliance", "ril"),
    "TCS": ("tcs", "tata consultancy services", "tata consultancy"),
    "HDFCBANK": ("hdfc bank", "hdfc"),
    "INFY": ("infosys", "infy"),
    "ICICIBANK": ("icici bank", "icici"),
    "HINDUNILVR": ("hindustan unilever", "hul", "hind unilever"),
    "ITC": ("itc",),
    "SBIN": ("state bank of india", "sbi", "sbin"),
    "BHARTIARTL": ("bharti airtel", "airtel"),
    "KOTAKBANK": ("kotak mahindra bank", "kotak bank", "kotak"),
    "LT": ("larsen & toubro", "larsen and toubro", "l&t", "larsen"),
    "AXISBANK": ("axis bank", "axis"),
    "ASIANPAINT": ("asian paints", "asian paint"),
    "MARUTI": ("maruti suzuki", "maruti"),
    "SUNPHARMA": ("sun pharma", "sun pharmaceutical"),
    "TITAN": ("titan",),
    "BAJFINANCE": ("bajaj finance", "bajfinance"),
    "NESTLEIND": ("nestle india", "nestle", "nestlé"),
    "WIPRO": ("wipro",),
    "ULTRACEMCO": ("ultratech cement", "ultratech"),
}

NON_ARTICLE_PATTERNS = [
    r"\b(?:share|stock)\s+price\s+today\b(?!\s*:)",
    r"\b(?:share|stock)\s+price\s*,\s*news\s*,\s*quote\b",
    r"\b(?:share|stock)\s+price\s+(?:and|&)\s+chart\b",
    r"\b(?:share|stock)\s+price\s*[-–—]\s*[^:]+$",
    r"\blive\s+nse\b",
]
NON_ARTICLE_RE = re.compile("|".join(NON_ARTICLE_PATTERNS), re.IGNORECASE)

PRICE_COMMENTARY_RE = re.compile(
    r"\b(?:share|stock)\s+price\b.*\bprice\s+action\b",
    re.IGNORECASE,
)
PRICE_NEWS_ACTION_RE = re.compile(
    r"\b(?:rises?|falls?|gains?|drops?|jumps?|surges?|climbs?|slips?|declines?|"
    r"beats?|misses?|announces?|reports?|results?|profit|revenue|orders?)\b",
    re.IGNORECASE,
)
ROUNDUP_RE = re.compile(
    r"\bstocks?\s+in\s+news\b|\b(?:stocks?|shares?|companies)\s+to\s+(?:watch|track)\b|"
    r"\bstocks?\s+in\s+focus\b|\b\d+\s+other\s+stocks?\b|"
    r"\b(?:results|earnings)\b[^:]{0,30}:\s*[^.]{0,180}\bothers?\b|"
    r"\bmarket\s+(?:update|wrap|roundup)\b|\bplayers\s+in\s+focus\b|\btrade\s+spotlight\b",
    re.IGNORECASE,
)

# General rule for price commentary: movement verb + (percent, ₹ amount, or session/week wording)
# with no corporate-event keyword.
PRICE_VERB_RE = re.compile(
    r"\b(?:surges?|climbs?|drifts?|eases?|gains?|falls?|drops?|rises?|slips?|jumps?|declines?|rallies|tumbles?|slides?|crashes?|cools?)\b",
    re.IGNORECASE,
)
PRICE_QUANT_OR_TIMEFRAME_RE = re.compile(
    r"\d[\d.,]*\s*%|(?:[₹\$]|rs\.?|inr)\s*[\d.,]+|\b(?:sessions?|straight\s+session|weeks?|week['’]s|intraday|day|close|high|low|levels?)\b|\bprice\s+action\b",
    re.IGNORECASE,
)

SPECULATION_RE = re.compile(
    r"\b(?:rumou?rs?|speculat(?:e|es|ed|ing|ion)|unconfirmed|chatter|buzz|"
    r"may\s+(?:acquire|merge|announce|buy)|could\s+(?:acquire|merge|announce|buy)|"
    r"expected\s+to|preview)\b",
    re.IGNORECASE,
)


def matches_company_or_alias(title: str, ticker: str, company: str = "") -> bool:
    """Check if the title mentions the ticker, company name, or known aliases."""
    ticker_clean = normalize_ticker(ticker).upper() if ticker else ""
    candidates = set()
    if ticker_clean:
        candidates.add(ticker_clean.lower())
    if company:
        candidates.add(company.lower())
    for alias in TICKER_ALIASES.get(ticker_clean, ()):
        candidates.add(alias.lower())

    low = title.lower()
    for cand in candidates:
        pat = r"(?:\b|(?<=[^a-zA-Z0-9]))" + re.escape(cand) + r"(?:\b|(?=[^a-zA-Z0-9]))"
        if re.search(pat, low):
            return True
    return False


def is_non_article_page(title: str) -> bool:
    """Detect price-page title forms without excluding price-movement reporting."""
    if PRICE_COMMENTARY_RE.search(title) or PRICE_NEWS_ACTION_RE.search(title):
        return False
    return bool(NON_ARTICLE_RE.search(title))


def event_type(title: str, company: str = "", ticker: str = "") -> str:
    """Classify a news headline into an event type.

    Parameters
    ----------
    title:   The article headline.
    company: Human-readable company name from UNIVERSE (e.g. "HDFC Bank").
    ticker:  NSE ticker symbol (e.g. "HDFCBANK").

    Notes
    -----
    Name-matching can misattribute headlines. For example, "L&T" in a headline
    may refer to a mutual fund promoted by Larsen & Toubro rather than the
    company itself. Treat ``market_wide`` and ``price_commentary`` tags as
    heuristic, not authoritative.
    """
    # 1. Multi-stock roundup
    if ROUNDUP_RE.search(title):
        return "roundup"

    # 2. Corporate event keywords (earnings, acquisition, regulatory)
    for event, pat in EVENT_PATTERNS.items():
        if pat.search(title):
            return event

    # 3. General rule for price commentary:
    # Movement verb + (percent, ₹ amount, or session/week wording) and no corporate-event keyword
    has_movement_verb = bool(PRICE_VERB_RE.search(title))
    has_quant_or_time = bool(PRICE_QUANT_OR_TIMEFRAME_RE.search(title))
    has_price_phrase = bool(PRICE_COMMENTARY_RE.search(title) or "technical levels" in title.lower())

    if (has_movement_verb and has_quant_or_time) or has_price_phrase:
        return "price_commentary"

    # 4. Company relevance check: headline names neither company nor ticker nor alias -> market_wide
    if ticker and not matches_company_or_alias(title, ticker, company):
        return "market_wide"

    return "other"


def article_hash(title: str, url: str, published: datetime | None) -> str:
    return hashlib.sha256(f"{title}|{url}|{published.isoformat() if published else ''}".encode()).hexdigest()


class NewsAgent:
    name = "news"

    def run(self, ctx: AgentContext) -> AgentResult:
        if ctx.as_of:
            return AgentResult(agent=self.name, status=AgentStatus.unavailable,
                               limitations=["News is not point-in-time and is skipped in replay mode"])
        now = ctx.now or datetime.now(timezone.utc)
        ticker = normalize_ticker(ctx.ticker)
        mkt = get_market(ctx.market_code)
        locale = (mkt or {}).get("news_locale", {"hl": "en-IN", "gl": "IN", "ceid": "IN:en", "query_label": "NSE stock"})
        company = get_market_universe(ctx.market_code).get(ticker, ticker)
        query = f"{company} {ticker} {locale['query_label']}"
        sig = inspect.signature(ctx.news.fetch)
        if "hl" in sig.parameters:
            articles = ctx.news.fetch(query, limit=15, hl=locale["hl"], gl=locale["gl"], ceid=locale["ceid"])
        else:
            articles = ctx.news.fetch(query, limit=15)  # ProviderError propagates (supervisor retries)

        extra_limitations: list[str] = []
        filings_articles: list = []
        if ctx.market_code in ("NASDAQ", "NYSE"):
            filings_provider = ctx.filings
            if filings_provider is None and getattr(ctx.news, "name", "") == "google-news-rss":
                filings_provider = SecEdgarProvider()
            if filings_provider is not None and hasattr(filings_provider, "fetch_filings"):
                try:
                    filings_articles = filings_provider.fetch_filings(ticker, limit=5)
                except ProviderError as exc:
                    extra_limitations.append(f"Official SEC EDGAR filings unavailable: {exc}")
        else:
            extra_limitations.append(
                f"Official exchange announcement feed is not integrated for {ctx.market_code}; using permitted secondary news"
            )

        # Official filings first so they take precedence in source ordering
        combined_articles = list(filings_articles) + list(articles)

        seen, kept, excluded_non_articles = set(), [], 0
        for a in combined_articles:
            key = a.url or a.title
            pub = a.published_at
            if pub is not None and pub.tzinfo is None:
                pub = pub.replace(tzinfo=timezone.utc)
            if key in seen or (pub is not None and pub < now - timedelta(days=MAX_AGE_DAYS)):
                continue
            seen.add(key)
            if is_non_article_page(a.title):
                excluded_non_articles += 1
                continue
            kept.append(a)
        if not kept:
            limitations = [f"No news found for {ticker} in the last {MAX_AGE_DAYS} days"] + extra_limitations
            if excluded_non_articles:
                limitations.append(f"{excluded_non_articles} items excluded as non-article pages")
            return AgentResult(agent=self.name, status=AgentStatus.unavailable,
                               limitations=limitations)

        limitations = ["Sentiment labels are AI-classified from headlines and snippets, not full articles"] + extra_limitations
        sentiment_excluded = {"roundup", "price_commentary", "market_wide"}
        scored = [(i, a) for i, a in enumerate(kept) if event_type(a.title, company, ticker) not in sentiment_excluded]
        labels = safe_llm_classify_sentiment(ctx.llm, [a.title for _, a in scored], limitations) if scored else []
        labels_by_index = {i: label for (i, _), label in zip(scored, labels)}
        b, items = ClaimBuilder(self.name), []
        corporate_events: list[dict] = []
        cluster_map: dict[str, dict] = {}
        material_event_types = {"earnings", "acquisition", "ownership_change", "regulatory", "leadership"}
        for i, a in enumerate(kept):
            label = labels_by_index.get(i, "neutral")
            is_official = (a.publisher or "").upper() == "SEC EDGAR"
            source_tier = "official" if is_official else "secondary"
            confidence = 0.95 if is_official else 0.75
            ev_type = event_type(a.title, company, ticker)
            h = article_hash(a.title, a.url, a.published_at)
            source_document_id = None
            if ctx.task_id is not None:
                source_document = SourceDocument(
                    task_id=ctx.task_id,
                    source_type="announcement" if is_official else "news",
                    title=a.title,
                    source_url=a.url,
                    published_at=a.published_at,
                    retrieved_at=now,
                    content_hash=h,
                    content_excerpt=f"{a.title} {a.snippet}".strip(),
                )
                ctx.db.add(source_document)
                ctx.db.flush()
                source_document_id = source_document.source_id
            date_str = a.published_at.date().isoformat() if a.published_at else "undated"
            cid = b.fact(
                f"{date_str}: {a.title}",
                h,
                a.title,
                url=a.url,
                source_document_id=source_document_id,
                reporting_period=date_str,
                retrieved_at=now.isoformat(),
            )
            items.append(
                NewsItem(
                    title=a.title,
                    url=a.url,
                    published_at=a.published_at,
                    sentiment=label,
                    event_type=ev_type,
                    content_hash=h,
                    publisher=a.publisher,
                    source_tier=source_tier,
                    confidence=confidence,
                )
            )
            if ev_type in material_event_types:
                is_speculative = bool(SPECULATION_RE.search(a.title or ""))
                ev_conf = 0.40 if is_speculative else confidence
                ev_status = (
                    "unconfirmed_speculative"
                    if is_speculative
                    else ("official_confirmed" if is_official else "secondary_reported")
                )
                corporate_events.append({
                    "event_type": ev_type,
                    "title": a.title,
                    "event_date": date_str,
                    "retrieved_at": now.isoformat(),
                    "publisher": a.publisher,
                    "source_tier": source_tier,
                    "source_url": a.url,
                    "sentiment": label,
                    "confidence": ev_conf,
                    "verification_status": ev_status,
                    "is_speculative": is_speculative,
                    "claim_id": cid,
                })
            norm_title = re.sub(r"[^a-z0-9 ]+", "", (a.title or "").lower()).strip()
            if norm_title:
                cluster = cluster_map.setdefault(norm_title, {
                    "narrative": a.title,
                    "event_type": ev_type,
                    "count": 0,
                    "sources": [],
                    "has_official": False,
                })
                cluster["count"] += 1
                cluster["sources"].append(a.url)
                if is_official:
                    cluster["has_official"] = True
        if ctx.task_id is not None:
            ctx.db.commit()

        event_timeline = sorted(
            corporate_events,
            key=lambda e: (e["event_date"] == "undated", e["event_date"], 0 if e["source_tier"] == "official" else 1),
        )
        narrative_clusters = [c for c in cluster_map.values() if c["count"] > 1]

        scored_labels = list(labels_by_index.values())
        pos, neg = scored_labels.count("positive"), scored_labels.count("negative")
        net = (pos - neg) / len(scored_labels) if scored_labels else 0
        signal = Signal.bullish if net >= 0.3 else Signal.bearish if net <= -0.3 else Signal.neutral
        if excluded_non_articles:
            limitations.append(f"{excluded_non_articles} items excluded as non-article pages")
        price_commentary_count = sum(item.event_type == "price_commentary" for item in items)
        if price_commentary_count:
            limitations.append(
                f"{price_commentary_count} price-commentary item(s) listed but excluded from sentiment scoring. "
                "Headlines combining a price move and a stated reason (e.g. analyst concerns) "
                "are treated as price commentary and excluded from sentiment."
            )
        market_wide_count = sum(item.event_type == "market_wide" for item in items)
        if market_wide_count:
            limitations.append(
                f"{market_wide_count} market-wide headline(s) excluded from sentiment scoring. "
                "Name matching may misattribute headlines where a name fragment (e.g. 'L&T') "
                "refers to a fund or index constituent rather than the researched company."
            )
        for ev in ("earnings", "acquisition", "regulatory", "ownership_change", "leadership"):
            sent = {i.sentiment for i in items if i.event_type == ev}
            if {"positive", "negative"} <= sent:
                limitations.append(f"Conflicting reports on {ev} events: both positive and negative coverage")
        spec_count = sum(1 for ev in corporate_events if ev.get("is_speculative"))
        if spec_count:
            limitations.append(
                f"{spec_count} corporate-event item(s) contain speculative or rumour wording and are flagged as unconfirmed"
            )
        summary, has_llm_summary = safe_llm_summarize(
            ctx.llm,
            self.name,
            {"headlines reviewed": str(len(items)), "positive": str(pos),
             "negative": str(neg), "neutral": str(len(scored_labels) - pos - neg)},
            limitations,
        )
        if has_llm_summary:
            b.interpret(summary, key="summary")
        from app.algorithms.live_ml import news_ml_sentiment_insights

        scored_titles = [items[idx].title for idx in sorted(labels_by_index.keys()) if idx < len(items)]
        news_ml = news_ml_sentiment_insights(scored_titles, scored_labels)

        out = NewsOutput(
            items=items,
            signal=signal,
            summary=summary,
            corporate_events=corporate_events,
            event_timeline=event_timeline,
            narrative_clusters=narrative_clusters,
            model_insights=news_ml,
        )
        return AgentResult(agent=self.name, status=AgentStatus.success, data=out.model_dump(mode="json"),
                           claims=b.claims, limitations=limitations)
