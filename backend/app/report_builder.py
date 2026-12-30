"""Module 8: Report Generation Agent. Pure Python: builds a structured research report from the agents' stored results and renders it
as Markdown or PDF. No network, no database, no AI model.

Every statement carries a label so the reader can tell the three kinds of content apart (the project manual asks for this):
  fact  = Factual data   : a value exactly as retrieved from a source (a statement line item, a closing price, a headline)
  calc  = Calculated metric : computed by the platform from factual data (ratios, volatility, drawdown, scores)
  rule  = Rule-based interpretation : text produced by fixed rules or templates. It is NOT written by an AI model.
An analysis that is unavailable gets a section that says so and why. Nothing is written for it.
"""
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

KIND_LABEL = {"fact": "Factual data", "calc": "Calculated metric", "rule": "Rule-based interpretation", "ai": "AI-generated interpretation"}
KIND_SHORT = {"fact": "Factual", "calc": "Calculated", "rule": "Rule-based", "ai": "AI-generated"}
ANALYSES = ("fundamental", "technical", "news", "risk")
LABEL = {"fundamental": "Fundamental analysis", "technical": "Technical analysis", "news": "News and sentiment", "risk": "Risk analysis"}
DISCLAIMER = ("This report summarises data and rule-based analysis from public sources. It is not investment advice and does not predict "
              "future prices. Check the cited sources before relying on any item.")
GENERATOR = "Rule-based report builder (no AI language model is used)"
NA = "unavailable"


# ------------------------------------------------------------------ formatting
def num(v: Any, d: int = 2, suffix: str = "") -> str:
    if v is None or isinstance(v, bool):
        return NA
    try:
        return f"{float(v):,.{d}f}{suffix}"
    except (TypeError, ValueError):
        return str(v)


def pct(v: Any, d: int = 1) -> str:
    return NA if v is None else num(v, d, "%")


def money(v: Any, cur: Optional[str] = None) -> str:
    if v is None:
        return NA
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    a = abs(x)
    s = f"{x / 1e12:,.2f} T" if a >= 1e12 else f"{x / 1e9:,.2f} B" if a >= 1e9 else f"{x / 1e6:,.2f} M" if a >= 1e6 else f"{x:,.0f}"
    return f"{s} {cur}".strip() if cur else s


def _st(text: str, kind: str, refs: Optional[List[int]] = None) -> Dict[str, Any]:
    return {"text": text, "kind": kind, "refs": refs or []}


def _facts(rows: List[List[Any]]) -> Dict[str, Any]:
    """rows: [label, value, kind, refs?]"""
    return {"type": "facts", "rows": [{"label": r[0], "value": r[1], "kind": r[2], "refs": r[3] if len(r) > 3 else []} for r in rows]}


def _bullets(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {"type": "bullets", "items": items}


def _table(headers: List[str], rows: List[List[Any]], kind: str, refs: Optional[List[int]] = None) -> Dict[str, Any]:
    return {"type": "table", "headers": headers, "rows": rows, "kind": kind, "refs": refs or []}


def _section(sid: str, title: str, blocks: List[Dict[str, Any]], available: bool = True, reason: Optional[str] = None) -> Dict[str, Any]:
    return {"id": sid, "title": title, "available": available, "reason": reason, "blocks": blocks}


def _unavailable(sid: str, title: str, reason: str) -> Dict[str, Any]:
    return _section(sid, title, [{"type": "text", "text": f"This analysis is {NA}: {reason} No findings are reported for it.", "kind": "rule", "refs": []}],
                    False, reason)


# ------------------------------------------------------------------ source numbering
class Refs:
    """Numbers the saved source documents so statements can cite them as [1], [2]..."""

    def __init__(self, sources: List[Dict[str, Any]]):
        self.docs = [{**s, "n": i + 1} for i, s in enumerate(sources)]
        self.by_type: Dict[str, int] = {}
        self.by_url: Dict[str, int] = {}
        for d in self.docs:
            self.by_type.setdefault(d.get("source_type"), d["n"])
            if d.get("source_url") or d.get("url"):
                self.by_url[d.get("source_url") or d.get("url")] = d["n"]

    def t(self, source_type: str) -> List[int]:
        return [self.by_type[source_type]] if source_type in self.by_type else []

    def u(self, url: Optional[str]) -> List[int]:
        return [self.by_url[url]] if url and url in self.by_url else []


# ------------------------------------------------------------------ sections
def _output(agents, name):
    a = agents.get(name) or {}
    return a.get("output") if a.get("status") == "completed" and a.get("output") else None


def _reason(agents, name):
    a = agents.get(name) or {}
    return a.get("reason") or "the agent did not return a result."


def overview_section(agents, task, refs):
    f, t, n = _output(agents, "fundamental"), _output(agents, "technical"), _output(agents, "news")
    company = (f or {}).get("name") or (n or {}).get("company") or task.get("company_name") or task.get("ticker")
    rows = [["Company", company, "fact", refs.t("financial_statements")], ["Ticker", task.get("ticker"), "fact"], ["Market", task.get("market"), "fact"]]
    if f:
        rows += [["Sector", f.get("sector") or NA, "fact", refs.t("financial_statements")], ["Industry", f.get("industry") or NA, "fact", refs.t("financial_statements")],
                 ["Reporting currency", f.get("financial_currency") or NA, "fact", refs.t("financial_statements")]]
    if t:
        rows.append([f"Latest close ({t.get('as_of')})", num(t.get("latest_close")), "fact", refs.t("market_data")])
    rows.append(["Price history window requested", task.get("period"), "fact"])
    return _section("overview", "Company overview", [_facts(rows)])


def fundamental_section(agents, refs):
    f = _output(agents, "fundamental")
    if not f:
        return _unavailable("fundamental", "Fundamental analysis", _reason(agents, "fundamental"))
    r = refs.t("financial_statements")
    per = f.get("annual") or f.get("quarterly") or []
    freq = "annual" if f.get("annual") else "quarterly"
    cur = f.get("financial_currency")
    blocks: List[Dict[str, Any]] = []
    if per:
        c, p = per[-1], (per[-2] if len(per) > 1 else None)
        spec = [("Revenue", "revenue", lambda v: money(v, cur), "fact"), ("Operating income", "operating_income", lambda v: money(v, cur), "fact"),
                ("Net income", "net_income", lambda v: money(v, cur), "fact"), ("Operating cash flow", "operating_cash_flow", lambda v: money(v, cur), "fact"),
                ("Free cash flow", "free_cash_flow", lambda v: money(v, cur), "fact"), ("Gross margin", "gross_margin", pct, "calc"),
                ("Operating margin", "operating_margin", pct, "calc"), ("Net margin", "net_margin", pct, "calc"), ("Return on equity", "roe", pct, "calc"),
                ("Debt-to-equity", "debt_to_equity", lambda v: num(v, 2, "x"), "calc"), ("Current ratio", "current_ratio", lambda v: num(v, 2, "x"), "calc"),
                ("Interest coverage", "interest_coverage", lambda v: num(v, 1, "x"), "calc"), ("Revenue growth (year on year)", "revenue_growth", pct, "calc"),
                ("Net income growth (year on year)", "net_income_growth", pct, "calc")]
        rows = [[lab, fm(p.get(k)) if p else "n/a", fm(c.get(k)), KIND_SHORT[kind]] for lab, k, fm, kind in spec]
        blocks.append({"type": "text", "text": f"Latest {freq} statements for the period ending {c.get('period_end')}"
                                               + (f", compared with {p.get('period_end')}." if p else ". No earlier period was available for comparison."), "kind": "fact", "refs": r})
        blocks.append(_table(["Metric", p.get("period_end") if p else "Previous", c.get("period_end"), "Type"], rows, "mixed", r))
    val = [v for v in (f.get("valuation") or []) if v.get("available")]
    if val:
        blocks.append(_facts([[v.get("label"), num(v.get("value"), 2, "x" if v.get("unit") == "x" else ""), "calc", r] for v in val]))
    ins = f.get("insights") or []
    if ins:
        blocks.append({"type": "text", "text": "Observations produced by fixed rules from the figures above:", "kind": "rule", "refs": []})
        blocks.append(_bullets([_st(f"{i.get('category')}: {i.get('text')}", "rule", r) for i in ins[:8]]))
    iss = [i for i in (f.get("issues") or []) if i.get("severity") in ("error", "warning")]
    if iss:
        blocks.append({"type": "text", "text": "Data issues reported by the fundamental agent:", "kind": "rule", "refs": []})
        blocks.append(_bullets([_st(f"{i.get('area')}: {i.get('message')}", "rule") for i in iss[:5]]))
    if f.get("from_cache"):
        blocks.append({"type": "text", "text": "These statements are a stored snapshot because the live source returned nothing.", "kind": "rule", "refs": []})
    return _section("fundamental", "Fundamental analysis", blocks)


def technical_section(agents, refs):
    t = _output(agents, "technical")
    if not t:
        return _unavailable("technical", "Technical analysis", _reason(agents, "technical"))
    r = refs.t("market_data")
    v, tr = t.get("verdict") or {}, t.get("trend") or {}
    rows = [["Overall verdict", v.get("label"), "rule", r], ["Bullish / neutral / bearish conditions", f"{v.get('bullish')} / {v.get('neutral')} / {v.get('bearish')} of {v.get('evaluated')} evaluated", "calc", r],
            ["Verdict score", num(v.get("score")), "calc", r], ["Latest close", num(t.get("latest_close")), "fact", r], ["As of", t.get("as_of"), "fact", r],
            ["Trading days of history used", t.get("history_days"), "fact", r]]
    if tr.get("available"):
        rows += [["Return over the selected period", pct(tr.get("period_return_pct")), "calc", r], ["Trend direction and strength", f"{tr.get('direction')}, {tr.get('strength')} (R² {num(tr.get('r_squared'))})", "calc", r],
                 ["Annualised volatility", pct(tr.get("volatility_pct")), "calc", r], ["Maximum drawdown in the period", pct(tr.get("max_drawdown_pct")), "calc", r],
                 ["Period high", f"{num(tr.get('high'))} on {tr.get('high_date')}", "fact", r], ["Period low", f"{num(tr.get('low'))} on {tr.get('low_date')}", "fact", r]]
    blocks = [_facts(rows)]
    conds = [c for c in (t.get("conditions") or [])]
    if conds:
        blocks.append({"type": "text", "text": "Indicator conditions (the signal is a rule applied to the calculated indicator value):", "kind": "rule", "refs": []})
        blocks.append(_table(["Condition", "Signal", "Detail"], [[c.get("name"), c.get("signal"), c.get("detail") or c.get("reason") or ""] for c in conds], "rule", r))
    for w in (t.get("warnings") or [])[:3]:
        blocks.append({"type": "text", "text": w, "kind": "rule", "refs": []})
    return _section("technical", "Technical analysis", blocks)


def news_section(agents, refs):
    n = _output(agents, "news")
    if not n:
        return _unavailable("news", "News and sentiment", _reason(agents, "news"))
    o, st, cf = n.get("overall") or {}, n.get("stats") or {}, n.get("conflicts") or {}
    srcs = n.get("sources") or []
    ok = [s["name"] for s in srcs if s.get("status") == "ok"]
    bad = [f"{s['name']} ({s.get('error') or 'failed'})" for s in srcs if s.get("status") == "failed"]
    na = [s["name"] for s in srcs if s.get("status") == "not_applicable"]
    rows = [["News window", f"last {n.get('window_days')} days", "fact"], ["Items retrieved", st.get("total"), "fact"], ["Official announcements (SEC filings)", st.get("official"), "fact"],
            ["Financial media items", st.get("media"), "fact"], ["Sources reached", ", ".join(ok) or "none", "fact"]]
    if bad:
        rows.append(["Sources that failed", "; ".join(bad), "fact"])
    if na:
        rows.append(["Sources not applicable to this market", ", ".join(na), "fact"])
    rows += [["Overall sentiment", f"{o.get('label')}" + (f" (score {o.get('score')}/100)" if o.get("score") is not None else ""), "calc"],
             ["Positive / neutral / negative items", f"{o.get('positive')} / {o.get('neutral')} / {o.get('negative')}", "calc"],
             ["Report conflict level", cf.get("level"), "rule"], ["Sentiment engine", (n.get("engine") or {}).get("label"), "fact"]]
    blocks: List[Dict[str, Any]] = [_facts(rows)]
    if o.get("limited_data"):
        blocks.append({"type": "text", "text": "Fewer than 5 company-specific items were scored, so this sentiment rests on very little evidence.", "kind": "rule", "refs": []})
    if cf.get("message"):
        blocks.append({"type": "text", "text": cf["message"], "kind": "rule", "refs": []})
    ke = n.get("key_events") or []
    if ke:
        blocks.append({"type": "text", "text": "Key corporate events (headline, date and link are source data; the sentiment label and the 'why it may matter' sentence are rule-based):", "kind": "fact", "refs": []})
        items = []
        for e in ke:
            sub = f"{e.get('category')} · {e.get('source_name')} · {(e.get('date') or 'no date')[:10]} · {e.get('sentiment')}"
            items.append(_st(f"{e.get('title')} ({sub}). Why it may matter: {e.get('why_it_matters')}", "fact", refs.u(e.get("url"))))
        blocks.append(_bullets(items))
    elif not st.get("total"):
        blocks.append({"type": "text", "text": "No recent news or announcements were found from the sources that responded.", "kind": "fact", "refs": []})
    return _section("news", "News and sentiment", blocks)


def risk_section(agents, risk, refs):
    if not risk:
        return _unavailable("risk", "Risk analysis", _reason(agents, "risk"))
    r = refs.t("market_data")
    o, rel, p, f, s = risk.get("overall") or {}, risk.get("reliability") or {}, risk.get("price_risk") or {}, risk.get("financial_risks") or {}, risk.get("scenarios") or {}
    rows = [["Overall risk level", o.get("level"), "rule"], ["Reliability of the combined findings", f"{rel.get('level')} ({rel.get('score')}/100)", "calc"]]
    blocks: List[Dict[str, Any]] = [_facts(rows)]
    if p.get("available"):
        v, d, va = p["volatility"], p["drawdown"], p["var"]
        blocks.append(_facts([["Annualised volatility (1 year)", f"{pct(v.get('y1_pct') if v.get('y1_pct') is not None else v.get('full_pct'))} ({v.get('tier')})", "calc", r],
                              ["Maximum drawdown", f"{pct(d.get('max_pct'))} (peak {d.get('peak_date')}, trough {d.get('trough_date')}, {'recovered' if d.get('recovered') else 'not yet recovered'})", "calc", r],
                              ["Current drawdown from peak", pct(d.get("current_pct")), "calc", r], ["1-day value at risk (95%, historical)", pct(va.get("var95_1d_pct")), "calc", r],
                              ["Price sessions used", f"{p.get('sessions')} ({p.get('start_date')} to {p.get('end_date')})", "fact", r]]))
    else:
        blocks.append({"type": "text", "text": f"Price risk is {NA}: {p.get('reason')}", "kind": "rule", "refs": []})
    if f.get("available") and f.get("flags"):
        blocks.append({"type": "text", "text": f"Financial risk flags from statements for the period ending {f.get('period_end')}:", "kind": "rule", "refs": []})
        blocks.append(_bullets([_st(f"[{x['severity']}] {x['title']}: {x['detail']}", "rule", refs.t("financial_statements")) for x in f["flags"]]))
    elif f.get("available"):
        blocks.append({"type": "text", "text": "No financial risk flags were triggered by the rules.", "kind": "rule", "refs": []})
    else:
        blocks.append({"type": "text", "text": f"Financial risks are {NA}: {f.get('reason')}", "kind": "rule", "refs": []})
    sec = risk.get("sector_risks") or {}
    if sec.get("available"):
        blocks.append({"type": "text", "text": f"General considerations for the {sec.get('sector')} sector (not findings about this company):", "kind": "rule", "refs": []})
        blocks.append(_bullets([_st(c, "rule") for c in sec.get("considerations", [])]))
    if s.get("available"):
        blocks.append({"type": "text", "text": f"Historical what-if scenarios from this stock's own {s.get('horizon_sessions')}-session moves. They are not forecasts.", "kind": "calc", "refs": r})
        blocks.append(_table(["Scenario", "Basis", f"{s.get('horizon_sessions')}-session move", "Implied price"],
                             [[x["name"], x["basis"], pct(x["return_pct"]), num(x["implied_price"])] for x in s["rows"]], "calc", r))
    else:
        blocks.append({"type": "text", "text": f"Scenarios are {NA}: {s.get('reason')}", "kind": "rule", "refs": []})
    return _section("risk", "Risk analysis", blocks)


def conflicts_section(risk, agents):
    if not risk:
        return _section("conflicts", "Conflicting findings", [{"type": "text", "text": "Conflicts could not be assessed because the risk analysis is unavailable.", "kind": "rule", "refs": []}], False, "risk analysis unavailable")
    cs = risk.get("conflicts") or []
    if not cs:
        return _section("conflicts", "Conflicting findings", [{"type": "text", "text": "No disagreement between the analyses was found by the rules. Analyses that are unavailable cannot be compared.", "kind": "rule", "refs": []}])
    items = []
    for c in cs:
        ev = " ".join(f"{e['agent'].capitalize()}: {e['statement']}" for e in c.get("evidence", []))
        items.append(_st(f"[{c['severity']}] {c['title']}. {c['description']} {ev}", "rule"))
    return _section("conflicts", "Conflicting findings", [{"type": "text", "text": "These findings disagree. They are reported here and not resolved; do not read the report as one clear signal.", "kind": "rule", "refs": []}, _bullets(items)])


def gaps_section(agents, risk):
    items = []
    for name in ANALYSES:
        a = agents.get(name) or {}
        if name == "risk":
            if not risk:
                items.append(_st(f"{LABEL[name]} is {NA}: {_reason(agents, name)}", "rule"))
        elif a.get("status") != "completed":
            items.append(_st(f"{LABEL[name]} is {NA}: {_reason(agents, name)}", "rule"))
    for g in (risk or {}).get("data_gaps", []):
        if g.get("severity") in ("error", "warning"):
            items.append(_st(f"{g.get('agent', '').capitalize()}: {g['message']}", "rule"))
    if not items:
        return _section("gaps", "Missing or outdated information", [{"type": "text", "text": "No missing, stored or outdated data was found.", "kind": "rule", "refs": []}])
    return _section("gaps", "Missing or outdated information", [_bullets(items)])


# ------------------------------------------------------------------ the report
def summary_statements(agents, risk, refs, task) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    f, t, n = _output(agents, "fundamental"), _output(agents, "technical"), _output(agents, "news")
    if f:
        per = f.get("annual") or f.get("quarterly") or []
        if per:
            c = per[-1]
            out.append(_st(f"Fundamentals (period ending {c.get('period_end')}): net margin {pct(c.get('net_margin'))}, revenue growth {pct(c.get('revenue_growth'))}, "
                           f"debt-to-equity {num(c.get('debt_to_equity'), 2, 'x')}.", "calc", refs.t("financial_statements")))
        else:
            out.append(_st("Fundamentals: no statement periods were available.", "rule"))
    else:
        out.append(_st(f"Fundamental analysis is {NA}: {_reason(agents, 'fundamental')}", "rule"))
    if t:
        v = t.get("verdict") or {}
        out.append(_st(f"Technicals as of {t.get('as_of')}: {v.get('label')} ({v.get('bullish')} bullish, {v.get('bearish')} bearish, {v.get('neutral')} neutral of {v.get('evaluated')} conditions); "
                       f"latest close {num(t.get('latest_close'))}.", "rule", refs.t("market_data")))
    else:
        out.append(_st(f"Technical analysis is {NA}: {_reason(agents, 'technical')}", "rule"))
    if n:
        o, st = n.get("overall") or {}, n.get("stats") or {}
        extra = " This rests on fewer than 5 company-specific items." if o.get("limited_data") else ""
        out.append(_st(f"News: {st.get('total')} item(s) in the last {n.get('window_days')} days ({st.get('official')} official); sentiment {o.get('label')}"
                       + (f" ({o.get('score')}/100)" if o.get("score") is not None else "") + f"; conflict level {st.get('conflict_level')}.{extra}", "calc"))
    else:
        out.append(_st(f"News analysis is {NA}: {_reason(agents, 'news')}", "rule"))
    if risk:
        out.append(_st(f"Risk: overall {risk['overall']['level']}; reliability of the combined findings {risk['reliability']['level']} ({risk['reliability']['score']}/100); "
                       f"{len(risk.get('conflicts', []))} conflict(s) between analyses.", "rule", refs.t("market_data")))
        for c in risk.get("conflicts", [])[:4]:
            out.append(_st(f"Conflict ({c['severity']}): {c['title']}.", "rule"))
    else:
        out.append(_st(f"Risk analysis is {NA}: {_reason(agents, 'risk')}", "rule"))
    return out


def build_report(task: Dict[str, Any], agents: Dict[str, Dict[str, Any]], risk: Optional[Dict[str, Any]], sources: List[Dict[str, Any]],
                 now: Optional[datetime] = None) -> Dict[str, Any]:
    """task: {task_id, ticker, market, company_name, period, news_days}; agents: {name: {status, output, reason}}; risk: the Risk agent's report."""
    now = now or datetime.now(timezone.utc)
    refs = Refs(sources)
    names = {a: bool(_output(agents, a)) for a in ("fundamental", "technical", "news")}
    names["risk"] = bool(risk)
    available = [k for k, v in names.items() if v]
    missing = [k for k, v in names.items() if not v]
    company = (_output(agents, "fundamental") or {}).get("name") or (_output(agents, "news") or {}).get("company") or task.get("company_name") or task.get("ticker")
    sections = [overview_section(agents, task, refs), fundamental_section(agents, refs), technical_section(agents, refs), news_section(agents, refs),
                risk_section(agents, risk, refs), conflicts_section(risk, agents), gaps_section(agents, risk)]
    lims = list((risk or {}).get("limitations") or [])
    lims += [RULE_LIMIT,
             "Each statement is labelled as factual data, a calculated metric or a rule-based interpretation; rule-based text can miss context.",
             f"Analyses unavailable in this report: {', '.join(LABEL[m] for m in missing)}." if missing else "All four analyses were available when this report was generated."]
    return {
        "title": f"Research report: {company} ({task.get('ticker')})", "task_id": task.get("task_id"), "symbol": task.get("ticker"), "market": task.get("market"),
        "company": company, "period": task.get("period"), "news_days": task.get("news_days"), "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "generator": GENERATOR,
        "executive_summary": summary_statements(agents, risk, refs, task),
        "completeness": {"available": available, "missing": missing, "total": 4, "pct": round(100 * len(available) / 4)},
        "sections": sections,
        "sources": [{"n": d["n"], "type": d.get("source_type"), "title": d.get("title"), "url": d.get("source_url") or d.get("url"), "published_at": d.get("published_at"),
                     "retrieved_at": d.get("retrieved_at"), "content_hash": d.get("content_hash")} for d in refs.docs],
        "limitations": lims, "legend": [{"kind": k, "label": v} for k, v in KIND_LABEL.items() if k != "ai"], "disclaimer": DISCLAIMER,
    }


# ------------------------------------------------------------------ AI wording (checked text from ai_narrative.write_narrative)
AI_GENERATOR = "Rule-based analysis; the parts labelled AI-generated were written by {model} from the stored results and checked against them"
RULE_LIMIT = "This report was assembled by fixed rules and templates. No AI language model wrote or summarised any part of it."
AI_LIMIT = ("The parts labelled AI-generated interpretation were written by a language model ({model}) from the stored results only. Each sentence was checked: "
            "its numbers must appear in the stored data and its citations must exist. The check cannot prove that a sentence's reasoning is right, so read the "
            "factual and calculated rows alongside it.")


def apply_ai_status(rep: Dict[str, Any], reason: str) -> Dict[str, Any]:
    """The report stays fully rule-based. Records why no AI wording was added."""
    rep["ai"] = {"used": False, "reason": reason}
    return rep


def apply_narrative(rep: Dict[str, Any], narr: Dict[str, Any]) -> Dict[str, Any]:
    """Adds validated AI wording: summary sentences before the rule-based summary, and one paragraph at the top of each section it covers."""
    model = narr.get("model") or "a language model"
    rep["executive_summary"] = [{"text": x["text"], "kind": "ai", "refs": x.get("refs", [])} for x in narr["summary"]] + rep["executive_summary"]
    covered = []
    for sec in rep["sections"]:
        item = (narr.get("sections") or {}).get(sec["id"])
        if item and sec.get("available", True):
            sec["blocks"].insert(0, {"type": "text", "text": item["text"], "kind": "ai", "refs": item.get("refs", [])})
            covered.append(sec["id"])
    rep["legend"].append({"kind": "ai", "label": KIND_LABEL["ai"]})
    rep["generator"] = AI_GENERATOR.format(model=model)
    rep["limitations"] = [AI_LIMIT.format(model=model) if x == RULE_LIMIT else x for x in rep["limitations"]]
    rep["ai"] = {"used": True, "model": model, "usage": narr.get("usage"), "sections": covered, "sentences_dropped": narr.get("dropped", 0)}
    return rep


# ------------------------------------------------------------------ Markdown
def _cite(refs: List[int]) -> str:
    return " " + "".join(f"[{n}]" for n in refs) if refs else ""


def _md(s: Any) -> str:
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


def to_markdown(rep: Dict[str, Any]) -> str:
    L: List[str] = [f"# {rep['title']}", "", f"*Generated {rep['generated_at']} · {rep['market']} · price window {rep.get('period')} · news window {rep.get('news_days')} days*  ",
                    f"*{rep['generator']}*", "", f"> {rep['disclaimer']}", "",
                    "**How to read the labels:** " + "; ".join(f"*{KIND_SHORT[x['kind']]}* = {x['label']}" for x in rep["legend"]) + ".", "",
                    f"**Completeness:** {rep['completeness']['pct']}% of the four analyses available"
                    + (f" (unavailable: {', '.join(LABEL[m] for m in rep['completeness']['missing'])})" if rep["completeness"]["missing"] else "") + ".", "", "## Executive summary", ""]
    L += [f"- {s['text']} *({KIND_SHORT[s['kind']]})*{_cite(s['refs'])}" for s in rep["executive_summary"]]
    for sec in rep["sections"]:
        L += ["", f"## {sec['title']}", ""]
        for b in sec["blocks"]:
            if b["type"] == "facts":
                L += [f"- **{r['label']}:** {_md(r['value'])} *({KIND_SHORT[r['kind']]})*{_cite(r['refs'])}" for r in b["rows"]]
            elif b["type"] == "text":
                L += [f"{b['text']} *({KIND_SHORT[b['kind']]})*{_cite(b['refs'])}"]
            elif b["type"] == "bullets":
                L += [f"- {i['text']} *({KIND_SHORT[i['kind']]})*{_cite(i['refs'])}" for i in b["items"]]
            elif b["type"] == "table":
                L += ["| " + " | ".join(_md(h) for h in b["headers"]) + " |", "|" + "---|" * len(b["headers"])]
                L += ["| " + " | ".join(_md(c) for c in row) + " |" for row in b["rows"]]
                L += ["", f"*Table type: {KIND_SHORT.get(b['kind'], 'Mixed')}*{_cite(b['refs'])}"]
            L.append("")
    L += ["## Limitations and uncertainty", ""] + [f"- {x}" for x in rep["limitations"]]
    L += ["", "## Sources", ""]
    for s in rep["sources"]:
        L.append(f"{s['n']}. {s['title']} ({s['type'].replace('_', ' ')})" + (f" · published {s['published_at'][:10]}" if s.get("published_at") else "")
                 + (f" · retrieved {s['retrieved_at'][:10]}" if s.get("retrieved_at") else "") + (f" · <{s['url']}>" if s.get("url") else "")
                 + (f" · hash `{s['content_hash'][:12]}`" if s.get("content_hash") else ""))
    if not rep["sources"]:
        L.append("No source documents were saved for this report.")
    return "\n".join(L).replace("\n\n\n", "\n\n").strip() + "\n"


def summary_text(rep: Dict[str, Any]) -> str:
    return " ".join(s["text"] for s in rep["executive_summary"][:4])[:1500]


# ------------------------------------------------------------------ PDF
_UNI = {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u2022": "-", "\u00b7": "|", "\u20b9": "INR ", "\u2212": "-",
        "\u00b2": "2", "\u2026": "...", "\u2192": "->", "\u00a0": " ", "\u20ac": "EUR ", "\u00a3": "GBP "}


def _font() -> tuple:
    """A Unicode font if one can be found (DejaVu ships with most Linux systems and with matplotlib), otherwise Helvetica."""
    import os
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    cands = [("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")]
    try:
        import matplotlib
        d = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
        cands.append((os.path.join(d, "DejaVuSans.ttf"), os.path.join(d, "DejaVuSans-Bold.ttf")))
    except Exception:
        pass
    for reg, bold in cands:
        if os.path.exists(reg) and os.path.exists(bold):
            try:
                pdfmetrics.registerFont(TTFont("RptSans", reg))
                pdfmetrics.registerFont(TTFont("RptSans-Bold", bold))
                return "RptSans", "RptSans-Bold", True
            except Exception:
                continue
    return "Helvetica", "Helvetica-Bold", False


def to_pdf(rep: Dict[str, Any]) -> bytes:
    """Renders the report as a PDF. Needs the `reportlab` package (the Markdown download works without it)."""
    import io
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    reg, bold, unicode_ok = _font()

    def clean(x: Any) -> str:
        s = str(x if x is not None else "")
        if not unicode_ok:
            s = "".join(_UNI.get(ch, ch) for ch in s)
            s = s.encode("latin-1", "replace").decode("latin-1")
        return escape(s)

    base = ParagraphStyle("b", fontName=reg, fontSize=9, leading=12.5)
    small = ParagraphStyle("s", parent=base, fontSize=7.5, leading=10, textColor=colors.HexColor("#475569"))
    h1 = ParagraphStyle("h1", parent=base, fontName=bold, fontSize=17, leading=21, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=base, fontName=bold, fontSize=12, leading=15, spaceBefore=12, spaceAfter=5, textColor=colors.HexColor("#0f766e"))
    cell = ParagraphStyle("c", parent=base, fontSize=8, leading=10.5)
    cellb = ParagraphStyle("cb", parent=cell, fontName=bold)
    bullet = ParagraphStyle("bl", parent=base, leftIndent=11, bulletIndent=2, spaceAfter=2.5)
    tag = lambda k: f'<font size="7" color="#64748b">[{KIND_SHORT.get(k, "Mixed")}]</font>'
    cite = lambda refs: (' <font size="7" color="#0f766e">' + "".join(f"[{n}]" for n in refs) + "</font>") if refs else ""
    W = A4[0] - 36 * mm

    def tbl(data, widths, header=True):
        t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
        st = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")), ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
        if header:
            st.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")))
        t.setStyle(TableStyle(st))
        return t

    S: List[Any] = [Paragraph(clean(rep["title"]), h1), Paragraph(clean(f"Generated {rep['generated_at']} | {rep['market']} | price window {rep.get('period')} | news window {rep.get('news_days')} days"), small),
                    Paragraph(clean(rep["generator"]), small), Spacer(1, 5), Paragraph(clean(rep["disclaimer"]), small), Spacer(1, 4),
                    Paragraph("<b>Labels:</b> " + "; ".join(f"{KIND_SHORT[x['kind']]} = {clean(x['label'])}" for x in rep["legend"]) + ".", small),
                    Paragraph(clean(f"Completeness: {rep['completeness']['pct']}% of the four analyses available"
                                    + (f" (unavailable: {', '.join(LABEL[m] for m in rep['completeness']['missing'])})" if rep["completeness"]["missing"] else "") + "."), small),
                    Paragraph("Executive summary", h2)]
    for s in rep["executive_summary"]:
        S.append(Paragraph(f"{clean(s['text'])} {tag(s['kind'])}{cite(s['refs'])}", bullet, bulletText="\u2022" if unicode_ok else "-"))
    for sec in rep["sections"]:
        S.append(Paragraph(clean(sec["title"]), h2))
        for b in sec["blocks"]:
            if b["type"] == "facts":
                data = [[Paragraph(clean(r["label"]), cellb), Paragraph(clean(r["value"]) + cite(r["refs"]), cell), Paragraph(KIND_SHORT[r["kind"]], cell)] for r in b["rows"]]
                S += [tbl(data, [W * 0.34, W * 0.52, W * 0.14], header=False), Spacer(1, 4)]
            elif b["type"] == "text":
                S.append(Paragraph(f"{clean(b['text'])} {tag(b['kind'])}{cite(b['refs'])}", base))
                S.append(Spacer(1, 3))
            elif b["type"] == "bullets":
                for i in b["items"]:
                    S.append(Paragraph(f"{clean(i['text'])} {tag(i['kind'])}{cite(i['refs'])}", bullet, bulletText="\u2022" if unicode_ok else "-"))
                S.append(Spacer(1, 3))
            elif b["type"] == "table":
                k = len(b["headers"])
                widths = [W / k] * k if k != 3 else [W * 0.28, W * 0.14, W * 0.58]
                if k == 4 and b["headers"][-1] == "Type":
                    widths = [W * 0.34, W * 0.22, W * 0.22, W * 0.22]
                data = [[Paragraph(clean(h), cellb) for h in b["headers"]]] + [[Paragraph(clean(c), cell) for c in row] for row in b["rows"]]
                S += [tbl(data, widths), Paragraph(f"Table type: {KIND_SHORT.get(b['kind'], 'Mixed')}{clean(''.join(f'[{n}]' for n in b['refs']))}", small), Spacer(1, 4)]
    S.append(Paragraph("Limitations and uncertainty", h2))
    S += [Paragraph(clean(x), bullet, bulletText="\u2022" if unicode_ok else "-") for x in rep["limitations"]]
    S.append(Paragraph("Sources", h2))
    for s in rep["sources"]:
        link = f' <link href="{escape(s["url"], {chr(34): "&quot;"})}" color="#0f766e">{clean(s["url"])}</link>' if s.get("url") else ""
        meta = " | ".join(x for x in [s["type"].replace("_", " "), f"published {s['published_at'][:10]}" if s.get("published_at") else "", f"retrieved {s['retrieved_at'][:10]}" if s.get("retrieved_at") else ""] if x)
        S.append(Paragraph(f"[{s['n']}] {clean(s['title'])} <font size=\"7\" color=\"#64748b\">({clean(meta)})</font>{link}", ParagraphStyle("src", parent=base, fontSize=8, leading=10.5, leftIndent=14, firstLineIndent=-14, spaceAfter=2)))
    if not rep["sources"]:
        S.append(Paragraph("No source documents were saved for this report.", base))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(reg, 7)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(18 * mm, 10 * mm, "Not investment advice. Rule-based analysis of public data.".encode("latin-1", "replace").decode("latin-1") if not unicode_ok else "Not investment advice. Rule-based analysis of public data.")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm, title=rep["title"], author="Multi-Agent Stock Research Analyst").build(S, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def filename(rep: Dict[str, Any], ext: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", f"research_report_{rep.get('symbol') or 'stock'}_{rep['generated_at'][:10]}")
    return f"{base}.{ext}"
