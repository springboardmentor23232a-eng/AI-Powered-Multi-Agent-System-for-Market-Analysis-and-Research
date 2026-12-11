"""
Module 5: News & Sentiment Agent
Task 1: Retrieve Recent Financial News from Permitted Sources
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Optional, Tuple
from urllib.parse import urlparse, urlunparse
import logging

from app.core.cache import market_cache

from app.shared.services.validation_service import validate_ticker_symbol
from app.shared.services.stock_data_service import get_company_overview
from app.agents.news_sentiment.providers import NewsProviderRegistry
from app.agents.news_sentiment.announcement_providers import AnnouncementProviderRegistry
from app.agents.news_sentiment.schemas import (
    NewsArticleItem,
    FinancialNewsResponse,
    OfficialAnnouncementItem,
    OfficialAnnouncementsResponse,
    CorporateEventsResponse,
    FinancialDevelopmentsResponse,
    NewsSentimentClassificationResponse,
    ConflictsUncertaintyResponse,
)
from app.agents.news_sentiment.events import extract_and_summarize_events
from app.agents.news_sentiment.developments import identify_developments_from_events
from app.agents.news_sentiment.sentiment_engine import classify_all_items
from app.agents.news_sentiment.conflicts import detect_conflicts_and_uncertainties
from app.agents.news_sentiment.source_utils import validate_source_url, normalize_publication_date

logger = logging.getLogger("uvicorn.error")

ANNOUNCEMENT_CATEGORIES = (
    "Financial results",
    "Earnings announcements",
    "Board meetings",
    "Dividends",
    "Mergers and acquisitions",
    "Management changes",
    "Regulatory disclosures",
    "Other corporate announcements",
)


def classify_announcement_category(
    title: str,
    description: Optional[str] = None,
    form_type: Optional[str] = None,
) -> str:
    """
    Deterministic, maintainable classifier for official corporate announcements.
    Falls back to 'Other corporate announcements' when not confidently matched.
    """
    text = f"{title or ''} {description or ''} {form_type or ''}".lower()

    if any(k in text for k in ("dividend", "record date", "book closure", "interim dividend", "final dividend")):
        return "Dividends"
    if any(k in text for k in ("board meeting", "intimation of board", "outcome of board")):
        return "Board meetings"
    if any(k in text for k in ("merger", "acquisition", "amalgamation", "takeover", "scheme of arrangement", "buyout")):
        return "Mergers and acquisitions"
    if any(k in text for k in ("appointment", "resignation", "ceo", "cfo", "director", "key managerial", "kmp")):
        return "Management changes"
    if any(k in text for k in ("earnings", "eps", "revenue guidance", "earnings release", "conference call")):
        return "Earnings announcements"
    if any(k in text for k in ("10-q", "10-k", "financial results", "quarterly results", "annual report", "audited results")):
        return "Financial results"
    if any(k in text for k in ("8-k", "def 14a", "form 4", "regulation 30", "sebi", "compliance", "regulatory", "postal ballot")):
        return "Regulatory disclosures"
    return "Other corporate announcements"


def _normalize_url(url: str) -> str:
    try:
        parsed = urlparse(url.strip())
        clean = parsed._replace(query="", fragment="")
        return urlunparse(clean).rstrip("/").lower()
    except Exception:
        return url.strip().lower()


def _parse_iso_dt(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        s = val.strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


class NewsSentimentAgent:
    """
    Module 5 Agent — Task 1: Financial News Retrieval.
    """

    def __init__(
        self,
        registry: Optional[NewsProviderRegistry] = None,
        announcement_registry: Optional[AnnouncementProviderRegistry] = None,
    ):
        self.registry = registry or NewsProviderRegistry()
        self.announcement_registry = announcement_registry or AnnouncementProviderRegistry()

    def retrieve_financial_news(
        self,
        ticker: str,
        days: int = 7,
        limit: int = 20,
    ) -> FinancialNewsResponse:
        clean_ticker = validate_ticker_symbol(ticker)
        retrieved_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

        # Resolve company name from shared stock data service
        company_name = clean_ticker
        try:
            overview = get_company_overview(clean_ticker)
            if overview and overview.company_name:
                company_name = overview.company_name
        except Exception as exc:
            logger.warning(f"Company name lookup fallback for {clean_ticker}: {exc}")

        raw_articles, provider_used = self.registry.retrieve(
            ticker=clean_ticker,
            company_name=company_name,
            days=days,
            limit=limit,
        )

        cutoff_dt = datetime.now(timezone.utc) - timedelta(days=days)
        seen_urls = set()
        seen_titles = set()
        duplicates_removed = 0
        normalized: List[NewsArticleItem] = []

        for item in raw_articles:
            title = (item.get("title") or "").strip()
            url = validate_source_url(item.get("url"))
            if not title or not url:
                continue

            norm_url = _normalize_url(url)
            norm_title = title.lower()
            if norm_url in seen_urls or norm_title in seen_titles:
                duplicates_removed += 1
                continue

            pub_str = item.get("published_at")
            pub_dt = _parse_iso_dt(pub_str)
            if pub_dt is not None and pub_dt < cutoff_dt:
                continue

            seen_urls.add(norm_url)
            seen_titles.add(norm_title)

            normalized.append(
                NewsArticleItem(
                    ticker=clean_ticker,
                    company_name=company_name,
                    title=title,
                    summary=item.get("summary"),
                    source=(item.get("source") or provider_used).strip(),
                    url=url,
                    published_at=pub_dt.isoformat().replace("+00:00", "Z") if pub_dt else pub_str,
                    retrieved_at=retrieved_at,
                )
            )

        # Sort newest first when published_at is available
        normalized.sort(
            key=lambda a: _parse_iso_dt(a.published_at) or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )
        final_articles = normalized[:limit]

        msg = (
            f"Retrieved {len(final_articles)} financial news article(s) for {company_name} ({clean_ticker}) via {provider_used}."
            if final_articles
            else f"No recent financial news articles found for {company_name} ({clean_ticker}) in the last {days} day(s)."
        )

        return FinancialNewsResponse(
            ticker=clean_ticker,
            company_name=company_name,
            days=days,
            limit=limit,
            total_articles=len(final_articles),
            duplicates_removed=duplicates_removed,
            provider_used=provider_used,
            retrieved_at=retrieved_at,
            articles=final_articles,
            message=msg,
        )

    def retrieve_official_announcements(
        self,
        ticker: str,
        days: int = 30,
        limit: int = 20,
    ) -> OfficialAnnouncementsResponse:
        clean_ticker = validate_ticker_symbol(ticker)
        retrieved_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

        company_name = clean_ticker
        try:
            overview = get_company_overview(clean_ticker)
            if overview and overview.company_name:
                company_name = overview.company_name
        except Exception as exc:
            logger.warning(f"Company name lookup fallback for {clean_ticker}: {exc}")

        raw_items, provider_used = self.announcement_registry.retrieve(
            ticker=clean_ticker,
            company_name=company_name,
            days=days,
            limit=limit,
        )

        cutoff_dt = datetime.now(timezone.utc) - timedelta(days=days)
        seen_urls = set()
        seen_titles = set()
        duplicates_removed = 0
        normalized: List[OfficialAnnouncementItem] = []

        for item in raw_items:
            title = (item.get("title") or "").strip()
            url = validate_source_url(item.get("source_url"))
            if not title or not url:
                continue

            norm_url = _normalize_url(url)
            norm_title = title.lower()
            if norm_url in seen_urls or norm_title in seen_titles:
                duplicates_removed += 1
                continue

            pub_str = item.get("published_at")
            pub_dt = _parse_iso_dt(pub_str)
            if pub_dt is not None and pub_dt < cutoff_dt:
                continue

            seen_urls.add(norm_url)
            seen_titles.add(norm_title)

            category = classify_announcement_category(
                title=title,
                description=item.get("description"),
                form_type=item.get("form_type"),
            )

            normalized.append(
                OfficialAnnouncementItem(
                    ticker=clean_ticker,
                    company_name=company_name,
                    title=title,
                    category=category,
                    description=item.get("description"),
                    publishing_organization=(item.get("publishing_organization") or provider_used).strip(),
                    published_at=pub_dt.isoformat().replace("+00:00", "Z") if pub_dt else pub_str,
                    source_url=url,
                    retrieved_at=retrieved_at,
                )
            )

        normalized.sort(
            key=lambda a: _parse_iso_dt(a.published_at) or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )
        final_items = normalized[:limit]

        msg = (
            f"Retrieved {len(final_items)} official announcement(s) for {company_name} ({clean_ticker}) via {provider_used}."
            if final_items
            else f"No official company announcements found for {company_name} ({clean_ticker}) in the last {days} day(s)."
        )

        return OfficialAnnouncementsResponse(
            ticker=clean_ticker,
            company_name=company_name,
            days=days,
            limit=limit,
            total_announcements=len(final_items),
            duplicates_removed=duplicates_removed,
            provider_used=provider_used,
            retrieved_at=retrieved_at,
            announcements=final_items,
            message=msg,
        )

    def _fetch_ann_and_news_parallel(
        self,
        clean_ticker: str,
        days: int,
        limit: int,
        context_label: str,
    ) -> Tuple[Optional[OfficialAnnouncementsResponse], Optional[FinancialNewsResponse], str]:
        ann_res: Optional[OfficialAnnouncementsResponse] = None
        news_res: Optional[FinancialNewsResponse] = None
        company_name = clean_ticker

        with ThreadPoolExecutor(max_workers=2) as pool:
            ann_fut = pool.submit(
                self.retrieve_official_announcements,
                clean_ticker,
                days=days,
                limit=limit,
            )
            news_fut = pool.submit(
                self.retrieve_financial_news,
                clean_ticker,
                days=min(days, 90),
                limit=limit,
            )
            try:
                ann_res = ann_fut.result(timeout=20.0)
                if ann_res and ann_res.company_name:
                    company_name = ann_res.company_name
            except Exception as exc:
                logger.warning(f"Official announcements unavailable for {clean_ticker} during {context_label}: {exc}")

            try:
                news_res = news_fut.result(timeout=20.0)
                if company_name == clean_ticker and news_res and news_res.company_name:
                    company_name = news_res.company_name
            except Exception as exc:
                logger.warning(f"Financial news unavailable for {clean_ticker} during {context_label}: {exc}")

        return ann_res, news_res, company_name

    def summarize_corporate_events(
        self,
        ticker: str,
        days: int = 30,
        limit: int = 20,
    ) -> CorporateEventsResponse:
        clean_ticker = validate_ticker_symbol(ticker)
        retrieved_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

        ann_res, news_res, company_name = self._fetch_ann_and_news_parallel(
            clean_ticker, days, limit, "event summary"
        )

        events, duplicates_merged = extract_and_summarize_events(
            ticker=clean_ticker,
            company_name=company_name,
            announcements_res=ann_res,
            news_res=news_res,
            limit=limit,
        )

        msg = (
            f"Summarized {len(events)} corporate event(s) for {company_name} ({clean_ticker})."
            if events
            else f"No corporate events found for {company_name} ({clean_ticker}) in the last {days} day(s)."
        )

        return CorporateEventsResponse(
            ticker=clean_ticker,
            company_name=company_name,
            days=days,
            limit=limit,
            total_events=len(events),
            duplicates_merged=duplicates_merged,
            retrieved_at=retrieved_at,
            events=events,
            message=msg,
        )

    def identify_financial_developments(
        self,
        ticker: str,
        days: int = 30,
        limit: int = 20,
    ) -> FinancialDevelopmentsResponse:
        events_res = self.summarize_corporate_events(ticker=ticker, days=days, limit=limit)
        devs = identify_developments_from_events(events_res, limit=limit)
        msg = (
            f"Identified {len(devs)} financial development(s) for {events_res.company_name} ({events_res.ticker})."
            if devs
            else f"No important financial developments identified for {events_res.company_name} ({events_res.ticker})."
        )
        return FinancialDevelopmentsResponse(
            ticker=events_res.ticker,
            company_name=events_res.company_name,
            days=days,
            limit=limit,
            total_developments=len(devs),
            duplicates_merged=events_res.duplicates_merged,
            retrieved_at=events_res.retrieved_at,
            developments=devs,
            message=msg,
        )

    def classify_news_sentiment(
        self,
        ticker: str,
        days: int = 30,
        limit: int = 20,
    ) -> NewsSentimentClassificationResponse:
        clean_ticker = validate_ticker_symbol(ticker)
        classified_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        ann_res, news_res, company_name = self._fetch_ann_and_news_parallel(
            clean_ticker, days, limit, "sentiment classification"
        )

        items = classify_all_items(clean_ticker, company_name, ann_res, news_res, limit=limit)
        pos_c = sum(1 for i in items if i.sentiment_label == "Positive")
        neg_c = sum(1 for i in items if i.sentiment_label == "Negative")
        neu_c = sum(1 for i in items if i.sentiment_label == "Neutral")

        msg = (
            f"Classified {len(items)} item(s) for {company_name} ({clean_ticker}): "
            f"{pos_c} Positive, {neg_c} Negative, {neu_c} Neutral."
            if items
            else f"No news or announcements available to classify for {company_name} ({clean_ticker})."
        )

        return NewsSentimentClassificationResponse(
            ticker=clean_ticker,
            company_name=company_name,
            days=days,
            limit=limit,
            total_classified=len(items),
            positive_count=pos_c,
            negative_count=neg_c,
            neutral_count=neu_c,
            classified_at=classified_at,
            items=items,
            message=msg,
        )

    def analyze_conflicts_and_uncertainty(
        self,
        ticker: str,
        days: int = 30,
        limit: int = 20,
    ) -> ConflictsUncertaintyResponse:
        clean_ticker = validate_ticker_symbol(ticker)
        analyzed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        ann_res, news_res, company_name = self._fetch_ann_and_news_parallel(
            clean_ticker, days, limit, "conflict analysis"
        )

        findings, c_count, u_count = detect_conflicts_and_uncertainties(
            clean_ticker, company_name, ann_res, news_res, limit=limit
        )

        msg = (
            f"Detected {c_count} conflict(s) and {u_count} uncertainty record(s) for {company_name} ({clean_ticker})."
            if findings
            else f"No conflicting reports or uncertain claims detected for {company_name} ({clean_ticker})."
        )

        return ConflictsUncertaintyResponse(
            ticker=clean_ticker,
            company_name=company_name,
            days=days,
            limit=limit,
            total_findings=len(findings),
            conflicts_count=c_count,
            uncertainties_count=u_count,
            analyzed_at=analyzed_at,
            findings=findings,
            message=msg,
        )
