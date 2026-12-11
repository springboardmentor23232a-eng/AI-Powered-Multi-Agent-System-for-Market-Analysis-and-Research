"""
Module 5 — Task 4: Identify Important Financial Developments

Builds on Task 3 (CorporateEventItem) to classify material financial developments,
assign transparent Importance Levels (High/Medium/Low) and Evidence-Grounded Impact Direction
(Positive/Negative/Neutral/Unclear), without fabricating figures or impact.
"""

from typing import List, Tuple

from app.agents.news_sentiment.schemas import (
    CorporateEventsResponse,
    FinancialDevelopmentItem,
)

_POSITIVE_CUES = (
    "growth", "beat", "surge", "profit", "increase", "dividend",
    "expansion", "approval", "record", "partnership", "contract win",
)
_NEGATIVE_CUES = (
    "loss", "decline", "drop", "miss", "penalty", "fine",
    "lawsuit", "investigation", "downgrade", "layoff", "default",
)


def _map_development_category(event_category: str, title: str, summary: str) -> str:
    text = f"{title} {summary}".lower()
    if any(k in text for k in ("revenue", "profit", "loss", "margin", "guidance")) and "earnings" not in event_category.lower():
        if "performance" in text or "decline" in text or "surge" in text:
            return "Significant financial performance changes"

    mapping = {
        "Earnings and financial results": "Earnings announcements and financial results",
        "Mergers and acquisitions": "Mergers and acquisitions",
        "Regulatory developments": "Regulatory developments",
        "Major business expansions": "Major investments and business expansions",
        "Dividends": "Dividends and capital actions",
        "Management changes": "Management decisions with material financial implications",
        "Board decisions and meetings": "Management decisions with material financial implications",
    }
    return mapping.get(event_category, "Other important financial developments")


def _classify_importance(dev_category: str, source_type: str, key_facts: List[str]) -> Tuple[str, str]:
    has_figures = bool(key_facts) and not key_facts[0].startswith("No explicit financial figures")
    high_cats = {
        "Earnings announcements and financial results",
        "Mergers and acquisitions",
        "Regulatory developments",
        "Significant financial performance changes",
    }
    med_cats = {
        "Dividends and capital actions",
        "Major investments and business expansions",
        "Management decisions with material financial implications",
    }
    if dev_category in high_cats or (source_type == "official_announcement" and has_figures):
        return "High", f"High importance: '{dev_category}' is a material financial category" + (" with explicit figures." if has_figures else ".")
    if dev_category in med_cats:
        return "Medium", f"Medium importance: '{dev_category}' represents a notable corporate/capital action."
    return "Low", f"Low importance: '{dev_category}' without explicit material financial figures."


def _classify_impact(title: str, summary: str, dev_category: str) -> Tuple[str, str, str]:
    text = f"{title} {summary}".lower()
    pos_hits = [w for w in _POSITIVE_CUES if w in text]
    neg_hits = [w for w in _NEGATIVE_CUES if w in text]

    if pos_hits and not neg_hits:
        return (
            "Positive",
            f"Positive cues detected in source: {', '.join(pos_hits[:3])}.",
            f"Potential positive financial implication indicated by {', '.join(pos_hits[:2])} in source text.",
        )
    if neg_hits and not pos_hits:
        return (
            "Negative",
            f"Negative cues detected in source: {', '.join(neg_hits[:3])}.",
            f"Potential negative financial implication indicated by {', '.join(neg_hits[:2])} in source text.",
        )
    if pos_hits and neg_hits:
        return (
            "Unclear",
            f"Conflicting cues detected (positive: {', '.join(pos_hits[:2])}; negative: {', '.join(neg_hits[:2])}).",
            "Insufficient directional clarity due to mixed cues in source excerpt.",
        )
    if dev_category == "Management decisions with material financial implications" and "board meeting" in text:
        return (
            "Neutral",
            "Procedural board/management notice without directional financial cues.",
            "Procedural disclosure; financial impact depends on subsequent outcome.",
        )
    return (
        "Unclear",
        "No explicit directional financial cues found in source excerpt.",
        "Insufficient evidence in source excerpt to quantify financial impact.",
    )


def identify_developments_from_events(
    events_res: CorporateEventsResponse,
    limit: int = 20,
) -> List[FinancialDevelopmentItem]:
    items: List[FinancialDevelopmentItem] = []
    for ev in events_res.events:
        dev_cat = _map_development_category(ev.category, ev.event_title, ev.summary)
        importance, imp_rule = _classify_importance(dev_cat, ev.source_type, ev.key_facts)
        impact_dir, evidence, potential_impact = _classify_impact(ev.event_title, ev.summary, dev_cat)

        items.append(
            FinancialDevelopmentItem(
                development_title=ev.event_title,
                ticker=ev.ticker,
                company_name=ev.company_name,
                category=dev_cat,
                description=ev.summary,
                key_facts=ev.key_facts,
                event_date=ev.event_date,
                publication_date=ev.publication_date,
                potential_financial_impact=potential_impact,
                impact_direction=impact_dir,
                importance_level=importance,
                importance_rule=imp_rule,
                source_url=ev.source_url,
                source_type=ev.source_type,
                classification_evidence=evidence,
            )
        )

    rank = {"High": 0, "Medium": 1, "Low": 2}
    items.sort(key=lambda x: (rank.get(x.importance_level, 3), 0 if x.source_type == "official_announcement" else 1))
    return items[:limit]
