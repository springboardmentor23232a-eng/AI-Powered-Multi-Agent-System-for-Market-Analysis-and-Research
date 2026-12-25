from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from app import report_builder as rb
from app import risk_analysis as ra

NOW = datetime(2026, 11, 19, tzinfo=timezone.utc)


def period(end, **kw):
    base = {"period_end": end, "revenue": 5.2e9, "operating_income": 1.1e9, "net_income": 8.0e8, "operating_cash_flow": 1.0e9, "free_cash_flow": 7.0e8,
            "gross_margin": 41.0, "operating_margin": 21.0, "net_margin": 15.0, "roe": 18.0, "debt_to_equity": 0.5, "current_ratio": 1.6,
            "interest_coverage": 9.0, "revenue_growth": 8.0, "net_income_growth": 5.0, "net_debt_to_ebitda": 1.0}
    base.update(kw)
    return base


FUND = {"name": "Acme Corporation", "sector": "Technology", "industry": "Software", "financial_currency": "USD", "annual": [period("2025-12-31", net_margin=20.0), period("2026-12-31", net_margin=9.0)],
        "valuation": [{"key": "pe", "label": "P/E (trailing)", "unit": "x", "value": 24.5, "available": True}, {"key": "pb", "label": "P/B", "unit": "x", "value": None, "available": False}],
        "insights": [{"category": "Profitability", "tone": "negative", "text": "Net margin fell from 20.0% to 9.0%."}], "issues": [{"severity": "warning", "area": "Freshness", "message": "Statements are 11 months old."}],
        "source": "Yahoo Finance", "symbol": "ACME"}
TECH = {"verdict": {"label": "Upward trend", "score": 0.6, "bullish": 6, "bearish": 1, "neutral": 2, "evaluated": 9}, "as_of": "2026-11-18", "latest_close": 123.45, "history_days": 500,
        "trend": {"available": True, "period_return_pct": 12.3, "direction": "upward", "strength": "moderate", "r_squared": 0.55, "volatility_pct": 28.0, "max_drawdown_pct": -14.0,
                  "high": 130.0, "high_date": "2026-10-01", "low": 100.0, "low_date": "2026-01-05"},
        "conditions": [{"name": "Price vs SMA 50", "signal": "bullish", "detail": "Close is 4.0% above the 50-day SMA."}], "warnings": []}
NEWS = {"company": "Acme Corporation", "window_days": 30, "overall": {"label": "Positive", "score": 70, "positive": 7, "neutral": 2, "negative": 1, "limited_data": False},
        "stats": {"total": 10, "official": 2, "media": 8, "conflict_level": "Low"}, "conflicts": {"level": "Low", "message": "No conflicting sentiment was found."},
        "engine": {"label": "Finance word list"}, "sources": [{"name": "Google News", "status": "ok"}, {"name": "Yahoo Finance news", "status": "failed", "error": "offline"}],
        "key_events": [{"category": "Earnings & Guidance", "title": "Acme reports record quarter", "date": "2026-11-17T09:00:00Z", "source_name": "Reuters", "url": "https://example.com/a",
                        "sentiment": "positive", "why_it_matters": "Earnings drive valuation."}]}
SOURCES = [{"source_type": "market_data", "title": "Daily prices (Yahoo Finance) for ACME", "source_url": "https://finance.yahoo.com/quote/ACME", "retrieved_at": "2026-11-19T01:00:00Z", "content_hash": "a" * 64},
           {"source_type": "financial_statements", "title": "Financial statements (Yahoo Finance) for ACME", "source_url": "https://finance.yahoo.com/quote/ACME/financials", "retrieved_at": "2026-11-19T01:00:00Z", "content_hash": "b" * 64},
           {"source_type": "news", "title": "Acme reports record quarter", "source_url": "https://example.com/a", "published_at": "2026-11-17T09:00:00", "retrieved_at": "2026-11-19T01:00:00Z", "content_hash": "c" * 64}]
TASK = {"task_id": 7, "ticker": "ACME", "market": "NASDAQ", "company_name": None, "period": "1y", "news_days": 30}


def prices():
    d = pd.bdate_range(end="2026-11-18", periods=520)
    return pd.DataFrame({"date": d, "close": 100 * np.cumprod(1 + np.random.default_rng(5).normal(0.0005, 0.013, 520))})


def agents(**over):
    a = {"fundamental": {"status": "completed", "output": FUND}, "technical": {"status": "completed", "output": TECH}, "news": {"status": "completed", "output": NEWS}}
    a.update(over)
    return a


def risk_for(a):
    return ra.analyse_risk(prices(), {k: {"status": v["status"], "output": v.get("output"), "reason": v.get("reason")} for k, v in a.items()}, symbol="ACME", now=NOW)


def make(a=None):
    a = a or agents()
    return rb.build_report(TASK, a, risk_for(a), SOURCES, NOW)


def sec(rep, sid):
    return [s for s in rep["sections"] if s["id"] == sid][0]


def test_full_report_has_all_sections_labels_and_citations():
    rep = make()
    assert [s["id"] for s in rep["sections"]] == ["overview", "fundamental", "technical", "news", "risk", "conflicts", "gaps"]
    assert rep["completeness"] == {"available": ["fundamental", "technical", "news", "risk"], "missing": [], "total": 4, "pct": 100}
    assert rep["title"] == "Research report: Acme Corporation (ACME)" and "no AI" in rep["generator"]
    kinds = set()
    for s in rep["sections"]:
        for b in s["blocks"]:
            kinds |= {r["kind"] for r in b.get("rows", []) if b["type"] == "facts"} | ({b["kind"]} if b["type"] in ("text", "table") else set()) | {i["kind"] for i in b.get("items", [])}
    assert {"fact", "calc", "rule"} <= kinds
    assert all(s["n"] == i + 1 for i, s in enumerate(rep["sources"]))
    news_items = [i for b in sec(rep, "news")["blocks"] if b["type"] == "bullets" for i in b["items"]]
    assert news_items[0]["refs"] == [3] and "Why it may matter" in news_items[0]["text"]
    assert any(s["refs"] == [2] for s in rep["executive_summary"]) and any(s["refs"] == [1] for s in rep["executive_summary"])


def test_figures_come_straight_from_the_agent_outputs():
    md = rb.to_markdown(make())
    for needle in ["5.20 B USD", "123.45", "Upward trend", "6 / 2 / 1 of 9", "P/E (trailing):** 24.50x", "70/100", "Acme reports record quarter", "https://example.com/a"]:
        assert needle in md, needle
    assert "P/B" not in md                                       # an unavailable valuation figure is not printed as if it were data


def test_conflict_from_the_spec_is_reported_not_resolved():
    rep = make()
    c = sec(rep, "conflicts")
    text = " ".join(i["text"] for b in c["blocks"] if b["type"] == "bullets" for i in b["items"])
    assert "Price trend is up but profitability is declining" in text and "not resolved" in c["blocks"][0]["text"]
    assert any("Conflict (high)" in s["text"] for s in rep["executive_summary"])


def test_unavailable_agent_gets_an_honest_section_and_no_invented_content():
    a = agents(news={"status": "unavailable", "output": None, "reason": "No news source could be reached"})
    rep = make(a)
    n = sec(rep, "news")
    assert not n["available"] and len(n["blocks"]) == 1 and "No news source could be reached" in n["blocks"][0]["text"] and "No findings are reported" in n["blocks"][0]["text"]
    assert rep["completeness"]["missing"] == ["news"] and rep["completeness"]["pct"] == 75
    assert not any(b["type"] in ("facts", "bullets") for b in n["blocks"])
    gaps = " ".join(i["text"] for b in sec(rep, "gaps")["blocks"] if b["type"] == "bullets" for i in b["items"])
    assert "News and sentiment is unavailable" in gaps
    assert any("News analysis is unavailable" in s["text"] for s in rep["executive_summary"])
    assert any("News and sentiment" in x and "unavailable" in x for x in rep["limitations"])


def test_report_without_risk_or_with_only_one_agent():
    a = agents(fundamental={"status": "unavailable", "output": None, "reason": "x"}, technical={"status": "unavailable", "output": None, "reason": "y"}, news={"status": "unavailable", "output": None, "reason": "z"})
    rep = rb.build_report(TASK, a, None, [], NOW)
    assert rep["completeness"]["pct"] == 0 and all(not sec(rep, i)["available"] for i in ("fundamental", "technical", "news", "risk"))
    md = rb.to_markdown(rep)
    assert "No source documents were saved" in md and rep["title"] == "Research report: ACME (ACME)"


def test_markdown_is_well_formed():
    md = rb.to_markdown(make())
    assert md.startswith("# Research report") and "## Executive summary" in md and "## Sources" in md and "## Limitations and uncertainty" in md
    assert "| Metric | 2025-12-31 | 2026-12-31 | Type |" in md and "\n1. Daily prices" in md
    assert rb.summary_text(make()).startswith("Fundamentals")


def test_pipes_in_values_do_not_break_tables():
    f = dict(FUND, name="A|B Corp")
    a = agents(fundamental={"status": "completed", "output": f})
    md = rb.to_markdown(rb.build_report(TASK, a, risk_for(a), SOURCES, NOW))
    assert "A\\|B Corp" in md


@pytest.mark.parametrize("name", ["Acme Corporation", "Tata Motors \u20b9 \u201cquoted\u201d \u2014 test \u00b7 \u2022"])
def test_pdf_renders_even_with_unicode(name):
    pytest.importorskip("reportlab")
    a = agents(fundamental={"status": "completed", "output": dict(FUND, name=name)})
    rep = rb.build_report(TASK, a, risk_for(a), SOURCES, NOW)
    pdf = rb.to_pdf(rep)
    assert pdf[:5] == b"%PDF-" and len(pdf) > 4000 and pdf.rstrip().endswith(b"%%EOF")


def test_pdf_of_a_report_with_everything_unavailable():
    pytest.importorskip("reportlab")
    a = {k: {"status": "unavailable", "output": None, "reason": "down"} for k in ("fundamental", "technical", "news")}
    assert rb.to_pdf(rb.build_report(TASK, a, None, [], NOW))[:5] == b"%PDF-"


def test_filename_is_safe():
    rep = make()
    rep["symbol"] = "../RELIANCE.NS"
    assert rb.filename(rep, "pdf") == "research_report_.._RELIANCE.NS_2026-11-19.pdf".replace("..", "..") or "/" not in rb.filename(rep, "pdf")
    assert "/" not in rb.filename(rep, "md") and rb.filename(rep, "md").endswith(".md")


def test_pdf_falls_back_to_plain_font_and_replaces_unsupported_characters(monkeypatch):
    pytest.importorskip("reportlab")
    monkeypatch.setattr(rb, "_font", lambda: ("Helvetica", "Helvetica-Bold", False))
    a = agents(fundamental={"status": "completed", "output": dict(FUND, name="Tata \u20b9 \u201cq\u201d \u2014 x")})
    pdf = rb.to_pdf(rb.build_report(TASK, a, risk_for(a), SOURCES, NOW))
    assert pdf[:5] == b"%PDF-"
