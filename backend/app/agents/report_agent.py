"""Report Generation Agent (Module 8).

A LangGraph graph that turns the other agents' outputs into the research report:

    collect_outputs -> build_overview -> build_sections -> attach_citations -> label_content -> check_completeness -> render -> finalize

* collect_outputs   reads the request's plan (roles: requested / supporting / not needed), the agents' outputs and the stored sources.
* build_overview    the company overview, always present, from the market-data company profile and the price data.
* build_sections    executive summary, fundamental, technical, news, risk, conflicting findings (+ comparison and the research process),
                    and the data limitations. Not-requested sections get one line; unavailable ones say why. Nothing is invented.
* attach_citations  numbers every source [S1], [S2]... (the same numbering in Markdown, PDF, Excel and the web report).
* label_content     every block is Fact / Calculated / Automated interpretation; interpretations cite the facts they rest on.
* check_completeness  section statuses, overview fields, blocks without a citation, Complete / Partial.
* render            Markdown (GitHub-flavoured), PDF and (when the caller supplies a builder) Excel.
* finalize          the output model, the one-paragraph summary and the limitations text.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Callable, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from app.agents.catalog import SUPERVISOR
from app.agents.catalog import info as agent_info
from app.market_data.markets import MARKET_LABELS, PERIOD_LABELS, AnalysisPeriod, Market
from app.supervisor.planner import STEPS as PLAN_STEPS
from app.workflow.report_sections import (
    LABEL_TEXT, NEWS_TYPES, NOT_PROVIDED, NOT_REQUESTED, RB, ContentBlock, KeyFinding, ReportSection, SectionAuthor, comparison_section,
    conflicts_section, executive_summary, fundamental_section, limitations_section, news_section, overview_section, process_block,
    risk_section, technical_section,
)

AGENT_NAME = "report_agent"
TIMELINE_LABEL = "Report generation agent"
DISCLAIMER = "Generated automatically for research and education. Not investment advice."
LEGEND = ("**Legend:** **Fact** = taken from the source (price history, company profile, financial statements, news), with its date. "
          "**Calculated** = computed by code from those facts. **Automated interpretation** = levels, signals, sentiment and explanations "
          "produced by fixed rules or a trained model. [S1], [S2]... are citations: each points to the numbered list under Sources, "
          "which gives the link, the date of the data and when it was retrieved.")
TYPE_LABELS = {"price_history": "Price history", "company_profile": "Company profile", "financial_statements": "Financial statements",
               "benchmark_history": "Index prices", "fx_rate": "Exchange rate", "news": "News article", "press_release": "Press release",
               "third_party_release": "Third-party release", "model_card": "Model card", "run_log": "Run log", "search": "Search results"}
SECTION_ORDER = ["overview", "comparison", "fundamental", "technical", "news", "risk", "conflicts", "process", "limitations"]
TOKEN = re.compile(r"\u27e6(\d+)\u27e7")
# which plan step's output each part of the report is built from ("supervisor" = the Supervisor's own records)
SECTION_STEPS: dict[str, list[str]] = {
    "summary": ["report"], "overview": ["market_data"], "comparison": ["comparison"], "fundamental": ["fundamental"],
    "technical": ["technical"], "news": ["news"], "risk": ["risk"], "conflicts": ["risk", SUPERVISOR], "process": [SUPERVISOR],
    "limitations": ["report"], "sources": ["report"],
}
NOT_RUN = "not run for this request"


class ReportSource(BaseModel):
    id: str
    source_type: str
    type_label: str
    title: str
    publisher: str | None = None
    url: str | None = None
    published_at: str | None = None
    data_as_of: str | None = None
    retrieved_at: str | None = None
    content_hash: str | None = None


class Completeness(BaseModel):
    status: Literal["Complete", "Partial"]
    note: str | None = None
    present: list[str]
    not_requested: list[str]
    unavailable: list[str]
    overview_missing_fields: list[str]
    blocks: int
    labels: dict[str, int]
    uncited_blocks: list[str]  # "section: label" of any fact / calculated / interpretation block without a citation (should be empty)
    formats: dict[str, Any] = {}


class ReportAgentOutput(BaseModel):
    agent: str = AGENT_NAME
    ticker: str
    market: str
    period: str
    title: str
    scope: str
    mode: str
    report_status: Literal["Complete", "Partial"]
    report_note: str | None = None
    generated_at: str
    overview: dict[str, Any]
    executive_summary: list[KeyFinding]
    sections: list[ReportSection]
    sources: list[ReportSource]
    completeness: Completeness
    summary: str
    limitations: list[str]
    disclaimer: str = DISCLAIMER
    markdown: str = ""
    generated_by: str = "rule-based"
    summary_authors: list[SectionAuthor] = []  # the executive summary's "Prepared by" (the sections carry their own)
    sources_authors: list[SectionAuthor] = []


class ReportInput(BaseModel):
    ticker: str
    market: str
    period: str
    company_name: str | None = None
    market_data: dict | None = None
    technical: dict | None = None
    fundamental: dict | None = None
    news: dict | None = None
    risk: dict | None = None
    comparison: dict | None = None
    company_markets: dict[str, dict] = {}
    failures: dict[str, str] = {}
    sources: list[dict] = []  # stored source documents (source_type, title, url, published_at, data_as_of, retrieved_at, content_hash)
    process: dict | None = None
    supervisor_conflicts: list[dict] = []
    report_status: str | None = None
    report_note: str | None = None
    task_id: int | None = None


class State(TypedDict, total=False):
    inp: ReportInput
    rb: RB
    title: str
    scope: str
    overview: dict
    sections: dict[str, ReportSection]
    findings: list[KeyFinding]
    flat_limits: list[str]
    sources: list[ReportSource]
    completeness: Completeness
    authors: dict[str, list[SectionAuthor]]
    markdown: str
    output: ReportAgentOutput


def _iso(v: Any) -> str | None:
    if v is None:
        return None
    return v.isoformat() if hasattr(v, "isoformat") else str(v)


def _publisher(src: dict, news: dict | None) -> str | None:
    if src.get("source_type") in NEWS_TYPES and news:
        for i in news.get("items", []) + news.get("also_mentions", []):
            if i.get("url") and i.get("url") == src.get("url"):
                return i.get("publisher")
    url = src.get("url") or ""
    if "finance.yahoo.com" in url:
        return "Yahoo Finance"
    if "kaggle.com" in url:
        return "Kaggle dataset"
    return src.get("provider")


def _cites(ids: list[str]) -> str:
    """[S1] [S2] [S3] [S4] -> '[S1]-[S4]'; other ids stay separate."""
    nums = sorted({int(i[1:]) for i in ids})
    parts, k = [], 0
    while k < len(nums):
        j = k
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        parts.append(f"[S{nums[k]}]-[S{nums[j]}]" if j - k >= 2 else " ".join(f"[S{n}]" for n in nums[k:j + 1]))
        k = j + 1
    return " ".join(parts)


class ReportGenerationAgent:
    """Builds the report. `render_xlsx(output) -> bytes` lets the caller (which holds the database rows) render the Excel workbook too."""

    def __init__(self, render_xlsx: Callable[[ReportAgentOutput], bytes] | None = None, render_pdf: bool = True):
        self.render_xlsx = render_xlsx
        self.render_pdf = render_pdf
        self.graph = self._build()

    def _build(self):
        g = StateGraph(State)
        for name in ("collect_outputs", "build_overview", "build_sections", "attach_citations", "label_content", "check_completeness",
                     "render", "finalize"):
            g.add_node(name, getattr(self, "_" + name))
        g.add_edge(START, "collect_outputs")
        g.add_edge("collect_outputs", "build_overview")
        g.add_edge("build_overview", "build_sections")
        g.add_edge("build_sections", "attach_citations")
        g.add_edge("attach_citations", "label_content")
        g.add_edge("label_content", "check_completeness")
        g.add_edge("check_completeness", "render")
        g.add_edge("render", "finalize")
        g.add_edge("finalize", END)
        return g.compile()

    def run(self, inp: ReportInput | dict) -> ReportAgentOutput:
        inp = inp if isinstance(inp, ReportInput) else ReportInput.model_validate(inp)
        return self.graph.invoke({"inp": inp})["output"]

    # ------------------------------------------------------------------ nodes
    def _collect_outputs(self, state: State) -> dict:
        inp = state["inp"]
        process = inp.process or {}
        roles = {s["step"]: s.get("role") or "requested" for s in process.get("steps", [])}
        comparing = process.get("mode") == "comparison" or inp.comparison is not None
        mode = "comparison" if comparing else (process.get("mode") or "full")
        markets = dict(inp.company_markets) or ({"market_data": inp.market_data} if inp.market_data else {})
        rb = RB(ticker=inp.ticker, market=inp.market, period=inp.period, name=inp.company_name or inp.ticker, mode=mode, roles=roles,
                failures=dict(inp.failures), market_data=inp.market_data or markets.get("market_data"), technical=inp.technical,
                fundamental=inp.fundamental, news=inp.news, risk=inp.risk, comparison=inp.comparison, company_markets=markets,
                process=inp.process, supervisor_conflicts=list(inp.supervisor_conflicts), generated_at=datetime.now(timezone.utc), task_id=inp.task_id)
        # stored sources first, grouped by kind, so the numbering is stable: data sources, then news, then the rest
        rank = {"company_profile": 0, "price_history": 1, "benchmark_history": 2, "financial_statements": 3, "fx_rate": 4}
        stored = sorted(enumerate(inp.sources), key=lambda p: (rank.get(p[1].get("source_type"), 5 if p[1].get("source_type") in NEWS_TYPES else 4), p[0]))
        for _, s in stored:
            rb.ref({**s, "url": s.get("url") or s.get("source_url")})
        companies = process.get("companies") or []
        title = (f"{' vs '.join(c['ticker'] for c in companies)} - Comparison Report" if comparing and companies
                 else f"{rb.name} ({inp.ticker}) - Stock Research Report")
        return {"rb": rb, "title": title, "scope": process.get("scope") or ("Comparison" if comparing else "Full analysis")}

    def _build_overview(self, state: State) -> dict:
        sec, data = overview_section(state["rb"])
        return {"sections": {"overview": sec}, "overview": data}

    def _build_sections(self, state: State) -> dict:
        rb = state["rb"]
        secs = dict(state["sections"])
        if rb.mode == "comparison":
            secs["comparison"] = comparison_section(rb)
        builders = {"fundamental": fundamental_section, "technical": technical_section, "news": news_section}
        for sid in ("fundamental", "technical", "news"):
            role = rb.role(sid)
            if role == "not_needed":
                secs[sid] = ReportSection(id=sid, title={"fundamental": "Fundamental analysis", "technical": "Technical analysis",
                                                         "news": "News and sentiment"}[sid], status="not_requested", role="not_needed",
                                          reason=NOT_REQUESTED + (" The comparison covers these measures per company." if rb.mode == "comparison" else ""))
            else:
                secs[sid] = builders[sid](rb, supporting=role == "supporting")
        if rb.role("risk") == "not_needed":
            secs["risk"] = ReportSection(id="risk", title="Risk assessment", status="not_requested", role="not_needed",
                                         reason=NOT_REQUESTED + (" With a risk focus the comparison shows each company's risk level."
                                                                 if rb.mode == "comparison" and "risk" in (rb.process or {}).get("focus", []) else ""))
        else:
            secs["risk"] = risk_section(rb)
        secs["conflicts"] = conflicts_section(rb)
        proc = process_block(rb)
        if proc:
            secs["process"] = proc
        findings = executive_summary(rb, secs)
        secs["limitations"], flat = limitations_section(rb, secs)
        return {"sections": secs, "findings": findings, "flat_limits": flat}

    def _attach_citations(self, state: State) -> dict:
        rb = state["rb"]
        ids = {k + 1: f"S{k + 1}" for k in range(len(rb.pool))}
        sections = {}
        for sid, sec in state["sections"].items():
            blocks = []
            for b in sec.blocks:
                inline = [int(x) for x in TOKEN.findall(b.text)]
                text = TOKEN.sub(lambda m: f"[{ids[int(m.group(1))]}]", b.text)
                text = re.sub(r"(\[S\d+\])(?=\[S)", r"\1 ", text)
                cites = list(dict.fromkeys(ids[k] for k in b.refs + inline))
                blocks.append(b.model_copy(update={"text": text, "citations": cites}))
            sections[sid] = sec.model_copy(update={"blocks": blocks})
        findings = [f.model_copy(update={"citations": list(dict.fromkeys(ids[k] for k in f.refs))}) for f in state["findings"]]
        sources = []
        for k, s in enumerate(rb.pool):
            st = s.get("source_type") or "source"
            sources.append(ReportSource(id=ids[k + 1], source_type=st, type_label=TYPE_LABELS.get(st, st.replace("_", " ").capitalize()),
                                        title=s.get("title") or "untitled", publisher=_publisher(s, rb.news), url=s.get("url") or s.get("source_url"),
                                        published_at=_iso(s.get("published_at")), data_as_of=_iso(s.get("data_as_of")),
                                        retrieved_at=_iso(s.get("retrieved_at")), content_hash=s.get("content_hash")))
        return {"sections": sections, "findings": findings, "sources": sources}

    def _label_content(self, state: State) -> dict:
        """Every block carries a known label; an interpretation without its own citation cites the facts of its section.
        Every section is also labelled with the agent that prepared it (from the plan step whose output it is built from)."""
        rb = state["rb"]
        sections = {}
        for sid, sec in state["sections"].items():
            pool = list(dict.fromkeys(c for b in sec.blocks for c in b.citations))
            blocks = []
            for b in sec.blocks:
                if b.label not in LABEL_TEXT:
                    b = b.model_copy(update={"label": "interpretation"})
                if not b.citations and b.label == "interpretation" and pool:
                    b = b.model_copy(update={"citations": pool})
                blocks.append(b)
            who = section_authors(rb, sid)
            sections[sid] = sec.model_copy(update={"blocks": blocks, "authors": who, "author_agent": who[0].agent,
                                                   "author_name": " + ".join(a.name for a in who)})
        return {"sections": sections, "authors": {"summary": section_authors(rb, "summary"), "sources": section_authors(rb, "sources")}}

    def _check_completeness(self, state: State) -> dict:
        inp, secs = state["inp"], state["sections"]
        analyses = [s for s in SECTION_ORDER if s in secs and s not in ("process", "limitations")]
        unavailable = [secs[s].title for s in analyses if secs[s].status == "unavailable" and secs[s].role in ("requested", "always")]
        status = inp.report_status if inp.report_status in ("Complete", "Partial") else ("Partial" if unavailable else "Complete")
        labels = {k: 0 for k in LABEL_TEXT}
        uncited = []
        for s in secs.values():
            for b in s.blocks:
                labels[b.label] += 1
                if not b.citations:
                    uncited.append(f"{s.id}: {LABEL_TEXT[b.label]}")
        missing = []
        for c in state["overview"].get("companies", []):
            missing += [f"{c['ticker']}: {k}" for k, v in c["fields"].items() if v is None]
        comp = Completeness(status=status, note=inp.report_note or (f"Partial - unavailable: {', '.join(unavailable)}" if unavailable and status == "Partial" else None),
                            present=[secs[s].title for s in analyses if secs[s].status == "present"],
                            not_requested=[secs[s].title for s in analyses if secs[s].status == "not_requested"],
                            unavailable=[secs[s].title for s in analyses if secs[s].status == "unavailable"],
                            overview_missing_fields=missing, blocks=sum(labels.values()), labels=labels, uncited_blocks=uncited)
        return {"completeness": comp}

    def _render(self, state: State) -> dict:
        """Markdown, PDF and Excel are rendered from the same sections, labels and source numbering."""
        md = render_markdown(state)
        formats: dict[str, Any] = {"markdown_chars": len(md)}
        if self.render_pdf:
            from app.workflow.pdf_report import build_pdf
            pdf = build_pdf(md, _summary(state))
            formats.update({"pdf_bytes": len(pdf), "pdf_ok": pdf.startswith(b"%PDF")})
        out = _output(state, md, state["completeness"])
        if self.render_xlsx is not None:
            xlsx = self.render_xlsx(out)
            formats.update({"xlsx_bytes": len(xlsx), "xlsx_ok": xlsx[:2] == b"PK"})
        return {"markdown": md, "completeness": state["completeness"].model_copy(update={"formats": formats})}

    def _finalize(self, state: State) -> dict:
        return {"output": _output(state, state["markdown"], state["completeness"])}


def _output(state: State, md: str, comp: Completeness) -> ReportAgentOutput:
    inp, rb = state["inp"], state["rb"]
    return ReportAgentOutput(
        ticker=inp.ticker, market=inp.market, period=inp.period, title=state["title"], scope=state["scope"], mode=rb.mode,
        report_status=comp.status, report_note=comp.note, generated_at=rb.generated_at.isoformat(), overview=state["overview"],
        executive_summary=state["findings"], sections=[state["sections"][s] for s in SECTION_ORDER if s in state["sections"]],
        sources=state["sources"], completeness=comp, summary=_summary(state), limitations=state["flat_limits"], markdown=md,
        summary_authors=state["authors"]["summary"], sources_authors=state["authors"]["sources"])


def _summary(state: State) -> str:
    """One paragraph for the PDF summary box and the research history: the executive summary's findings, without citations."""
    parts = [f.text for f in state["findings"]]
    if not parts:
        return f"Research report for {state['rb'].name}."
    return " ".join(parts[:4])


def _block_md(b: ContentBlock) -> list[str]:
    tag = f"**{LABEL_TEXT[b.label]}:**"
    inline = re.findall(r"\[S\d+\]", b.text)
    own = [c for c in b.citations if f"[{c}]" not in b.text]
    cites = _cites(own) if own and not (inline and len(own) > 3) else ""
    out = [f"### {b.heading}", ""] if b.heading else []
    multi = "\n" in b.text or b.text.lstrip().startswith(("|", "- "))
    if multi:
        out += [f"{tag} {('sources ' + cites) if cites else 'source given on each line'}".rstrip(), "", b.text, ""]
    else:
        out += [f"{tag} {b.text}" + (f" {cites}" if cites else ""), ""]
    return out


def render_markdown(state: State) -> str:
    inp, rb, comp = state["inp"], state["rb"], state["completeness"]
    market = MARKET_LABELS.get(Market(inp.market), inp.market) if inp.market in Market._value2member_map_ else inp.market
    period = PERIOD_LABELS.get(AnalysisPeriod(inp.period), inp.period) if inp.period in AnalysisPeriod._value2member_map_ else inp.period
    lines = [f"# {state['title']}", "",
             f"- **Market:** {market}",
             f"- **Analysis period:** {period}",
             f"- **Scope:** {state['scope']}",
             f"- **Report status:** {comp.note or comp.status}",
             f"- **Generated:** {rb.generated_at.strftime('%Y-%m-%d %H:%M UTC')}", "",
             LEGEND, "",
             "## Executive summary", "", prepared_by(state["authors"]["summary"]), ""]
    if state["findings"]:
        for f in state["findings"]:
            lines.append(f"- **{LABEL_TEXT[f.label]}:** {f.text}" + (f" {_cites(f.citations)}" if f.citations else ""))
    else:
        lines.append("No findings could be summarised: the requested analyses did not produce results (see the sections below).")
    lines.append("")
    for sid in SECTION_ORDER:
        sec = state["sections"].get(sid)
        if sec is None:
            continue
        lines += [f"## {sec.title}", "", prepared_by(sec.authors), ""]
        if sec.status != "present":
            lines += [sec.reason or (NOT_REQUESTED if sec.status == "not_requested" else "Unavailable."), ""]
            continue
        if sec.reason:
            lines += [f"**Note:** {sec.reason}", ""]
        for b in sec.blocks:
            lines += _block_md(b)
        if sid == "limitations":
            lines += [f"**Not investment advice.** {DISCLAIMER.split('. ')[0]}. This report describes historical and reported data; it is "
                      "not investment advice and does not recommend buying or selling any security.", ""]
    lines += ["## Sources", "", prepared_by(state["authors"]["sources"]), "", "Every [S#] above points to one entry here. Published = when the article or release came out; "
              "data as of = the last date the data covers; retrieved = when StockIT fetched it.", ""]
    for s in state["sources"]:
        when = []
        if s.published_at:
            when.append(f"published {s.published_at[:16].replace('T', ' ')}")
        if s.data_as_of:
            when.append(f"data as of {s.data_as_of[:10]}")
        if s.retrieved_at:
            when.append(f"retrieved {s.retrieved_at[:16].replace('T', ' ')} UTC")
        link = f"[{s.url}]({s.url})" if s.url else "no link (local file or run record)"
        lines.append(f"- **[{s.id}]** {s.type_label} - {s.title}" + (f" - {s.publisher}" if s.publisher else "") + f" - {link} - "
                     + "; ".join(when or ["date not given"]) + (f" - sha256 {s.content_hash}" if s.content_hash else ""))
    if not state["sources"]:
        lines.append("- No sources were stored.")
    lines += ["", "---", f"_{DISCLAIMER} Facts come from the listed sources; calculated metrics are computed from them; interpretations are produced by rules or trained models._"]
    return "\n".join(lines)


def section_authors(rb: RB, sid: str) -> list[SectionAuthor]:
    """The agents behind a part of the report, read from the plan steps the Supervisor passed in (agent, role, status).
    Without a plan (the agent used on its own) the registry's step -> agent table and the outputs present are used."""
    plan = {s["step"]: s for s in (rb.process or {}).get("steps", [])}
    outputs = {"market_data": rb.market_data, "technical": rb.technical, "fundamental": rb.fundamental, "news": rb.news,
               "risk": rb.risk, "comparison": rb.comparison}
    out = []
    for st in SECTION_STEPS.get(sid, ["report"]):
        if st == SUPERVISOR:
            agent, ran, note = SUPERVISOR, True, None
        elif st == "report":
            agent = plan[st]["agent"] if st in plan else PLAN_STEPS[st][0]
            ran, note = True, ("compiled from all agents" if sid == "limitations" else None)
        elif st in plan:
            ps = plan[st]
            agent = ps["agent"]
            if ps.get("role") == "not_needed" or ps.get("needed") is False:
                ran, note = False, NOT_RUN
            elif ps.get("status") in ("failed", "unavailable", "skipped"):
                ran, note = False, "did not finish"
            else:
                ran, note = True, None
        else:
            agent = PLAN_STEPS[st][0]
            not_run = rb.mode != "comparison" if st == "comparison" else rb.role(st) == "not_needed"
            if not_run:
                ran, note = False, NOT_RUN
            else:
                ran = outputs.get(st) is not None
                note = None if ran else "did not finish"
        a = agent_info(agent)
        out.append(SectionAuthor(agent=agent, name=a.name, role_name=a.role_name, step=None if st == SUPERVISOR else st, ran=ran, note=note))
    return out


def prepared_by(authors: list[SectionAuthor]) -> str:
    """'Prepared by: Risk analysis agent + Supervisor' (a plain line under each section heading in the Markdown and PDF)."""
    return "Prepared by: " + " + ".join(a.name + (f" ({a.note})" if a.note else "") for a in authors)


def missing_note(value: Any) -> str:
    return NOT_PROVIDED if value in (None, "") else str(value)
