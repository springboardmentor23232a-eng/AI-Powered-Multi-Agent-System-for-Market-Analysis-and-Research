"""Report Generation Agent (Milestone 3): one structured, source-linked research report from the four analyses.

The report is plain JSON (stored in research_reports.content["report"]) so the same data feeds the web view, the Markdown
download and the PDF download (report_export.py) - nothing is recomputed when a report is opened.

Every statement is labelled:  fact (taken from a source) | calculated (we computed it, formula shown) | interpretation
(rule-based reading, or AI-written summary when an LLM is configured). Missing analyses are listed as unavailable with the
reason; data limitations, conflicting findings and source links with retrieval times are always included.

The executive summary is deterministic by default. If LLM_PROVIDER=anthropic is set, an LLM may rewrite it from the
structured facts ONLY; its text is rejected (and the deterministic summary used) if it contains a number that is not in
those facts or sounds like investment advice.
"""
import json
import logging
import re
from datetime import datetime, timezone

import httpx

from ..catalog import PERIOD_INFO
from ..config import settings

log = logging.getLogger(__name__)
DISCLAIMER = ("This report is produced by an automated, rule-based research system for study purposes. It describes past data and "
              "is not investment advice, a recommendation or a prediction.")
TITLES = {"fundamental": "Fundamental analysis", "technical": "Technical analysis", "news": "News and sentiment", "risk": "Risk assessment"}
_ADVICE = re.compile(r"\b(buy|sell|hold|outperform|underperform|price target|should invest|we recommend|i recommend)\b", re.I)


# ------------------------------------------------------------------------------------------------ helpers
def _pct(v, d=1):
    return "n/a" if v is None else f"{v * 100:.{d}f}%"


def _num(v, d=2):
    return "n/a" if v is None else f"{v:,.{d}f}"


def _day(v):
    if not v:
        return "not given"
    return str(v)[:10]


def _ratio_text(r) -> str:
    if r.value is None:
        return "Not available"
    return _pct(r.value) if r.unit == "%" else f"{r.value:.2f}x"


def _table(title, columns, rows):
    return {"title": title, "columns": columns, "rows": [[str(c) for c in r] for r in rows]}


def _list(title, items):
    return {"title": title, "items": [str(i) for i in items]} if items else None


# --------------------------------------------------------------------------------------------- sections
MONEY_SERIES = {"revenue", "net_income", "equity", "operating_cash_flow"}


def _compact(x: float) -> str:
    """12,345,000,000 -> 12.35B (readable in a narrow table column)."""
    a = abs(x)
    for div, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            return f"{x / div:,.2f}{suf}"
    return f"{x:,.2f}"


def _fundamental_details(f):
    tables, lists = [], []
    if f.ratios:
        tables.append(_table("Financial ratios", ["Metric", "Value", "Type", "Formula / reason"],
                             [[r.name, _ratio_text(r), r.kind, r.formula if r.value is not None else (r.reason_unavailable or "")] for r in f.ratios]))
    h = f.history or {}
    if h.get("periods"):
        mult = h.get("unit_multiplier") or 1

        def cell(k, v):
            if v is None:
                return "n/a"
            if k == "net_margin":
                return _pct(v)
            if k in MONEY_SERIES:
                return _compact(v * mult)
            return f"{v:,.2f}"
        tables.append(_table("History", ["Metric", *[str(p)[:4] for p in h["periods"]]],
                             [[k.replace("_", " ").capitalize(), *[cell(k, v) for v in vals]] for k, vals in h["series"].items()]))
    if f.peers:
        p = f.peers
        tables.append(_table(f"Peers: {p['category']}, {p['year']} ({p['count']} companies in the reference dataset)", ["Ratio", "This company", "Peer median"],
                             [[k.replace("_", " ").capitalize(), (_num(p["company"].get(k)) + "x") if k == "debt_to_equity" else _pct(p["company"].get(k)),
                               (_num(m) + "x") if k == "debt_to_equity" else _pct(m)] for k, m in p["median"].items()]))
    lists.append(_list("Data issues found", f.data_issues))
    return tables, [x for x in lists if x]


def _technical_details(t):
    ind = t.indicators
    rows = [["Last close", _num(ind.get("last_close"))], ["SMA 20 / 50 / 200", " / ".join(_num(ind.get(k)) for k in ("sma_20", "sma_50", "sma_200"))],
            ["EMA 12 / 26", " / ".join(_num(ind.get(k)) for k in ("ema_12", "ema_26"))], ["RSI (14)", _num(ind.get("rsi_14"), 1)],
            ["MACD / signal / histogram", " / ".join(_num(ind.get(k), 3) for k in ("macd", "macd_signal", "macd_histogram"))]]
    tables = [_table("Indicators (calculated)", ["Indicator", "Value"], rows)]
    if t.conditions:
        tables.append(_table("What the indicators show (rule-based)", ["Signal", "Reading"], [[c.bias.capitalize(), c.text] for c in t.conditions]))
    if t.patterns:
        tables.append(_table("Chart patterns (descriptive of past prices, not predictions)", ["Type", "Pattern"], [[c.bias.capitalize(), c.text] for c in t.patterns]))
    return tables, []


def _news_details(n):
    tables, lists = [], []
    if n.articles:
        tables.append(_table("Headlines", ["Sentiment", "Headline", "Source", "Published", "Link"],
                             [[a.sentiment, a.title + (" [uncertain wording]" if a.uncertain else ""), a.source or "unknown", _day(a.published_at), a.url or ("sample, no link" if a.synthetic else "no link")]
                              for a in n.articles]))
    if n.announcements:
        tables.append(_table("Official announcements (listed from the source; documents not read)", ["Date", "Announcement", "Source", "Events", "Link"],
                             [[_day(a.published_at), a.title, a.source, ", ".join(a.events) or "-", a.url or ("sample, no link" if a.synthetic else "no link")]
                              for a in n.announcements]))
    lists.append(_list("Conflicting or uncertain reports", n.conflicts))
    return tables, [x for x in lists if x]


def _risk_details(r):
    m = r.metrics
    tables = [_table("Risk metrics (calculated)", ["Metric", "Value"],
                     [["Annualised volatility", f"{_num(m.get('annualised_volatility_pct'))}%"], ["Maximum drawdown", f"{_num(m.get('max_drawdown_pct'))}%"],
                      ["1-day historical VaR (95%)", f"{_num(m.get('var_95_1d_pct'))}%"], ["Worst / best day", f"{_num(m.get('worst_day_pct'))}% / {_num(m.get('best_day_pct'))}%"]])]
    if r.scenarios:
        tables.append(_table("Scenarios from historical returns (not forecasts)", ["Scenario", "Return", "Implied price", "Meaning"],
                             [[s.name, f"{s.return_pct:+.1f}%", f"{s.price:,.2f} {r.currency or ''}".strip(), s.description] for s in r.scenarios]))
    lists = [_list("How the risk level was set", r.level_basis), _list("Financial risks", r.financial_risks),
             _list("Sector and macro risks", r.sector_risks), _list("Data gaps", r.data_gaps)]
    return tables, [x for x in lists if x]


_DETAILS = {"fundamental": _fundamental_details, "technical": _technical_details, "news": _news_details, "risk": _risk_details}


def _section(name, out, attempts, issues):
    sec = {"key": name, "title": TITLES[name], "status": out.status, "attempts": attempts, "summary": out.summary,
           "error": out.error, "validation_issues": issues, "findings": [f.model_dump() for f in out.findings],
           "tables": [], "lists": [], "limitations": out.limitations}
    if out.status == "Completed":
        sec["tables"], sec["lists"] = _DETAILS[name](out)
    return sec


# ---------------------------------------------------------------------------------------------- overview
def _overview(run, ctx, profile):
    p = (profile.data if profile is not None else None) or {}
    closes = [b.close for b in ctx.window]
    ret = (closes[-1] / closes[0] - 1) * 100 if len(closes) > 1 else None
    src = ctx.ohlcv.source
    facts = [["Company", p.get("name") or run.stock.name, "fact"], ["Ticker / market", f"{run.stock.ticker} / {run.stock.market}", "fact"],
             ["Currency", ctx.currency, "fact"]]
    for label, key in (("Exchange", "exchange"), ("Sector", "sector"), ("Industry", "industry")):
        if p.get(key):
            facts.append([label, p[key], "fact"])
    facts.append(["Latest close", f"{ctx.bars[-1].close:,.2f} {ctx.currency} on {ctx.bars[-1].date}", "fact"])
    if p.get("week52_high") and p.get("week52_low"):
        facts.append(["52-week range (provider)", f"{p['week52_low']:,.2f} - {p['week52_high']:,.2f} {ctx.currency}", "fact"])
    if ret is not None:
        facts += [["Return over the period", f"{ret:+.2f}%", "calculated"], ["Period low / high", f"{min(closes):,.2f} / {max(closes):,.2f} {ctx.currency}", "calculated"]]
    q = ctx.quality
    facts.append(["Price data checked", f"{q.get('valid_rows', len(ctx.bars))} valid rows; source: {src}", "fact"])
    note = None if profile is not None else "The company profile could not be retrieved, so the overview shows price data only."
    return {"facts": facts, "note": note, "return_pct": ret}


# ----------------------------------------------------------------------------------- executive summary
def _signals(results):
    s = []
    t, n, f = results.get("technical"), results.get("news"), results.get("fundamental")
    if t and t.status == "Completed" and t.bias in ("upward", "downward", "mixed"):
        s.append(("technical", {"upward": 1, "downward": -1, "mixed": 0}[t.bias], f"price indicators: {t.bias} trend"))
    if n and n.status == "Completed" and n.tone:
        s.append(("news", {"Positive": 1, "Negative": -1}.get(n.tone, 0), f"news tone: {n.tone.lower()}"))
    if f and f.status == "Completed":
        g = next((r.value for r in f.ratios if r.key == "net_income_growth_yoy" and r.value is not None), None)
        if g is not None:
            s.append(("fundamental", 1 if g > 0 else -1 if g < 0 else 0, f"net income {'grew' if g > 0 else 'fell' if g < 0 else 'was flat'} {abs(g) * 100:.1f}% year over year"))
    return s


def _deterministic_summary(run, state, ov, ctx):
    results, conflicts = state["results"], state["conflicts"]
    label = PERIOD_INFO[run.period]["label"].lower()
    parts = []
    if ov["return_pct"] is not None:
        parts.append(f"{run.stock.name} ({run.stock.ticker}) closed at {ctx.bars[-1].close:,.2f} {ctx.currency} on {ctx.bars[-1].date}, "
                     f"{ov['return_pct']:+.1f}% over the last {label} (calculated from the price history).")
    sig = _signals(results)
    if sig:
        pos, neg = sum(1 for _, v, _ in sig if v > 0), sum(1 for _, v, _ in sig if v < 0)
        parts.append(f"Of {len(sig)} directional signal(s) available, {pos} point positive, {neg} negative and {len(sig) - pos - neg} are neutral or mixed "
                     f"({'; '.join(d for _, _, d in sig)}).")
    r = results.get("risk")
    if r and r.status == "Completed":
        parts.append(f"The rule-based risk level is {r.level} (annualised volatility {_num(r.metrics.get('annualised_volatility_pct'))}%, "
                     f"maximum drawdown {_num(r.metrics.get('max_drawdown_pct'))}%).")
    if conflicts:
        parts.append(f"{len(conflicts)} conflicting finding(s) need to be weighed - see 'Conflicting findings'.")
    missing = [TITLES[k].lower() for k, v in results.items() if v.status != "Completed"]
    if missing:
        parts.append(f"Not available: {', '.join(missing)} (see 'Data limitations').")
    if any(s.synthetic for v in results.values() for s in v.sources):
        parts.append("Some inputs are SYNTHETIC demo data and must not be used for real decisions.")
    return " ".join(parts)


def _numbers(text):
    out = []
    for tok in re.findall(r"\d[\d,]*\.?\d*", text):
        tok = tok.replace(",", "").rstrip(".")
        try:
            out.append(float(tok))
        except ValueError:
            pass
    return out


def numbers_are_grounded(text: str, facts_text: str) -> bool:
    """Every number in `text` must appear in `facts_text` (exactly, or as a rounding of one)."""
    allowed = _numbers(facts_text)
    for v in _numbers(text):
        if not any(abs(v - a) < 1e-9 or abs(v - round(a, 1)) < 1e-9 or abs(v - round(a)) < 1e-9 or abs(v - abs(a)) < 1e-9 for a in allowed):
            return False
    return True


def llm_summary(facts: dict, post=None, usage: dict | None = None) -> tuple[str | None, str | None]:
    """(text, None) on success or (None, reason). Never raises. Only called when LLM_PROVIDER=anthropic."""
    if settings.llm_provider != "anthropic":
        return None, None
    post = post or httpx.post
    if not settings.anthropic_api_key:
        return None, "LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set."
    facts_text = json.dumps(facts, ensure_ascii=False, default=str)
    try:
        r = post("https://api.anthropic.com/v1/messages", timeout=30,
                 headers={"x-api-key": settings.anthropic_api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                 json={"model": settings.llm_model, "max_tokens": 450,
                       "system": ("You write the executive summary of a student stock-research report. Use ONLY the JSON facts you are given. "
                                  "Copy every number exactly as written; never add numbers, predictions, price targets or advice (no buy/sell/hold). "
                                  "Mention the conflicting findings and the data limitations. At most 150 words, plain prose, no headings."),
                       "messages": [{"role": "user", "content": facts_text}]})
        r.raise_for_status()
        if usage is not None:                                  # tokens are what the provider bills, so keep them for the cost metric
            u = r.json().get("usage") or {}
            usage["input_tokens"] = usage.get("input_tokens", 0) + int(u.get("input_tokens") or 0)
            usage["output_tokens"] = usage.get("output_tokens", 0) + int(u.get("output_tokens") or 0)
            usage["calls"] = usage.get("calls", 0) + 1
        text = "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text").strip()
    except Exception as exc:
        return None, f"The AI summary could not be generated ({exc.__class__.__name__}); the rule-based summary is shown instead."
    if not text:
        return None, "The AI returned an empty summary; the rule-based summary is shown instead."
    if _ADVICE.search(text):
        return None, "The AI summary was rejected because it sounded like investment advice; the rule-based summary is shown instead."
    if not numbers_are_grounded(text, facts_text):
        return None, "The AI summary was rejected because it contained a number that is not in the analysis; the rule-based summary is shown instead."
    return text, None


# ------------------------------------------------------------------------------------------------ build
CHART_POINTS = 260     # about one trading year of bars is enough for the report charts


def _charts(results: dict) -> dict:
    """Chart data kept inside the stored report, so the web view and the PDF can draw charts without re-fetching anything."""
    out: dict = {}
    t = results.get("technical")
    if t is not None and t.status == "Completed" and t.chart.dates:
        c = t.chart.model_dump(mode="json")
        out["price"] = {k: (v[-CHART_POINTS:] if isinstance(v, list) and k != "levels" else v) for k, v in c.items()}
    f = results.get("fundamental")
    if f is not None and f.status == "Completed" and f.history.get("periods"):
        out["fundamental"] = f.history
        out["currency"] = getattr(f, "currency", None)
    return out


def build_report(run, state) -> dict:
    ctx, results, conflicts = run.ctx, state["results"], state["conflicts"]
    now = datetime.now(timezone.utc)
    overview = _overview(run, ctx, run.profile)
    sections = {name: _section(name, results[name], results[name].attempts, state["issues"].get(name, [])) for name in state["plan"] if name in results}

    base_summary = _deterministic_summary(run, state, overview, ctx)
    facts = {"company": run.stock.name, "ticker": run.stock.ticker, "period": run.period, "deterministic_summary": base_summary,
             "analyses": {k: {"status": v.status, "summary": v.summary} for k, v in results.items()},
             "conflicts": [c.description for c in conflicts], "limitations": [x for v in results.values() for x in v.limitations][:12]}
    text, why = llm_summary(facts, usage=run.usage)
    generator = f"llm:{settings.llm_model}" if text else "rule-based"
    exec_summary = {"text": text or base_summary, "kind": "interpretation", "generated_by": generator, "note": why}

    srcs: dict[tuple, dict] = {}

    def add_src(s, used_by):
        key = (s.name, s.url)
        e = srcs.setdefault(key, {"name": s.name, "url": s.url, "retrieved_at": s.retrieved_at.isoformat() if s.retrieved_at else None,
                                  "synthetic": s.synthetic, "used_by": []})
        if used_by not in e["used_by"]:
            e["used_by"].append(used_by)
    from .schemas import SourceRef
    add_src(SourceRef(name=ctx.ohlcv.source, url=ctx.ohlcv.source_url, retrieved_at=ctx.ohlcv.retrieved_at, synthetic=ctx.ohlcv.synthetic), "price data")
    if run.profile is not None:
        add_src(SourceRef(name=run.profile.source, url=run.profile.source_url, retrieved_at=run.profile.retrieved_at, synthetic=run.profile.synthetic), "company overview")
    for k, v in results.items():
        for s in v.sources:
            add_src(s, k)

    limits: list[str] = []

    def add_lim(x):
        if x and x not in limits:
            limits.append(x)
    add_lim("Rule-based analysis of past data: interpretations are deterministic readings of the numbers, not predictions or advice.")
    for k, v in results.items():
        if v.status != "Completed":
            add_lim(f"{TITLES[k]} is {v.status.lower()}" + (f" after {v.attempts} attempt(s): {v.error}" if v.error else ".") + " Nothing was estimated or invented in its place.")
    for k, v in results.items():
        for x in v.limitations:
            add_lim(f"[{TITLES[k]}] {x}")
    if overview["note"]:
        add_lim(overview["note"])
    for t in state["trace"]:
        if t["node"] == "fetch_data" and t["status"] == "Failed":
            add_lim(t["message"])

    return {
        "title": f"{run.stock.name} ({run.stock.ticker}) - {PERIOD_INFO[run.period]['label']} research report",
        "company": run.stock.name, "ticker": run.stock.ticker, "market": run.stock.market, "period": run.period,
        "period_label": PERIOD_INFO[run.period]["label"], "currency": ctx.currency, "generated_at": now.isoformat(), "task_id": run.task_id,
        "generator": generator, "executive_summary": exec_summary, "overview": overview, "sections": sections,
        "conflicts": [c.model_dump() for c in conflicts], "sources": list(srcs.values()), "limitations": limits,
        "charts": _charts(results),
        "workflow": {"plan": state["plan"], "max_retries": run.max_retries,
                     "agents": {k: {"status": v.status, "attempts": v.attempts, "error": v.error} for k, v in results.items()},
                     "trace": state["trace"]},
        "legend": {"fact": "A value taken from a data source.", "calculated": "A number computed by this system (formula shown).",
                   "interpretation": "A rule-based reading of the numbers, or an AI-written summary - never a prediction."},
        "disclaimer": DISCLAIMER,
    }
