import datetime
import logging
import re
from typing import Dict, Any, List, Optional, Tuple
import yfinance as yf
from app.agents.base_agent import BaseAgent
from app.services.market_data import resolve_symbol

logger = logging.getLogger(__name__)

POSITIVE_KEYWORDS = [
    "profit", "surge", "surges", "gain", "gains", "growth", "jump", "jumps",
    "outperform", "rally", "rallies", "dividend", "expansion", "record", "beat",
    "beats", "high", "upgrade", "upgrades", "buy", "bull", "bullish", "partnership",
    "win", "wins", "soar", "soars", "positive", "strong", "rebound", "innovation",
    "order", "orders", "approval", "approved", "boost", "rise", "rises", "upside",
]

NEGATIVE_KEYWORDS = [
    "loss", "losses", "fall", "falls", "drop", "drops", "plunge", "plunges",
    "decline", "declines", "cut", "cuts", "miss", "misses", "fraud", "investigation",
    "penalty", "downgrade", "downgrades", "sell", "bear", "bearish", "down",
    "slump", "weak", "warning", "lawsuit", "layoff", "layoffs", "debt", "default",
    "scandal", "headwind", "headwinds", "risk", "probe", "fine", "fined", "concern",
]

UNCERTAINTY_MARKERS = [
    "may", "might", "could", "rumor", "rumour", "reportedly", "sources say",
    "unconfirmed", "expected to", "likely to", "speculation", "talks",
    "considering", "potential", "alleged", "uncertain", "weighs",
]

CATEGORY_PATTERNS = {
    "Earnings & Financials": [
        "quarter", "q1", "q2", "q3", "q4", "earnings", "revenue", "profit",
        "result", "results", "ebitda", "margin", "guidance", "eps",
    ],
    "Acquisitions & Mergers": [
        "acquire", "acquisition", "merge", "merger", "buyout", "takeover",
        "stake", "m&a", "subsidiary",
    ],
    "Regulatory & Governance": [
        "sec", "sebi", "rbi", "court", "probe", "investigation", "compliance",
        "penalty", "lawsuit", "tax", "regulator", "regulatory", "antitrust", "fine",
    ],
    "Expansion & Partnerships": [
        "partner", "partnership", "expand", "expansion", "launch", "contract",
        "deal", "agreement", "joint venture", "invest", "investment", "plant", "ai",
    ],
    "Dividends & Capital Actions": [
        "dividend", "buyback", "repurchase", "split", "bonus", "ipo", "rights issue",
    ],
    "Analyst & Market Outlook": [
        "upgrade", "downgrade", "target", "rating", "analyst", "brokerage",
        "outperform", "underperform", "overweight",
    ],
}

WHY_IT_MATTERS_MAP = {
    "Earnings & Financials": {
        "POSITIVE": "Signals stronger revenue/margin execution, which can support valuation multiples and upward earnings revisions.",
        "NEGATIVE": "Indicates earnings or margin pressure that may weigh on near-term profitability and investor confidence.",
        "NEUTRAL": "Provides a financial performance checkpoint for tracking revenue trajectory and management guidance.",
    },
    "Acquisitions & Mergers": {
        "POSITIVE": "Strategic M&A can unlock market share, synergies, and long-term top-line expansion.",
        "NEGATIVE": "M&A execution, integration, or overpaying risk could strain the balance sheet in the short term.",
        "NEUTRAL": "Reshapes competitive positioning and capital allocation; investors will watch deal valuation and integration.",
    },
    "Regulatory & Governance": {
        "POSITIVE": "Favorable regulatory clarity reduces legal overhang and strengthens institutional governance confidence.",
        "NEGATIVE": "Regulatory scrutiny or penalties create compliance uncertainty and potential financial or reputational risk.",
        "NEUTRAL": "Policy or governance development that warrants monitoring for operational or compliance impact.",
    },
    "Expansion & Partnerships": {
        "POSITIVE": "New partnerships or capacity expansion strengthen the future revenue pipeline and competitive moat.",
        "NEGATIVE": "Delayed expansion or partnership friction could slow projected growth initiatives.",
        "NEUTRAL": "Operational update reflecting strategic positioning in core or adjacent markets.",
    },
    "Dividends & Capital Actions": {
        "POSITIVE": "Shareholder-friendly capital returns signal healthy cash flows and management confidence.",
        "NEGATIVE": "Reduced payouts or dilutive capital actions may indicate tighter liquidity or cash preservation.",
        "NEUTRAL": "Capital structure update affecting shareholder yield and share liquidity.",
    },
    "Analyst & Market Outlook": {
        "POSITIVE": "Institutional upgrades or raised targets often attract incremental buying interest.",
        "NEGATIVE": "Brokerage downgrades or target cuts can trigger short-term institutional selling pressure.",
        "NEUTRAL": "Updated street commentary reflecting evolving consensus expectations.",
    },
    "General Market & Corporate": {
        "POSITIVE": "Contributes to supportive short-term market sentiment around the stock.",
        "NEGATIVE": "Adds cautious headline pressure that may increase short-term volatility.",
        "NEUTRAL": "General market coverage providing context on trading activity and sector mood.",
    },
}


class NewsSentimentAgent(BaseAgent):
    """
    Module 5: News and Sentiment Analysis Agent
    - Retrieves live financial news & company announcements from Yahoo Finance
    - Classifies sentiment (POSITIVE / NEGATIVE / NEUTRAL) with word-boundary scoring
    - Categorizes corporate events (Earnings, M&A, Regulatory, Expansion, Dividends, Analyst)
    - Explains why key events matter to investors
    - Attaches source links and publication timestamps
    - Identifies conflicting reports and uncertain/speculative information
    """

    def __init__(self):
        super().__init__(name="News & Sentiment Analysis Agent")

    def _has_keyword(self, text: str, keyword: str) -> bool:
        if " " in keyword or "&" in keyword:
            return keyword in text
        return re.search(rf"\b{re.escape(keyword)}\b", text) is not None

    def _classify_article(self, title: str, raw_summary: str = "") -> Dict[str, Any]:
        title_lower = (title or "").lower()
        combined_text = f"{title or ''} {raw_summary or ''}".lower()

        pos_matches = sum(1 for w in POSITIVE_KEYWORDS if self._has_keyword(combined_text, w))
        neg_matches = sum(1 for w in NEGATIVE_KEYWORDS if self._has_keyword(combined_text, w))

        if pos_matches > neg_matches:
            sentiment = "POSITIVE"
            score = round(min(0.95, 0.35 + (pos_matches * 0.15)), 2)
        elif neg_matches > pos_matches:
            sentiment = "NEGATIVE"
            score = round(max(-0.95, -0.35 - (neg_matches * 0.15)), 2)
        else:
            sentiment = "NEUTRAL"
            score = 0.0

        category = "General Market & Corporate"
        for cat, keywords in CATEGORY_PATTERNS.items():
            if any(self._has_keyword(title_lower, k) for k in keywords):
                category = cat
                break
        if category == "General Market & Corporate" and raw_summary:
            for cat, keywords in CATEGORY_PATTERNS.items():
                if any(self._has_keyword(combined_text, k) for k in keywords):
                    category = cat
                    break

        matched_uncertain = [m for m in UNCERTAINTY_MARKERS if self._has_keyword(combined_text, m)]
        is_uncertain = len(matched_uncertain) > 0
        uncertainty_reason = (
            f"Contains speculative/unconfirmed language ({', '.join(matched_uncertain[:3])})."
            if is_uncertain
            else None
        )

        why_it_matters = WHY_IT_MATTERS_MAP.get(category, WHY_IT_MATTERS_MAP["General Market & Corporate"]).get(
            sentiment, ""
        )

        return {
            "sentiment": sentiment,
            "sentiment_score": score,
            "category": category,
            "why_it_matters": why_it_matters,
            "is_uncertain": is_uncertain,
            "uncertainty_reason": uncertainty_reason,
        }

    def _parse_publish_time(self, item: Dict[str, Any]) -> Tuple[str, float]:
        pub_ts = item.get("providerPublishTime")
        if pub_ts:
            try:
                dt = datetime.datetime.fromtimestamp(float(pub_ts), datetime.timezone.utc)
                return dt.strftime("%d %b %Y, %H:%M UTC"), dt.timestamp()
            except Exception:
                pass

        pub_iso = item.get("content", {}).get("pubDate") if isinstance(item.get("content"), dict) else None
        if pub_iso:
            try:
                dt = datetime.datetime.fromisoformat(pub_iso.replace("Z", "+00:00"))
                return dt.astimezone(datetime.timezone.utc).strftime("%d %b %Y, %H:%M UTC"), dt.timestamp()
            except Exception:
                return str(pub_iso), 0.0

        return "Recent", 0.0

    def _extract_raw_item(self, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        content = item.get("content") if isinstance(item.get("content"), dict) else {}
        title = item.get("title") or content.get("title")
        if not title:
            return None

        publisher = item.get("publisher")
        if not publisher and isinstance(content.get("provider"), dict):
            publisher = content["provider"].get("displayName")

        link = item.get("link")
        if not link:
            canonical = content.get("canonicalUrl") if isinstance(content.get("canonicalUrl"), dict) else {}
            click = content.get("clickThroughUrl") if isinstance(content.get("clickThroughUrl"), dict) else {}
            link = canonical.get("url") or click.get("url")

        raw_summary = item.get("summary") or content.get("summary") or content.get("description") or ""
        raw_summary = re.sub(r"<[^>]+>", "", str(raw_summary)).strip()

        time_str, sort_ts = self._parse_publish_time(item)
        return {
            "title": title.strip(),
            "publisher": publisher or "Financial Wire",
            "source_url": link or "https://finance.yahoo.com",
            "published_at": time_str,
            "sort_ts": sort_ts,
            "raw_summary": raw_summary,
        }

    def analyze(self, ticker: str, market: str = "NSE", period: str = "1y", **kwargs) -> Dict[str, Any]:
        resolved = resolve_symbol(ticker, market)
        now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
        data_source = "Yahoo Finance News API (yfinance)"

        try:
            yf_ticker = yf.Ticker(resolved)
            raw_news = yf_ticker.news or []

            # Secondary live Yahoo Finance news search if ticker.news is sparse
            if len(raw_news) < 3:
                try:
                    search_obj = yf.Search(f"{ticker} stock", news_count=10)
                    extra_news = getattr(search_obj, "news", None) or []
                    if extra_news:
                        raw_news = list(raw_news) + list(extra_news)
                        data_source = "Yahoo Finance News API & Search (yfinance)"
                except Exception:
                    pass

            seen_titles = set()
            parsed_items: List[Dict[str, Any]] = []
            for item in raw_news:
                extracted = self._extract_raw_item(item)
                if not extracted:
                    continue
                norm_title = extracted["title"].lower()
                if norm_title in seen_titles:
                    continue
                seen_titles.add(norm_title)
                parsed_items.append(extracted)

            # Sort newest first and cap at 12 articles
            parsed_items.sort(key=lambda x: x["sort_ts"], reverse=True)
            parsed_items = parsed_items[:12]

            articles: List[Dict[str, Any]] = []
            corporate_events: List[str] = []
            corporate_event_details: List[Dict[str, Any]] = []
            category_breakdown: Dict[str, int] = {}
            uncertain_information: List[str] = []
            pos_articles: List[Dict[str, Any]] = []
            neg_articles: List[Dict[str, Any]] = []

            pos_count = 0
            neg_count = 0
            neu_count = 0
            total_score = 0.0

            for ext in parsed_items:
                meta = self._classify_article(ext["title"], ext["raw_summary"])

                if meta["sentiment"] == "POSITIVE":
                    pos_count += 1
                    pos_articles.append(ext)
                elif meta["sentiment"] == "NEGATIVE":
                    neg_count += 1
                    neg_articles.append(ext)
                else:
                    neu_count += 1

                total_score += meta["sentiment_score"]
                cat = meta["category"]
                category_breakdown[cat] = category_breakdown.get(cat, 0) + 1

                clean_summary = (
                    ext["raw_summary"][:260] + ("..." if len(ext["raw_summary"]) > 260 else "")
                    if ext["raw_summary"]
                    else f"{cat} update reported by {ext['publisher']} regarding {ticker.upper()}."
                )

                if cat != "General Market & Corporate" and len(corporate_events) < 6:
                    corporate_events.append(f"{cat}: {ext['title']}")
                    corporate_event_details.append({
                        "category": cat,
                        "title": ext["title"],
                        "publisher": ext["publisher"],
                        "published_at": ext["published_at"],
                        "source_url": ext["source_url"],
                        "sentiment": meta["sentiment"],
                        "why_it_matters": meta["why_it_matters"],
                    })

                if meta["is_uncertain"] and len(uncertain_information) < 5:
                    uncertain_information.append(
                        f"Speculative / Unconfirmed ({ext['publisher']}): \"{ext['title']}\" — {meta['uncertainty_reason']}"
                    )

                articles.append({
                    "title": ext["title"],
                    "publisher": ext["publisher"],
                    "source_url": ext["source_url"],
                    "published_at": ext["published_at"],
                    "sentiment": meta["sentiment"],
                    "sentiment_score": meta["sentiment_score"],
                    "category": cat,
                    "summary": clean_summary,
                    "why_it_matters": meta["why_it_matters"],
                    "is_uncertain": meta["is_uncertain"],
                    "uncertainty_reason": meta["uncertainty_reason"],
                })

            # Detect conflicting reports across retrieved articles
            conflicting_reports: List[str] = []
            if pos_articles and neg_articles:
                conflicting_reports.append(
                    f"Sentiment Split Detected: {len(pos_articles)} positive vs {len(neg_articles)} negative reports in recent coverage "
                    f"(e.g., Positive: \"{pos_articles[0]['title'][:70]}...\" [{pos_articles[0]['publisher']}] vs "
                    f"Negative: \"{neg_articles[0]['title'][:70]}...\" [{neg_articles[0]['publisher']}])."
                )

            # Check same-category contradictions
            cat_sentiments: Dict[str, set] = {}
            for art in articles:
                if art["sentiment"] in ("POSITIVE", "NEGATIVE"):
                    cat_sentiments.setdefault(art["category"], set()).add(art["sentiment"])
            for cat_name, sents in cat_sentiments.items():
                if "POSITIVE" in sents and "NEGATIVE" in sents:
                    conflicting_reports.append(
                        f"Mixed Signals in {cat_name}: Competing bullish and bearish narratives detected within the same category."
                    )

            total_articles = len(articles)
            if total_articles == 0:
                uncertain_information.append(
                    f"No live news articles were returned by Yahoo Finance for {resolved}. Sentiment assessment cannot be confirmed."
                )
            elif total_articles < 3:
                uncertain_information.append(
                    f"Limited sample size ({total_articles} article(s)): Low news volume reduces statistical confidence in overall sentiment."
                )

            avg_score = round(total_score / total_articles, 2) if total_articles else 0.0

            if total_articles == 0:
                overall_sentiment = "No Recent Coverage"
                narrative = "No live news headlines were available for this ticker in the current feed."
            elif avg_score >= 0.2:
                overall_sentiment = "Bullish / Positive"
                narrative = "Market coverage displays favorable optimism driven by positive earnings, growth prospects, or strategic developments."
            elif avg_score <= -0.2:
                overall_sentiment = "Bearish / Cautionary"
                narrative = "Prevailing news tone reflects headwind concerns, regulatory hurdles, or cautious investor sentiment."
            else:
                overall_sentiment = "Neutral / Balanced"
                narrative = "News coverage exhibits balanced or mixed reporting with no singular dominant emotional catalyst."

            sentiment_summary = (
                f"Synthesized {total_articles} live public articles for {ticker.upper()} ({resolved}). "
                f"Sentiment profile: {pos_count} Positive, {neg_count} Negative, {neu_count} Neutral (Average polarity: {avg_score:+.2f}). "
                f"Overall narrative is {overall_sentiment}. {narrative}"
            )

            timeline_points = [
                {
                    "index": idx + 1,
                    "label": a["published_at"],
                    "title": a["title"][:60] + ("..." if len(a["title"]) > 60 else ""),
                    "score": a["sentiment_score"],
                    "sentiment": a["sentiment"],
                    "category": a["category"],
                }
                for idx, a in enumerate(reversed(articles))
            ]

            return {
                "ticker": ticker.upper(),
                "overall_sentiment": overall_sentiment,
                "sentiment_distribution": {
                    "total_articles": total_articles,
                    "positive_count": pos_count,
                    "negative_count": neg_count,
                    "neutral_count": neu_count,
                    "average_score": avg_score,
                },
                "articles": articles,
                "corporate_events": corporate_events if corporate_events else ["No major earnings, M&A, or regulatory announcements flagged in recent headlines."],
                "corporate_event_details": corporate_event_details,
                "conflicting_reports": conflicting_reports,
                "uncertain_information": uncertain_information,
                "category_breakdown": category_breakdown,
                "timeline_points": timeline_points,
                "sentiment_summary": sentiment_summary,
                "data_source": data_source,
                "disclaimer": "News sentiment reflects automated analysis of recent public headlines and should not be treated as investment advice.",
                "timestamp": now_str,
            }

        except Exception as e:
            logger.error(f"NewsSentimentAgent analysis failed for {ticker}: {e}")
            return {
                "ticker": ticker.upper(),
                "overall_sentiment": "Neutral / Unavailable",
                "sentiment_distribution": {
                    "total_articles": 0, "positive_count": 0, "negative_count": 0, "neutral_count": 0, "average_score": 0.0
                },
                "articles": [],
                "corporate_events": ["Live news retrieval limited."],
                "corporate_event_details": [],
                "conflicting_reports": [],
                "uncertain_information": [f"Live news retrieval error: {str(e)}"],
                "category_breakdown": {},
                "timeline_points": [],
                "sentiment_summary": f"Could not fetch live news intelligence: {str(e)}",
                "data_source": data_source,
                "disclaimer": "News sentiment reflects automated analysis of recent public headlines and should not be treated as investment advice.",
                "timestamp": now_str,
            }
