"""Module 10: Testing and Evaluation. Pure Python (no database, no network), so every rule is unit-tested.

The project manual asks for these metrics; this module measures each one from what the platform really stored:
  * calculation accuracy  : the agents' reported figures against reference values recomputed independently
  * citation coverage     : share of factual or calculated claims in the report that cite a source
  * citation correctness  : whether each cited source is of the right kind and matches the claim (a structural check)
  * agent completion rate, error recovery, response time, operational cost, report completeness

Honest limits (also printed with the results):
  * The reference calculations re-implement the documented formulas with plain loops, separately from the code under test. They
    catch coding slips and wrong data handling. They cannot catch a formula that is simply the wrong choice.
  * Citation correctness checks the structure (right kind of source, same headline, link and hash present). Whether a web page's
    text really supports a statement cannot be verified automatically; sample some claims by hand.
"""
import math
from . import llm
import statistics
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

TRADING_DAYS = 252
PERIOD_DAYS = {"1mo": 31, "3mo": 92, "6mo": 183, "1y": 366, "5y": 1830}
ANALYSES = ("fundamental", "technical", "news", "risk")


# ------------------------------------------------------------------ comparison helpers
def _num(x: Any) -> Optional[float]:
    try:
        if x is None or isinstance(x, bool):
            return None
        f = float(x)
        return None if math.isnan(f) or math.isinf(f) else f
    except (TypeError, ValueError):
        return None


def _check(group: str, name: str, reported: Any, reference: Any, note: str = "", tol: Optional[float] = None) -> Dict[str, Any]:
    """Pass when both are unavailable, or both exist and agree within 0.01% (plus 0.0001). `tol` sets an absolute tolerance instead, for
    figures the agent stores rounded (the Risk agent keeps two decimals)."""
    a, b = _num(reported), _num(reference)
    if a is None and b is None:
        ok, diff = True, None
    elif a is None or b is None:
        ok, diff = False, None
    else:
        diff = a - b
        ok = abs(diff) <= (tol if tol is not None else 1e-4 + 1e-4 * abs(b))
    return {"group": group, "name": name, "reported": a, "reference": b, "difference": diff, "passed": ok, "note": note}


def _summ(checks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Only figures that exist on at least one side are scored. A figure both the agent and the reference leave unavailable (for example,
    a ratio whose inputs were missing) agrees, but it proves nothing about accuracy, so it is listed and not counted."""
    for c in checks:
        c["scored"] = c["reported"] is not None or c["reference"] is not None
    scored = [c for c in checks if c["scored"]]
    n, p = len(scored), sum(1 for c in scored if c["passed"])
    return {"checks": checks, "total": n, "passed": p, "rate": round(100 * p / n, 1) if n else None, "not_scored": len(checks) - n}


# ------------------------------------------------------------------ 1a. Fundamental ratios recomputed from the raw statement lines
def _ratio(a, b):
    a, b = _num(a), _num(b)
    return None if a is None or b is None or b == 0 else a / b


def _days(d1: str, d2: str) -> int:
    return (datetime.fromisoformat(d1[:10]) - datetime.fromisoformat(d2[:10])).days


def reference_period(p: Dict[str, Any]) -> Dict[str, Optional[float]]:
    eq = _num(p.get("total_equity"))
    pos_eq = eq if eq is not None and eq > 0 else None
    pct = lambda a, b: (None if _ratio(a, b) is None else _ratio(a, b) * 100)
    ie = _num(p.get("interest_expense"))
    debt, cash, ebitda = _num(p.get("total_debt")), _num(p.get("cash")), _num(p.get("ebitda"))
    net_debt = debt - cash if debt is not None and cash is not None else None
    return {"gross_margin": pct(p.get("gross_profit"), p.get("revenue")), "operating_margin": pct(p.get("operating_income"), p.get("revenue")),
            "net_margin": pct(p.get("net_income"), p.get("revenue")), "roe": pct(p.get("net_income"), pos_eq), "roa": pct(p.get("net_income"), p.get("total_assets")),
            "debt_to_equity": _ratio(p.get("total_debt"), pos_eq), "debt_to_assets": _ratio(p.get("total_debt"), p.get("total_assets")),
            "current_ratio": _ratio(p.get("current_assets"), p.get("current_liabilities")),
            "interest_coverage": _ratio(p.get("operating_income"), abs(ie)) if ie not in (None, 0) else None,
            "net_debt": net_debt, "net_debt_to_ebitda": _ratio(net_debt, ebitda) if (ebitda or 0) > 0 else None}


def _growth(cur, prev):
    cur, prev = _num(cur), _num(prev)
    return None if cur is None or prev is None or prev <= 0 else (cur - prev) / prev * 100


def check_fundamental(out: Optional[Dict[str, Any]], latest_n: int = 2) -> Dict[str, Any]:
    if not out or not (out.get("annual") or out.get("quarterly")):
        return {"available": False, "reason": "No financial statement periods were stored for this task.", **_summ([])}
    freq = "annual" if out.get("annual") else "quarterly"
    rows = out[freq]
    tol_days = 45 if freq == "annual" else 20
    checks: List[Dict[str, Any]] = []
    for idx in range(max(0, len(rows) - latest_n), len(rows)):
        p, label = rows[idx], f"{freq} period ending {rows[idx]['period_end']}"
        for k, ref in reference_period(p).items():
            checks.append(_check("Fundamental", f"{k} ({label})", p.get(k), ref, "Recomputed from the statement lines in the same period."))
        earlier = [q for q in rows[:idx] if abs(_days(p["period_end"], q["period_end"]) - 365) <= tol_days]
        prior = min(earlier, key=lambda q: abs(_days(p["period_end"], q["period_end"]) - 365)) if earlier else None
        for k, src in (("revenue_growth", "revenue"), ("net_income_growth", "net_income")):
            checks.append(_check("Fundamental", f"{k} ({label})", p.get(k), _growth(p.get(src), prior.get(src)) if prior else None,
                                 "Year-on-year change against the period about 365 days earlier; unavailable when the base is zero or negative."))
    return {"available": True, "reason": None, **_summ(checks)}


# ------------------------------------------------------------------ 1b. Technical indicators recomputed from the raw closes
def _closes(prices) -> tuple:
    rows = sorted(((str(r["date"])[:10], float(r["close"])) for r in prices.to_dict("records") if _num(r.get("close")) is not None), key=lambda x: x[0])
    return [d for d, _ in rows], [c for _, c in rows]


def _ema(c: List[float], n: int) -> List[float]:
    a, out = 2 / (n + 1), [c[0]]
    for x in c[1:]:
        out.append(a * x + (1 - a) * out[-1])
    return out


def _rsi(c: List[float], n: int = 14) -> Optional[float]:
    if len(c) < n + 1:
        return None
    a, ag, al = 1 / n, None, None
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        g, l = max(d, 0.0), max(-d, 0.0)
        ag, al = (g, l) if ag is None else (a * g + (1 - a) * ag, a * l + (1 - a) * al)
    if al == 0:
        return 100.0 if ag > 0 else 50.0
    return 100 - 100 / (1 + ag / al)


def _std(xs: List[float]) -> float:
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def _logret(c: List[float]) -> List[float]:
    return [math.log(c[i] / c[i - 1]) for i in range(1, len(c))]


def reference_technical(prices, period: str = "1y") -> Dict[str, Optional[float]]:
    dates, c = _closes(prices)
    n, last = len(c), c[-1]
    sma = lambda k: sum(c[-k:]) / k if n >= k else None
    ref: Dict[str, Optional[float]] = {"latest_close": last}
    s50, s200 = sma(50), sma(200)
    ref["price_vs_sma50"] = (last - s50) / s50 * 100 if s50 else None
    ref["price_vs_sma200"] = (last - s200) / s200 * 100 if s200 else None
    ref["sma_cross"] = (s50 - s200) / s200 * 100 if s50 and s200 else None
    e12, e26 = _ema(c, 12), _ema(c, 26)
    ref["ema_cross"] = (e12[-1] - e26[-1]) / e26[-1] * 100 if n >= 26 else None
    line = [a - b for a, b in zip(e12, e26)]
    ref["macd_zero"] = line[-1] if n >= 26 else None
    ref["macd_signal"] = None
    if n >= 34:
        sig = line[25]
        for x in line[26:]:
            sig = 0.2 * x + 0.8 * sig
        ref["macd_signal"] = line[-1] - sig
    ref["rsi_zone"] = _rsi(c, 14)
    ref["volatility"] = _std(_logret(c)[-20:]) * math.sqrt(TRADING_DAYS) * 100 if n >= 50 else None      # the agent shows this condition from 50 sessions
    win252 = c[-252:]
    ref["range_52w"] = (last - max(win252)) / max(win252) * 100 if len(win252) >= 60 else None
    # trend statistics over the selected period
    cutoff = datetime.fromisoformat(dates[-1]) - timedelta(days=PERIOD_DAYS.get(period, 366))
    w = [x for d, x in zip(dates, c) if datetime.fromisoformat(d) >= cutoff]
    if len(w) >= 5:
        peak, mdd = w[0], 0.0
        for x in w:
            peak = max(peak, x)
            mdd = min(mdd, (x - peak) / peak * 100)
        ref.update(period_return_pct=(w[-1] / w[0] - 1) * 100, max_drawdown_pct=mdd, volatility_pct=_std(_logret(w)) * math.sqrt(TRADING_DAYS) * 100, high=max(w), low=min(w))
    return ref


def check_technical(out: Optional[Dict[str, Any]], prices, period: str = "1y") -> Dict[str, Any]:
    if not out:
        return {"available": False, "reason": "The technical analysis was unavailable for this task.", **_summ([])}
    if prices is None or len(prices) == 0:
        return {"available": False, "reason": "Price history could not be loaded to recompute the indicators.", **_summ([])}
    prices = prices[prices["date"].astype(str).str[:10] <= str(out.get("as_of"))[:10]]       # the same sessions the agent saw
    if len(prices) < 2:
        return {"available": False, "reason": "No stored prices up to the analysis date.", **_summ([])}
    ref = reference_technical(prices, period)
    checks = [_check("Technical", "Latest close", out.get("latest_close"), ref["latest_close"], "Last stored closing price.")]
    labels = {"price_vs_sma50": "Close vs 50-day SMA (%)", "price_vs_sma200": "Close vs 200-day SMA (%)", "sma_cross": "SMA 50 vs SMA 200 (%)", "ema_cross": "EMA 12 vs EMA 26 (%)",
              "macd_zero": "MACD line", "macd_signal": "MACD histogram", "rsi_zone": "RSI (14)", "volatility": "20-day volatility (%)", "range_52w": "Distance from 52-week high (%)"}
    by_id = {c["id"]: c for c in out.get("conditions", [])}
    for cid, lab in labels.items():
        if cid in by_id:
            checks.append(_check("Technical", lab, by_id[cid].get("value"), ref.get(cid), "Indicator recomputed with plain loops from the stored closes."))
    tr = out.get("trend") or {}
    if tr.get("available"):
        for k, lab in (("period_return_pct", "Period return (%)"), ("max_drawdown_pct", "Maximum drawdown (%)"), ("volatility_pct", "Annualised volatility (%)"), ("high", "Period high"), ("low", "Period low")):
            checks.append(_check("Technical", lab, tr.get(k), ref.get(k), f"Over the {period} window."))
    return {"available": True, "reason": None, **_summ(checks)}


# ------------------------------------------------------------------ 1c. Risk agent's price measures recomputed
def check_risk_price(risk: Optional[Dict[str, Any]], prices) -> Dict[str, Any]:
    p = (risk or {}).get("price_risk") or {}
    if not p.get("available"):
        return {"available": False, "reason": (p.get("reason") if p else "The risk analysis was unavailable for this task."), **_summ([])}
    if prices is None or len(prices) == 0:
        return {"available": False, "reason": "Price history could not be loaded to recompute the risk measures.", **_summ([])}
    dates, c = _closes(prices)
    keep = [(d, x) for d, x in zip(dates, c) if d <= p["end_date"] and x > 0]
    seen, uniq = set(), []
    for d, x in keep:
        if d not in seen:
            seen.add(d)
            uniq.append((d, x))
    c = [x for _, x in uniq]
    lr = _logret(c)
    sr = sorted(c[i] / c[i - 1] - 1 for i in range(1, len(c)))
    pos = 0.05 * (len(sr) - 1)
    lo = int(math.floor(pos))
    var95 = sr[lo] + (sr[min(lo + 1, len(sr) - 1)] - sr[lo]) * (pos - lo)           # linear-interpolated 5th percentile
    peak, mdd = c[0], 0.0
    for x in c:
        peak = max(peak, x)
        mdd = min(mdd, (x / peak - 1) * 100)
    vol = p["volatility"]
    base = _std(lr[-252:]) * math.sqrt(TRADING_DAYS) * 100 if len(lr) >= 252 else None
    full = _std(lr) * math.sqrt(TRADING_DAYS) * 100
    R = 0.006                                                                         # the Risk agent stores two decimals
    checks = [_check("Risk", "Maximum drawdown (%)", p["drawdown"]["max_pct"], mdd, tol=R), _check("Risk", "Annualised volatility, full history (%)", vol.get("full_pct"), full, tol=R),
              _check("Risk", "1-day value at risk, 95% (%)", p["var"]["var95_1d_pct"], var95 * 100, tol=R), _check("Risk", "Worst single day (%)", p["extremes"]["worst_day_pct"], sr[0] * 100, tol=R),
              _check("Risk", "Latest close", p.get("latest_close"), c[-1], tol=0.0001)]
    if base is not None:
        checks.append(_check("Risk", "Annualised volatility, 1 year (%)", vol.get("y1_pct"), base, tol=R))
    return {"available": True, "reason": None, **_summ(checks)}


# ------------------------------------------------------------------ 2. Report: citations and completeness
FACT_KINDS = ("fact", "calc")
NO_SOURCE_NEEDED = {"Ticker", "Market", "Price history window requested", "News window", "Sources reached", "Sources that failed", "Sources not applicable to this market"}
EXPECTED_SOURCE = {"overview": {"financial_statements", "market_data"}, "fundamental": {"financial_statements"}, "technical": {"market_data"},
                   "risk": {"market_data", "financial_statements"}, "news": {"news", "official_filing"}}
REQUIRED_SECTIONS = ("overview", "fundamental", "technical", "news", "risk", "conflicts", "gaps")


def _claims(rep: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Every factual or calculated statement in the report, with the section it sits in and the sources it cites."""
    out: List[Dict[str, Any]] = []
    for s in rep.get("executive_summary", []):
        if s["kind"] in FACT_KINDS:
            out.append({"section": "summary", "text": s["text"], "refs": s.get("refs", [])})
    for sec in rep.get("sections", []):
        if not sec.get("available", True):
            continue
        for b in sec["blocks"]:
            if b["type"] == "facts":
                out += [{"section": sec["id"], "text": f"{r['label']}: {r['value']}", "refs": r.get("refs", []), "label": r["label"]} for r in b["rows"] if r["kind"] in FACT_KINDS]
            elif b["type"] in ("text", "table") and b.get("kind") in FACT_KINDS:
                out.append({"section": sec["id"], "text": b.get("text") or f"Table: {', '.join(map(str, b.get('headers', [])))}", "refs": b.get("refs", [])})
            elif b["type"] == "bullets":
                out += [{"section": sec["id"], "text": i["text"], "refs": i.get("refs", [])} for i in b["items"] if i["kind"] in FACT_KINDS]
    return [c for c in out if c.get("label") not in NO_SOURCE_NEEDED]


def citation_metrics(rep: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not rep:
        return {"available": False, "reason": "No report exists for this task."}
    docs = {s["n"]: s for s in rep.get("sources", [])}
    claims = _claims(rep)
    cited = [c for c in claims if c["refs"]]
    uncited = [c for c in claims if not c["refs"]]
    checks: List[Dict[str, Any]] = []
    for c in cited:
        for n in c["refs"]:
            d = docs.get(n)
            if d is None:
                checks.append({"claim": c["text"], "ref": n, "passed": False, "problem": "The cited source number does not exist in the source list."})
                continue
            problems = []
            exp = EXPECTED_SOURCE.get(c["section"])
            if exp and d["type"] not in exp:
                problems.append(f"a '{d['type']}' source cannot support a {c['section']} statement")
            if not d.get("url"):
                problems.append("the source has no link")
            if not d.get("content_hash"):
                problems.append("the source has no content hash")
            if not d.get("retrieved_at"):
                problems.append("the source has no retrieval date")
            if c["section"] == "news" and d["type"] in ("news", "official_filing") and not c["text"].startswith(d["title"]):
                problems.append("the cited headline does not match the claim")
            checks.append({"claim": c["text"], "ref": n, "passed": not problems, "problem": "; ".join(problems) or None})
    ok = sum(1 for x in checks if x["passed"])
    return {"available": True, "reason": None, "claims": len(claims), "cited": len(cited), "uncited": len(uncited),
            "coverage_pct": round(100 * len(cited) / len(claims), 1) if claims else None,
            "uncited_claims": [{"section": c["section"], "text": c["text"][:200]} for c in uncited[:25]],
            "citation_checks": len(checks), "citation_passed": ok, "correctness_pct": round(100 * ok / len(checks), 1) if checks else None,
            "failed_checks": [{"claim": x["claim"][:160], "ref": x["ref"], "problem": x["problem"]} for x in checks if not x["passed"]][:25],
            "note": "Coverage counts factual and calculated statements that cite at least one numbered source (request settings such as the ticker are excluded). "
                    "Correctness checks that each cited source is of a suitable kind and, for news, has the same headline. It does not read the web page, so a manual sample is still advisable."}


def report_completeness(rep: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not rep:
        return {"available": False, "reason": "No report exists for this task."}
    have = {s["id"] for s in rep.get("sections", []) if s.get("blocks")}
    parts = [("Executive summary", bool(rep.get("executive_summary"))), ("Limitations and uncertainty", bool(rep.get("limitations"))), ("Source list", "sources" in rep),
             ("Disclaimer", bool(rep.get("disclaimer"))), ("Label legend", bool(rep.get("legend")))] + [(f"Section: {s}", s in have) for s in REQUIRED_SECTIONS]
    present = sum(1 for _, ok in parts if ok)
    comp = rep.get("completeness") or {}
    return {"available": True, "reason": None, "required": len(parts), "present": present, "structure_pct": round(100 * present / len(parts), 1),
            "missing_parts": [n for n, ok in parts if not ok], "analyses_available_pct": comp.get("pct"), "analyses_missing": comp.get("missing", []),
            "note": "Structure counts required report parts that exist (an analysis marked unavailable still has its section). Analyses available shows how many of the four analyses had data."}


# ------------------------------------------------------------------ 3. Operational metrics across tasks
def _pctl(xs: List[float], p: float) -> float:
    s = sorted(xs)
    pos = p * (len(s) - 1)
    lo = int(math.floor(pos))
    return s[lo] + (s[min(lo + 1, len(s) - 1)] - s[lo]) * (pos - lo)


def _secs(a, b) -> Optional[float]:
    return None if a is None or b is None else (b - a).total_seconds()


def _cost(done: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Language model cost, from the token counts the model API reported for each task (planning plus report wording). Hosting cost is not measured."""
    u = llm.add_usage(*[t.get("ai_usage") for t in done])
    with_ai = [t for t in done if (t.get("ai_usage") or {}).get("calls")]
    note = ("Prices, filings and news come from free public sources. " + (
        f"Cost is the model's reported token use at the configured prices ({len(with_ai)} of {len(done)} tasks used the model). " if with_ai else
        "No task in this set used the language model, so the model cost is zero. ") + "Server hosting cost is not measured here.")
    return {"model_cost_usd": u["cost_usd"], "cost_per_task_usd": round(u["cost_usd"] / len(done), 6) if done else None, "tasks_with_ai": len(with_ai), "llm_calls": u["calls"],
            "tokens": u["prompt_tokens"] + u["output_tokens"], "paid_api_calls": u["calls"], "note": note}


def ai_text_check(report: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Re-runs the numbers-and-citations check on every AI sentence in a stored report, against the report's own non-AI content."""
    if not report:
        return {"available": False, "reason": "There is no report."}
    if not (report.get("ai") or {}).get("used"):
        return {"available": False, "reason": (report.get("ai") or {}).get("reason") or "This report has no AI-written wording."}
    plain: List[Any] = []
    ai_items: List[Dict[str, Any]] = []
    for s in report.get("executive_summary", []):
        (ai_items if s.get("kind") == "ai" else plain).append(s)
    for sec in report.get("sections", []):
        for b in sec.get("blocks", []):
            (ai_items if b.get("kind") == "ai" and b["type"] == "text" else plain).append(b)
    allowed = llm.allowed_numbers(plain, report.get("sources"), report.get("completeness"), report.get("period"), report.get("news_days"))
    valid = [s["n"] for s in report.get("sources", [])]
    bad = []
    for it in ai_items:
        p = llm.check_text(it.get("text"), allowed, valid, 800)
        if p:
            bad.append({"text": (it.get("text") or "")[:160], "problems": p})
    n = len(ai_items)
    return {"available": True, "statements": n, "passed": n - len(bad), "rate": round(100 * (n - len(bad)) / n, 1) if n else None, "failed": bad,
            "model": report["ai"].get("model"), "note": "Every AI sentence is re-checked: its numbers must appear in the report's factual and calculated content and its citations must exist. "
                                                         "This cannot prove that the reasoning in a sentence is right."}


def operational(tasks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """tasks: [{task_id, status, created_at, completed_at (datetimes), agents: {name: {status, attempts, duration_s}}, report: bool, report_pct}]"""
    done = [t for t in tasks if t["status"] in ("completed", "failed")]
    if not done:
        return {"available": False, "reason": "No finished Multi-Agent Research tasks yet. Run some tasks first.", "tasks": len(tasks)}
    completed = [t for t in done if t["status"] == "completed"]
    full = [t for t in done if all((t["agents"].get(a) or {}).get("status") == "completed" for a in ANALYSES) and t.get("report")]
    per_agent = {}
    for a in ANALYSES:
        runs = [t["agents"][a] for t in done if t["agents"].get(a) and t["agents"][a].get("status") in ("completed", "unavailable")]
        ok = [r for r in runs if r["status"] == "completed"]
        durs = [r["duration_s"] for r in runs if r.get("duration_s") is not None]
        per_agent[a] = {"runs": len(runs), "completed": len(ok), "unavailable": len(runs) - len(ok), "completion_rate": round(100 * len(ok) / len(runs), 1) if runs else None,
                        "mean_duration_s": round(statistics.mean(durs), 2) if durs else None}
    retried = [r for t in done for a in ANALYSES for r in [t["agents"].get(a)] if r and (r.get("attempts") or 0) > 1]
    recovered = [r for r in retried if r["status"] == "completed"]
    secs = [x for x in (_secs(t["created_at"], t["completed_at"]) for t in done) if x is not None]
    rt = None
    if secs:
        rt = {"n": len(secs), "mean_s": round(statistics.mean(secs), 1), "median_s": round(statistics.median(secs), 1), "p90_s": round(_pctl(secs, 0.9), 1),
              "min_s": round(min(secs), 1), "max_s": round(max(secs), 1)}
    pcts = [t["report_pct"] for t in done if t.get("report_pct") is not None]
    with_report = [t for t in done if t.get("report")]
    return {"available": True, "reason": None, "tasks": len(done),
            "task_completion_rate": round(100 * len(completed) / len(done), 1), "full_completion_rate": round(100 * len(full) / len(done), 1),
            "full_completion_note": "A task counts as fully complete when all four analyses finished and a report was generated.",
            "per_agent": per_agent,
            "error_recovery": {"agent_runs_needing_retry": len(retried), "recovered": len(recovered), "gave_up": len(retried) - len(recovered),
                               "recovery_rate": round(100 * len(recovered) / len(retried), 1) if retried else None,
                               "note": "Only agent runs that needed more than one attempt are counted. With no failures there is nothing to recover from, so the rate is not defined."},
            "response_time": rt,
            "report": {"generated": len(with_report), "generation_rate": round(100 * len(with_report) / len(done), 1), "mean_analyses_available_pct": round(statistics.mean(pcts), 1) if pcts else None},
            "operational_cost": _cost(done)}


# ------------------------------------------------------------------ one task, all checks
def evaluate_task(meta: Dict[str, Any], agents: Dict[str, Dict[str, Any]], risk: Optional[Dict[str, Any]], report: Optional[Dict[str, Any]], prices,
                  prices_error: Optional[str] = None) -> Dict[str, Any]:
    fund = check_fundamental((agents.get("fundamental") or {}).get("output"))
    tech = check_technical((agents.get("technical") or {}).get("output"), prices, meta.get("period") or "1y")
    rk = check_risk_price(risk, prices)
    if prices_error:
        for r in (tech, rk):
            if not r["available"]:
                r["reason"] = f"Price history could not be loaded: {prices_error}"
    allchecks = fund["checks"] + tech["checks"] + rk["checks"]
    s = _summ(allchecks)
    return {"task_id": meta.get("task_id"), "ticker": meta.get("ticker"), "market": meta.get("market"),
            "calculation_accuracy": {"total": s["total"], "passed": s["passed"], "rate": s["rate"], "groups": {"fundamental": fund, "technical": tech, "risk": rk},
                                     "note": "Reported figures against values recomputed with independent plain-Python formulas. Run soon after the task: if the stored prices were revised since (for example a stock split), figures can differ."},
            "citations": citation_metrics(report), "report_completeness": report_completeness(report), "ai_text": ai_text_check(report)}


# ------------------------------------------------------------------ Markdown document of results
def _f(v, suffix="") -> str:
    return "n/a" if v is None else f"{v}{suffix}"


def to_markdown(op: Dict[str, Any], evals: List[Dict[str, Any]], generated_at: Optional[datetime] = None) -> str:
    g = (generated_at or datetime.now(timezone.utc)).strftime("%Y-%m-%d %H:%M UTC")
    L = ["# Testing and evaluation results", "", f"*Generated {g} from this user's stored research tasks.*", "",
         "## How each metric is measured", "",
         "- **Calculation accuracy:** each figure reported by the Fundamental, Technical and Risk agents is recomputed with independent plain-Python formulas from the raw statement lines or stored prices. A figure passes when it agrees within 0.01%.",
         "- **Citation coverage:** share of factual or calculated statements in the report that cite at least one numbered source.",
         "- **Citation correctness:** share of citations whose source is of a suitable kind, has a link, hash and retrieval date and, for news, has the same headline as the claim. It does not read the web page itself.",
         "- **Agent completion rate, error recovery, response time:** from the status, attempts and timing the Supervisor stored for each task.",
         "- **Operational cost:** language model cost per task, from the token use the model API reported (planning plus report wording). Zero when the model is not used.",
         "- **AI text check:** every AI-written sentence is re-checked against the report's factual and calculated content.",
         "- **Report completeness:** required report parts present, and how many of the four analyses had data.", "", "## Operational metrics", ""]
    if not op.get("available"):
        L.append(op.get("reason", "Not available."))
    else:
        rt, er = op["response_time"], op["error_recovery"]
        L += [f"- Tasks evaluated: {op['tasks']}", f"- Task completion rate: {op['task_completion_rate']}%", f"- Full completion rate (all four analyses and a report): {op['full_completion_rate']}%",
              f"- Error recovery: {er['recovered']} of {er['agent_runs_needing_retry']} agent runs that needed a retry recovered ({_f(er['recovery_rate'], '%')})",
              (f"- Response time: median {rt['median_s']} s, mean {rt['mean_s']} s, 90th percentile {rt['p90_s']} s (n={rt['n']})" if rt else "- Response time: n/a"),
              f"- Reports generated: {op['report']['generated']} ({op['report']['generation_rate']}%); mean analyses available per report: {_f(op['report']['mean_analyses_available_pct'], '%')}",
              f"- Model cost: ${op['operational_cost']['model_cost_usd']:.4f} in total, ${(op['operational_cost']['cost_per_task_usd'] or 0):.4f} per task, {op['operational_cost']['llm_calls']} model call(s), {op['operational_cost']['tokens']} tokens ({op['operational_cost']['note']})", "",
              "| Agent | Runs | Completed | Unavailable | Completion rate | Mean duration (s) |", "|---|---|---|---|---|---|"]
        L += [f"| {a.capitalize()} | {v['runs']} | {v['completed']} | {v['unavailable']} | {_f(v['completion_rate'], '%')} | {_f(v['mean_duration_s'])} |" for a, v in op["per_agent"].items()]
    L += ["", "## Per-task evaluation", ""]
    if not evals:
        L.append("No task was evaluated.")
    else:
        L += ["| Task | Calculation accuracy | Citation coverage | Citation correctness | Report structure | Analyses available |", "|---|---|---|---|---|---|"]
        for e in evals:
            ca, ci, rc = e["calculation_accuracy"], e["citations"], e["report_completeness"]
            L.append(f"| {e['ticker']} ({e['market']}) #{e['task_id']} | {ca['passed']}/{ca['total']} ({_f(ca['rate'], '%')}) | {_f(ci.get('coverage_pct'), '%')} | {_f(ci.get('correctness_pct'), '%')} | {_f(rc.get('structure_pct'), '%')} | {_f(rc.get('analyses_available_pct'), '%')} |")
        for e in evals:
            at = e.get("ai_text") or {}
            if at.get("available"):
                L += ["", f"AI text check for {e['ticker']} #{e['task_id']}: {at['passed']}/{at['statements']} AI sentences passed ({at['model']})."]
        for e in evals:
            fails = [c for g in e["calculation_accuracy"]["groups"].values() for c in g["checks"] if not c["passed"]]
            if fails:
                L += ["", f"### Failed calculation checks for {e['ticker']} #{e['task_id']}", ""] + [f"- {c['group']}: {c['name']}: reported {c['reported']}, reference {c['reference']}" for c in fails]
            un = [g for g, v in e["calculation_accuracy"]["groups"].items() if not v["available"]]
            if un:
                L += ["", f"Not checked for {e['ticker']} #{e['task_id']}: " + "; ".join(f"{g} ({e['calculation_accuracy']['groups'][g]['reason']})" for g in un)]
            ci = e["citations"]
            if ci.get("uncited_claims"):
                L += ["", f"### Uncited claims for {e['ticker']} #{e['task_id']} (these cannot be tied to one source)", ""] + [f"- ({c['section']}) {c['text']}" for c in ci["uncited_claims"][:10]]
    L += ["", "## Limitations of this evaluation", "",
          "- The reference calculations are written separately from the code they check, but by the same project. They catch coding errors and data-handling slips; they cannot show that a chosen formula is the right one.",
          "- Citation correctness is a structural check. Whether a source's text supports a statement needs a human reading a sample.",
          "- Accuracy checks use the prices stored at evaluation time. Prices revised after the task (a split, for example) can cause differences that are not calculation errors.",
          "- Response times include Yahoo Finance, SEC and Google News response times and the Colab or server environment, so they vary between runs.",
          "- Results describe this user's tasks only and are not a statistical guarantee."]
    return "\n".join(L) + "\n"
