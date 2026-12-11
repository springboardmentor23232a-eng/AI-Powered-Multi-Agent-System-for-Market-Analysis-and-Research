"""
Module 5 — Task 7: Conflicting Reports & Uncertain Information Detection

Compares Official Announcements (Task 2, prioritized) and Financial News (Task 1)
to detect genuine factual contradictions (conflicting figures or event dates) and
uncertain/unverified/speculative claims without fabricating evidence.
"""

import hashlib
import re
from typing import Dict, List, Optional, Set, Tuple

from app.agents.news_sentiment.events import _FIGURE_RE, _EVENT_DATE_RE, _classify_event_category
from app.agents.news_sentiment.schemas import (
    FinancialNewsResponse,
    OfficialAnnouncementsResponse,
    SourceComparisonItem,
    ConflictUncertaintyItem,
)

_SPECULATIVE_CUES = (
    "rumor", "rumour", "sources say", "people familiar", "reportedly",
    "allegedly", "unconfirmed", "speculation", "according to sources",
    "may consider", "might", "could potentially",
)

_STOPWORDS = {"the", "a", "an", "and", "or", "of", "for", "in", "on", "to", "with", "by", "at", "from"}


def _tokens(text: str) -> Set[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def _jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


_UNIT_MULTIPLIERS = {
    "k": 1e3,
    "m": 1e6,
    "mn": 1e6,
    "million": 1e6,
    "b": 1e9,
    "bn": 1e9,
    "billion": 1e9,
    "lakh": 1e5,
    "cr": 1e7,
    "crore": 1e7,
}


def _normalize_figure(raw: str) -> Tuple[str, float]:
    s = raw.strip().lower().replace(",", "")
    unit = ""
    if s.startswith(("₹", "$", "€", "£")):
        unit = s[0]
        s = s[1:].strip()
    elif "%" in s:
        unit = "%"
    elif "bps" in s:
        unit = "bps"
    elif "per share" in s:
        unit = "per share"

    m = re.match(r"^(\d+(?:\.\d+)?)\s*([a-z% ]*)$", s)
    if not m:
        return (raw.strip().lower(), 0.0)
    num = float(m.group(1))
    suffix = m.group(2).strip()
    mult = _UNIT_MULTIPLIERS.get(suffix, 1.0)
    return (unit or suffix, round(num * mult, 6))


def _extract_figures(text: str) -> List[str]:
    return sorted({m.strip().lower() for m in _FIGURE_RE.findall(text or "") if m.strip()})


def _figures_conflict(figs1: List[str], figs2: List[str]) -> bool:
    if not figs1 or not figs2:
        return False
    norm1 = {_normalize_figure(f) for f in figs1}
    norm2 = {_normalize_figure(f) for f in figs2}
    if norm1 == norm2:
        return False
    # Subset means one report simply omits/adds an extra context figure rather than contradicting
    if norm1.issubset(norm2) or norm2.issubset(norm1):
        return False
    return True


def _extract_dates(text: str) -> List[str]:
    return sorted({m.strip().lower() for m in _EVENT_DATE_RE.findall(text or "") if m.strip()})


def _make_id(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]


def detect_conflicts_and_uncertainties(
    ticker: str,
    company_name: str,
    announcements_res: Optional[OfficialAnnouncementsResponse],
    news_res: Optional[FinancialNewsResponse],
    limit: int = 20,
) -> Tuple[List[ConflictUncertaintyItem], int, int]:
    """
    Returns (records, conflict_count, uncertainty_count).
    """
    raw_records: List[Dict[str, Optional[str]]] = []

    if announcements_res and announcements_res.announcements:
        for ann in announcements_res.announcements:
            raw_records.append({
                "title": ann.title,
                "body": ann.description or "",
                "source_org": ann.publishing_organization,
                "source_type": "official_announcement",
                "published_at": ann.published_at,
                "url": ann.source_url,
                "category": _classify_event_category(ann.title, ann.description, ann.category),
            })

    if news_res and news_res.articles:
        for art in news_res.articles:
            raw_records.append({
                "title": art.title,
                "body": art.summary or "",
                "source_org": art.source,
                "source_type": "financial_news",
                "published_at": art.published_at,
                "url": art.url,
                "category": _classify_event_category(art.title, art.summary, None),
            })

    findings: List[ConflictUncertaintyItem] = []
    seen_ids: Set[str] = set()
    conflict_count = 0
    uncertainty_count = 0

    # 1. Pairwise conflict detection on related reports (same category + token overlap >= 0.35, distinct URLs)
    n = len(raw_records)
    for i in range(n):
        r1 = raw_records[i]
        t1 = _tokens(r1["title"] or "")
        text1 = f"{r1['title']} {r1['body']}"
        figs1 = _extract_figures(text1)
        dates1 = _extract_dates(r1["body"] or "")

        for j in range(i + 1, n):
            r2 = raw_records[j]
            if r1["url"] == r2["url"]:
                continue
            if r1["category"] != r2["category"]:
                continue
            t2 = _tokens(r2["title"] or "")
            if _jaccard(t1, t2) < 0.35:
                continue

            text2 = f"{r2['title']} {r2['body']}"
            figs2 = _extract_figures(text2)
            dates2 = _extract_dates(r2["body"] or "")

            fig_conflict = _figures_conflict(figs1, figs2)
            date_conflict = bool(dates1 and dates2 and set(dates1) != set(dates2))

            if fig_conflict or date_conflict:
                reasons = []
                if fig_conflict:
                    reasons.append(f"Conflicting financial figures ({', '.join(figs1)} vs {', '.join(figs2)})")
                if date_conflict:
                    reasons.append(f"Conflicting event dates ({', '.join(dates1)} vs {', '.join(dates2)})")

                rec_id = _make_id("conflict", r1["url"] or "", r2["url"] or "")
                if rec_id in seen_ids:
                    continue
                seen_ids.add(rec_id)
                conflict_count += 1

                findings.append(
                    ConflictUncertaintyItem(
                        record_id=rec_id,
                        ticker=ticker,
                        company_name=company_name,
                        related_event=r1["title"] or "Related Corporate Event",
                        category=r1["category"] or "Other significant corporate events",
                        status="Conflicting",
                        claim_or_issue="; ".join(reasons),
                        explanation=(
                            f"{'; '.join(reasons)}. Official announcements are prioritized for confirmed company facts, "
                            f"while conflicting news reports are retained for transparency."
                        ),
                        confidence_level="High" if (r1["source_type"] == "official_announcement" or r2["source_type"] == "official_announcement") else "Medium",
                        source_comparisons=[
                            SourceComparisonItem(
                                title=r1["title"] or "",
                                source_organization=r1["source_org"] or "",
                                source_type=r1["source_type"] or "financial_news",
                                publication_date=r1["published_at"],
                                source_url=r1["url"] or "",
                                evidence_excerpt=(r1["body"] or r1["title"] or "")[:200],
                            ),
                            SourceComparisonItem(
                                title=r2["title"] or "",
                                source_organization=r2["source_org"] or "",
                                source_type=r2["source_type"] or "financial_news",
                                publication_date=r2["published_at"],
                                source_url=r2["url"] or "",
                                evidence_excerpt=(r2["body"] or r2["title"] or "")[:200],
                            ),
                        ],
                    )
                )

    # 2. Uncertainty detection (speculative cues, anonymous sources, missing evidence/dates)
    for r in raw_records:
        full_text = f"{r['title']} {r['body']}".lower()
        spec_hits = [cue for cue in _SPECULATIVE_CUES if cue in full_text]
        missing_body = not (r["body"] or "").strip()
        missing_date = not r["published_at"]

        status_val: Optional[str] = None
        issue_desc = ""
        conf_lvl = "Low"

        if spec_hits and r["source_type"] == "financial_news":
            status_val = "Unverified"
            issue_desc = f"Speculative or anonymous-source phrasing detected: {', '.join(spec_hits[:3])}."
            conf_lvl = "Medium"
        elif missing_body and missing_date:
            status_val = "Insufficient evidence"
            issue_desc = "Missing both supporting description/content and publication date."
            conf_lvl = "Low"

        if status_val:
            rec_id = _make_id(status_val, r["url"] or "", r["title"] or "")
            if rec_id in seen_ids:
                continue
            seen_ids.add(rec_id)
            uncertainty_count += 1

            findings.append(
                ConflictUncertaintyItem(
                    record_id=rec_id,
                    ticker=ticker,
                    company_name=company_name,
                    related_event=r["title"] or "Corporate Report",
                    category=r["category"] or "Other significant corporate events",
                    status=status_val,
                    claim_or_issue=issue_desc,
                    explanation=(
                        f"Marked as '{status_val}' because {issue_desc.lower()} "
                        f"Do not treat unverified or incomplete reports as confirmed company facts."
                    ),
                    confidence_level=conf_lvl,
                    source_comparisons=[
                        SourceComparisonItem(
                            title=r["title"] or "",
                            source_organization=r["source_org"] or "",
                            source_type=r["source_type"] or "financial_news",
                            publication_date=r["published_at"],
                            source_url=r["url"] or "",
                            evidence_excerpt=(r["body"] or r["title"] or "")[:200],
                        )
                    ],
                )
            )

    return findings[:limit], conflict_count, uncertainty_count
