"""Module 8: the Report Generation Agent - sections, citations, labels, completeness and the PDF / Markdown / Excel renders."""

import io
import os
import re

import pytest
from openpyxl import load_workbook

from app.agents.report_agent import LEGEND, ReportGenerationAgent, ReportInput
from app.supervisor.registry import REPORT_AGENT, REPORT_STEP
from tests.conftest import csrf
from tests.test_supervisor import demo, start, steps_of  # noqa: F401  (demo is a fixture)

SECTION_TITLES = ["Executive summary", "Company overview", "Fundamental analysis", "Technical analysis", "News and sentiment",
                  "Risk assessment", "Conflicting findings", "Research process", "Data limitations and uncertainty", "Sources"]
CITE = re.compile(r"\[S(\d+)\]")


def run(client, body):
    t = start(client, body)
    steps_of(client, t["task_id"])  # waits for the background task
    detail = client.get(f"/api/research/{t['task_id']}").json()
    report = next(a["output_json"] for a in detail["agent_results"] if a["agent_name"] == REPORT_AGENT)
    return t["task_id"], detail, report


def sec(report, sid):
    return next(s for s in report["sections"] if s["id"] == sid)


def dump(name, md):  # STOCKIT_DUMP_REPORTS=<dir> writes the generated Markdown for a manual look
    d = os.environ.get("STOCKIT_DUMP_REPORTS")
    if d:
        with open(os.path.join(d, f"{name}.md"), "w", encoding="utf-8") as fh:
            fh.write(md)


# ------------------------------------------------------------------ full analysis
def test_full_analysis_has_every_section_with_labels_and_citations(auth_client):
    tid, detail, rep = run(auth_client, {"request_text": "Full analysis of ACME"})
    md = detail["report"]["report_content"]
    dump("full", md)
    assert REPORT_STEP["label"] == "Report generation agent"
    steps = steps_of(auth_client, tid)
    report_step = next(s for s in steps["steps"] if s["step"] == "report")
    assert report_step["agent"] == REPORT_AGENT == "report_agent" and report_step["label"] == "Report generation agent"
    assert report_step["status"] == "completed", report_step

    # every section present, in the document order
    for t in SECTION_TITLES:
        assert f"## {t}" in md, t
    pos = [md.index(f"## {t}") for t in SECTION_TITLES]
    assert pos == sorted(pos)
    assert {s["id"]: s["status"] for s in rep["sections"]} == {
        "overview": "present", "fundamental": "present", "technical": "present", "news": "present", "risk": "present",
        "conflicts": "present", "process": "present", "limitations": "present"}
    assert rep["report_status"] == "Complete" and rep["completeness"]["status"] == "Complete"
    assert rep["generated_at"] and rep["mode"] == "full" and rep["scope"] == "Full analysis"

    # labels: legend at the top, every block labelled, all three kinds used
    assert LEGEND in md and md.index(LEGEND) < md.index("## Executive summary")
    assert "**Fact** = taken from the source" in md
    labels = rep["completeness"]["labels"]
    assert labels["fact"] and labels["calculated"] and labels["interpretation"]
    for s in rep["sections"]:
        for b in s["blocks"]:
            assert b["label"] in ("fact", "calculated", "interpretation")
            tag = {"fact": "**Fact:**", "calculated": "**Calculated:**", "interpretation": "**Automated interpretation:**"}[b["label"]]
            assert tag in md

    # citations: every block cites at least one source, and every id exists in Sources
    ids = {s["id"] for s in rep["sources"]}
    assert rep["completeness"]["uncited_blocks"] == []
    for s in rep["sections"]:
        for b in s["blocks"]:
            assert b["citations"], (s["id"], b["text"][:80])
            assert set(b["citations"]) <= ids
    body, _, sources_md = md.partition("## Sources")
    assert {f"S{n}" for n in CITE.findall(body)} <= ids
    for s in rep["sources"]:
        assert f"**[{s['id']}]**" in sources_md
        assert s["retrieved_at"] and s["content_hash"]
    # every line with a number in the analysis sections carries a citation, on the line or on its block's tag
    for f in rep["executive_summary"]:
        assert f["citations"] and set(f["citations"]) <= ids

    # sources list type, title, URL, published (news) / data as of (prices, statements), retrieved, hash
    by_type = {}
    for s in rep["sources"]:
        by_type.setdefault(s["source_type"], s)
    assert {"price_history", "company_profile", "financial_statements", "news"} <= set(by_type)
    assert by_type["news"]["published_at"] and by_type["news"]["publisher"]
    assert "published 2025-06" in sources_md and "retrieved " in sources_md and "sha256 " in sources_md
    assert "(https://example.com/news/n2)" in sources_md  # news is cited, so it is listed under Sources
    assert by_type["price_history"]["data_as_of"] and "data as of " in sources_md

    # numbers used in the report are the agents' own numbers (the same ones the UI shows)
    tech = next(a for a in detail["agent_results"] if a["agent_name"] == "technical_analysis")["output_json"]
    rsi = tech["analysis"]["latest"]["rsi_14"]
    assert f"| RSI (14) | {rsi:,.1f} |" in md
    risk = next(a for a in detail["agent_results"] if a["agent_name"] == "risk_analysis")["output_json"]
    assert f"overall risk level: **{risk['overall_risk']['level']}**" in md

    # executive summary: 4-6 findings, all from requested sections
    es = rep["executive_summary"]
    assert 4 <= len(es) <= 6
    assert {f["section"] for f in es} <= {"technical", "fundamental", "news", "risk", "conflicts"}
    assert {"technical", "fundamental", "news", "risk"} <= {f["section"] for f in es}

    # risk section has every Module 6 part
    risk_md = md.split("## Risk assessment")[1].split("\n## ")[0]
    for part in ("### Overall risk", "### Research reliability", "### Volatility", "### Drawdown", "### Financial risks", "### Sector risks",
                 "### Peer risk comparison", "### Scenarios (historical ranges, not forecasts)", "### Stress tests"):
        assert part in risk_md, part

    # data limitations: model accuracies read from the model files, sentiment limits, scenario disclaimer, not advice
    lim = md.split("## Data limitations and uncertainty")[1].split("## Sources")[0]
    assert "### Model accuracy (from the model files)" in lim and "test accuracy" in lim
    assert "### Sentiment model limits" in lim and "### Scenarios" in lim and "not forecasts" in lim
    assert "**Not investment advice.**" in lim


def test_company_overview_is_present_without_fundamentals(auth_client):
    _tid, detail, rep = run(auth_client, {"request_text": "ACME technical"})
    md = detail["report"]["report_content"]
    dump("focus_technical", md)
    ov = sec(rep, "overview")
    assert ov["status"] == "present" and sec(rep, "fundamental")["status"] == "not_requested"
    over = md.split("## Company overview")[1].split("\n## ")[0]
    assert "| Company name | Acme Corp |" in over and "| Ticker | ACME |" in over and "| Sector | Technology |" in over
    assert "| Country | not provided by source |" in over and "| Employees | not provided by source |" in over  # the fake profile has none
    assert "Last close" in over and "Period return" in over and "52-week high / low" in over
    fields = rep["overview"]["companies"][0]["fields"]
    assert fields["country"] is None and fields["market_cap"]
    assert "ACME: country" in rep["completeness"]["overview_missing_fields"]


def test_focused_request_marks_sections_not_requested(auth_client):
    _tid, detail, rep = run(auth_client, {"request_text": "ACME news"})
    md = detail["report"]["report_content"]
    dump("focus_news", md)
    status = {s["id"]: s["status"] for s in rep["sections"]}
    assert status["news"] == "present" and status["overview"] == "present"
    for sid in ("technical", "fundamental", "risk", "conflicts"):
        assert status[sid] == "not_requested", sid
    for title in ("Technical analysis", "Fundamental analysis", "Risk assessment"):
        block = md.split(f"## {title}")[1].split("\n## ")[0]
        assert block.strip().startswith("Not requested in this research."), block
    assert {f["section"] for f in rep["executive_summary"]} <= {"news", "overview"}
    assert "- **Scope:** Focus: news" in md


def test_comparison_request_marks_analysis_sections_not_requested(auth_client):
    _tid, detail, rep = run(auth_client, {"request_text": "ACME vs PEER1"})
    md = detail["report"]["report_content"]
    dump("comparison", md)
    status = {s["id"]: s["status"] for s in rep["sections"]}
    assert status["comparison"] == "present" and status["overview"] == "present"
    for sid in ("technical", "fundamental", "news", "risk"):
        assert status[sid] == "not_requested", sid
    assert rep["mode"] == "comparison" and rep["scope"] == "Comparison: ACME vs PEER1"
    over = md.split("## Company overview")[1].split("\n## ")[0]
    assert "| Field | ACME | PEER1 |" in over  # one column per company
    assert {f["section"] for f in rep["executive_summary"]} <= {"comparison", "overview"}
    assert any("ACME" in f["text"] and "PEER1" in f["text"] for f in rep["executive_summary"])


def test_unavailable_agent_gives_an_unavailable_section_with_nothing_invented(auth_client, demo):
    _tid, detail, rep = run(auth_client, {"request_text": "Full analysis of ACME", "simulate": {"news": "fail_always"}})
    md = detail["report"]["report_content"]
    news = sec(rep, "news")
    assert news["status"] == "unavailable" and news["blocks"] == [] and "simulated" in news["reason"].lower()
    assert rep["report_status"] == "Partial"
    assert "Acme beats estimates" not in md and "Acme misses estimates" not in md
    assert "News and sentiment" in rep["completeness"]["unavailable"]
    assert all(f["section"] != "news" for f in rep["executive_summary"])


def test_executive_summary_uses_only_requested_sections_for_a_risk_focus(auth_client):
    _tid, detail, rep = run(auth_client, {"request_text": "ACME risk"})
    md = detail["report"]["report_content"]
    dump("focus_risk", md)
    # technical / fundamental / news ran only to support the risk analysis: headline only, and never in the executive summary
    for sid in ("technical", "fundamental", "news"):
        s = sec(rep, sid)
        assert s["role"] == "supporting" and s["status"] == "present" and len(s["blocks"]) == 1 and "Supporting" in s["reason"]
    assert {f["section"] for f in rep["executive_summary"]} <= {"risk", "conflicts", "overview"}
    assert 4 <= len(rep["executive_summary"]) <= 6


# ------------------------------------------------------------------ renders
def test_pdf_markdown_and_excel_downloads(auth_client):
    tid, detail, rep = run(auth_client, {"request_text": "Full analysis of ACME"})
    md = auth_client.get(f"/api/research/{tid}/report.md")
    day = rep["generated_at"][:10]
    assert md.status_code == 200 and f'filename="StockIT_ACME_{day}_report.md"' in md.headers["content-disposition"]
    assert md.text.startswith("# Acme Corp (ACME)")

    pdf = auth_client.get(f"/api/research/{tid}/report.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert f'filename="StockIT_ACME_{day}_report.pdf"' in pdf.headers["content-disposition"]
    try:
        import fitz  # pymupdf
    except ImportError:  # pragma: no cover
        fitz = None
    if fitz is not None:
        doc = fitz.open(stream=pdf.content, filetype="pdf")
        text = " ".join(p.get_text() for p in doc)
        flat = " ".join(text.split())
        for t in SECTION_TITLES:
            assert t in flat, t
        for s in rep["sources"]:
            assert f"[{s['id']}]" in flat, s["id"]
        assert "Fact:" in flat and "Calculated:" in flat and "Automated interpretation:" in flat
        assert "Page 1" in flat and f"ACME | {day}" in flat  # page header with ticker and date, page numbers
        assert "Why it may matter to investors" in flat  # italic text is kept
        assert doc.page_count >= 3

    xl = auth_client.get(f"/api/research/{tid}/report.xlsx")
    assert f'filename="StockIT_ACME_{day}_report.xlsx"' in xl.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(xl.content))
    rows = list(wb["Sources"].iter_rows(values_only=True))
    assert rows[0][0] == "ID" and [r[0] for r in rows[1:]] == [s["id"] for s in rep["sources"]]
    summary = {r[0]: r[1] for r in wb["Summary"].iter_rows(min_row=2, values_only=True)}
    assert any(k.startswith("Key finding") for k in summary)


def test_markdown_renders_cleanly_on_github(auth_client):
    _tid, detail, _rep = run(auth_client, {"request_text": "Full analysis of ACME"})
    md = detail["report"]["report_content"]
    assert "\u27e6" not in md and "\u27e7" not in md  # no unresolved citation placeholders
    lines = md.splitlines()
    for i, line in enumerate(lines):  # every table: header, separator with the same column count, then rows; a blank line before it
        if line.startswith("|") and (i == 0 or not lines[i - 1].startswith("|")):
            assert lines[i - 1] == "", line
            n = line.count("|")
            assert re.fullmatch(r"\|(---\|)+", lines[i + 1]) and lines[i + 1].count("|") == n, line
    assert re.search(r"\[https://example\.com/news/n1\]\(https://example\.com/news/n1\)", md)


def test_agent_runs_without_the_supervisor():
    """The graph on its own: no market data and no agents -> an overview that says it is unavailable, and no invented content."""
    out = ReportGenerationAgent(render_pdf=True).run(ReportInput(ticker="ACME", market="NASDAQ", period="1Y",
                                                                 failures={"market_data": "provider down"}))
    assert out.completeness.formats["pdf_ok"]
    ov = next(s for s in out.sections if s.id == "overview")
    assert ov.status == "unavailable" and "provider down" in ov.reason
    for s in out.sections:
        if s.id in ("technical", "fundamental", "news", "risk"):
            assert s.status == "unavailable" and s.blocks == []
    assert out.sources == [] and out.executive_summary == []
    assert "No findings could be summarised" in out.markdown


def test_report_needs_ownership(auth_client, client):
    tid, _detail, _rep = run(auth_client, {"request_text": "ACME technical"})
    client.post("/api/auth/logout")
    from tests.conftest import login, register
    register(client, email="other@example.com")
    login(client, email="other@example.com")
    for ext in ("md", "pdf", "xlsx"):
        assert client.get(f"/api/research/{tid}/report.{ext}").status_code == 404
    assert client.get(f"/api/research/{tid}").status_code == 404
    assert csrf(client)
