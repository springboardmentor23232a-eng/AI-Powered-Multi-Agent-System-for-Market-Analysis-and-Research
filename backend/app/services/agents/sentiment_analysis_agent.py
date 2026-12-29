import re
from typing import Any, Dict, List
from app.schemas.agent_outputs import SentimentAnalysisOutput, SentimentArticleItem
from app.schemas.market_data import StockMarketData

# Financial Domain Lexicon for Rule-based Lexical Sentiment Scoring
POSITIVE_KEYWORDS = {
    "growth", "record", "beat", "surge", "gain", "profit", "expansion", "bullish",
    "upgrade", "breakout", "rally", "innovation", "outperform", "milestone", "dividend",
    "buyback", "partnership", "strong", "higher", "positive", "success", "leader",
    "approval", "approved", "cleared", "raise", "raises", "exceed", "exceeds",
}

NEGATIVE_KEYWORDS = {
    "loss", "fall", "drop", "plunge", "decline", "bearish", "downgrade", "probe",
    "investigation", "lawsuit", "cut", "warning", "miss", "weak", "slump", "fraud",
    "recession", "layoff", "debt", "risk", "struggle", "disappoint", "headwind",
    "fine", "penalty", "antitrust", "ban", "delay", "shortfall", "scandal",
}

EARNINGS_TERMS = {
    "earnings", "eps", "quarterly", "q1", "q2", "q3", "q4", "guidance",
    "revenue", "fiscal", "profit", "results", "beat", "estimates",
}

MA_TERMS = {
    "acquire", "acquired", "acquisition", "merger", "merge", "buyout",
    "takeover", "divest", "divestiture", "spinoff", "spin-off", "stake",
}

REGULATORY_TERMS = {
    "sec", "sebi", "rbi", "ftc", "doj", "antitrust", "regulatory", "regulator",
    "regulation", "compliance", "probe", "investigation", "lawsuit", "fine",
    "penalty", "tariff", "ban", "approval", "fda", "court", "settlement",
}

UNCERTAINTY_TERMS = {
    "uncertain", "uncertainty", "mixed", "unconfirmed", "rumor", "rumour",
    "volatile", "volatility", "unclear", "speculation", "debated",
}


class SentimentAnalysisAgent:
    """
    Specialist Agent responsible for financial news sentiment analysis,
    corporate event classification (Earnings, M&A, Regulatory, Official Announcements),
    conflicting-news detection, and uncertainty identification.
    """
    AGENT_NAME = "News & Market Sentiment Analyst"

    @classmethod
    def _score_headline(cls, text: str) -> float:
        """Scores a single headline or summary using financial keyword sentiment density."""
        if not text:
            return 0.0

        words = re.findall(r"\b[a-z0-9]+\b", text.lower())
        if not words:
            return 0.0

        pos_count = sum(1 for w in words if w in POSITIVE_KEYWORDS)
        neg_count = sum(1 for w in words if w in NEGATIVE_KEYWORDS)

        total_matches = pos_count + neg_count
        if total_matches == 0:
            return 0.0

        return (pos_count - neg_count) / total_matches

    @classmethod
    def _classify_event_category(cls, text: str, source_type: str) -> str:
        """Classifies an article into EARNINGS, MA_ACQUISITION, REGULATORY, OFFICIAL_ANNOUNCEMENT, or GENERAL."""
        tokens = set(re.findall(r"\b[a-z0-9\-]+\b", (text or "").lower()))
        if tokens & REGULATORY_TERMS:
            return "REGULATORY"
        if tokens & MA_TERMS or "spin off" in (text or "").lower():
            return "MA_ACQUISITION"
        if tokens & EARNINGS_TERMS:
            return "EARNINGS"
        if source_type == "OFFICIAL_ANNOUNCEMENT":
            return "OFFICIAL_ANNOUNCEMENT"
        return "GENERAL"

    @classmethod
    def analyze(cls, data: StockMarketData) -> SentimentAnalysisOutput:
        ticker = data.ticker
        articles = data.news or []
        earnings_calendar = getattr(data, "earnings_calendar", None) or {}
        official_announcements = getattr(data, "official_announcements", None) or []

        key_findings: List[str] = []
        warnings: List[str] = []
        uncertainty_flags: List[str] = []
        positive_catalysts: List[str] = []
        negative_concerns: List[str] = []
        event_breakdown: Dict[str, int] = {
            "EARNINGS": 0,
            "MA_ACQUISITION": 0,
            "REGULATORY": 0,
            "OFFICIAL_ANNOUNCEMENT": 0,
            "GENERAL": 0,
        }

        if earnings_calendar.get("Earnings Date"):
            ed = earnings_calendar["Earnings Date"]
            ed_str = ed[0] if isinstance(ed, list) and ed else str(ed)
            key_findings.append(f"Upcoming / scheduled corporate earnings event tracked for {ed_str}.")

        if not articles:
            warnings.append("Sentiment analysis is limited by the absence of fresh news items.")
            warnings.append("No official company press releases or regulatory filings were returned by Yahoo Finance.")
            uncertainty_flags.append("Insufficient news coverage to validate prevailing investor sentiment.")
            return SentimentAnalysisOutput(
                agent_name=cls.AGENT_NAME,
                sentiment_score=0.0,
                sentiment_label="NEUTRAL",
                news_sample_size=0,
                articles=[],
                event_breakdown=event_breakdown,
                conflicting_news_detected=False,
                uncertainty_flags=uncertainty_flags,
                analysis=f"No recent news articles were returned for {ticker} by the market data provider.",
                key_findings=key_findings + ["No recent news headlines available to evaluate market sentiment."],
                supporting_data={
                    "news_count": 0,
                    "positive_count": 0,
                    "negative_count": 0,
                    "articles": [],
                    "event_breakdown": event_breakdown,
                    "earnings_calendar": earnings_calendar,
                    "official_announcements": official_announcements,
                    "conflicting_news_detected": False,
                    "uncertainty_flags": uncertainty_flags,
                },
                warnings_and_limitations=warnings,
                confidence_level=0.30,
            )

        scores: List[float] = []
        structured_articles: List[SentimentArticleItem] = []
        missing_dates = 0
        missing_urls = 0
        hedging_hits = 0

        for article in articles:
            title = (article.title or "").strip()
            summary = article.summary.strip() if article.summary else None
            publisher = article.publisher.strip() if article.publisher else None
            raw_link = article.link.strip() if article.link else None
            safe_link = (
                raw_link
                if raw_link and (raw_link.startswith("https://") or raw_link.startswith("http://"))
                else None
            )
            published_at = article.published_at.strip() if article.published_at else None
            source_type = getattr(article, "source_type", "NEWS") or "NEWS"

            if not published_at:
                missing_dates += 1
            if not safe_link:
                missing_urls += 1

            combined_text = f"{title} {summary or ''}"
            if set(re.findall(r"\b[a-z]+\b", combined_text.lower())) & UNCERTAINTY_TERMS:
                hedging_hits += 1

            event_category = cls._classify_event_category(combined_text, source_type)
            event_breakdown[event_category] = event_breakdown.get(event_category, 0) + 1

            score = cls._score_headline(combined_text)
            rounded_score = round(score, 2)
            scores.append(score)

            if score > 0.15:
                article_sentiment = "BULLISH"
                positive_catalysts.append(title)
            elif score < -0.15:
                article_sentiment = "BEARISH"
                negative_concerns.append(title)
            else:
                article_sentiment = "NEUTRAL"

            structured_articles.append(
                SentimentArticleItem(
                    title=title,
                    summary=summary,
                    publisher=publisher,
                    link=safe_link,
                    published_at=published_at,
                    source_type=source_type,
                    event_category=event_category,
                    sentiment=article_sentiment,
                    sentiment_score=rounded_score,
                )
            )

        # Average sentiment score
        avg_score = sum(scores) / len(scores) if scores else 0.0
        normalized_score = round(max(-1.0, min(1.0, avg_score)), 2)

        # Sentiment Category Label
        if normalized_score >= 0.40:
            sentiment_label = "VERY_BULLISH"
        elif normalized_score >= 0.10:
            sentiment_label = "BULLISH"
        elif normalized_score <= -0.40:
            sentiment_label = "VERY_BEARISH"
        elif normalized_score <= -0.10:
            sentiment_label = "BEARISH"
        else:
            sentiment_label = "NEUTRAL"

        # Conflicting news & uncertainty detection
        conflicting_news_detected = (
            (len(positive_catalysts) >= 2 and len(negative_concerns) >= 2)
            or (len(positive_catalysts) >= 1 and len(negative_concerns) >= 1 and abs(normalized_score) < 0.25)
        )

        key_findings.append(
            f"Evaluated {len(articles)} recent news articles, arriving at a {sentiment_label.replace('_', ' ').lower()} sentiment rating (Score: {normalized_score:+.2f})."
        )

        if positive_catalysts:
            key_findings.append(f"Identified {len(positive_catalysts)} constructive headlines highlighting operational and commercial catalysts.")
        if negative_concerns:
            key_findings.append(f"Identified {len(negative_concerns)} risk-related headlines noting operational, competitive, or macroeconomic hurdles.")

        # Corporate event highlights
        if event_breakdown["EARNINGS"] > 0:
            key_findings.append(f"Earnings coverage: Detected {event_breakdown['EARNINGS']} earnings/results article(s).")
        if event_breakdown["MA_ACQUISITION"] > 0:
            key_findings.append(f"M&A / Acquisition activity: Detected {event_breakdown['MA_ACQUISITION']} merger or acquisition article(s).")
        if event_breakdown["REGULATORY"] > 0:
            key_findings.append(f"Regulatory developments: Detected {event_breakdown['REGULATORY']} regulatory, compliance, or legal article(s).")
        if official_announcements:
            key_findings.append(f"Official corporate releases: Verified {len(official_announcements)} press wire / regulatory source item(s).")
        else:
            warnings.append("Official exchange filings or direct press-release wire items were unavailable in the Yahoo Finance feed.")

        confidence = 0.85 if len(articles) >= 5 else 0.65
        if len(articles) < 5:
            warnings.append(f"Small news sample size ({len(articles)} articles) reduces narrative sentiment reliability.")
            uncertainty_flags.append(f"Low article volume ({len(articles)} items).")

        if conflicting_news_detected:
            msg = (
                f"Conflicting media narratives detected ({len(positive_catalysts)} bullish vs "
                f"{len(negative_concerns)} bearish articles), indicating mixed investor consensus."
            )
            uncertainty_flags.append(msg)
            warnings.append(msg)
            key_findings.append(msg)
            confidence -= 0.10

        if hedging_hits >= 2:
            msg = f"Elevated uncertainty language detected across {hedging_hits} news articles."
            uncertainty_flags.append(msg)
            confidence -= 0.05

        if missing_dates > 0:
            uncertainty_flags.append(f"{missing_dates} article(s) lacked publication timestamps.")
        if missing_urls > 0:
            uncertainty_flags.append(f"{missing_urls} article(s) lacked valid verifiable source URLs.")

        confidence = round(max(0.15, min(0.95, confidence)), 2)

        narrative = (
            f"Sentiment coverage for {ticker} reflects a {sentiment_label.replace('_', ' ').lower()} narrative "
            f"across {len(articles)} tracked news articles with an aggregate score of {normalized_score:+.2f}. "
            f"Positive catalysts account for {len(positive_catalysts)} items vs {len(negative_concerns)} risk factors."
        )
        if conflicting_news_detected:
            narrative += " Conflicting positive and negative headlines highlight elevated narrative uncertainty."

        serialized_articles = [a.model_dump() for a in structured_articles]

        supporting_data = {
            "news_count": len(articles),
            "raw_average_score": normalized_score,
            "positive_headlines_count": len(positive_catalysts),
            "negative_headlines_count": len(negative_concerns),
            "latest_headline": articles[0].title if articles else None,
            "articles": serialized_articles,
            "event_breakdown": event_breakdown,
            "earnings_calendar": earnings_calendar,
            "official_announcements": official_announcements,
            "conflicting_news_detected": conflicting_news_detected,
            "uncertainty_flags": uncertainty_flags,
        }

        return SentimentAnalysisOutput(
            agent_name=cls.AGENT_NAME,
            sentiment_score=normalized_score,
            sentiment_label=sentiment_label,
            news_sample_size=len(articles),
            positive_catalysts=positive_catalysts[:5],
            negative_concerns=negative_concerns[:5],
            articles=structured_articles,
            event_breakdown=event_breakdown,
            conflicting_news_detected=conflicting_news_detected,
            uncertainty_flags=uncertainty_flags,
            analysis=narrative,
            key_findings=key_findings,
            supporting_data=supporting_data,
            warnings_and_limitations=warnings,
            confidence_level=confidence,
        )

