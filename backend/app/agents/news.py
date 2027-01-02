from ..analysis import sentiment as st
from ..services import market_data as md
from ..services.news import fetch_announcements, fetch_news
from .schemas import AgentResult, Finding, Request, make_source


def company_name(req: Request) -> str:
    try:
        return md.get_provider().fundamentals(md.to_symbol(req.ticker, req.market))["name"]
    except Exception:
        return req.ticker


def run(req: Request) -> AgentResult:
    notes = []
    items = fetch_news(company_name(req), req.market)  # raises -> supervisor retries
    try:
        items = fetch_announcements(req.ticker, req.market) + items
    except Exception:
        notes.append("Official announcements could not be retrieved")
    if not any(i["type"] == "announcement" for i in items):
        notes.append("Official company announcements not covered (SEC EDGAR is used for US stocks only)")
    if not items:
        return AgentResult(agent="news", status="unavailable", limitations=notes + ["No recent news found"])
    labels, model = st.classify([i["title"] for i in items])
    findings, sources = [], []
    for n, (item, label) in enumerate(zip(items, labels), 1):
        sid = f"N{n}"
        item.update(source_id=sid, sentiment="neutral" if item["type"] == "announcement" else label,
                    events=st.events(item["title"]), uncertain=st.is_uncertain(item["title"]))
        sources.append(make_source(sid, item["type"], item["title"], item["url"], item["retrieved_at"], item["published_at"]))
        findings.append(Finding(claim=f"{item['title']} (published {(item['published_at'] or 'date unknown')[:10]})",
                                kind="fact", source_ids=[sid]))
    news = [i for i in items if i["type"] == "news"]
    counts = {k: sum(i["sentiment"] == k for i in news) for k in ("positive", "negative", "neutral")}
    conflicts = []
    for ev in st.EVENTS:
        tagged = [i for i in news if ev in i["events"]]
        if {"positive", "negative"} <= {i["sentiment"] for i in tagged}:
            conflicts.append({"event": ev, "source_ids": [i["source_id"] for i in tagged]})
    diff = counts["positive"] - counts["negative"]
    signal = "positive" if diff > 1 else "negative" if diff < -1 else "mixed"
    findings.append(Finding(claim=f"Headline sentiment: {counts['positive']} positive, {counts['negative']} negative, "
                                  f"{counts['neutral']} neutral ({model}).", kind="calculated",
                            source_ids=[i["source_id"] for i in news]))
    notes.append("Sentiment is judged from headlines only, not full articles")
    return AgentResult(agent="news", status="completed", signal=signal, findings=findings, sources=sources,
                       data={"items": items, "counts": counts, "conflicts": conflicts}, limitations=notes)
