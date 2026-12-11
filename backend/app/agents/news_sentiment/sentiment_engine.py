"""
Module 5 — Task 5: Financial News & Announcement Sentiment Classification Engine

Lightweight, deterministic financial-domain sentiment scorer:
- Scale: [-1.0, +1.0]
  - Positive: score > 0.10
  - Neutral: -0.10 <= score <= 0.10
  - Negative: score < -0.10
- Confidence: [0.0, 1.0] based on cue density & directional agreement.
"""

import hashlib
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from app.agents.news_sentiment.schemas import (
    FinancialNewsResponse,
    OfficialAnnouncementsResponse,
    SentimentItem,
)

NEUTRAL_THRESHOLD = 0.10
LOW_CONFIDENCE_THRESHOLD = 0.45

_POS_WEIGHTS: Dict[str, float] = {
    "beat": 0.45,
    "surge": 0.45,
    "record": 0.40,
    "profit": 0.35,
    "growth": 0.35,
    "gain": 0.30,
    "increase": 0.30,
    "expansion": 0.35,
    "approval": 0.35,
    "dividend": 0.25,
    "upgrade": 0.40,
    "outperform": 0.40,
    "strong": 0.30,
    "partnership": 0.25,
    "contract win": 0.40,
}

_NEG_WEIGHTS: Dict[str, float] = {
    "loss": -0.45,
    "decline": -0.35,
    "drop": -0.35,
    "miss": -0.45,
    "penalty": -0.45,
    "fine": -0.40,
    "lawsuit": -0.40,
    "investigation": -0.40,
    "downgrade": -0.45,
    "layoff": -0.35,
    "default": -0.50,
    "warning": -0.30,
    "weak": -0.30,
    "slump": -0.40,
    "fraud": -0.55,
}

_NEGATIONS = ("not ", "no ", "never ", "without ", "neither ")


def _make_item_id(source_url: str, title: str) -> str:
    raw = f"{source_url.strip()}|{title.strip()}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def score_financial_text(title: str, body: Optional[str]) -> Tuple[str, float, float, bool, str, List[str]]:
    """
    Scores text in [-1.0, +1.0] and returns:
    (label, score, confidence, is_low_confidence, explanation, evidence_list)
    """
    text = f"{title or ''} {body or ''}".strip().lower()
    if not text:
        return (
            "Neutral",
            0.0,
            0.20,
            True,
            "Insufficient text content; classified as Neutral with low confidence.",
            ["No textual content available for sentiment evaluation."],
        )

    pos_total = 0.0
    neg_total = 0.0
    evidence: List[str] = []

    for term, w in _POS_WEIGHTS.items():
        for m in re.finditer(rf"\b{re.escape(term)}\b", text):
            prefix = text[max(0, m.start() - 12) : m.start()]
            if any(neg in prefix for neg in _NEGATIONS):
                neg_total += -w * 0.7
                evidence.append(f"Negated positive cue: 'not {term}'")
            else:
                pos_total += w
                evidence.append(f"Positive cue: '{term}' (+{w:.2f})")

    for term, w in _NEG_WEIGHTS.items():
        for m in re.finditer(rf"\b{re.escape(term)}\b", text):
            prefix = text[max(0, m.start() - 12) : m.start()]
            if any(neg in prefix for neg in _NEGATIONS):
                pos_total += -w * 0.5
                evidence.append(f"Negated negative cue: 'not {term}'")
            else:
                neg_total += w
                evidence.append(f"Negative cue: '{term}' ({w:.2f})")

    raw_score = pos_total + neg_total
    # Clamp to [-1.0, 1.0]
    score = round(max(-1.0, min(1.0, raw_score)), 4)

    if score > NEUTRAL_THRESHOLD:
        label = "Positive"
    elif score < -NEUTRAL_THRESHOLD:
        label = "Negative"
    else:
        label = "Neutral"

    # Confidence calculation
    abs_sum = pos_total + abs(neg_total)
    if abs_sum == 0.0:
        confidence = 0.35
    else:
        agreement = abs(pos_total + neg_total) / abs_sum  # 1.0 if unanimous, <1.0 if mixed
        strength = min(1.0, abs_sum / 0.8)
        confidence = round(max(0.25, min(0.95, 0.35 + 0.60 * agreement * strength)), 4)

    is_low_conf = confidence < LOW_CONFIDENCE_THRESHOLD
    if not evidence:
        evidence.append("No directional financial cues found; routine or factual phrasing.")

    explanation = (
        f"Classified as {label} (score {score:+.2f}, confidence {confidence:.2f}) "
        f"based on {len(evidence)} extracted cue(s)."
    )
    if is_low_conf:
        explanation += " Marked low confidence due to sparse or mixed cues."

    return label, score, confidence, is_low_conf, explanation, evidence[:6]


def classify_all_items(
    ticker: str,
    company_name: str,
    announcements_res: Optional[OfficialAnnouncementsResponse],
    news_res: Optional[FinancialNewsResponse],
    limit: int = 20,
) -> List[SentimentItem]:
    classified_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    items: List[SentimentItem] = []
    seen_ids = set()

    if announcements_res and announcements_res.announcements:
        for ann in announcements_res.announcements:
            iid = _make_item_id(ann.source_url, ann.title)
            if iid in seen_ids:
                continue
            seen_ids.add(iid)
            lbl, sc, conf, low_c, exp, ev = score_financial_text(ann.title, ann.description)
            items.append(
                SentimentItem(
                    item_id=iid,
                    ticker=ticker,
                    company_name=company_name,
                    title=ann.title,
                    source_type="official_announcement",
                    sentiment_label=lbl,
                    sentiment_score=sc,
                    confidence=conf,
                    is_low_confidence=low_c,
                    explanation=exp,
                    evidence=ev,
                    source_url=ann.source_url,
                    published_at=ann.published_at,
                    classified_at=classified_at,
                )
            )

    if news_res and news_res.articles:
        for art in news_res.articles:
            iid = _make_item_id(art.url, art.title)
            if iid in seen_ids:
                continue
            seen_ids.add(iid)
            lbl, sc, conf, low_c, exp, ev = score_financial_text(art.title, art.summary)
            items.append(
                SentimentItem(
                    item_id=iid,
                    ticker=ticker,
                    company_name=company_name,
                    title=art.title,
                    source_type="financial_news",
                    sentiment_label=lbl,
                    sentiment_score=sc,
                    confidence=conf,
                    is_low_confidence=low_c,
                    explanation=exp,
                    evidence=ev,
                    source_url=art.url,
                    published_at=art.published_at,
                    classified_at=classified_at,
                )
            )

    return items[:limit]
