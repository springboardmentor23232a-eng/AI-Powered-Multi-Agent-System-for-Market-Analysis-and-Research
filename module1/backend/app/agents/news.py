"""News & Sentiment Analysis Agent (Milestone 2).

Retrieves recent headlines from the configured provider, classifies each (Positive / Negative / Neutral) with the
transparent rule-based classifier in analysis/sentiment.py, detects key events (earnings, acquisitions, regulatory ...),
attaches source links and publication dates, and flags conflicting or uncertain reports.
It also lists OFFICIAL company announcements (SEC EDGAR filings / BSE announcements, see announcements.py) next to the headlines.
If neither headlines nor announcements can be retrieved the analysis is Unavailable - news is never invented.
"""
from datetime import datetime, timezone

from ..analysis.sentiment import WHY_IT_MATTERS, classify, why_it_matters
from ..announcements import AnnouncementError, fetch_announcements
from ..news_data import NewsError, fetch_news
from .context import ResearchContext
from .schemas import Announcement, Article, Finding, NewsOutput, SourceRef


def _announcements(ctx: ResearchContext):
    """(announcements, source, note). A failure is a note, never an exception: headlines can still be analysed."""
    try:
        f = fetch_announcements(ctx.stock)
    except AnnouncementError as exc:
        return [], None, str(exc)
    ctx.record("news", f, len(f.data), {"kind": "official announcements"})
    ctx.record_documents("news", f.source, f.retrieved_at, f.synthetic,
                         [{"title": a.title, "url": a.url, "published_at": a.published_at, "source": a.source, "form": a.form} for a in f.data])
    src = SourceRef(name=f.source, url=f.source_url, retrieved_at=f.retrieved_at, synthetic=f.synthetic)
    items = sorted(f.data, key=lambda a: a.published_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    out = [Announcement(title=a.title, url=a.url, source=a.source, published_at=a.published_at, form=a.form, category=a.category,
                        events=list(a.events), why_it_matters=why_it_matters(list(a.events)), synthetic=f.synthetic) for a in items]
    return out, src, (None if out else f"{f.source} lists no announcements for {ctx.stock.name} in the recent period.")


def run(ctx: ResearchContext) -> NewsOutput:
    stock = ctx.stock
    base = dict(ticker=stock.ticker, market=stock.market, generated_at=datetime.now(timezone.utc))
    news_error = None
    fetched = None
    try:
        fetched = fetch_news(stock)
    except NewsError as exc:
        news_error = str(exc)
    ann, ann_src, ann_note = _announcements(ctx)
    sources: list[SourceRef] = []
    if ann_src:
        sources.append(ann_src)

    raw = []
    src = None
    if fetched is not None:
        ctx.record("news", fetched, len(fetched.data), None)
        src = SourceRef(name=fetched.source, url=fetched.source_url, retrieved_at=fetched.retrieved_at, synthetic=fetched.synthetic)
        sources.insert(0, src)
        raw = [a for a in fetched.data if a.title]
        ctx.record_documents("news", fetched.source, fetched.retrieved_at, fetched.synthetic,
                             [{"title": a.title, "url": a.url, "published_at": a.published_at, "source": a.source, "summary": a.summary} for a in raw])

    if not raw and not ann:
        if news_error:
            reasons = [news_error] + ([ann_note] if ann_note else [])
            return NewsOutput(status="Unavailable", summary="News analysis is unavailable - no news or announcements could be retrieved.",
                              limitations=reasons + ["No news was invented to fill the gap."], error=news_error, sources=sources,
                              announcements_note=ann_note, **base)
        return NewsOutput(status="Unavailable", summary=f"No recent news or announcements were found for {stock.name}.", sources=sources,
                          limitations=["The providers returned nothing; nothing was invented."] + ([ann_note] if ann_note else []),
                          announcements_note=ann_note, **base)

    arts: list[Article] = []
    for a in raw:
        c = classify(f"{a.title}. {a.summary or ''}")
        arts.append(Article(title=a.title, url=a.url, source=a.source, published_at=a.published_at, summary=a.summary,
                            sentiment=c["sentiment"], score=c["score"], events=c["events"], why_it_matters=why_it_matters(c["events"]), uncertain=c["uncertain"],
                            synthetic=fetched.synthetic))
    arts.sort(key=lambda x: x.published_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)

    counts = {k: sum(a.sentiment == k for a in arts) for k in ("Positive", "Negative", "Neutral")}
    net = sum(a.score for a in arts) / len(arts) if arts else None
    tone = None
    if arts:
        tone = ("Mixed" if counts["Positive"] and counts["Negative"] and min(counts["Positive"], counts["Negative"]) / len(arts) >= 0.25
                else "Positive" if net >= 0.2 else "Negative" if net <= -0.2 else "Neutral")
    events: dict[str, list[int]] = {}
    for i, a in enumerate(arts):
        for e in a.events:
            events.setdefault(e, []).append(i)

    conflicts = []
    if counts["Positive"] and counts["Negative"]:
        conflicts.append(f"Coverage is split: {counts['Positive']} positive and {counts['Negative']} negative headline(s).")
    for e, idx in events.items():
        s = {arts[i].sentiment for i in idx}
        if "Positive" in s and "Negative" in s:
            conflicts.append(f"Reports about '{e}' disagree (both positive and negative headlines).")
    uncertain = [i for i, a in enumerate(arts) if a.uncertain]

    limitations = []
    if arts:
        limitations.append("Sentiment is a rule-based reading of headline/summary wording only; it can miss nuance, sarcasm and context.")
    if news_error:
        limitations.insert(0, f"Headlines are unavailable: {news_error}")
    if fetched is not None and fetched.synthetic:
        limitations.insert(0, "These headlines are SAMPLE data for demonstration, NOT real news. Set NEWS_PROVIDER=yahoo (no key) "
                              "or newsapi for real articles.")
    if arts and any(a.url is None for a in arts) and not fetched.synthetic:
        limitations.append(f"{sum(a.url is None for a in arts)} article(s) have no source link.")
    if arts and any(a.published_at is None for a in arts):
        limitations.append(f"{sum(a.published_at is None for a in arts)} article(s) have no publication date.")
    if ann:
        limitations.append("Official announcements are listed from the source's index (title, form, date, link). The documents themselves "
                           "are not read, so they are not scored as good or bad news.")
        if any(a.synthetic for a in ann):
            limitations.insert(0, "The announcements shown are SAMPLE data, NOT real filings. Set ANNOUNCEMENTS_PROVIDER=auto for real ones.")
        if "not cross-checked" in (ann_src.name if ann_src else ""):
            limitations.append("BSE's response did not include the company name, so the BSE scrip code could not be cross-checked.")
    elif ann_note:
        limitations.append(f"Official announcements are unavailable: {ann_note}")

    findings = []
    if arts:
        findings.append(Finding(text=f"{len(arts)} recent headline(s): {counts['Positive']} positive, {counts['Negative']} negative, "
                                     f"{counts['Neutral']} neutral (average sentiment score {net:+.2f}).", kind="calculated"))
    for e, idx in events.items():
        a = arts[idx[0]]
        findings.append(Finding(text=f"{e.capitalize()}: \"{a.title}\"" + (f" ({a.published_at.date()})" if a.published_at else "") +
                                (f" - {a.source}" if a.source else ""), kind="fact",
                                tone={"Positive": "positive", "Negative": "negative", "Neutral": "neutral"}[a.sentiment]))
        findings.append(Finding(text=f"Why it may matter: {WHY_IT_MATTERS[e]}", kind="interpretation") if e in WHY_IT_MATTERS else None)
    if ann:
        findings.append(Finding(text=f"{len(ann)} official announcement(s) listed by {ann[0].source}; the most recent"
                                     + (f" is dated {ann[0].published_at.date()}" if ann[0].published_at else " has no date") + f": \"{ann[0].title}\".",
                                kind="fact"))
        shown = set()
        for a in ann:
            for e in a.events:
                if e in ("earnings", "acquisition", "regulatory") and e not in shown:
                    shown.add(e)
                    findings.append(Finding(text=f"Official {e} announcement: \"{a.title}\"" + (f" ({a.published_at.date()})" if a.published_at else "")
                                                 + f" - {a.source}.", kind="fact", tone="caution" if e == "regulatory" else "neutral"))
                    findings.append(Finding(text=f"Why it may matter: {WHY_IT_MATTERS[e]}", kind="interpretation"))
    findings = [f for f in findings if f is not None]
    for c in conflicts:
        findings.append(Finding(text=c, kind="interpretation", tone="caution"))
    if uncertain:
        findings.append(Finding(text=f"{len(uncertain)} headline(s) use uncertain wording (e.g. 'may', 'reportedly'): treat as unconfirmed.",
                                kind="interpretation", tone="caution"))

    sample = (fetched is not None and fetched.synthetic) or any(a.synthetic for a in ann)
    if arts:
        summary = f"News tone is {tone.lower()} across {len(arts)} headline(s)"
    else:
        summary = "No headlines could be retrieved"
    summary += f"; {len(ann)} official announcement(s) listed" if ann else ""
    summary += " (SAMPLE data)." if sample else "."
    return NewsOutput(summary=summary, findings=findings, limitations=limitations, sources=sources, articles=arts, announcements=ann,
                      announcements_note=ann_note if not ann else None, counts=counts,
                      net_score=None if net is None else round(net, 2), tone=tone, key_events=events, conflicts=conflicts, **base)
