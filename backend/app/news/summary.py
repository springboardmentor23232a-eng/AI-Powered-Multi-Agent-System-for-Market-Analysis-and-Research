"""Event summaries and the overall reading, built only from the retrieved items."""

import re
from datetime import date

from app.news.events import EVENT_LABELS
from app.news.types import AnalyzedNewsItem, EventSummary, ItemLink, OverallSentiment

NET_POSITIVE = 0.15
NET_NEGATIVE = -0.15
KEY_SENTENCE_MAX = 300

# Fixed explanations of why an event type may matter to investors; they say nothing about this company
WHY_IT_MATTERS = {
    "earnings": "Earnings show whether revenue and profit met expectations, and the result often moves the share price.",
    "acquisition": "An acquisition or merger can change a company's growth, debt and integration risk, and can take time to pay off or fail to.",
    "regulatory": "Regulatory and legal developments can bring fines, restrictions or approvals that affect future business.",
    "dividend_buyback": "Dividends and buybacks return cash to shareholders and can signal management's view of the company's finances.",
    "management_change": "Changes in senior management can alter strategy and signal confidence or trouble.",
    "deal_partnership": "Deals and partnerships can add revenue or capabilities, but their value depends on delivery.",
    "guidance": "Guidance shows what the company expects ahead, which markets use to judge future earnings.",
}


def fmt_date(d: date | str | None) -> str:
    if d is None:
        return "date not given"
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return f"{d.day} {d:%b %Y}"


def fmt_range(first: date | None, last: date | None) -> str:
    if first is None or last is None:
        return "date not given"
    if first == last:
        return fmt_date(first)
    if (first.month, first.year) == (last.month, last.year):
        return f"{first.day}-{last.day} {last:%b %Y}"
    return f"{fmt_date(first)} to {fmt_date(last)}"


def first_sentence(text: str | None) -> str | None:
    """First complete sentence, or None (Yahoo summaries are often cut mid-sentence; never show a fragment)."""
    if not text:
        return None
    first = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", text.strip(), maxsplit=1)[0]
    if not re.search(r"[.!?][\"')]?$", first) or len(first) > KEY_SENTENCE_MAX:
        return None
    return first


def link_for(i: AnalyzedNewsItem) -> ItemLink:
    return ItemLink(id=i.id, title=i.title, publisher=i.publisher, url=i.url, published_at=i.published_at)


def _day(i: AnalyzedNewsItem) -> date | None:
    return i.published_at.date() if i.published_at else None


def summarize_events(items: list[AnalyzedNewsItem]) -> list[EventSummary]:
    out: list[EventSummary] = []
    for event, label in EVENT_LABELS.items():
        group = [i for i in items if event in i.events]
        if not group:
            continue
        dated = sorted((i for i in group if i.published_at), key=lambda i: i.published_at, reverse=True)
        group = dated + [i for i in group if not i.published_at]
        latest = group[0]
        days = [d for i in dated if (d := _day(i))]
        first_d, last_d = (min(days), max(days)) if days else (None, None)
        n = len(group)
        key = first_sentence(latest.summary) or latest.title
        pub = f" ({latest.publisher})" if latest.publisher else ""
        out.append(
            EventSummary(
                event=event,  # type: ignore[arg-type]
                label=label,
                item_count=n,
                first_date=first_d.isoformat() if first_d else None,
                latest_date=last_d.isoformat() if last_d else None,
                date_range=fmt_range(first_d, last_d),
                key_sentence=key,
                latest_headline=latest.title,
                latest_publisher=latest.publisher,
                positive=sum(i.sentiment.label == "positive" for i in group),
                negative=sum(i.sentiment.label == "negative" for i in group),
                neutral=sum(i.sentiment.label == "neutral" for i in group),
                summary=f"{label} - {n} item{'s' if n != 1 else ''} ({fmt_range(first_d, last_d)}): {key}{pub}",
                why_it_matters=WHY_IT_MATTERS[event],
                item_ids=[i.id for i in group],
                sources=[link_for(i) for i in group],
            )
        )
    return sorted(out, key=lambda e: (e.latest_date or "", e.item_count), reverse=True)


def overall_sentiment(items: list[AnalyzedNewsItem]) -> OverallSentiment:
    if not items:
        return OverallSentiment(label="unavailable", summary="No recent news was retrieved, so there is no sentiment reading.")
    pos = sum(i.sentiment.label == "positive" for i in items)
    neg = sum(i.sentiment.label == "negative" for i in items)
    neu = len(items) - pos - neg
    mean = round(sum(i.sentiment.score for i in items) / len(items), 3)
    if mean >= NET_POSITIVE:
        label = "positive"
    elif mean <= NET_NEGATIVE:
        label = "negative"
    elif pos and neg:
        label = "mixed"
    else:
        label = "neutral"
    days = [d for i in items if (d := _day(i))]
    first_d, last_d = (min(days), max(days)) if days else (None, None)
    n = len(items)
    covered = f"Items cover {fmt_range(first_d, last_d)}." if days else "No item gave a publication date."
    return OverallSentiment(
        label=label, score=mean, positive=pos, negative=neg, neutral=neu, total=n,
        earliest_date=first_d.isoformat() if first_d else None, latest_date=last_d.isoformat() if last_d else None,
        date_range=fmt_range(first_d, last_d),
        summary=f"Of {n} recent item{'s' if n != 1 else ''}, {pos} read positive, {neg} negative and {neu} neutral. "
                f"Net reading: {label}. {covered}",
    )
