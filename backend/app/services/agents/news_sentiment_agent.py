import hashlib
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.services.agents.base import BaseResearchAgent
from app.services.market_data_service import get_yf_symbol

logger = logging.getLogger(__name__)

POSITIVE_KEYWORDS = {
    "beat", "beats", "surge", "surges", "growth", "record", "profit", "upgrade",
    "upgraded", "outperform", "bullish", "strong", "gain", "gains", "rally",
    "rallies", "expansion", "partnership", "awarded", "launch", "launches",
    "approval", "approved", "dividend", "buyback", "raise", "raises", "exceeds",
    "acquisition", "acquire", "boost", "boosts", "rebound", "optimistic", "win",
}

NEGATIVE_KEYWORDS = {
    "miss", "misses", "drop", "drops", "fall", "falls", "decline", "declines",
    "downgrade", "downgraded", "underperform", "bearish", "loss", "losses",
    "lawsuit", "probe", "investigation", "fine", "fined", "penalty", "recall",
    "layoff", "layoffs", "cut", "cuts", "warning", "warned", "slump", "plunge",
    "plunges", "weak", "risk", "debt", "default", "delay", "regulatory", "antitrust",
    "selloff", "concern", "concerns", "headwind", "headwinds", "fraud",
}

EVENT_RULES: List[Tuple[str, List[str]]] = [
    ("Earnings & Guidance", ["earnings", "quarter", "q1", "q2", "q3", "q4", "revenue", "eps", "guidance", "results", "profit"]),
    ("M&A & Partnerships", ["acquire", "acquisition", "merger", "deal", "stake", "partnership", "joint venture", "collaborat"]),
    ("Regulatory & Legal", ["sec", "fda", "antitrust", "regulatory", "regulation", "lawsuit", "investigation", "probe", "court", "compliance", "approval"]),
    ("Dividends & Capital", ["dividend", "buyback", "repurchase", "split", "offering", "bond", "debt"]),
    ("Leadership & Strategy", ["ceo", "cfo", "board", "executive", "appoint", "resign", "restructur", "layoff"]),
    ("Product & Operations", ["launch", "product", "ai", "chip", "plant", "factory", "contract", "order"]),
]


def classify_headline_sentiment(title: str, summary: str = "") -> Dict[str, Any]:
    """Classify financial headline/summary sentiment using deterministic lexicon scoring."""
    text = f"{title} {summary}".lower()
    tokens = re.findall(r"[a-z]+", text)
    pos_hits = sorted({t for t in tokens if t in POSITIVE_KEYWORDS})
    neg_hits = sorted({t for t in tokens if t in NEGATIVE_KEYWORDS})

    score = len(pos_hits) - len(neg_hits)
    if score > 0:
        label = "Positive"
    elif score < 0:
        label = "Negative"
    else:
        label = "Neutral"

    total_hits = len(pos_hits) + len(neg_hits)
    confidence = min(0.95, round(0.55 + (abs(score) * 0.12), 2)) if total_hits > 0 else 0.50

    return {
        "sentiment": label,
        "score": score,
        "confidence": confidence,
        "positive_signals": pos_hits[:5],
        "negative_signals": neg_hits[:5],
    }


def detect_corporate_event(title: str, summary: str = "") -> str:
    text = f"{title} {summary}".lower()
    for category, kws in EVENT_RULES:
        if any(kw in text for kw in kws):
            return category
    return "Market & Analyst Coverage"


def parse_yfinance_news_item(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Normalize both yfinance >=1.8 nested `content` format and legacy flat news items."""
    if not isinstance(item, dict):
        return None

    content = item.get("content") if isinstance(item.get("content"), dict) else item
    title = (content.get("title") or "").strip()
    if not title:
        return None

    summary = (content.get("summary") or content.get("description") or "").strip()

    # Resolve URL
    source_url = None
    for key in ("canonicalUrl", "clickThroughUrl"):
        val = content.get(key)
        if isinstance(val, dict) and val.get("url"):
            source_url = val["url"]
            break
        if isinstance(val, str) and val:
            source_url = val
            break
    if not source_url:
        source_url = content.get("link") or item.get("link")

    # Resolve publisher
    provider = content.get("provider")
    if isinstance(provider, dict):
        publisher = provider.get("displayName") or "Financial News Wire"
    else:
        publisher = content.get("publisher") or item.get("publisher") or "Financial News Wire"

    # Resolve publication timestamp
    pub_raw = content.get("pubDate") or content.get("displayTime") or item.get("providerPublishTime")
    published_at = None
    if isinstance(pub_raw, (int, float)):
        published_at = datetime.fromtimestamp(pub_raw, tz=timezone.utc).isoformat()
    elif isinstance(pub_raw, str) and pub_raw:
        published_at = pub_raw

    sent = classify_headline_sentiment(title, summary)
    event_type = detect_corporate_event(title, summary)
    content_hash = hashlib.sha256(f"{title}|{source_url or ''}|{published_at or ''}".encode("utf-8")).hexdigest()

    return {
        "title": title,
        "summary": summary or title,
        "publisher": publisher,
        "source_url": source_url,
        "published_at": published_at,
        "event_category": event_type,
        "sentiment": sent["sentiment"],
        "sentiment_score": sent["score"],
        "confidence": sent["confidence"],
        "positive_signals": sent["positive_signals"],
        "negative_signals": sent["negative_signals"],
        "content_hash": content_hash,
    }


class NewsSentimentAnalysisAgent(BaseResearchAgent):
    """
    Module 5 Agent: Retrieves recent financial news & corporate announcements,
    classifies sentiment (Positive/Negative/Neutral), attaches source links & dates,
    summarizes corporate events, and detects conflicting news signals.
    """

    @property
    def agent_name(self) -> str:
        return "news_sentiment_agent"

    def _fetch_raw_news(self, ticker: str, market: str, yf_symbol: str) -> List[Dict[str, Any]]:
        import yfinance as yf

        collected: List[Dict[str, Any]] = []
        seen_titles = set()

        # 1. Primary feed: yfinance Ticker.news
        try:
            raw_items = yf.Ticker(yf_symbol).news or []
            for raw in raw_items:
                parsed = parse_yfinance_news_item(raw)
                if parsed and parsed["title"].lower() not in seen_titles:
                    seen_titles.add(parsed["title"].lower())
                    collected.append(parsed)
        except Exception as e:
            logger.warning(f"yfinance news fetch failed for {yf_symbol}: {e}")

        # 2. Secondary feed: Yahoo Finance news search endpoint (when fewer than 5 items)
        if len(collected) < 5:
            try:
                url = f"https://query2.finance.yahoo.com/v1/finance/search?q={ticker}&quotesCount=0&newsCount=10"
                headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
                with httpx.Client(timeout=4.0) as client:
                    res = client.get(url, headers=headers)
                    if res.status_code == 200:
                        for item in res.json().get("news", []):
                            parsed = parse_yfinance_news_item(item)
                            if parsed and parsed["title"].lower() not in seen_titles:
                                seen_titles.add(parsed["title"].lower())
                                collected.append(parsed)
            except Exception as e:
                logger.warning(f"Secondary news search failed for {ticker}: {e}")

        return collected[:12]

    async def analyze(
        self,
        ticker: str,
        market: str,
        period: str,
        market_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        analyzed_at = datetime.now(timezone.utc).isoformat()
        profile = market_data.get("profile") or {}
        yf_symbol = market_data.get("yf_symbol") or get_yf_symbol(ticker, market)
        company_name = profile.get("company_name") or ticker

        # Allow pre-supplied news items for deterministic unit testing
        if "news_items_override" in market_data:
            articles = [
                p for p in (parse_yfinance_news_item(x) for x in market_data["news_items_override"])
                if p is not None
            ]
        else:
            articles = self._fetch_raw_news(ticker, market, yf_symbol)

        if not articles:
            return {
                "agent_name": self.agent_name,
                "analyzed_at": analyzed_at,
                "ticker": ticker,
                "market": market,
                "status": "UNAVAILABLE",
                "overall_sentiment": "Unavailable",
                "sentiment_score": 0.0,
                "sentiment_breakdown": {"positive": 0, "negative": 0, "neutral": 0},
                "total_articles": 0,
                "corporate_events": [],
                "articles": [],
                "conflicting_reports": [
                    "No verifiable recent financial news articles were returned by permitted feeds; no headlines were fabricated."
                ],
                "sources": [],
                "explanation": (
                    f"No recent verified financial news or official announcements were returned for "
                    f"{company_name} ({yf_symbol}) at {analyzed_at}."
                ),
            }

        pos_count = sum(1 for a in articles if a["sentiment"] == "Positive")
        neg_count = sum(1 for a in articles if a["sentiment"] == "Negative")
        neu_count = sum(1 for a in articles if a["sentiment"] == "Neutral")
        avg_score = round(sum(a["sentiment_score"] for a in articles) / len(articles), 2)

        if pos_count > neg_count and avg_score > 0.15:
            overall = "Positive"
        elif neg_count > pos_count and avg_score < -0.15:
            overall = "Negative"
        else:
            overall = "Neutral"

        # Group key corporate events
        events_map: Dict[str, List[Dict[str, Any]]] = {}
        for a in articles:
            cat = a["event_category"]
            events_map.setdefault(cat, []).append(a)

        corporate_events = [
            {
                "category": cat,
                "count": len(items),
                "highlights": [i["title"] for i in items[:3]],
            }
            for cat, items in events_map.items()
        ]

        # Identify conflicting reports or uncertain signals
        conflicting_reports: List[str] = []
        if pos_count > 0 and neg_count > 0:
            conflicting_reports.append(
                f"Mixed news coverage detected: {pos_count} positive vs {neg_count} negative articles across recent announcements."
            )
        missing_links = sum(1 for a in articles if not a.get("source_url"))
        if missing_links > 0:
            conflicting_reports.append(f"{missing_links} news item(s) lacked a direct canonical source URL.")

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
            f"News & Sentiment Summary for {company_name} ({ticker}): Analyzed {len(articles)} recent articles "
            f"({pos_count} Positive, {neg_count} Negative, {neu_count} Neutral), resulting in an overall "
            f"{overall} media sentiment (average polarity score {avg_score:+.2f}). "
            f"Primary event themes include {event_summary}."
        )
        if conflicting_reports:
            explanation += f" Note: {conflicting_reports[0]}"

        return {
            "agent_name": self.agent_name,
            "analyzed_at": analyzed_at,
            "ticker": ticker,
            "market": market,
            "status": "COMPLETED",
            "overall_sentiment": overall,
            "sentiment_score": avg_score,
            "sentiment_breakdown": {
                "positive": pos_count,
                "negative": neg_count,
                "neutral": neu_count,
            },
            "total_articles": len(articles),
            "corporate_events": corporate_events,
            "articles": articles,
            "conflicting_reports": conflicting_reports,
            "sources": sources,
            "explanation": explanation,
        }

