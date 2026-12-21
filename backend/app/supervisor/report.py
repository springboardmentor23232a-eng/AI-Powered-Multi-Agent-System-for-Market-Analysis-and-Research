"""Final report: composed only from the validated outputs of the agents. Anything unavailable is stated as unavailable, never filled in."""
from datetime import datetime, timezone

DISCLAIMER = ("This report is generated automatically from historical data, company filings and news. It describes conditions and risks, it is not investment advice, "
              "and it does not predict future prices.")
STANCE_TXT = {"positive": "leans positive", "negative": "leans negative", "neutral": "is neutral or mixed"}


def _fund_line(r):
    sig = [s["text"] for s in r.get("signals", []) if s["area"] in ("Growth", "Profitability", "Financial stability")][:3]
    ml = r.get("ml") or {}
    extra = f" The AI model scores next-year profitability prospects at {ml['ensemble'] * 100:.0f}% ({ml['label']}); {ml['validation']['summary']}" if ml.get("available") else ""
    return " ".join(sig) + extra if sig else "Fundamental signals were produced but contain no headline text."


def _tech_line(r):
    L, p = r.get("latest", {}), ((r.get("ml") or {}).get("predictions") or {})
    s = f"{r['verdict']} (indicator score {r['score']:+d}); last close {L.get('close')}, RSI {L.get('rsi14')}, annualised volatility {(L.get('vol_ann20') or 0) * 100:.0f}%."
    if "trend" in p:
        s += f" The trend model gives {p['trend']['probability'] * 100:.0f}% odds that an upward trend is in place in 10 days."
    return s


def _news_line(r):
    k = r["key_events"][0] if r.get("key_events") else None
    s = f"{r['overall_label'].capitalize()} sentiment (score {r['overall_score']:+.2f}) across {r['articles_used']} stories from the last {r['lookback_days']} days; {r['counts'].get('positive', 0)} positive, {r['counts'].get('neutral', 0)} neutral, {r['counts'].get('negative', 0)} negative."
    if k:
        s += f" Most important event: {k['event'].lower()} on {k['date']} ({k['source']}): {k['title']}."
    return s


def _risk_line(r):
    return f"{r['risk']['verdict']} (score {r['risk']['score']} of 100). Reliability of the combined research is {r['reliability']['level'].lower()} ({r['reliability']['score']} of 100)."


def build(state: dict, col, status: str) -> dict:
    u, res, tasks, errors = state["understanding"], state["results"], state["tasks"], state["errors"]
    conf = state.get("conflicts") or {"items": [], "stances": {}}
    any_res = next(iter(res.values()))
    company = getattr(col, "company_name", None) or any_res.get("company") or u["ticker"]
    asof = [str(r.get("as_of") or r.get("price_date") or "")[:10] for r in res.values()]
    sec, unavailable = [], [{"agent": k, "reason": v} for k, v in errors.items() if k in tasks and tasks[k]["status"] in ("unavailable", "skipped")]
    total = [n for n in tasks if n != "Market data"]
    ok = [n for n in total if tasks[n]["status"] in ("done", "done_with_warnings")]

    head = [f"Request: “{u['request']}”", u["interpretation"], f"{len(ok)} of {len(total)} planned analyses are available."]
    if unavailable:
        head.append("Not available: " + "; ".join(f"{x['agent']} ({x['reason']})" for x in unavailable) + ". These are left out rather than estimated.")
    sec.append({"title": "Scope and completeness", "paragraphs": head})

    lines = []
    if "Fundamental" in res: lines.append("Fundamental: " + _fund_line(res["Fundamental"]))
    if "Technical" in res: lines.append("Technical: " + _tech_line(res["Technical"]))
    if "News" in res: lines.append("News: " + _news_line(res["News"]))
    if "Risk" in res: lines.append("Risk: " + _risk_line(res["Risk"]))
    sec.append({"title": "Executive summary", "paragraphs": lines})

    st = conf.get("stances") or {}
    if st:
        sec.append({"title": "How the agents lean", "paragraphs": [f"The {a.lower()} analysis {STANCE_TXT[v]}." for a, v in st.items()]})
    items = conf.get("items", [])
    agree = ["The compared analyses do not contradict each other. They share the same price history, so agreement is weaker evidence than independent confirmation."] if not items and len(conf.get("checked", [])) >= 2 \
        else [conf.get("note", "Fewer than two analyses are available, so findings could not be compared.")] if not items else []
    for c in items:
        agree.append(f"[{c['severity'].upper()}] {c['title']}. {c['text']} What to check: {c['check']}")
    sec.append({"title": "Agreement and conflicting findings", "paragraphs": agree})

    for name, key in (("Fundamental", "Fundamental analysis"), ("Technical", "Technical analysis"), ("News", "News and sentiment"), ("Risk", "Risk and reliability")):
        r = res.get(name)
        if not r:
            continue
        paras = []
        for t, ls in (r.get("sections") or {}).items():
            paras += [f"{t}: {x}" for x in ls]
        if r.get("key_events"):
            paras += [f"Key event, {e['event']} ({e['date']}, {e['source']}{', ' + e['url'] if e.get('url') else ''}): {e['title']}. Why it may matter: {e['why_it_matters']}" for e in r["key_events"][:4]]
        sec.append({"title": key, "paragraphs": paras or ["No narrative sections were produced."]})

    if unavailable:
        sec.append({"title": "Unavailable analyses", "paragraphs": [f"{x['agent']}: {x['reason']}. No substitute was generated." for x in unavailable]})
    inc = [f"{n}: {w}" for n in total for w in tasks[n].get("warnings", [])]
    if inc:
        sec.append({"title": "Incomplete parts", "paragraphs": inc})
    retried = [f"{n} needed {tasks[n]['attempts']} attempts ({tasks[n]['status'].replace('_', ' ')})." for n in tasks if tasks[n]["attempts"] > 1]
    if retried:
        sec.append({"title": "Retries", "paragraphs": retried})
    lim = (res.get("Risk") or {}).get("limitations") or ["Past behaviour does not predict future results.", "Annual statements lag current conditions.", "Live data can be delayed or incomplete."]
    sec.append({"title": "Uncertainty, limitations and disclaimer", "paragraphs": lim + [DISCLAIMER]})

    title = f"Research report: {company} ({u['ticker']}, {u['market']})"
    rep = {"title": title, "status": status, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "data_as_of": max(asof) if asof else None, "sections": sec, "unavailable": unavailable}
    md = [f"# {title}", f"*Status: {status}. Generated {rep['generated_at']}. Data up to {rep['data_as_of']}.*", ""]
    for s in sec:
        md += [f"## {s['title']}", ""] + [f"- {p}" for p in s["paragraphs"]] + [""]
    rep["markdown"] = "\n".join(md)
    return rep
