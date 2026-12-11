"""
Module 5 — Task 3: Evidence-Grounded Corporate Event Extraction & Summarization

Extracts important corporate events from retrieved Official Announcements (Task 2, prioritized)
and Financial News (Task 1), without inventing figures or confusing event dates with publication dates.
"""

import re
from typing import List, Optional, Tuple
from urllib.parse import urlparse, urlunparse

from app.agents.news_sentiment.schemas import (
    FinancialNewsResponse,
    OfficialAnnouncementsResponse,
    CorporateEventItem,
)

# Regex patterns for explicit facts/figures & explicit event dates
_FIGURE_RE = re.compile(
    r"(?:₹|\$|€|£)\s*\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:%|billion|million|crore|lakh|cr|bn|mn|bps|per share)\b|[mbk]\b)?"
    r"|\b\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:%|billion|million|crore|lakh|cr|bn|mn|bps|per share)\b|[mb]\b)",
    re.IGNORECASE,
)
_EVENT_DATE_RE = re.compile(
    r"\b(?:\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{4}-\d{2}-\d{2}|"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4})\b",
    re.IGNORECASE,
)


def _normalize_url(url: str) -> str:
    try:
        parsed = urlparse(url.strip())
        return urlunparse(parsed._replace(query="", fragment="")).rstrip("/").lower()
    except Exception:
        return url.strip().lower()


def _classify_event_category(title: str, text: Optional[str], existing_cat: Optional[str] = None) -> str:
    if existing_cat:
        mapping = {
            "Financial results": "Earnings and financial results",
            "Earnings announcements": "Earnings and financial results",
            "Board meetings": "Board decisions and meetings",
            "Dividends": "Dividends",
            "Mergers and acquisitions": "Mergers and acquisitions",
            "Management changes": "Management changes",
            "Regulatory disclosures": "Regulatory developments",
        }
        if existing_cat in mapping:
            return mapping[existing_cat]

    combined = f"{title} {text or ''}".lower()
    if any(k in combined for k in ("dividend", "record date", "book closure")):
        return "Dividends"
    if any(k in combined for k in ("merger", "acquisition", "amalgamation", "takeover", "buyout")):
        return "Mergers and acquisitions"
    if any(k in combined for k in ("board meeting", "board decision", "outcome of board")):
        return "Board decisions and meetings"
    if any(k in combined for k in ("appointment", "resignation", "ceo", "cfo", "director", "kmp")):
        return "Management changes"
    if any(k in combined for k in ("expansion", "new plant", "facility", "launch", "partnership", "contract win")):
        return "Major business expansions"
    if any(k in combined for k in ("earnings", "financial results", "q1", "q2", "q3", "q4", "10-q", "10-k", "revenue")):
        return "Earnings and financial results"
    if any(k in combined for k in ("sec", "sebi", "regulation", "8-k", "def 14a", "regulatory", "compliance")):
        return "Regulatory developments"
    return "Other significant corporate events"


def _extract_key_facts(title: str, body: Optional[str]) -> List[str]:
    text = f"{title}. {body or ''}"
    matches = _FIGURE_RE.findall(text)
    seen = set()
    facts: List[str] = []
    for m in matches:
        clean = m.strip()
        if clean and clean.lower() not in seen:
            seen.add(clean.lower())
            facts.append(f"Mentioned figure: {clean}")
    if not facts:
        facts.append("No explicit financial figures stated in source excerpt.")
    return facts[:5]


def _extract_event_date(body: Optional[str]) -> Optional[str]:
    if not body:
        return None
    m = _EVENT_DATE_RE.search(body)
    return m.group(0).strip() if m else None


def _build_summary(title: str, body: Optional[str], source_type: str) -> str:
    prefix = (
        "Official filing/announcement: "
        if source_type == "official_announcement"
        else "Reported by financial news: "
    )
    if body and body.strip() and body.strip().lower() != title.strip().lower():
        snippet = body.strip()
        if len(snippet) > 240:
            snippet = snippet[:237].rstrip() + "..."
        return f"{prefix}{snippet}"
    return f"{prefix}{title.strip()}"


def extract_and_summarize_events(
    ticker: str,
    company_name: str,
    announcements_res: Optional[OfficialAnnouncementsResponse],
    news_res: Optional[FinancialNewsResponse],
    limit: int = 20,
) -> Tuple[List[CorporateEventItem], int]:
    """
    Combines official announcements (preferred) and financial news into deduplicated,
    evidence-grounded CorporateEventItem objects.
    Returns (events, duplicates_merged).
    """
    events: List[CorporateEventItem] = []
    seen_urls = set()
    seen_titles = set()
    duplicates_merged = 0

    # 1. Prioritize Official Announcements first
    if announcements_res and announcements_res.announcements:
        for ann in announcements_res.announcements:
            norm_u = _normalize_url(ann.source_url)
            norm_t = ann.title.strip().lower()
            if norm_u in seen_urls or norm_t in seen_titles:
                duplicates_merged += 1
                continue
            seen_urls.add(norm_u)
            seen_titles.add(norm_t)

            events.append(
                CorporateEventItem(
                    event_title=ann.title,
                    ticker=ticker,
                    company_name=company_name,
                    category=_classify_event_category(ann.title, ann.description, ann.category),
                    summary=_build_summary(ann.title, ann.description, "official_announcement"),
                    key_facts=_extract_key_facts(ann.title, ann.description),
                    event_date=_extract_event_date(ann.description),
                    publication_date=ann.published_at,
                    source_url=ann.source_url,
                    source_type="official_announcement",
                    evidence_status="official_source_attributed",
                )
            )

    # 2. Add Financial News (deduplicating against official announcements)
    if news_res and news_res.articles:
        for art in news_res.articles:
            norm_u = _normalize_url(art.url)
            norm_t = art.title.strip().lower()
            if norm_u in seen_urls or norm_t in seen_titles:
                duplicates_merged += 1
                continue
            seen_urls.add(norm_u)
            seen_titles.add(norm_t)

            events.append(
                CorporateEventItem(
                    event_title=art.title,
                    ticker=ticker,
                    company_name=company_name,
                    category=_classify_event_category(art.title, art.summary, None),
                    summary=_build_summary(art.title, art.summary, "financial_news"),
                    key_facts=_extract_key_facts(art.title, art.summary),
                    event_date=_extract_event_date(art.summary),
                    publication_date=art.published_at,
                    source_url=art.url,
                    source_type="financial_news",
                    evidence_status="news_reported_unverified",
                )
            )

    return events[:limit], duplicates_merged
