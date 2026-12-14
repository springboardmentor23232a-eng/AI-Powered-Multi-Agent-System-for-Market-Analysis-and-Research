"""News and sentiment agent: turns raw articles into sentiment, events, a summary, conflicts and uncertainty flags."""
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone

from .events import PRIORITY, detect, why_it_matters
from .lexicon import CONFIRM, HEDGES
from .sentiment import engine_info, label_of, score_texts

DISCLAIMER = ("News sentiment summarises what has been published and is scored automatically, so it can be wrong or incomplete. "
              "It is not investment advice. Always open the source link before relying on an item.")
DENIAL = re.compile(r"\b(denies|denied|dismisses|rejects|refutes|no plans|not in talks|false report|baseless|calls .* untrue)\b", re.I)


def _tokens(t: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", t.lower()) if len(w) > 2}


def dedupe(arts):
    """Merges near-identical headlines (the same story syndicated by several outlets), counting how many outlets carried it."""
    kept = []
    for a in sorted(arts, key=lambda x: (x.kind != "official", -x.published.timestamp())):
        ta = _tokens(a.title)
        for k in kept:
            tk = _tokens(k.title)
            if ta and tk and len(ta & tk) / len(ta | tk) >= 0.7:
                k.extra.setdefault("also", []).append(a.source)
                break
        else:
            kept.append(a)
    return kept


def _sentence(text: str, limit=240) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    m = max(cut.rfind(". "), cut.rfind("; "))
    return (cut[: m + 1] if m > 80 else cut.rsplit(" ", 1)[0] + "…")


def certainty(a, text: str) -> tuple[str, list[str]]:
    low = " " + text.lower() + " "
    hedges = [h.strip() for h in HEDGES if h in low]
    confirms = [c for c in CONFIRM if c in low]
    if a.kind == "official":
        return "official", []
    if hedges and not (confirms and len(hedges) < 2):
        return "uncertain", hedges[:4]
    if confirms or a.kind == "press release":
        return "confirmed", []
    return "reported", []


def analyze(arts, ticker: str, company: str, market: str, days: int, now: datetime | None = None, source_status=None) -> dict:
    now = now or datetime.now(timezone.utc)
    arts = [a for a in arts if 0 <= (now - a.published).total_seconds() <= days * 86400 + 86400]
    if not arts:
        raise ValueError(f"No news from the last {days} days was found for {ticker}.")
    raw_count = len(arts)
    arts = dedupe(arts)
    texts = [f"{a.title}. {a.text}"[:700] for a in arts]
    scored = score_texts([f"{a.title}. {a.text}"[:500] for a in arts])
    rows = []
    for a, t, s in zip(arts, texts, scored):
        cert, why_unsure = certainty(a, t)
        ev = detect(a.title + " " + a.text)
        age = max(0.0, (now - a.published).total_seconds() / 86400)
        rows.append({"title": a.title, "url": a.url, "source": a.source, "kind": a.kind, "provider": a.provider, "published": a.published.isoformat(),
                     "date": a.published.date().isoformat(), "age_days": round(age, 1), "sentiment": s["label"], "score": round(s["score"], 3),
                     "drivers": s["drivers"], "events": ev, "certainty": cert, "uncertain_because": why_unsure,
                     "summary": _sentence(a.text if a.text and not a.text.lower().startswith(a.title.lower()[:40]) else a.title),
                     "also_reported_by": sorted(set(a.extra.get("also", [])))[:5],
                     "weight": math.exp(-age / 10) * (1.5 if a.kind == "official" else 1.0) * (0.7 if cert == "uncertain" else 1.0)})
    rows.sort(key=lambda r: r["published"], reverse=True)
    wsum = sum(r["weight"] for r in rows)
    overall = sum(r["score"] * r["weight"] for r in rows) / wsum if wsum else 0.0
    counts = Counter(r["sentiment"] for r in rows)
    n = len(rows)

    daily = defaultdict(list)
    for r in rows:
        daily[r["date"]].append(r["score"])
    timeline = [{"date": d, "score": round(sum(v) / len(v), 3), "count": len(v)} for d, v in sorted(daily.items())]

    by_event = defaultdict(list)
    for r in rows:
        for e in r["events"]:
            by_event[e].append(r["score"])
    events_summary = sorted(({"event": e, "count": len(v), "avg_score": round(sum(v) / len(v), 3)} for e, v in by_event.items()), key=lambda x: -x["count"])

    key_events, seen = [], set()
    for r in rows:
        if not r["events"]:
            continue
        ev = r["events"][0]
        prio = (len(PRIORITY) - PRIORITY.index(ev)) / len(PRIORITY)
        imp = (3 if r["kind"] == "official" else 1) + abs(r["score"]) * 2 + math.exp(-r["age_days"] / 10) * 2 + prio * 2 - (1 if r["certainty"] == "uncertain" else 0)
        r["_imp"] = imp
    for r in sorted((r for r in rows if r["events"]), key=lambda r: -r["_imp"]):
        key = (r["events"][0], r["date"])
        if key in seen:
            continue
        seen.add(key)
        ev = r["events"][0]
        tone = {"positive": "The coverage reads positive.", "negative": "The coverage reads negative.", "neutral": "The tone is neutral."}[r["sentiment"]]
        caveat = " This is not confirmed, so treat it with care." if r["certainty"] == "uncertain" else ""
        key_events.append({"event": ev, "also": r["events"][1:], "title": r["title"], "summary": r["summary"], "source": r["source"], "url": r["url"],
                           "date": r["date"], "sentiment": r["sentiment"], "score": r["score"], "certainty": r["certainty"], "kind": r["kind"],
                           "why_it_matters": f"{why_it_matters(ev)} {tone}{caveat}"})
        if len(key_events) >= 6:
            break
    for r in rows:
        r.pop("_imp", None)

    conflicts = _conflicts(rows, counts, n)
    uncertain = [{"title": r["title"], "source": r["source"], "url": r["url"], "date": r["date"], "reasons": r["uncertain_because"]} for r in rows if r["certainty"] == "uncertain"]
    official = [r for r in rows if r["kind"] == "official"]
    label = label_of(overall)
    src_counts = Counter(r["source"] for r in rows)
    sections = {
        "Overview": [f"{n} distinct stories from {len(src_counts)} sources in the last {days} days"
                     + (f" ({raw_count - n} duplicates merged)" if raw_count > n else "") + f". Overall sentiment is {label} (score {overall:+.2f}, recent and official items weigh more): "
                     f"{counts['positive']} positive, {counts['neutral']} neutral, {counts['negative']} negative."],
        "Important corporate events": [f"{e['event']} ({e['date']}): {e['summary'] or e['title']}" for e in key_events] or ["No clear corporate events were detected in the headlines."],
        "Official announcements": [f"{r['date']}: {r['title']}" for r in official[:5]] or ["No official filings were found in this period. Press releases and news are shown instead."],
        "Conflicting and uncertain information": [c["explanation"] for c in conflicts] + ([f"{len(uncertain)} item(s) use hedged wording such as 'reportedly' or 'could' and are not confirmed."] if uncertain else [])
                                                 or ["No conflicting reports were detected and no item relies on unconfirmed wording."],
    }
    return {"ticker": ticker, "market": market, "company": company or ticker, "lookback_days": days, "as_of": rows[0]["date"], "articles_found": raw_count,
            "articles_used": n, "overall_score": round(overall, 3), "overall_label": label, "counts": dict(counts),
            "timeline": timeline, "events_summary": events_summary, "key_events": key_events, "articles": rows, "conflicts": conflicts, "uncertain": uncertain,
            "sources": [{"source": s, "count": c} for s, c in src_counts.most_common()], "source_status": source_status or [],
            "official_count": len(official), "engine": engine_info(), "sections": sections, "disclaimer": DISCLAIMER}


def _conflicts(rows, counts, n) -> list[dict]:
    out = []
    by_event = defaultdict(list)
    for i, r in enumerate(rows):
        for e in r["events"]:
            by_event[e].append(i)
    for e, idx in by_event.items():
        pos = [i for i in idx if rows[i]["score"] >= 0.3]
        neg = [i for i in idx if rows[i]["score"] <= -0.3]
        if pos and neg:
            out.append({"type": "Mixed tone", "event": e, "articles": [rows[i]["title"] for i in (pos[:2] + neg[:2])],
                        "links": [rows[i]["url"] for i in (pos[:2] + neg[:2])],
                        "explanation": f"Reports about {e.lower()} disagree: {len(pos)} read positive and {len(neg)} read negative (for example “{rows[pos[0]]['title']}” versus “{rows[neg[0]]['title']}”)."})
        den = [i for i in idx if DENIAL.search(rows[i]["title"])]
        rest = [i for i in idx if i not in den]
        if den and rest:
            out.append({"type": "Report versus denial", "event": e, "articles": [rows[den[0]]["title"], rows[rest[0]]["title"]],
                        "links": [rows[den[0]]["url"], rows[rest[0]]["url"]],
                        "explanation": f"A denial or dismissal appears alongside other coverage of {e.lower()}: “{rows[den[0]]['title']}” versus “{rows[rest[0]]['title']}”. Check which is the official statement."})
    if n >= 6 and counts["positive"] / n >= 0.3 and counts["negative"] / n >= 0.3:
        out.append({"type": "Split sentiment", "event": "Overall", "articles": [], "links": [],
                    "explanation": f"Sentiment is split: {counts['positive']} positive and {counts['negative']} negative stories, so the average hides real disagreement."})
    return out
