import hashlib
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.services.agents.base import BaseResearchAgent
from app.services.market_data_service import get_yf_symbol

logger = logging.getLogger(__name__)

POSITIVE_WORDS = {
    "beat", "beats", "surge", "surges", "growth", "record", "profit", "upgrade",
    "upgraded", "outperform", "bullish", "strong", "gain", "gains", "expansion",
    "partnership", "launch", "launches", "approval", "approved", "dividend",
    "buyback", "repurchase", "innovation", "soar", "soars", "rally", "exceeds",
    "rebound", "awarded", "raise", "raises", "optimistic",
}

NEGATIVE_WORDS = {
    "miss", "misses", "drop", "drops", "fall", "falls", "decline", "declines",
    "downgrade", "downgraded", "bearish", "lawsuit", "probe", "investigation",
    "loss", "losses", "cut", "cuts", "layoff", "layoffs", "warning", "warned",
    "risk", "weak", "slump", "plunge", "plunges", "recall", "fine", "fined",
    "delay", "antitrust", "headwind", "headwinds", "underperform", "penalty",
}

EVENT_RULES: List[Tuple[str, List[str], str]] = [
    (
        "Earnings & Guidance",
        ["earnings", "quarter", "q1", "q2", "q3", "q4", "revenue", "eps", "guidance", "results"],
        "Signals operational momentum, margin trajectory, and management outlook.",
    ),
    (
        "M&A & Partnerships",
        ["acquire", "acquisition", "merger", "deal", "stake", "partnership", "joint venture", "buyout"],
        "May reshape market share, capital allocation, and long-term strategic growth.",
    ),
    (
        "Regulatory & Legal",
        ["sec", "fda", "antitrust", "regulatory", "regulation", "lawsuit", "investigation", "probe", "court", "fine", "approval"],
        "Introduces compliance, legal, or licensing catalysts that affect valuation.",
    ),
    (
        "Dividends & Capital",
        ["dividend", "buyback", "repurchase", "split", "offering", "bond"],
        "Directly impacts shareholder capital returns and balance-sheet structure.",
    ),
    (
        "Leadership & Strategy",
        ["ceo", "cfo", "chair", "board", "restructuring", "layoff", "appoint", "resign"],
        "Indicates governance shifts or cost-discipline initiatives.",
    ),
    (
        "Product & Operations",
        ["launch", "product", "ai", "chip", "plant", "factory", "contract", "order"],
        "Reflects commercial execution and future revenue pipeline.",
    ),
]

OFFICIAL_PUBLISHERS = {"pr newswire", "business wire", "globe newswire", "accesswire", "sec", "nse", "bse"}


def _classify_sentiment(text: str) -> Tuple[str, int]:
    tokens = set(text.lower().replace(",", " ").replace(".", " ").replace(":", " ").split())
    pos = len(tokens & POSITIVE_WORDS)
    neg = len(tokens & NEGATIVE_WORDS)
    score = pos - neg
    if score > 0:
        return "Positive", score
    if score < 0:
        return "Negative", score
    return "Neutral", 0


def _detect_events(text: str) -> Tuple[List[str], str]:
    lower = text.lower()
    events: List[str] = []
    rationale = "General market commentary affecting short-term investor sentiment."
    for label, kws, why in EVENT_RULES:
        if any(kw in lower for kw in kws):
            events.append(label)
            if len(events) == 1:
                rationale = why
    return (events or ["Market Update"]), rationale


def _normalize_news_item(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize both yfinance 1.8 nested `content` items and flat news dicts."""
    content = raw.get("content") if isinstance(raw.get("content"), dict) else raw
    title = (content.get("title") or "Untitled Market News").strip()
    summary = (content.get("summary") or content.get("description") or "").strip()
    pub_date = content.get("pubDate") or content.get("displayTime")
    if not pub_date and raw.get("providerPublishTime"):
        try:
            pub_date = datetime.fromtimestamp(int(raw["providerPublishTime"]), tz=timezone.utc).isoformat()
        except Exception:
            pub_date = None

    provider = content.get("provider")
    publisher = (
        provider.get("displayName")
        if isinstance(provider, dict)
        else (content.get("publisher") or "Yahoo Finance")
    )
    publisher = publisher or "Market Wire"

    canonical = content.get("canonicalUrl") or content.get("clickThroughUrl")
    url: Optional[str] = None
    if isinstance(canonical, dict):
        url = canonical.get("url")
    elif isinstance(content.get("link"), str):
        url = content.get("link")

    combined = f"{title} {summary}"
    sentiment, score = _classify_sentiment(combined)
    events, investor_impact = _detect_events(combined)
    is_official = (
        any(op in publisher.lower() for op in OFFICIAL_PUBLISHERS)
        or "announces" in title.lower()
        or "press release" in combined.lower()
    )

    content_hash = hashlib.sha256(f"{title}|{url}|{pub_date}".encode("utf-8")).hexdigest()

    return {
        "title": title,
        "summary": summary,
        "publisher": publisher,
        "published_at": pub_date,
        "source_url": url,
        "sentiment": sentiment,
        "sentiment_score": score,
        "events": events,
        "event_category": events[0],
        "is_official_announcement": is_official,
        "investor_impact": investor_impact,
        "content_hash": content_hash,
    }


class NewsSentimentAgent(BaseResearchAgent):
    """
    Module 5 Agent: Retrieves recent financial news and company announcements,
    summarizes corporate events (earnings, M&A, regulatory), classifies sentiment,
    attaches source links & dates, and flags conflicting reports.
    """

    @property
    def agent_name(self) -> str:
        return "news_sentiment_agent"

    async def analyze(
        self,
        ticker: str,
        market: str,
        period: str,
        market_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        import yfinance as yf

        analyzed_at = datetime.now(timezone.utc).isoformat()
        profile = market_data.get("profile") or {}
        company_name = profile.get("company_name") or ticker
        yf_symbol = market_data.get("yf_symbol") or get_yf_symbol(ticker, market)

        raw_news = market_data.get("news_items")
        if raw_news is None:
            raw_news = market_data.get("news")
        if raw_news is None:
            try:
                raw_news = yf.Ticker(yf_symbol).news or []
            except Exception as e:
                logger.warning(f"Failed to fetch news for {yf_symbol}: {e}")
                raw_news = []

        articles = [_normalize_news_item(item) for item in raw_news[:12] if isinstance(item, dict)]

        pos_count = sum(1 for a in articles if a["sentiment"] == "Positive")
        neg_count = sum(1 for a in articles if a["sentiment"] == "Negative")
        neu_count = sum(1 for a in articles if a["sentiment"] == "Neutral")
        official_count = sum(1 for a in articles if a["is_official_announcement"])

        if not articles:
            return {
                "agent_name": self.agent_name,
                "analyzed_at": analyzed_at,
                "ticker": ticker,
                "market": market,
                "yf_symbol": yf_symbol,
                "status": "UNAVAILABLE",
                "overall_sentiment": "Unavailable",
                "sentiment_score": 0.0,
                "sentiment_breakdown": {
                    "total_articles": 0,
                    "positive": 0,
                    "negative": 0,
                    "neutral": 0,
                    "official_announcements": 0,
                    "conflicting_signals": False,
                },
                "corporate_events": [],
                "articles": [],
                "conflicting_reports": [
                    f"No verified news articles were returned for {company_name} ({yf_symbol}); news is not fabricated."
                ],
                "sources": [],
                "explanation": (
                    f"No recent news articles were returned by the market news feed for {company_name} ({yf_symbol}). "
                    "News sentiment is marked as unavailable rather than fabricated."
                ),
            }

        avg_score = round(sum(a["sentiment_score"] for a in articles) / len(articles), 2)
        if pos_count > neg_count:
            overall = "Positive"
        elif neg_count > pos_count:
            overall = "Negative"
        else:
            overall = "Neutral"

        events_map: Dict[str, List[Dict[str, Any]]] = {}
        for a in articles:
            events_map.setdefault(a["event_category"], []).append(a)

        corporate_events = [
            {
                "category": cat,
                "count": len(items),
                "highlights": [i["title"] for i in items[:3]],
                "investor_relevance": items[0]["investor_impact"],
            }
            for cat, items in events_map.items()
        ]

        conflicting_reports: List[str] = []
        conflicting = pos_count > 0 and neg_count > 0
        if conflicting:
            conflicting_reports.append(
                f"Conflicting coverage detected: {pos_count} Positive vs {neg_count} Negative articles across recent headlines."
            )
        missing_links = sum(1 for a in articles if not a.get("source_url"))
        if missing_links > 0:
            conflicting_reports.append(f"{missing_links} article(s) lacked a direct canonical source URL.")

        sources = [
            {
                "source_type": "NEWS_ARTICLE",
                "title": f"[{a['publisher']}] {a['title']}"[:480],
                "source_url": a.get("source_url"),
                "published_at": a.get("published_at"),
                "retrieved_at": analyzed_at,
                "content_hash": a.get("content_hash"),
            }
            for a in articles
            if a.get("source_url")
        ]

        event_summary = ", ".join(f"{e['category']} ({e['count']})" for e in corporate_events[:3])
        explanation = (
            f"Analyzed {len(articles)} recent news items for {company_name} ({yf_symbol}): "
            f"{pos_count} Positive, {neg_count} Negative, and {neu_count} Neutral "
            f"(overall sentiment: {overall}, {official_count} official announcement(s)). "
            f"Key event themes: {event_summary}."
        )
        if conflicting:
            explanation += f" {conflicting_reports[0]}"

        return {
            "agent_name": self.agent_name,
            "analyzed_at": analyzed_at,
            "ticker": ticker,
            "market": market,
            "yf_symbol": yf_symbol,
            "status": "COMPLETED",
            "overall_sentiment": overall,
            "sentiment_score": avg_score,
            "sentiment_breakdown": {
                "total_articles": len(articles),
                "positive": pos_count,
                "negative": neg_count,
                "neutral": neu_count,
                "official_announcements": official_count,
                "conflicting_signals": conflicting,
            },
            "corporate_events": corporate_events,
            "articles": articles,
            "conflicting_reports": conflicting_reports,
            "sources": sources,
            "explanation": explanation,
        }
