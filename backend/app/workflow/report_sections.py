"""Section builders for the research report (Module 8), used by the Report Generation Agent.

Every piece of content is a block with a label - Fact (taken from a source), Calculated (computed by code from those facts) or
Automated interpretation (levels, signals, sentiment and explanations produced by fixed rules or a trained model) - and the
sources it rests on. Sources are referenced through `RB.tok()` / block refs while the sections are built; the agent's
attach_citations node turns them into numbered citations [S1], [S2]... that point to the Sources section.

Nothing is invented: a section whose agent did not run or failed says so, with the reason, and has no content blocks.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.market_data.markets import MARKET_LABELS, PERIOD_LABELS, AnalysisPeriod, Market
from app.risk.text import disagreement_text, plural
from app.workflow.report import DIGITS, METRIC_NAMES, _big, _fmt_day, _figure_text, _num, _pct, _x
from app.workflow.windows import VOL_1Y, dd_window, tech_window

Label = Literal["fact", "calculated", "interpretation"]
LABEL_TEXT: dict[str, str] = {"fact": "Fact", "calculated": "Calculated", "interpretation": "Automated interpretation"}
NOT_PROVIDED = "not provided by source"
NOT_REQUESTED = "Not requested in this research."
NEWS_TYPES = ("news", "press_release", "third_party_release")
MODELS_DIR = Path(__file__).resolve().parents[1] / "ml" / "models"
MODEL_FILES = {"trend": "trend_model.json", "stability": "stability_model.json", "sentiment": "news_sentiment.json"}
ANALYSES = ("technical", "fundamental", "news", "risk")


class ContentBlock(BaseModel):
    label: Label
    text: str  # Markdown (a paragraph, a bullet list or a table); [S#] markers are filled in by attach_citations
    heading: str | None = None  # a ### sub-heading shown before the block
    citations: list[str] = []  # S ids this block rests on
    refs: list[int] = Field(default=[], exclude=True)  # source references (1-based pool positions), resolved by attach_citations


class SectionAuthor(BaseModel):
    """Who prepared a section: the agent of the plan step whose output the section is built from (or the Supervisor)."""

    agent: str  # registry agent name: market_data, risk_analysis, ..., or "supervisor"
    name: str  # display name, e.g. "Risk analysis agent"
    role_name: str  # e.g. "The risk officer"
    step: str | None = None  # the plan step that produced the content
    ran: bool = True  # False = the agent was not run for this request (or did not finish)
    note: str | None = None  # "not run for this request" | "did not finish" | "compiled from all agents"


class ReportSection(BaseModel):
    id: str
    title: str
    status: Literal["present", "not_requested", "unavailable"]
    role: str = "requested"  # always | requested | supporting | not_needed
    reason: str | None = None  # why it is not requested / unavailable, or a note for a supporting section
    blocks: list[ContentBlock] = []
    author_agent: str = ""  # the main author's agent name (filled in by the agent's label_content node)
    author_name: str = ""  # e.g. "Risk analysis agent + Supervisor"
    authors: list[SectionAuthor] = []


class KeyFinding(BaseModel):
    section: str
    topic: str
    label: Label
    text: str
    citations: list[str] = []
    refs: list[int] = Field(default=[], exclude=True)


def B(label: Label, text: str | list[str], refs: list[int | None] | None = None, heading: str | None = None) -> ContentBlock:
    body = "\n".join(text) if isinstance(text, list) else text
    return ContentBlock(label=label, text=body.strip("\n"), heading=heading, refs=[r for r in (refs or []) if r is not None])


def _cell(v: Any) -> str:
    return str(v if v is not None and v != "" else "n/a").replace("|", "/").replace("\n", " ")


def table(header: list[str], rows: list[list[Any]]) -> list[str]:
    return (["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
            + ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows])


def _src_key(s: dict) -> tuple[str, str, str]:
    return (s.get("source_type") or "", s.get("url") or s.get("source_url") or "", (s.get("title") or "")[:500])


def model_card(kind: str) -> dict[str, Any] | None:
    try:
        raw = (MODELS_DIR / MODEL_FILES[kind]).read_bytes()
        return json.loads(raw) | {"_hash": hashlib.sha256(raw).hexdigest(), "_file": MODEL_FILES[kind]}
    except (OSError, ValueError, KeyError):
        return None


@dataclass
class RB:
    """Everything a section builder needs, plus the citation pool and the collected limitations."""

    ticker: str
    market: str
    period: str
    name: str
    mode: str  # full | focus | comparison
    roles: dict[str, str]
    failures: dict[str, str]
    market_data: dict | None
    technical: dict | None
    fundamental: dict | None
    news: dict | None
    risk: dict | None
    comparison: dict | None
    company_markets: dict[str, dict]
    process: dict | None
    supervisor_conflicts: list[dict]
    generated_at: datetime
    task_id: int | None = None
    pool: list[dict] = field(default_factory=list)
    _keys: dict = field(default_factory=dict)
    issues: list[tuple[str, list[int | None]]] = field(default_factory=list)  # data issues and the sources they concern
    missing: list[str] = field(default_factory=list)  # missing / unavailable data
    gaps: list[tuple[str, list[int | None]]] = field(default_factory=list)  # agent-reported gaps and uncertainty
    models_used: list[str] = field(default_factory=list)

    # ---------------------------------------------------------------- roles
    def role(self, step: str) -> str:
        if self.mode == "comparison":
            return "not_needed"
        return self.roles.get(step, "requested")

    def requested(self, step: str) -> bool:
        return self.role(step) in ("requested", "always")

    # ---------------------------------------------------------------- citations
    def ref(self, src: dict | None) -> int | None:
        """Register a source (an agent's SourceInfo dump or a stored source document) and return its reference (1-based, never 0)."""
        if not src:
            return None
        k = _src_key(src)
        if k not in self._keys:
            self._keys[k] = len(self.pool)
            self.pool.append(src)
        return self._keys[k] + 1

    def tok(self, *srcs: dict | None) -> str:
        """Inline citation placeholders for one line (a news item, an event): replaced by [S#] in attach_citations."""
        idx = [i for i in (self.ref(s) for s in srcs) if i is not None]
        return "".join(f"\u27e6{i}\u27e7" for i in dict.fromkeys(idx))

    def market_for(self, ticker: str | None = None) -> dict | None:
        if ticker is None or ticker == self.ticker:
            return self.market_data or self.company_markets.get("market_data")
        return self.company_markets.get(f"market_data:{ticker}") or next(
            (m for m in self.company_markets.values() if m and m.get("ticker") == ticker), None)

    def price_src(self, ticker: str | None = None) -> int | None:
        md = self.market_for(ticker)
        if md and md.get("source"):
            return self.ref(md["source"])
        for out in (self.technical, self.risk):
            s = _first(out, "price_history")
            if s:
                return self.ref(s)
        return None

    def profile_src(self, ticker: str | None = None) -> int | None:
        md = self.market_for(ticker)
        if md and md.get("profile"):
            return self.ref(md["profile"]["source"])
        return self.ref(_first(self.fundamental, "company_profile")) if ticker in (None, self.ticker) else None

    def stmt_src(self) -> int | None:
        return self.ref(_first(self.fundamental, "financial_statements"))

    def fx_srcs(self) -> list[int | None]:
        """The exchange rates used to convert EPS and book value per share (a company or peer listed in another currency)."""
        return [self.ref(s) for s in _all(self.fundamental, "fx_rate")]

    def peer_srcs(self) -> list[int | None]:
        return [self.ref(s) for s in _all(self.fundamental, "financial_statements")[1:]]

    def bench_src(self) -> int | None:
        return self.ref(_first(self.risk, "benchmark_history"))

    def news_src(self, url: str | None, title: str | None = None, published_at: str | None = None, kind: str = "news") -> int | None:
        if self.news:
            for s in self.news.get("sources", []):
                if url and s.get("url") == url:
                    return self.ref(s)
        if not url and not title:
            return None
        # an item that mentions the stock only in passing is not stored as a source document: it came in the same news download,
        # so it carries that download's retrieval time, and a hash of exactly what is cited (title, link, date)
        fetched = next((s.get("retrieved_at") for s in (self.news or {}).get("sources", []) if s.get("retrieved_at")), None)
        digest = hashlib.sha256(json.dumps([title, url, published_at], default=str).encode()).hexdigest()
        return self.ref({"source_type": "press_release" if kind == "press_release" else "news", "title": title or url, "url": url,
                         "published_at": published_at, "retrieved_at": fetched or self.generated_at.isoformat(), "content_hash": digest})

    def news_item_refs(self) -> list[int | None]:
        return [self.news_src(i.get("url"), i.get("title"), i.get("published_at"), i.get("content_type", "news"))
                for i in (self.news or {}).get("items", [])]

    def model_src(self, kind: str) -> int | None:
        card = model_card(kind)
        if not card:
            return None
        if kind not in self.models_used:
            self.models_used.append(kind)
        return self.ref({"source_type": "model_card", "title": f"{card['name']} - model card ({card['_file']})", "url": None,
                         "data_as_of": None, "retrieved_at": self.generated_at.isoformat(), "content_hash": card["_hash"],
                         "provider": "StockIT trained model"})

    def runlog_src(self) -> int | None:
        if self.process is None:
            return None
        h = hashlib.sha256(json.dumps(self.process, sort_keys=True, default=str).encode()).hexdigest()
        return self.ref({"source_type": "run_log", "title": f"StockIT Supervisor step log{f', task #{self.task_id}' if self.task_id else ''}",
                         "url": None, "retrieved_at": self.generated_at.isoformat(), "content_hash": h, "provider": "StockIT"})

    def why(self, agent: str, default: str = "it did not run") -> str:
        return self.failures.get(agent) or default


def _all(out: dict | None, source_type: str) -> list[dict]:
    return [s for s in (out or {}).get("sources", []) if s.get("source_type") == source_type]


def _first(out: dict | None, source_type: str) -> dict | None:
    found = _all(out, source_type)
    return found[0] if found else None


def _signed(v: float | None) -> str:
    return "n/a" if v is None else f"{v * 100:+.1f}%"


def _label(v: str | None) -> str:
    return (v or "n/a").replace("_", " ")


def _trim(text: str | None, limit: int = 600) -> str | None:
    if not text:
        return None
    t = " ".join(text.split())
    if len(t) <= limit:
        return t
    cut = t[:limit]
    stop = cut.rfind(". ")
    return (cut[: stop + 1] if stop > limit * 0.5 else cut.rsplit(" ", 1)[0] + " ...")


# ====================================================================== 1. company overview
def overview_section(rb: RB) -> tuple[ReportSection, dict[str, Any]]:
    """Always built, from the market-data profile (and the price data), whether or not fundamentals were requested."""
    tickers = [c["ticker"] for c in (rb.process or {}).get("companies", [])] if rb.mode == "comparison" else []
    tickers = tickers or [rb.ticker]
    companies: list[dict[str, Any]] = []
    for t in tickers:
        md = rb.market_for(t)
        prof = (md or {}).get("profile") or {}
        fm = (rb.fundamental or {}).get("metrics", {}) if t == rb.ticker else {}
        tm = ((rb.technical or {}).get("analysis") or {}).get("trend", {}) if t == rb.ticker else {}
        s = (md or {}).get("summary", {})
        cur = prof.get("currency") or (md or {}).get("currency") or s.get("currency")
        mk = MARKET_LABELS.get(Market(rb.market), rb.market) if rb.market in Market._value2member_map_ else rb.market
        hi, lo, hl_basis = prof.get("high_52w"), prof.get("low_52w"), "fact"
        if hi is None and tm.get("high_52w") is not None:
            hi, lo, hl_basis = tm.get("high_52w"), tm.get("low_52w"), "calculated"
        companies.append({
            "ticker": t, "available": bool(md or prof), "profile_error": (md or {}).get("profile_error"),
            "fields": {
                "name": prof.get("name") or (rb.name if t == rb.ticker else None) or t,
                "ticker": t,
                "exchange": (f"{prof['exchange']} ({mk})" if prof.get("exchange") else mk),
                "sector": prof.get("sector") or fm.get("sector"),
                "industry": prof.get("industry") or fm.get("industry"),
                "country": prof.get("country"),
                "website": prof.get("website"),
                "employees": f"{prof['employees']:,}" if prof.get("employees") else None,
                "currency": cur,
                "market_cap": f"{_big(prof['market_cap'])} {cur or ''}".strip() if prof.get("market_cap") else None,
            },
            "description": _trim(prof.get("description")),
            "price": {"last_close": s.get("last_close"), "last_date": s.get("last_date"), "first_date": s.get("first_date"),
                      "period_return": s.get("period_return"), "currency": cur, "high_52w": hi, "low_52w": lo, "high_low_basis": hl_basis},
            "refs": {"profile": rb.profile_src(t), "price": rb.price_src(t)},
        })
    labels = [("name", "Company name"), ("ticker", "Ticker"), ("exchange", "Exchange / market"), ("sector", "Sector"),
              ("industry", "Industry"), ("country", "Country"), ("website", "Website"), ("employees", "Employees"),
              ("currency", "Trading currency"), ("market_cap", "Market capitalisation")]
    blocks: list[ContentBlock] = []
    if not any(c["available"] for c in companies):
        sec = ReportSection(id="overview", title="Company overview", status="unavailable", role="always",
                            reason=f"No company profile or price data was retrieved ({rb.why('market_data', 'market data unavailable')}).")
        return sec, {"companies": companies}
    multi = len(companies) > 1
    prof_refs = [c["refs"]["profile"] or c["refs"]["price"] for c in companies]
    if multi:
        rows = [[lab] + [c["fields"][k] or NOT_PROVIDED for c in companies] for k, lab in labels]
        blocks.append(B("fact", table(["Field"] + [c["ticker"] for c in companies], rows), prof_refs, heading="Profile"))
    else:
        c = companies[0]
        rows = [[lab, c["fields"][k] or NOT_PROVIDED] for k, lab in labels]
        blocks.append(B("fact", table(["Field", "Value"], rows), prof_refs, heading="Profile"))
    for c in companies:
        if c["profile_error"]:
            rb.missing.append(f"Company profile for {c['ticker']} could not be retrieved ({c['profile_error']}); its overview fields show '{NOT_PROVIDED}'.")
        if c["description"]:
            blocks.append(B("fact", f"{('**' + c['ticker'] + ':** ') if multi else ''}{c['description']}", [c["refs"]["profile"]],
                            heading="Business description (from the provider's company profile, shortened)" if c is companies[0] or not blocks[-1].heading else None))
    price_rows, calc_rows, prefs, crefs = [], [], [], []
    for c in companies:
        p = c["price"]
        if p["last_close"] is None:
            price_rows.append([c["ticker"], NOT_PROVIDED, NOT_PROVIDED])
            continue
        price_rows.append([c["ticker"], f"{_num(p['last_close'])} {p['currency'] or ''}".strip(), p["last_date"] or NOT_PROVIDED])
        prefs.append(c["refs"]["price"])
        hl = (f"{_num(p['high_52w'])} / {_num(p['low_52w'])}" if p["high_52w"] is not None else NOT_PROVIDED)
        calc_rows.append([c["ticker"], f"{_signed(p['period_return'])} ({p['first_date']} to {p['last_date']})", hl])
        crefs.append(c["refs"]["price"])
        if p["high_low_basis"] == "fact" and p["high_52w"] is not None:
            prefs.append(c["refs"]["profile"])
    blocks.append(B("fact", table(["Company", "Last close", "Date"], price_rows), prefs, heading="Price snapshot"))
    period = PERIOD_LABELS.get(AnalysisPeriod(rb.period), rb.period) if rb.period in AnalysisPeriod._value2member_map_ else rb.period
    basis = {c["price"]["high_low_basis"] for c in companies}
    blocks.append(B("calculated", [f"Period return over the analysis period ({period}) is calculated from the first and last close. "
                                   + ("The 52-week high / low comes from the provider's profile (intraday)." if basis == {"fact"} and any(c["price"]["high_52w"] is not None for c in companies)
                                      else "The 52-week high / low is the provider's figure where given, else calculated from daily closes; "
                                           f"'{NOT_PROVIDED}' where neither is available."),
                                   ""] + table(["Company", "Period return", "52-week high / low"], calc_rows), crefs))
    return ReportSection(id="overview", title="Company overview", status="present", role="always", blocks=blocks), {"companies": companies}


# ====================================================================== 2. fundamental
def fundamental_section(rb: RB, supporting: bool = False) -> ReportSection:
    f = rb.fundamental
    sec = ReportSection(id="fundamental", title="Fundamental analysis", status="present", role=rb.role("fundamental"))
    if not f:
        sec.status, sec.reason = "unavailable", f"Fundamental analysis unavailable: {rb.why('fundamental_analysis', 'unknown error')}"
        rb.missing.append("Fundamental analysis could not be completed; no financial statement figures are used.")
        return sec
    m, i, val = f["metrics"], f["interpretation"], f["metrics"]["valuation"]
    st = rb.stmt_src()
    prof = rb.profile_src()
    sm = m.get("stability_model")
    for g in i.get("data_gaps", []):
        rb.gaps.append((f"Fundamental: {g}", [st]))
    for issue in m.get("issues", []):
        rb.issues.append((f"Financial statements ({issue['severity']}): {issue['message']}", [st]))
    if f.get("ungrounded_numbers"):
        rb.gaps.append(("The fundamental explanation contains numbers that do not match any calculated metric: "
                        + ", ".join(f["ungrounded_numbers"]) + ". Rely on the tables.", [st]))
    if supporting:
        sec.reason = "Supporting: this ran because the risk analysis reads it. Only its headline result is shown."
        sec.blocks.append(B("interpretation", f"Overall {_label(i['overall_assessment'])} (confidence {i['confidence']})"
                            + (f"; stability model {sm['display']}" if sm and sm.get("available") else "") + f". {i['summary']}", [st]))
        return sec
    years = m["years"][-4:]
    if years:
        spec = [("Revenue", "revenue", _big), ("Net income", "net_income", _big), ("Revenue growth", "revenue_growth", _pct),
                ("Net income growth", "net_income_growth", _pct), ("Gross margin", "gross_margin", _pct),
                ("Operating margin", "operating_margin", _pct), ("Net margin", "net_margin", _pct), ("ROE", "roe", _pct),
                ("ROA", "roa", _pct), ("Debt-to-equity", "debt_to_equity", _x), ("Current ratio", "current_ratio", _x),
                ("Interest coverage", "interest_coverage", _x), ("EPS", "eps", _num), ("Free cash flow", "free_cash_flow", _big)]
        rows = [[lab] + [fmt(y.get(k)) for y in years] for lab, k, fmt in spec]
        sec.blocks.append(B("calculated", [f"Ratios computed from the reported annual statements ({m.get('currency') or 'currency n/a'}); "
                                           f"latest fiscal year {m.get('latest_period') or 'n/a'}.", ""]
                            + table(["Metric"] + [f"FY {y['period_end']}" for y in years], rows), [st], heading="Ratios by fiscal year"))
    gr = m.get("growth") or {}
    sec.blocks.append(B("calculated", f"Revenue growth (latest year) {_pct(gr.get('revenue_growth_latest'))}, net income growth "
                        f"{_pct(gr.get('net_income_growth_latest'))}; compound annual growth over {gr.get('years_covered', 0)} fiscal years: "
                        f"revenue {_pct(gr.get('revenue_cagr'))}, net income {_pct(gr.get('net_income_cagr'))}.", [st], heading="Growth"))
    sec.blocks.append(B("interpretation", f"Revenue trend: {_label(gr.get('revenue_trend'))}; earnings trend: {_label(gr.get('earnings_trend'))} "
                        "(rule: direction of the year-on-year changes).", [st]))
    na = f"not available ({val['unavailable_reason']})" if val.get("unavailable_reason") else "n/a"
    vlines = [f"- **P/E:** {_x(val['pe_ratio']) if val.get('pe_ratio') is not None else na}",
              f"- **P/B:** {_x(val['pb_ratio']) if val.get('pb_ratio') is not None else na}",
              f"- **Market cap:** {_big(val.get('market_cap'))} {val.get('price_currency') or ''}".rstrip(),
              f"- **EPS basis:** {val.get('eps_basis') or 'n/a'}"]
    if val.get("basis"):
        vlines.append(f"- **Basis:** {val['basis']}")  # "Calculated - converted at 1 USD = 85.20 INR (Yahoo Finance, date)"
    sec.blocks.append(B("calculated", vlines, [st, prof, *(rb.fx_srcs() if val.get("fx_rate") else [])], heading="Valuation"))
    pc = f.get("peer_comparison")
    if pc and pc.get("peers"):
        rows = []
        for c in pc["comparisons"]:
            fmt = _x if c["metric"] in ("pe_ratio", "pb_ratio", "debt_to_equity") else _pct
            rows.append([METRIC_NAMES.get(c["metric"], c["metric"]), fmt(c["company_value"]), fmt(c["peer_median"]),
                         c.get("peers_with_data", "n/a"), _label(c["position"])])
        notes = [f"- {p['ticker']}: P/E and P/B {p['valuation_basis'].replace('Calculated - ', '')}." for p in pc["peers"] if p.get("valuation_basis")]
        notes += [f"- {p['ticker']}: P/E and P/B not available ({p['valuation_unavailable']})." for p in pc["peers"] if p.get("valuation_unavailable")]
        sec.blocks.append(B("calculated", [f"Peers: {', '.join(p['ticker'] + ' (' + p['name'] + ')' for p in pc['peers'])}. {pc['note']}", ""]
                            + table(["Metric", rb.ticker, "Peer median", "Peers with data", "Position"], rows) + ([""] + notes if notes else []),
                            [st, *rb.peer_srcs(), *rb.fx_srcs()], heading="Peer comparison"))
    else:
        sec.blocks.append(B("fact", "No peer data was available for a comparison.", [st], heading="Peer comparison"))
    if sm and sm.get("available"):
        sec.blocks.append(B("interpretation", f"Financial stability model (machine learning): {sm['display']} - distress-risk score "
                            f"{sm['risk_probability'] * 100:.0f}% (flagged at {sm['threshold'] * 100:.0f}%). Model: {sm['model']['algorithm']}. "
                            "Indicative only; see Data limitations for its accuracy and training data.", [st, rb.model_src("stability")],
                            heading="Stability model"))
    elif sm:
        sec.blocks.append(B("fact", f"Financial stability model not applied: {sm.get('reason')}.", [st], heading="Stability model"))
    if m.get("issues"):
        sec.blocks.append(B("calculated", [f"- {x['field']} ({x['severity']}): {x['message']}" for x in m["issues"]], [st], heading="Data issues"))
    else:
        sec.blocks.append(B("calculated", "No data issues were found in the reported statements.", [st], heading="Data issues"))
    paras = [f"**{t}.** {i[k]}" for t, k in (("Summary", "summary"), ("Revenue and earnings", "revenue_and_earnings"),
                                              ("Profitability", "profitability"), ("Financial stability", "financial_stability"),
                                              ("Valuation", "valuation"), ("Historical performance", "historical_performance"),
                                              ("Peer comparison", "peer_comparison"))]
    sec.blocks.append(B("interpretation", "\n\n".join(paras), [st, prof], heading=f"Interpretation (generated by {f.get('generated_by', 'rule-based')})"))
    sw = []
    if i.get("strengths"):
        sw += ["**Strengths**", ""] + [f"- {s}" for s in i["strengths"]] + [""]
    if i.get("concerns"):
        sw += ["**Concerns**", ""] + [f"- {s}" for s in i["concerns"]] + [""]
    sw.append(f"**Overall assessment:** {_label(i['overall_assessment'])} (confidence: {i['confidence']})")
    sec.blocks.append(B("interpretation", sw, [st]))
    return sec


# ====================================================================== 3. technical
def technical_section(rb: RB, supporting: bool = False) -> ReportSection:
    t = rb.technical
    sec = ReportSection(id="technical", title="Technical analysis", status="present", role=rb.role("technical"))
    if not t:
        sec.status, sec.reason = "unavailable", f"Technical analysis unavailable: {rb.why('technical_analysis', 'unknown error')}"
        rb.missing.append("Technical analysis could not be completed; no indicators are used.")
        return sec
    a, ti = t["analysis"], t["interpretation"]
    L, T = a["latest"], a["trend"]
    p = rb.price_src()
    ml = a.get("ml_trend")
    for g in ti.get("data_gaps", []):
        rb.gaps.append((f"Technical: {g}", [p]))
    if t.get("ungrounded_numbers"):
        rb.gaps.append(("The technical explanation contains numbers that do not match any calculated value: "
                        + ", ".join(t["ungrounded_numbers"]) + ". Rely on the tables.", [p]))
    if supporting:
        sec.reason = "Supporting: this ran because the risk analysis reads it. Only its headline result is shown."
        sec.blocks.append(B("interpretation", f"Overall signal {_label(ti['overall_signal'])} (confidence {ti['confidence']}); RSI (14) "
                            f"{_num(L['rsi_14'], 1)}" + (f"; 20-day trend {ml['display']}" if ml else "") + f". {ti['summary']}",
                            [p, rb.model_src("trend") if ml else None]))
        return sec
    sec.blocks.append(B("fact", f"Daily closing prices from {a['analysis_start']} to {a['analysis_end']} ({a['bars_in_window']} trading days; "
                        f"indicators warmed up on {a['bars_total']} days of history).", [p], heading="Data window"))
    sec.blocks.append(B("calculated", table(["Indicator", "Value"], [
        ["Close", _num(L["close"])],
        ["SMA 20 / 50 / 200", f"{_num(L['sma_20'])} / {_num(L['sma_50'])} / {_num(L['sma_200'])}"],
        ["EMA 12 / 26", f"{_num(L['ema_12'])} / {_num(L['ema_26'])}"],
        ["RSI (14)", _num(L["rsi_14"], 1)],
        ["MACD / signal / histogram", f"{_num(L['macd'], 3)} / {_num(L['macd_signal'], 3)} / {_num(L['macd_hist'], 3)}"],
        ["Volatility, 20-day (annualised)", _pct(L["volatility_20d"])],
        [f"Volatility, annualised ({tech_window(a)})", _pct(T["period_volatility"])],
        [f"Period return ({tech_window(a)})", _pct(T["period_return"])],
        ["Trend line (annualised) / R²", f"{_pct(T['annualized_trend'])} / {_num(T['trend_r2'])}"],
        [f"Max drawdown ({tech_window(a)})", _pct(T["max_drawdown"])],
        ["52-week high / low (closes)", f"{_num(T['high_52w'])} / {_num(T['low_52w'])}"],
    ]), [p], heading="Indicators (latest)"))
    sec.blocks.append(B("calculated", table(["Condition", "Status", "Suggests"],
                                            [[c["name"], _label(c["status"]), c["signal"]] for c in a["conditions"]]), [p],
                        heading="Predefined conditions"))
    sig = a["signals"]
    sec.blocks.append(B("calculated", f"{len(sig['bullish'])} bullish, {len(sig['bearish'])} bearish and {len(sig.get('neutral', []))} neutral "
                        "conditions are met.", [p], heading="Signal summary"))
    sec.blocks.append(B("interpretation", f"Overall technical signal: {_label(ti['overall_signal'])} (confidence: {ti['confidence']}); "
                        f"rule: the balance of the bullish and bearish conditions above.", [p]))
    if ml:
        sec.blocks.append(B("interpretation", f"Trend model (machine learning): {ml['display']} over the last {ml['window_days']} trading days "
                            f"({ml['confidence'] * 100:.0f}% confidence). Model: {ml['model']['algorithm']}; it describes the current trend, "
                            "it is not a forecast.", [p, rb.model_src("trend")], heading="ML trend"))
    else:
        sec.blocks.append(B("fact", "The trend model was not applied (not enough history for its features).", [p], heading="ML trend"))
    paras = [f"**{title}.** {ti[k]}" for title, k in (("Summary", "summary"), ("Trend", "trend"), ("Moving averages", "moving_averages"),
                                                      ("Momentum", "momentum"), ("Volatility", "volatility"), ("Conditions", "conditions_summary"))]
    sec.blocks.append(B("interpretation", "\n\n".join(paras), [p], heading=f"Interpretation (generated by {t.get('generated_by', 'rule-based')})"))
    return sec


# ====================================================================== 4. news
def news_section(rb: RB, supporting: bool = False) -> ReportSection:
    n = rb.news
    sec = ReportSection(id="news", title="News and sentiment", status="present", role=rb.role("news"))
    if n is None:
        sec.status, sec.reason = "unavailable", f"News analysis unavailable: {rb.why('news_analysis', 'unknown error')}"
        rb.missing.append("News analysis could not be completed; no news was used.")
        return sec
    refs = rb.news_item_refs()
    for g in n.get("data_gaps", []):
        rb.gaps.append((f"News: {g}", refs[:1] or [rb.price_src()]))
    items = n["items"]
    if not items:
        sec.blocks.append(B("fact", f"No recent news found on Yahoo Finance for {rb.ticker}, so there is no sentiment reading "
                            f"({n.get('retrieved_count', 0)} item(s) retrieved, {n.get('removed_count', 0)} removed as duplicates or not about this stock).",
                            [rb.profile_src() or rb.price_src()]))
        sec.blocks += _also_mentions(rb, n)
        return sec
    ov = n["overall"]
    if n.get("sentiment_method") == "trained model":
        rb.model_src("sentiment")
    if supporting:
        sec.reason = "Supporting: this ran because the risk analysis reads it. Only its headline result is shown."
        sec.blocks.append(B("interpretation", f"Overall {ov['label']} - {ov['positive']} positive, {ov['negative']} negative and {ov['neutral']} "
                            f"neutral of {ov['total']} items ({ov['date_range']}).", refs))
        return sec
    sec.blocks.append(B("calculated", f"{ov['positive']} positive, {ov['negative']} negative and {ov['neutral']} neutral of {ov['total']} items; "
                        f"{ov['date_range']}. {n.get('retrieved_count', ov['total'])} item(s) retrieved, {n.get('removed_count', 0)} removed as "
                        "duplicates or not about this stock.", refs, heading="Overall sentiment"))
    sec.blocks.append(B("interpretation", f"overall reading: {ov['label']} (sentiment method: {n.get('sentiment_method', 'lexicon')}; "
                        f"{n.get('sentiment_model', '')}).", refs + ([rb.model_src("sentiment")] if n.get("sentiment_method") == "trained model" else [])))
    if n["event_summaries"]:
        lines = []
        for e in n["event_summaries"]:
            pub = f" - {e['latest_publisher']}" if e.get("latest_publisher") else ""
            links = "; ".join(f"{_fmt_day(s['published_at'])} {s['url']}" for s in e["sources"] if s.get("url"))
            cite = rb.tok(*[_news_dict(rb, s) for s in e["sources"]])
            lines.append(f"- **{e['label']}** - {e['item_count']} item{'s' if e['item_count'] != 1 else ''} ({e['date_range']}). "
                         f"From the source: {e['key_sentence']}{pub}. _Why it may matter to investors: {e['why_it_matters']}_"
                         + (f" Sources: {links}" if links else "") + f" {cite}")
        sec.blocks.append(B("interpretation", lines, [], heading="Key events (automated grouping of the items below)"))
    if not n.get("announcements"):
        sec.blocks.append(B("fact", "No official company announcements in the retrieved news.", refs[:1], heading="Official announcements (press releases issued by the company)"))
    else:
        lines = []
        for an in n["announcements"]:
            it = an["item"]
            c = rb.tok(_news_dict(rb, it))
            figs = _figure_text(an.get("figures"))
            tags = [an["sentiment"]["label"]] + ([an["event"].replace("_", " ")] if an.get("event") else [])
            lines.append(f"- [{(it['published_at'] or '')[:10] or 'date n/a'}] {it['title']} - {it['publisher'] or 'unknown publisher'} "
                         f"{_link(it['url'])} {c}")
            lines.append(f"  Summary from the release: {an['summary']}" + (f" Key figures (calculated): {figs}." if figs else "")
                         + f" **Automated interpretation:** {' · '.join(tags)}. _Why it may matter: {an['why_it_matters']}_")
        sec.blocks.append(B("fact", lines, [], heading="Official announcements (press releases issued by the company)"))
    lines = []
    for i in sorted(items, key=lambda x: x["published_at"] or "0000", reverse=True):
        tags = [i["sentiment"]["label"], *[e.replace("_", " ") for e in i["events"]]]
        if i["content_type"] == "press_release":
            tags.append("official press release")
        elif i["content_type"] == "third_party_release":
            tags.append("third-party release")
        if i["uncertain"]:
            tags.append("unconfirmed")
        figs = _figure_text(i.get("figures"))
        if figs:
            tags.append(f"figures: {figs}")
        lines.append(f"- [{(i['published_at'] or '')[:10] or 'date n/a'}] {i['title']} - {i['publisher'] or 'unknown publisher'} "
                     f"{_link(i['url'])} \u00b7 " + " \u00b7 ".join(tags) + f" {rb.tok(_news_dict(rb, i))}")
    sec.blocks.append(B("fact", ["Headline, publisher, link and date are facts from the source; the tags after the first \u00b7 (sentiment, "
                                 "events, unconfirmed) are automated interpretation.", ""] + lines, [],
                        heading="Recent news and press releases"))
    if n["conflicts"] or n.get("uncertain_count"):
        lines = []
        for c in n["conflicts"]:
            refs_ = "; ".join(f"{_fmt_day(x['published_at'])} {x['url'] or 'no link given'}" for x in c.get("items", []))
            lines.append(f"- **Conflict:** {c['description']}" + (f" Sources: {refs_}" if refs_ else "")
                         + f" {rb.tok(*[_news_dict(rb, x) for x in c.get('items', [])])}")
        for u in n.get("uncertain_items", []):
            phrases = next((i["uncertain_phrases"] for i in items if i["id"] == u["id"]), [])
            lines.append(f"- **Unconfirmed:** {u['title']} (uses: {', '.join(phrases)}; {_fmt_day(u['published_at'])}, "
                         f"{u['publisher'] or 'unknown'}) {_link(u['url'])} {rb.tok(_news_dict(rb, u))}")
        sec.blocks.append(B("interpretation", lines, [], heading="Conflicting or unconfirmed reports"))
    sec.blocks += _also_mentions(rb, n)
    return sec


def _news_dict(rb: RB, item: dict) -> dict | None:
    i = rb.news_src(item.get("url"), item.get("title"), item.get("published_at"), item.get("content_type", "news"))
    return rb.pool[i - 1] if i is not None else None


def _link(url: str | None) -> str:
    return f"({url})" if url else "(no link given)"


def _also_mentions(rb: RB, n: dict) -> list[ContentBlock]:
    items = n.get("also_mentions") or []
    if not items:
        return []
    lines = [f"- [{(i['published_at'] or '')[:10] or 'date n/a'}] {i['title']} - {i['publisher'] or 'unknown publisher'} {_link(i['url'])} "
             f"{rb.tok(_news_dict(rb, i))}" for i in items]
    return [B("fact", lines, [], heading=f"Also mentions {n.get('subject') or 'the stock'} (not counted in sentiment, events or conflicts)")]


# ====================================================================== 5. risk
def risk_section(rb: RB) -> ReportSection:
    r = rb.risk
    sec = ReportSection(id="risk", title="Risk assessment", status="present", role=rb.role("risk"))
    if r is None:
        sec.status, sec.reason = "unavailable", f"Risk analysis unavailable: {rb.why('risk_analysis', 'unknown error')}"
        rb.missing.append("The risk analysis could not be completed, so no risk level is given.")
        return sec
    cur = r.get("currency") or ""
    p, bn, st = rb.price_src(), rb.bench_src(), rb.stmt_src()
    ov, rel, vol, dd = r["overall_risk"], r["reliability"], r["volatility"], r["drawdown"]
    sec.blocks.append(B("interpretation", f"overall risk level: **{ov['level']}** ({ov['total_points']} of {ov['max_points']} points). "
                        f"Bands: {'; '.join(ov['level_table'])}.", [p, bn, st], heading="Overall risk"))
    sec.blocks.append(B("calculated", table(["Factor", "Points", "Max", "Reason"], [[x["factor"], x["points"], x["max_points"], x["reason"]] for x in ov["rows"]]),
                        [p, bn, st]))
    sec.blocks.append(B("interpretation", f"research reliability: **{rel['level']}** ({plural(rel['penalty'], 'penalty point')}). "
                        f"Bands: {'; '.join(rel['level_table'])}.", [p, st], heading="Research reliability"))
    sec.blocks.append(B("calculated", table(["Factor", "Penalty", "Max", "Reason"], [[x["factor"], x["points"], x["max_points"], x["reason"]] for x in rel["rows"]]),
                        [p, st]))
    if r.get("top_risks"):
        sec.blocks.append(B("interpretation", [f"- **{t['title']}** ({t['severity']}): {t['detail']}" for t in r["top_risks"]], [p, bn, st], heading="Top risks"))
    # 1 volatility
    b = vol["benchmark"]
    sec.blocks.append(B("fact", f"Data used: {vol['period_used']}.", [p], heading="Volatility"))
    sec.blocks.append(B("calculated", f"Annualised volatility 20-day {_pct(vol['vol_20d'])}, 60-day {_pct(vol['vol_60d'])}, 1-year {_pct(vol['vol_1y'])} ({VOL_1Y}); "
                        f"downside deviation (1-year) {_pct(vol['downside_deviation_1y'])}; one-day historical VaR 95% {_pct(vol['var_95_1d'])} "
                        f"(the 5th-percentile daily return over the last {vol['var_window_days']} days).", [p]))
    sec.blocks.append(B("interpretation", f"Volatility level {vol['level']} (based on {vol['level_basis']}; cut-offs: "
                        + ", ".join(f"{c['level']} below {c['upper'] * 100:.0f}%" if c["upper"] else f"{c['level']} above" for c in vol["cutoffs"]) + ").", [p]))
    if b["status"] == "available":
        ratio = f"{b['vol_ratio']:.2f} times as volatile as the {b['name']}" if b.get("vol_ratio") else "volatility ratio n/a"
        sec.blocks.append(B("calculated", f"Against the {b['name']}: beta {_num(b['beta'])}, correlation {_num(b['correlation'])}, index 1-year volatility "
                            f"{_pct(b['benchmark_vol_1y'])}; the stock was {ratio} ({b['aligned_days']} matching trading days, "
                            f"{b.get('aligned_start') or 'n/a'} to {b.get('aligned_end') or 'n/a'})." + (f" Note: {b['note']}." if b.get("note") else ""), [p, bn]))
    else:
        sec.blocks.append(B("fact", f"Index comparison unavailable: {b.get('reason')}.", [p]))
    # 2 drawdown
    w = dd["worst"]
    if w:
        rec = (f"recovered on {w['recovery_date']} ({w['days_to_recover']} days after the trough)" if w["recovered"] else "not yet recovered")
        txt = (f"Maximum drawdown {_pct(dd['max_drawdown'])} ({dd_window(dd)}): peak {w['peak_date']} at {_num(w['peak_price'])} {cur}, trough {w['trough_date']} at "
               f"{_num(w['trough_price'])} {cur} ({w['days_peak_to_trough']} days), {rec}.")
    else:
        txt = f"Maximum drawdown {_pct(dd['max_drawdown'])} ({dd_window(dd)}); no fall of 2% or more from a peak in the period ({dd['period_used']})."
    txt += f" The last close is {_pct(dd['current_drawdown_from_1y_high'])} from its 1-year high of {_num(dd['high_1y_price'])} {cur} on {dd.get('high_1y_date') or 'n/a'}."
    lines = [txt]
    if dd["top"]:
        lines += [""] + table(["Rank", "Depth", "Peak", "Trough", "Recovered"],
                              [[k + 1, _pct(e["depth"]), e["peak_date"], e["trough_date"], e["recovery_date"] or "not yet recovered"] for k, e in enumerate(dd["top"])])
    sec.blocks.append(B("calculated", lines, [p], heading="Drawdown"))
    # 3 financial risks
    fin = r["financial_risks"]
    status = {"flagged": "FLAGGED", "ok": "ok", "not_checked": "not checked", "not_applicable": "not applicable"}
    sec.blocks.append(B("calculated", table(["Check", "Result", "Value", "Severity", "Period"], [
        [c["name"], status[c["status"]], c.get("value_text") or "n/a", c["severity"] if c["status"] in ("flagged", "ok") else "-", c.get("period") or "-"]
        for c in fin]), [st or p], heading="Financial risks (rule checks on reported statements)"))
    expl = [f"- **{c['name']} ({c['severity']}):** {c['explanation']} Threshold: {c['threshold']}." for c in fin if c["status"] == "flagged"]
    expl += [f"- {c['name']}: {c['explanation']}" for c in fin if c["status"] in ("not_checked", "not_applicable")]
    if expl:
        sec.blocks.append(B("interpretation", expl, [st or p]))
    # 4 sector
    sr = r["sector_risks"]
    sec.blocks.append(B("interpretation", [f"{sr['label']} (matched on {sr['matched_on']}).", ""] + [f"- {x}" for x in sr["risks"]],
                        [rb.profile_src() or p], heading=f"Sector risks - {sr['sector_label']}"))
    # 5 peers
    peers = r["peer_comparison"]
    if peers:
        sec.blocks.append(B("calculated", table(["Metric", "Company", "Peer median", "Peers", "Flagged"], [
            [x["metric"], _num(x["company_value"]), _num(x["peer_median"]), x["peers_with_data"], "yes" if x["flagged"] else "no"] for x in peers])
            + [""] + [f"- {x['note']}" for x in peers], [p, *rb.peer_srcs()], heading="Peer risk comparison"))
    else:
        sec.blocks.append(B("fact", "No peer data was available for a risk comparison.", [p], heading="Peer risk comparison"))
    # 6 scenarios
    sc = r["scenarios"]
    if sc["bands"]:
        rows = [["Bear (10th percentile)"] + [f"{_pct(x['bear_return'])} ({_num(x['bear_price'])})" for x in sc["bands"]],
                ["Base (median)"] + [f"{_pct(x['base_return'])} ({_num(x['base_price'])})" for x in sc["bands"]],
                ["Bull (90th percentile)"] + [f"{_pct(x['bull_return'])} ({_num(x['bull_price'])})" for x in sc["bands"]]]
        sec.blocks.append(B("calculated", [f"{sc['note']}", ""] + table(["Scenario"] + [f"{x['horizon']} (return, price {cur})" for x in sc["bands"]], rows)
                            + ["", f"From the stock's own rolling returns, {sc['bands'][0]['sample_period']} ({sc['bands'][0]['samples']} windows); prices "
                                   f"are applied to the last close of {_num(sc['last_close'])} {cur} on {sc['last_date']}."], [p],
                            heading="Scenarios (historical ranges, not forecasts)"))
    else:
        sec.blocks.append(B("fact", f"Scenario ranges unavailable: {sc.get('unavailable_reason')}.", [p], heading="Scenarios (historical ranges, not forecasts)"))
    if sc["stress_tests"]:
        sec.blocks.append(B("calculated", [f"- **{s['name']}:** " + (f"{_pct(s['move'])}, price {_num(s['price'])} {cur}. {s['explanation']}" if s["status"] == "computed"
                                                                    else f"not computed. {s['explanation']}") for s in sc["stress_tests"]], [p, bn],
                            heading="Stress tests (illustrative)"))
    if sc["triggers"]:
        sec.blocks.append(B("interpretation", [f"- {x}" for x in sc["triggers"]], [p, st], heading="What could change this"))
    for x in r["data_issues"]:
        rb.issues.append((f"Risk data ({x['severity']}): {x['what']} - {x['detail']}. Effect: {x['effect']}.", [p, bn]))
    for u in r["uncertainty"]:
        rb.gaps.append((f"Uncertainty: {u}", [p]))
    for x in r["limitations"]:
        rb.gaps.append((f"Limitation: {x}", [p]))
    return sec


# ====================================================================== 6. conflicting findings
AGENT_SRC = {"technical": "price", "technical_analysis": "price", "fundamental": "stmt", "fundamental_analysis": "stmt",
             "news": "news", "news_analysis": "news", "market_data": "price", "risk": "price", "risk_analysis": "price"}


def _agent_refs(rb: RB, agent: str) -> list[int | None]:
    kind = AGENT_SRC.get(agent.lower().split(" ")[0], "price")
    if kind == "stmt":
        return [rb.stmt_src() or rb.price_src()]
    if kind == "news":
        return rb.news_item_refs() or [rb.price_src()]
    return [rb.price_src()]


def conflicts_section(rb: RB) -> ReportSection:
    sec = ReportSection(id="conflicts", title="Conflicting findings", status="present", role=rb.role("risk"))
    sup = rb.supervisor_conflicts or []
    risk_shown = rb.requested("risk")
    if not risk_shown and not sup:
        sec.status, sec.reason = "not_requested", NOT_REQUESTED
        if rb.mode != "comparison" and rb.role("risk") == "not_needed":
            sec.reason = NOT_REQUESTED + " Disagreements between agents are checked by the risk analysis."
        return sec
    r = rb.risk if risk_shown else None
    if risk_shown and r is None:
        rb.missing.append("The risk analysis could not be completed, so disagreements between agents were not checked.")
        if not sup:
            sec.status, sec.reason = "unavailable", f"The cross-check between agents is unavailable: {rb.why('risk_analysis', 'risk analysis did not run')}."
            return sec
        sec.reason = f"The risk agent's cross-check is unavailable ({rb.why('risk_analysis', 'risk analysis did not run')}); only the Supervisor's checks are shown."
    lines: list[str] = []
    refs: list[int | None] = []
    if r is not None:
        rep = r["conflicts"]
        n = len(rep["conflicts"])
        head = (f"{disagreement_text(n, len(sup))}; each is listed with both sides." if n or sup else rep["summary"])
        sec.blocks.append(B("interpretation", head, [rb.price_src(), rb.stmt_src()]))
        for c in rep["conflicts"]:
            first, second = c["first"], c.get("second")
            cref = _agent_refs(rb, first["agent"]) + (_agent_refs(rb, second["agent"]) if second else [])
            refs += cref
            lines.append(f"- **{c['severity'].upper()} - {c['kind'].replace('_', ' ')}** (found by: Risk agent). {first['agent']} ({first['stance']}): "
                         f"{first['statement']}" + (f" **versus** {second['agent']} ({second['stance']}): {second['statement']}." if second else ".")
                         + f" Why it matters: {c['why_it_matters']}")
    for c in sup:
        refs.append(rb.runlog_src() or rb.price_src())
        lines.append(f"- **{c['severity'].upper()} - {c['kind'].replace('_', ' ')}** (found by: Supervisor). {c['summary']} Why it matters: {c['why_it_matters']}")
    if lines:
        sec.blocks.append(B("interpretation", lines, refs or [rb.price_src()], heading="Disagreements"))
    elif r is not None:
        sec.blocks.append(B("interpretation", "No disagreements were found between the findings.", [rb.price_src()], heading="Disagreements"))
    if r is not None and r["conflicts"]["signals"]:
        sig_refs = [x for s in r["conflicts"]["signals"] for x in _agent_refs(rb, s["agent"])]
        sec.blocks.append(B("interpretation", ["Each agent's finding as the risk agent read it (quoted numbers are facts from that agent's sources; the "
                                               "positive / negative stance is an automated interpretation):", ""]
                            + [f"- {s['agent']} - {s['stance']}: {s['statement']}" for s in r["conflicts"]["signals"]], sig_refs, heading="Findings compared"))
    return sec


# ====================================================================== comparison
def comparison_section(rb: RB) -> ReportSection:
    cmp = rb.comparison
    sec = ReportSection(id="comparison", title="Comparison", status="present", role="requested")
    if cmp is None:
        sec.status, sec.reason = "unavailable", f"The comparison is unavailable: {rb.why('comparison_agent', 'it did not run')}"
        rb.missing.append("The comparison could not be completed.")
        return sec
    cols = cmp["companies"]
    prefs = [rb.price_src(c["ticker"]) for c in cols]
    other = [rb.ref(s) for s in cmp.get("sources", []) if s.get("source_type") != "price_history"]
    heads = [c["ticker"] + ("" if c["status"] == "ok" else " (unavailable)") for c in cols]
    sec.blocks.append(B("calculated", f"Measured over {cmp['period']} (volatility over 1 year), as of {cmp['as_of'] or 'the latest trading day'}; every number "
                        "comes from each company's own retrieved data. Nothing is ranked and nothing here is advice.", prefs))
    for g in cmp["groups"]:
        rows = [x for x in cmp["rows"] if x["group"] == g["key"] and any(v is not None for v in x["values"].values())]
        if not rows:
            continue
        label: Label = "interpretation" if g["key"] == "risk_agent" else "calculated"
        sec.blocks.append(B(label, table(["Measure", *heads, "Basis"], [[x["label"], *[_cmp_cell(x, x["values"].get(c["ticker"])) for c in cols], x["basis"]] for x in rows]),
                            prefs + (other if g["key"] in ("fundamental", "risk_agent", "risk_measures") else []), heading=g["title"]))
    if cmp["notes"]:
        sec.blocks.append(B("calculated", [f"- {x}" for x in cmp["notes"]], prefs, heading="What the numbers say (calculated, not advice)"))
    risk_lines = [f"- **{t} - main risks (risk agent):** " + "; ".join(x["top_risks"]) for t, x in (cmp.get("risk") or {}).items() if x.get("top_risks")]
    if risk_lines:
        sec.blocks.append(B("interpretation", risk_lines, prefs + other, heading="Main risks per company"))
    down = [f"- **{c['ticker']}** is unavailable: {c['reason']}" for c in cols if c["status"] != "ok"]
    if down:
        sec.blocks.append(B("fact", down, [rb.runlog_src() or prefs[0]], heading="Companies without data"))
        rb.missing += [f"{c['ticker']}: {c['reason']}" for c in cols if c["status"] != "ok"]
    for g in cmp.get("data_gaps", []):
        rb.gaps.append((f"Comparison: {g}", prefs))
    return sec


def _cmp_cell(row: dict, v: Any) -> str:
    if v is None:
        return "n/a"
    if row["fmt"] == "text":
        return str(v)
    if row["fmt"] == "pct":
        return _pct(v)
    if row["fmt"] == "x":
        return _x(v)
    return _num(v, DIGITS.get(row["key"], 0 if float(v).is_integer() else 2))


# ====================================================================== process
def process_block(rb: RB) -> ReportSection | None:
    if rb.process is None:
        return None
    from app.workflow.process_report import process_section
    lines = process_section(rb.process)
    body = [x for x in lines if not x.startswith("## Research process")]
    sec = ReportSection(id="process", title="Research process", status="present", role="always")
    sec.blocks.append(B("fact", body, [rb.runlog_src()]))
    return sec


# ====================================================================== executive summary
def executive_summary(rb: RB, sections: dict[str, ReportSection]) -> list[KeyFinding]:
    """4-6 findings, taken only from sections the user asked for (round-robin, so each requested section is represented)."""
    cands: dict[str, list[KeyFinding]] = {}

    def add(sec: str, topic: str, label: Label, text: str, refs: list[int | None]):
        cands.setdefault(sec, []).append(KeyFinding(section=sec, topic=topic, label=label, text=text, refs=[r for r in refs if r is not None]))

    def present(sid: str) -> bool:
        s = sections.get(sid)
        return bool(s and s.status == "present" and s.role in ("requested", "always"))

    p = rb.price_src()
    if rb.mode == "comparison" and rb.comparison and present("comparison"):
        cmp = rb.comparison
        prefs = [rb.price_src(c["ticker"]) for c in cmp["companies"]]
        for key, topic in (("period_return", "Price change"), ("vol_1y", "Volatility"), ("max_drawdown", "Maximum drawdown"),
                           ("risk_level", "Risk level"), ("rsi", "RSI (14)"), ("trend_20d", "20-day trend"), ("revenue_growth", "Revenue growth")):
            row = next((x for x in cmp["rows"] if x["key"] == key and any(v is not None for v in x["values"].values())), None)
            if row:
                vals = ", ".join(f"{t} {_cmp_cell(row, v)}" for t, v in row["values"].items())
                add("comparison", topic, "interpretation" if key in ("risk_level", "trend_20d") else "calculated", f"{row['label']}: {vals} ({row['basis']}).", prefs)
        down = [c["ticker"] for c in cmp["companies"] if c["status"] != "ok"]
        if down:
            add("comparison", "Unavailable", "fact", f"No data for {', '.join(down)}; shown as n/a, nothing estimated.", prefs)
    t = rb.technical
    if t and present("technical"):
        a, ti = t["analysis"], t["interpretation"]
        ml = a.get("ml_trend")
        add("technical", "Trend", "interpretation", f"Trend: overall technical signal {_label(ti['overall_signal'])}"
            + (f"; 20-day trend model reads {ml['display']}" if ml else "") + f" (period return {_signed(a['trend']['period_return'])}).",
            [p] + ([rb.model_src("trend")] if ml else []))
        rsi = a["latest"]["rsi_14"]
        if rsi is not None:
            zone = "overbought (above 70)" if rsi > 70 else "oversold (below 30)" if rsi < 30 else "neutral zone (30-70)"
            add("technical", "RSI", "calculated", f"RSI (14) is {_num(rsi, 1)}, in the {zone}.", [p])
        sig = a["signals"]
        add("technical", "Signals", "calculated", f"{len(sig['bullish'])} bullish and {len(sig['bearish'])} bearish predefined conditions are met.", [p])
        add("technical", "Volatility", "calculated", f"20-day volatility (annualised) {_pct(a['latest']['volatility_20d'])}; maximum drawdown "
            f"{_pct(a['trend']['max_drawdown'])} ({tech_window(a)}).", [p])
    f = rb.fundamental
    if f and present("fundamental"):
        st = rb.stmt_src()
        y = (f["metrics"]["years"] or [{}])[-1]
        add("fundamental", "Revenue growth", "calculated", f"Revenue growth in FY {y.get('period_end', 'n/a')}: {_pct(y.get('revenue_growth'))}; "
            f"net income growth {_pct(y.get('net_income_growth'))}.", [st])
        add("fundamental", "Profitability", "calculated", f"Net margin {_pct(y.get('net_margin'))} and ROE {_pct(y.get('roe'))} in the latest fiscal year.", [st])
        add("fundamental", "Leverage", "calculated", f"Debt-to-equity {_x(y.get('debt_to_equity'))}, current ratio {_x(y.get('current_ratio'))}.", [st])
        add("fundamental", "Assessment", "interpretation", f"Overall fundamental assessment: {_label(f['interpretation']['overall_assessment'])} "
            f"(confidence {f['interpretation']['confidence']}).", [st])
    n = rb.news
    if n and present("news"):
        refs = rb.news_item_refs()
        if n["items"]:
            ov = n["overall"]
            add("news", "News sentiment", "interpretation", f"News sentiment reads {ov['label']}: {ov['positive']} positive, {ov['negative']} negative, "
                f"{ov['neutral']} neutral of {ov['total']} items ({ov['date_range']}).", refs)
            if n["event_summaries"]:
                top = n["event_summaries"][0]
                add("news", "Events", "interpretation", f"{len(n['event_summaries'])} event type(s) detected; most covered: {top['label']} "
                    f"({top['item_count']} item(s)).", refs)
            add("news", "Announcements", "fact", f"{len(n.get('announcements') or [])} official company announcement(s); "
                f"{len(n['conflicts'])} conflicting and {n.get('uncertain_count', 0)} unconfirmed report(s).", refs)
        else:
            add("news", "News", "fact", f"No recent news was found for {rb.ticker}, so there is no sentiment reading.", [rb.profile_src() or p])
    r = rb.risk
    if r and present("risk"):
        bn, st = rb.bench_src(), rb.stmt_src()
        add("risk", "Risk level", "interpretation", f"Overall risk level {r['overall_risk']['level']} ({r['overall_risk']['total_points']} of "
            f"{r['overall_risk']['max_points']} points); research reliability {r['reliability']['level']}.", [p, bn, st])
        add("risk", "Drawdown", "calculated", f"Maximum drawdown {_pct(r['drawdown']['max_drawdown'])} ({dd_window(r['drawdown'])}); "
            f"volatility {_pct(r['volatility']['vol_1y'])} ({VOL_1Y}).", [p])
        if r.get("top_risks"):
            add("risk", "Top risk", "interpretation", f"Main risk: {r['top_risks'][0]['title']} ({r['top_risks'][0]['severity']}).", [p, st])
    if present("conflicts"):
        k, ks = len((r or {}).get("conflicts", {}).get("conflicts", [])), len(rb.supervisor_conflicts or [])
        add("conflicts", "Disagreements", "interpretation", disagreement_text(k, ks) + (" - see Conflicting findings." if k or ks else "."),
            [p, rb.stmt_src()])
    order = [s for s in ("comparison", "technical", "fundamental", "news", "risk", "conflicts") if s in cands]
    out: list[KeyFinding] = []
    depth = 0
    while len(out) < 6 and any(depth < len(cands[s]) for s in order):
        for s in order:
            if depth < len(cands[s]) and len(out) < 6:
                out.append(cands[s][depth])
        depth += 1
    if len(out) < 4 and sections.get("overview") and sections["overview"].status == "present":
        md = rb.market_for()
        if md:
            s = md["summary"]
            out.append(KeyFinding(section="overview", topic="Price", label="calculated",
                                  text=f"Last close {_num(s.get('last_close'))} {s.get('currency') or ''} on {s.get('last_date')}; return over the period "
                                       f"{_signed(s.get('period_return'))}.".replace("  ", " "), refs=[r_ for r_ in [p] if r_ is not None]))
    return out


# ====================================================================== data limitations and uncertainty
def limitations_section(rb: RB, sections: dict[str, ReportSection]) -> tuple[ReportSection, list[str]]:
    sec = ReportSection(id="limitations", title="Data limitations and uncertainty", status="present", role="always")
    flat: list[str] = []
    p = rb.price_src()
    # price-data checks
    for st_, md in (rb.company_markets or ({"market_data": rb.market_data} if rb.market_data else {})).items():
        if not md:
            continue
        for issue in md["validation"]["issues"]:
            if issue["severity"] == "error" or issue["check"] == "coverage":
                rb.issues.insert(0, (f"Price data ({md['ticker']}): {issue['message']}" + (f" ({issue['date']})" if issue.get("date") else ""),
                                     [rb.ref(md["source"])]))
    if rb.issues:
        sec.blocks.append(B("calculated", [f"- {t}" for t, _ in rb.issues], [r for _, rs in rb.issues for r in rs] or [p], heading="Data issues found by the checks"))
        flat += [t for t, _ in rb.issues]
    else:
        sec.blocks.append(B("calculated", "No data issues were found by the validation checks.", [p], heading="Data issues found by the checks"))
    # missing / unavailable / not requested
    miss = list(dict.fromkeys(rb.missing))
    for sid, s in sections.items():
        if s.status == "not_requested" and sid in ANALYSES:
            miss.append(f"{s.title}: not requested in this research, so it is not part of this report.")
    stale = _staleness(rb)
    if miss:
        sec.blocks.append(B("fact", [f"- {m}" for m in miss], [rb.runlog_src() or p], heading="Missing or unavailable data"))
        flat += miss
    if stale:
        sec.blocks.append(B("calculated", [f"- {t}" for t, _ in stale], [r for _, rs in stale for r in rs], heading="How current the data is"))
        flat += [t for t, _ in stale]
    if rb.gaps:
        sec.blocks.append(B("interpretation", [f"- {t}" for t, _ in rb.gaps], [r for _, rs in rb.gaps for r in rs] or [p], heading="Gaps and uncertainty reported by the agents"))
        flat += [t for t, _ in rb.gaps]
    # model accuracy (read from the model files)
    lines, refs = [], []
    for kind in rb.models_used:
        card = model_card(kind)
        if not card:
            continue
        refs.append(rb.model_src(kind))
        if kind == "trend":
            lines.append(f"- **{card['name']}** ({card['algorithm']}): test accuracy {card['test_accuracy'] * 100:.1f}% (macro F1 {card['test_macro_f1']:.2f}) "
                         f"on {card['test_period']}, {card['n_test']:,} test rows from {card['dataset']}. " + " ".join(card.get("caveats", [])))
        elif kind == "stability":
            tm = card.get("test_metrics", {})
            lines.append(f"- **{card['name']}** ({card['algorithm']}): test accuracy {tm.get('accuracy', 0) * 100:.1f}%, balanced accuracy "
                         f"{tm.get('balanced_accuracy', 0) * 100:.1f}%, recall {tm.get('recall', 0) * 100:.1f}% (always-stable baseline "
                         f"{card.get('baseline_accuracy_always_stable', 0) * 100:.1f}%), {card['dataset']}. " + " ".join(card.get("caveats", [])))
        elif kind == "sentiment":
            lines.append(f"- **{card['name']}** ({card['algorithm']}): test accuracy {card['test_accuracy'] * 100:.1f}% (macro F1 {card['test_macro_f1']:.2f}) "
                         f"on {card['n_test']:,} held-out sentences; lexicon baseline {card.get('baselines', {}).get('lexicon_test_accuracy', 0) * 100:.1f}%. "
                         f"Dataset: {card['dataset']}.")
    if lines:
        sec.blocks.append(B("fact", lines, refs, heading="Model accuracy (from the model files)"))
        flat += [x[2:] for x in lines]
    # sentiment model limits
    if sections.get("news") and sections["news"].status == "present" and rb.news and rb.news.get("items"):
        card = model_card("sentiment") if rb.news.get("sentiment_method") == "trained model" else None
        lim = (card or {}).get("caveats") or ["The lexicon scores words in the headline and summary only; it does not read the article or understand context."]
        lim = lim + ["Sentiment is the tone of the text, not a prediction of the share price. Only items Yahoo Finance returned are covered."]
        sec.blocks.append(B("fact", [f"- {x}" for x in lim], [rb.model_src("sentiment") if card else None] + rb.news_item_refs()[:1],
                            heading="Sentiment model limits"))
        flat += lim
    # scenario disclaimer
    if sections.get("risk") and sections["risk"].status == "present" and rb.requested("risk"):
        txt = ("Scenario ranges and stress tests are historical ranges and illustrative moves calculated from the stock's own past returns. "
               "They are not forecasts and not probabilities of future prices.")
        sec.blocks.append(B("calculated", txt, [p], heading="Scenarios"))
        flat.append(txt)
    return sec, flat


def _staleness(rb: RB) -> list[tuple[str, list[int | None]]]:
    out = []
    today = rb.generated_at.date()
    for t, md in ([(rb.ticker, rb.market_for())] + [(m.get("ticker"), m) for k, m in rb.company_markets.items() if k != "market_data" and m]):
        if not md:
            continue
        last = md["summary"].get("last_date")
        try:
            age = (today - date.fromisoformat(str(last)[:10])).days
        except ValueError:
            continue
        msg = f"{t}: last price bar {last}" + (f", {age} days before this report (markets may have been closed, or the data is outdated)." if age > 4 else f" ({age} day(s) old).")
        out.append((msg, [rb.ref(md["source"])]))
    if rb.fundamental:
        lp = rb.fundamental["metrics"].get("latest_period")
        try:
            age = (today - date.fromisoformat(str(lp)[:10])).days
            out.append((f"Latest fiscal year in the statements ends {lp}" + (f" ({age // 30} months ago; newer results may exist)." if age > 450 else "."), [rb.stmt_src()]))
        except (TypeError, ValueError):
            pass
    if rb.news and rb.news.get("items"):
        out.append((f"News covers {rb.news['overall']['date_range']}.", rb.news_item_refs()[:1]))
    return out
