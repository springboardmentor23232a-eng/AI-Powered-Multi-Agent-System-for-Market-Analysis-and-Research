"""Evaluation of research tasks (Milestone 4: "evaluate calculation correctness and citation quality; measure response time and cost").

Every metric is computed from what is STORED for a task (report, agent results, source documents), so it can be re-run at any time.
 - calculation accuracy : key numbers are recomputed with an INDEPENDENT pandas/numpy implementation and compared with the report
 - citation coverage    : share of factual/calculated statements and news items that point to a recorded source
 - citation correctness : the cited source's link, time, flags and headline really match what was retrieved and stored
 - completion / recovery: agent success rate, and how many failing agents the supervisor's retries saved
 - response time / cost : seconds per task and the estimated LLM cost (data sources are free)
 - completeness         : how many required parts of the report are present
"""
import math
import statistics
from datetime import datetime, timezone
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from .agents.report import _ADVICE
from .models import AgentResult, ResearchReport, ResearchTask, SourceDocument

AGENTS = ("fundamental", "technical", "news", "risk")


def _close(a, b, abs_tol=0.0, rel_tol=0.0) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= max(abs_tol, rel_tol * abs(b))


def _check(name, reported, reference, **tol) -> dict:
    ok = _close(reported, reference, **tol)
    return {"name": name, "reported": None if reported is None else round(float(reported), 4),
            "reference": None if reference is None else round(float(reference), 4), "ok": bool(ok)}


# --------------------------------------------------------------------------------------- calculation accuracy
def calculation_accuracy(content: dict) -> dict:
    """Recompute prices-based, risk and ratio figures independently (pandas / numpy / plain arithmetic) and compare."""
    import numpy as np          # imported here so the rest of the app still starts if pandas is not installed
    import pandas as pd
    checks: list[dict] = []
    skipped: list[str] = []
    agents = content.get("agents", {})
    rep = content.get("report", {})
    stats = content.get("statistics", {})
    window = [b["close"] for b in content.get("price_history", [])]

    # --- price statistics, risk metrics: need the FULL analysis window (the stored history keeps up to 300 days)
    if window and len(window) == stats.get("data_points") and len(window) >= 30:
        c = pd.Series(window, dtype="float64")
        checks += [_check("Period return %", stats["period_return_pct"], (c.iloc[-1] / c.iloc[0] - 1) * 100, abs_tol=0.01),
                   _check("Period high", stats["period_high"], c.max(), abs_tol=0.01), _check("Period low", stats["period_low"], c.min(), abs_tol=0.01)]
        vol = float(np.log(c).diff().std(ddof=1) * math.sqrt(252) * 100)
        checks.append(_check("Annualised volatility %", stats["annualised_volatility_pct"], vol, abs_tol=0.02))
        risk = agents.get("risk", {})
        if risk.get("status") == "Completed":
            m = risk.get("metrics", {})
            r = c.pct_change().dropna()
            checks += [_check("Risk: volatility %", m.get("annualised_volatility_pct"), vol, abs_tol=0.02),
                       _check("Risk: max drawdown %", m.get("max_drawdown_pct"), float((c / c.cummax() - 1).min() * 100), abs_tol=0.02),
                       _check("Risk: worst day %", m.get("worst_day_pct"), float(r.min() * 100), abs_tol=0.01),
                       _check("Risk: best day %", m.get("best_day_pct"), float(r.max() * 100), abs_tol=0.01),
                       _check("Risk: down days %", m.get("down_days_pct"), float((r < 0).mean() * 100), abs_tol=0.1)]
            if m.get("var_95_1d_pct") is not None:   # historical VaR: the loss exceeded on ~5% of days (tolerance for percentile conventions)
                checks.append(_check("Risk: 1-day VaR 95% %", m["var_95_1d_pct"], float(-np.quantile(r, 0.05, method="lower") * 100), abs_tol=0.35))
    else:
        skipped.append("price statistics and risk metrics (the stored price history does not cover the whole analysis window)")

    # --- technical indicators from the stored close series
    chart = rep.get("charts", {}).get("price")
    tech = agents.get("technical", {})
    if chart and tech.get("status") == "Completed" and len(chart.get("close", [])) >= 50:
        s = pd.Series(chart["close"], dtype="float64")
        ind = tech.get("indicators", {})
        checks += [_check("Technical: last close", ind.get("last_close"), s.iloc[-1], abs_tol=0.01),
                   _check("Technical: SMA 20", ind.get("sma_20"), s.rolling(20).mean().iloc[-1], abs_tol=0.02),
                   _check("Technical: SMA 50", ind.get("sma_50"), s.rolling(50).mean().iloc[-1], abs_tol=0.02)]
        ema12, ema26 = s.ewm(span=12, adjust=False).mean(), s.ewm(span=26, adjust=False).mean()
        macd = ema12 - ema26
        d = s.diff()
        rsi = 100 - 100 / (1 + d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean() / (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean())
        # EMA/RSI/MACD depend on the whole history; the stored tail is long enough for them to converge, so allow a small tolerance
        checks += [_check("Technical: EMA 12", ind.get("ema_12"), ema12.iloc[-1], rel_tol=0.005),
                   _check("Technical: EMA 26", ind.get("ema_26"), ema26.iloc[-1], rel_tol=0.005),
                   _check("Technical: RSI 14", ind.get("rsi_14"), rsi.iloc[-1], abs_tol=1.0),
                   _check("Technical: MACD", ind.get("macd"), macd.iloc[-1], abs_tol=max(0.05, 0.005 * abs(s.iloc[-1])))]
    else:
        skipped.append("technical indicators (no stored chart series)")

    # --- financial ratios from their own recorded inputs
    fund = agents.get("fundamental", {})
    if fund.get("status") == "Completed":
        for r in fund.get("ratios", []):
            ref = _ratio_reference(r["key"], r.get("inputs") or {})
            if ref is not None and r.get("value") is not None and r.get("kind") == "calculated":
                checks.append(_check(f"Ratio: {r['name']}", r["value"], ref, abs_tol=1e-6, rel_tol=1e-6))
    ok = sum(c["ok"] for c in checks)
    return {"checks": checks, "passed": ok, "total": len(checks), "score": round(ok / len(checks), 4) if checks else None, "skipped": skipped}


def _ratio_reference(key: str, i: dict):
    def div(a, b):
        return a / b if a is not None and b not in (None, 0) else None
    if key == "revenue_growth_yoy":
        return div(None if i.get("revenue") is None or i.get("previous_revenue") is None else i["revenue"] - i["previous_revenue"], abs(i["previous_revenue"] or 0))
    if key == "net_income_growth_yoy":
        return div(None if i.get("net_income") is None or i.get("previous_net_income") is None else i["net_income"] - i["previous_net_income"], abs(i["previous_net_income"] or 0))
    if key == "revenue_cagr":
        f, l, y = i.get("first_revenue"), i.get("latest_revenue"), i.get("years")
        return (l / f) ** (1 / y) - 1 if f and l and f > 0 and l > 0 and y and y > 0 else None
    pairs = {"gross_margin": ("gross_profit", "revenue"), "operating_margin": ("operating_income", "revenue"), "net_margin": ("net_income", "revenue"),
             "roa": ("net_income", "total_assets"), "free_cash_flow_margin": ("free_cash_flow", "revenue"), "debt_to_equity": ("total_debt", "equity")}
    if key in pairs:
        a, b = pairs[key]
        return div(i.get(a), i.get(b)) if key != "debt_to_equity" or (i.get(b) or 0) > 0 else None
    if key == "roe":
        return div(i.get("net_income"), i.get("average_equity")) if (i.get("average_equity") or 0) > 0 else None
    if key == "cash_conversion":
        return div(i.get("operating_cash_flow"), i.get("net_income")) if (i.get("net_income") or 0) > 0 else None
    if key == "pe":
        return div(i.get("price"), i.get("eps")) if (i.get("eps") or 0) > 0 else None
    return None


# --------------------------------------------------------------------------------------- citations
def _aware(d):
    if isinstance(d, str):
        d = datetime.fromisoformat(d.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def citations(content: dict, docs: list[SourceDocument], task: ResearchTask) -> dict:
    rep = content.get("report", {})
    sources = rep.get("sources", [])
    used = {u for s in sources for u in s.get("used_by", [])}
    # ---- coverage: every factual / calculated statement and every news item must point to a recorded source
    statements = []
    for f in rep.get("overview", {}).get("facts", []):
        if f[2] in ("fact", "calculated"):
            statements.append(("overview", f[0], "price data" in used or "company overview" in used))
    for key, sec in rep.get("sections", {}).items():
        if sec["status"] != "Completed":
            continue
        for f in sec["findings"]:
            if f["kind"] in ("fact", "calculated"):
                statements.append((key, f["text"][:80], key in used))
    news = content.get("agents", {}).get("news", {})
    for kind in ("articles", "announcements"):
        for a in news.get(kind, []) or []:
            statements.append((f"news {kind[:-1]}", a["title"][:80], bool(a.get("url")) or bool(a.get("synthetic"))))
    covered = sum(1 for _, _, ok in statements if ok)

    # ---- correctness: the link, time, flags and headlines of every source really match what was retrieved
    checks: list[dict] = []

    def chk(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
    created = _aware(task.created_at)
    now = datetime.now(timezone.utc)
    by_name = {}
    for d in docs:
        by_name.setdefault(d.source_name, []).append(d)
    for s in sources:
        nm = s["name"]
        if s.get("url"):
            u = urlparse(s["url"])
            chk(f"{nm}: link is a valid web address", u.scheme in ("http", "https") and bool(u.netloc), s["url"])
        if s.get("retrieved_at"):
            t = _aware(s["retrieved_at"])
            chk(f"{nm}: retrieval time is during this task", created.timestamp() - 5 <= t.timestamp() <= now.timestamp() + 5, s["retrieved_at"])
        rows = by_name.get(nm)
        if rows is not None:
            chk(f"{nm}: synthetic flag matches the stored record", all(bool(r.is_synthetic) == bool(s.get("synthetic")) for r in rows))
        elif not s.get("synthetic") and "Kaggle" not in nm and "dataset" not in nm.lower():
            chk(f"{nm}: a matching record exists in source_documents", False, "no stored row with this source name")
    stored_titles = {(d.title or "").strip(): d for d in docs if d.doc_type == "news"}
    for kind in ("articles", "announcements"):
        for a in news.get(kind, []) or []:
            row = stored_titles.get(a["title"].strip())
            chk(f"{kind[:-1]} '{a['title'][:50]}': stored in source_documents", row is not None)
            if row is not None and a.get("url"):
                chk(f"{kind[:-1]} '{a['title'][:50]}': link matches the stored record", (row.source_url or "") == a["url"])
            if row is not None:
                chk(f"{kind[:-1]} '{a['title'][:50]}': has a content hash", bool(row.content_hash) and len(row.content_hash) == 64)
    es = rep.get("executive_summary", {}).get("text", "")
    chk("Executive summary contains no investment advice wording", not _ADVICE.search(es))
    good = sum(c["ok"] for c in checks)
    return {"coverage": {"covered": covered, "total": len(statements), "score": round(covered / len(statements), 4) if statements else None,
                         "uncited": [f"{a}: {b}" for a, b, ok in statements if not ok][:10]},
            "correctness": {"passed": good, "total": len(checks), "score": round(good / len(checks), 4) if checks else None,
                            "failed": [c for c in checks if not c["ok"]][:10]}}


# ------------------------------------------------------------------------------------ live link check
def _is_public_url(url: str) -> bool:
    """Only open http(s) links that point at public hosts (never localhost / private networks)."""
    import ipaddress
    import socket
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return False
    try:
        infos = socket.getaddrinfo(u.hostname, None)
    except OSError:
        return True            # cannot resolve here -> let the real request report it as unreachable
    return all(ipaddress.ip_address(i[4][0]).is_global for i in infos)


def verify_links(content: dict, fetch=None, limit: int = 15, timeout: float = 6.0) -> dict:
    """Actually OPEN the source and article links of a report (HEAD, then GET if HEAD is refused) and report which work.
    Network-dependent by nature, so it is on demand only (never part of the automatic score). 2xx/3xx = reachable;
    401/403/429 = the site answered but blocks bots (counted as 'blocked', not as broken)."""
    import httpx
    fetch = fetch or httpx.request
    rep = content.get("report", {})
    urls: dict[str, str] = {}
    for s in rep.get("sources", []):
        if s.get("url") and not s.get("synthetic"):
            urls.setdefault(s["url"], s["name"])
    news = content.get("agents", {}).get("news", {})
    for kind in ("articles", "announcements"):
        for a in news.get(kind, []) or []:
            if a.get("url") and not a.get("synthetic"):
                urls.setdefault(a["url"], a["title"][:60])
    items = list(urls.items())
    rows = []
    for url, label in items[:limit]:
        row = {"label": label, "url": url, "status": None, "result": "unreachable", "detail": ""}
        if not _is_public_url(url):
            row.update(result="skipped", detail="not a public http(s) address")
            rows.append(row)
            continue
        try:
            r = fetch("HEAD", url, timeout=timeout, follow_redirects=True, headers={"User-Agent": "StockResearchLinkCheck/1.0"})
            if r.status_code in (403, 405, 501):
                r = fetch("GET", url, timeout=timeout, follow_redirects=True, headers={"User-Agent": "StockResearchLinkCheck/1.0"})
            row["status"] = r.status_code
            row["result"] = "ok" if r.status_code < 400 else "blocked" if r.status_code in (401, 403, 429) else "broken"
        except Exception as e:  # noqa: BLE001 - any network failure is a result, not a crash
            row["detail"] = type(e).__name__
        rows.append(row)
    checked = [r for r in rows if r["result"] != "skipped"]
    ok = sum(1 for r in checked if r["result"] in ("ok", "blocked"))
    return {"checked": len(checked), "ok": sum(r["result"] == "ok" for r in checked), "blocked": sum(r["result"] == "blocked" for r in checked),
            "broken": sum(r["result"] in ("broken", "unreachable") for r in checked), "not_checked_limit": max(0, len(items) - limit),
            "score": round(ok / len(checked), 4) if checked else None, "links": rows}


# --------------------------------------------------------------------------------------- completeness
def completeness(content: dict) -> dict:
    rep = content.get("report", {})
    secs = rep.get("sections", {})
    parts = {"executive summary": bool(rep.get("executive_summary", {}).get("text")),
             "company overview": bool(rep.get("overview", {}).get("facts")),
             "source list": bool(rep.get("sources")), "limitations": bool(rep.get("limitations")),
             "disclaimer": bool(rep.get("disclaimer")), "conflicts section": "conflicts" in rep,
             "price chart": bool(rep.get("charts", {}).get("price")), "fundamental chart": bool(rep.get("charts", {}).get("fundamental"))}
    for a in AGENTS:
        parts[f"{a} section completed"] = secs.get(a, {}).get("status") == "Completed"
    have = [k for k, v in parts.items() if v]
    return {"present": len(have), "total": len(parts), "score": round(len(have) / len(parts), 4), "missing": [k for k, v in parts.items() if not v]}


# --------------------------------------------------------------------------------------- one task / many tasks
def timing(task: ResearchTask, content: dict) -> dict:
    m = content.get("metrics") or {}
    total = None
    if task.started_at and task.completed_at:
        total = round((_aware(task.completed_at) - _aware(task.started_at)).total_seconds(), 3)
    return {"task_seconds": total, "analysis_seconds": m.get("analysis_seconds"), "agent_seconds": m.get("agent_seconds", {}),
            "attempts": m.get("attempts", {}), "retries": m.get("retries"), "llm": m.get("llm", {}), "estimated_cost_usd": m.get("estimated_cost_usd")}


def evaluate_task(db: Session, task: ResearchTask) -> dict:
    report: ResearchReport | None = task.report
    if report is None:
        return {"task_id": task.task_id, "status": task.status, "available": False,
                "reason": "No report was written for this task, so there is nothing to evaluate."}
    content = report.content or {}
    docs = list(db.scalars(select(SourceDocument).where(SourceDocument.task_id == task.task_id)))
    return {"task_id": task.task_id, "ticker": task.ticker, "market": task.market, "status": task.status, "available": True,
            "calculation_accuracy": calculation_accuracy(content), "citations": citations(content, docs, task),
            "completeness": completeness(content), "performance": timing(task, content)}


def _pctile(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(math.ceil(q * len(xs))) - 1)] if xs else None


def summarize(db: Session, user_id: int | None = None, limit: int = 100) -> dict:
    """Aggregate over the most recent finished tasks (one user, or every user when user_id is None)."""
    q = select(ResearchTask).where(ResearchTask.status.in_(("Completed", "Failed")))
    if user_id is not None:
        q = q.where(ResearchTask.user_id == user_id)
    tasks = list(db.scalars(q.order_by(ResearchTask.task_id.desc()).limit(limit)))
    ids = [t.task_id for t in tasks]
    rows = list(db.scalars(select(AgentResult).where(AgentResult.task_id.in_(ids), AgentResult.agent_name != "supervisor"))) if ids else []
    done = [r for r in rows if r.status == "Completed"]
    retried = [r for r in rows if (r.output or {}).get("attempts", 1) > 1]
    recovered = [r for r in retried if r.status == "Completed"]
    per = [e for e in (evaluate_task(db, t) for t in tasks if t.status == "Completed") if e.get("available")]

    def avg(vals):
        vals = [v for v in vals if v is not None]
        return round(sum(vals) / len(vals), 4) if vals else None
    secs = [e["performance"]["task_seconds"] for e in per if e["performance"]["task_seconds"] is not None]
    costs = [e["performance"]["estimated_cost_usd"] for e in per if e["performance"]["estimated_cost_usd"] is not None]
    return {
        "tasks_evaluated": len(tasks), "reports_evaluated": len(per),
        "task_completion_rate": round(sum(t.status == "Completed" for t in tasks) / len(tasks), 4) if tasks else None,
        "agent_completion_rate": round(len(done) / len(rows), 4) if rows else None, "agent_runs": len(rows),
        "agent_completion_by_agent": {a: _rate([r for r in rows if r.agent_name == a]) for a in AGENTS},
        "error_recovery": {"agents_that_needed_retries": len(retried), "recovered": len(recovered),
                           "rate": round(len(recovered) / len(retried), 4) if retried else None},
        "calculation_accuracy": avg([e["calculation_accuracy"]["score"] for e in per]),
        "citation_coverage": avg([e["citations"]["coverage"]["score"] for e in per]),
        "citation_correctness": avg([e["citations"]["correctness"]["score"] for e in per]),
        "report_completeness": avg([e["completeness"]["score"] for e in per]),
        "response_time_seconds": {"mean": avg(secs), "median": round(statistics.median(secs), 3) if secs else None, "p95": _pctile(secs, 0.95), "max": max(secs) if secs else None},
        "cost_per_task_usd": avg(costs),
    }


def _rate(rows):
    return round(sum(r.status == "Completed" for r in rows) / len(rows), 4) if rows else None
