import hashlib
import re
from datetime import datetime, timedelta, timezone

from app.agents.base import AgentContext, ClaimBuilder
from app.data.universe import UNIVERSE
from app.models import SourceDocument
from app.schemas.agents import AgentResult, AgentStatus, NewsItem, NewsOutput, Signal
from app.services.market_data import normalize_ticker

MAX_AGE_DAYS = 30
EVENT_KEYWORDS = {
    "earnings": ("earnings", "results", "profit", "revenue", "quarter", "q1", "q2", "q3", "q4"),
    "acquisition": ("acquire", "acquisition", "merger", "takeover", "stake", "buyout"),
    "regulatory": ("sebi", "rbi", "regulator", "penalty", "fine", "probe", "investigation", "ban", "tax notice"),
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
    r"\b(?:results|earnings)\b[^:]{0,30}:\s*[^.]{0,180}\bothers?\b",
    re.IGNORECASE,
)


def is_non_article_page(title: str) -> bool:
    """Detect price-page title forms without excluding price-movement reporting."""
    if PRICE_COMMENTARY_RE.search(title) or PRICE_NEWS_ACTION_RE.search(title):
        return False
    return bool(NON_ARTICLE_RE.search(title))


def event_type(title: str) -> str:
    low = title.lower()
    if ROUNDUP_RE.search(title):
        return "roundup"
    if PRICE_COMMENTARY_RE.search(title):
        return "price_commentary"
    for event, words in EVENT_KEYWORDS.items():
        if any(w in low for w in words):
            return event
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
        company = UNIVERSE.get(ticker, ticker)
        articles = ctx.news.fetch(f"{company} {ticker} NSE stock", limit=15)  # ProviderError propagates (supervisor retries)

        seen, kept, excluded_non_articles = set(), [], 0
        for a in articles:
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
            limitations = [f"No news found for {ticker} in the last {MAX_AGE_DAYS} days"]
            if excluded_non_articles:
                limitations.append(f"{excluded_non_articles} items excluded as non-article pages")
            return AgentResult(agent=self.name, status=AgentStatus.unavailable,
                               limitations=limitations)

        sentiment_excluded = {"roundup", "price_commentary"}
        scored = [(i, a) for i, a in enumerate(kept) if event_type(a.title) not in sentiment_excluded]
        labels = ctx.llm.classify_sentiment([a.title for _, a in scored]) if scored else []
        if len(labels) != len(scored):
            labels = ["neutral"] * len(scored)
        labels_by_index = {i: label for (i, _), label in zip(scored, labels)}
        b, items = ClaimBuilder(self.name), []
        for i, a in enumerate(kept):
            label = labels_by_index.get(i, "neutral")
            h = article_hash(a.title, a.url, a.published_at)
            source_document_id = None
            if ctx.task_id is not None:
                source_document = SourceDocument(
                    task_id=ctx.task_id, source_type="news", title=a.title, source_url=a.url,
                    published_at=a.published_at, retrieved_at=now, content_hash=h,
                    content_excerpt=f"{a.title} {a.snippet}".strip())
                ctx.db.add(source_document)
                ctx.db.flush()
                source_document_id = source_document.source_id
            date = a.published_at.date().isoformat() if a.published_at else "undated"
            b.fact(f"{date}: {a.title}", h, a.title, url=a.url, source_document_id=source_document_id)
            items.append(NewsItem(title=a.title, url=a.url, published_at=a.published_at, sentiment=label,
                                  event_type=event_type(a.title), content_hash=h))
        if ctx.task_id is not None:
            ctx.db.commit()

        scored_labels = list(labels_by_index.values())
        pos, neg = scored_labels.count("positive"), scored_labels.count("negative")
        net = (pos - neg) / len(scored_labels) if scored_labels else 0
        signal = Signal.bullish if net >= 0.3 else Signal.bearish if net <= -0.3 else Signal.neutral
        limitations = ["Sentiment labels are AI-classified from headlines and snippets, not full articles"]
        if excluded_non_articles:
            limitations.append(f"{excluded_non_articles} items excluded as non-article pages")
        price_commentary_count = sum(item.event_type == "price_commentary" for item in items)
        if price_commentary_count:
            limitations.append(
                f"{price_commentary_count} price-commentary item(s) listed but excluded from sentiment scoring"
            )
        for ev in ("earnings", "acquisition", "regulatory"):
            sent = {i.sentiment for i in items if i.event_type == ev}
            if {"positive", "negative"} <= sent:
                limitations.append(f"Conflicting reports on {ev} events: both positive and negative coverage")
        summary = ctx.llm.summarize(self.name, {"headlines reviewed": str(len(items)), "positive": str(pos),
                                                "negative": str(neg),
                                                "neutral": str(len(scored_labels) - pos - neg)})
        b.interpret(summary, key="summary")
        out = NewsOutput(items=items, signal=signal, summary=summary)
        return AgentResult(agent=self.name, status=AgentStatus.success, data=out.model_dump(mode="json"),
                           claims=b.claims, limitations=limitations)
