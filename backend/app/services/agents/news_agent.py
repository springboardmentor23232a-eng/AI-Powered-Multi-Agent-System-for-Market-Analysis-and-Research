import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.services.agents.base import BaseResearchAgent
from app.services.market_data_service import get_yf_symbol

logger = logging.getLogger(__name__)

POSITIVE_WORDS = {
    "beat", "beats", "surge", "surges", "growth", "record", "profit", "upgrade",
    "bullish", "rally", "outperform", "strong", "gain", "gains", "expansion",
    "partnership", "launch", "approval", "dividend", "buyback", "innovation", "soar",
}

NEGATIVE_WORDS = {
    "miss", "misses", "drop", "drops", "fall", "falls", "decline", "downgrade",
    "bearish", "lawsuit", "probe", "investigation", "loss", "losses", "cut", "cuts",
    "layoff", "layoffs", "warning", "risk", "weak", "slump", "recall", "fine", "delay",
}

EVENT_KEYWORDS = {
    "Earnings": {"earnings", "quarter", "q1", "q2", "q3", "q4", "revenue", "eps", "guidance"},
    "M&A / Partnership": {"acquire", "acquisition", "merger", "deal", "partnership", "stake", "buyout"},
    "Regulatory": {"sec", "fda", "antitrust", "regulator", "regulation", "fine", "lawsuit", "court"},
    "Leadership / Strategy": {"ceo", "cfo", "chair", "board", "restructuring", "layoff", "strategy"},
}


def _classify_sentiment(text: str) -> tuple[str, int]:
    tokens = set(text.lower().replace(",", " ").replace(".", " ").split())
    pos = len(tokens & POSITIVE_WORDS)
    neg = len(tokens & NEGATIVE_WORDS)
    score = pos - neg
    if score > 0:
        return "Positive", score
    if score < 0:
        return "Negative", score
    return "Neutral", 0


def _detect_events(text: str) -> List[str]:
    lower = text.lower()
    events: List[str] = []
    for label, kws in EVENT_KEYWORDS.items():
        if any(kw in lower for kw in kws):
            events.append(label)
    return events or ["Market Update"]


def _normalize_news_item(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize both yfinance 1.8 nested `content` items and flat news dicts."""
    content = raw.get("content") if isinstance(raw.get("content"), dict) else raw
    title = content.get("title") or "Untitled Market News"
    summary = content.get("summary") or content.get("description") or ""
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

    canonical = content.get("canonicalUrl") or content.get("clickThroughUrl")
    url: Optional[str] = None
    if isinstance(canonical, dict):
        url = canonical.get("url")
    elif isinstance(content.get("link"), str):
        url = content.get("link")

    combined = f"{title} {summary}"
    sentiment, score = _classify_sentiment(combined)
    events = _detect_events(combined)

    return {
        "title": title,
        "summary": summary,
        "publisher": publisher or "Market Wire",
        "published_at": pub_date,
        "source_url": url,
        "sentiment": sentiment,
        "sentiment_score": score,
        "events": events,
    }


class NewsSentimentAgent(BaseResearchAgent):
    """
    Module 5 Agent: Retrieves recent financial news and company announcements,
    classifies sentiment (Positive / Negative / Neutral), detects corporate events,
    and attaches source links and publication timestamps.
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
        yf_symbol = market_data.get("yf_symbol") or get_yf_symbol(ticker, market)

        raw_news = market_data.get("news_items")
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

        if not articles:
            overall = "Unavailable"
            conflicting = False
            explanation = (
                f"No recent news articles were returned by the market news feed for {ticker} ({yf_symbol}). "
                "News sentiment is marked as unavailable rather than fabricated."
            )
        else:
            conflicting = pos_count > 0 and neg_count > 0
            if pos_count > neg_count:
                overall = "Positive"
            elif neg_count > pos_count:
                overall = "Negative"
            else:
                overall = "Neutral"

            conflict_note = (
                " Conflicting positive and negative headlines were detected across recent coverage."
                if conflicting
                else ""
            )
            explanation = (
                f"Analyzed {len(articles)} recent news items for {ticker} ({yf_symbol}): "
                f"{pos_count} Positive, {neg_count} Negative, and {neu_count} Neutral. "
                f"Overall news sentiment is {overall}.{conflict_note}"
            )

        return {
            "agent_name": self.agent_name,
            "analyzed_at": analyzed_at,
            "ticker": ticker,
            "market": market,
            "yf_symbol": yf_symbol,
            "status": "COMPLETED" if articles else "UNAVAILABLE",
            "overall_sentiment": overall,
            "sentiment_breakdown": {
                "total_articles": len(articles),
                "positive": pos_count,
                "negative": neg_count,
                "neutral": neu_count,
                "conflicting_signals": conflicting,
            },
            "articles": articles,
            "explanation": explanation,
        }

