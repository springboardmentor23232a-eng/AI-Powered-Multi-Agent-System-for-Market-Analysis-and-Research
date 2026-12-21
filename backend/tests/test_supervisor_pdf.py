from datetime import datetime
from io import BytesIO

import pytest

from app.supervisor.pdf import build_pdf, clean
from test_supervisor import ProviderError, flaky, run


def _result(st):
    return {k: st.get(k) for k in ("understanding", "plan", "tasks", "links", "errors", "conflicts", "report", "log", "engine")}


def _text(pdf: bytes) -> str:
    from pypdf import PdfReader
    return "\n".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)


def test_pdf_contains_report_and_graph():
    st = run(news=flaky(2, ProviderError("Yahoo Finance could not be reached")))
    pdf = build_pdf(ticker="AAPL", market="NASDAQ", company="Apple Inc.", request="Full research on AAPL", run_at=datetime(2026, 12, 17, 9, 30), result=_result(st))
    assert pdf.startswith(b"%PDF-")
    text = _text(pdf)
    assert "Research report: Apple Inc." in text and "Executive summary" in text and "not investment advice" in text
    assert "How this report was produced" in text and "validate_output" in text and "ran 7x" in text  # the graph and its visit counts
    assert "News" in text and "3 of 3" in text  # the retried task


def test_pdf_refuses_when_no_report():
    with pytest.raises(ValueError):
        build_pdf(ticker="X", market="NASDAQ", company="X", request="x", run_at=None, result={"report": None, "tasks": {}, "plan": [], "log": []})


def test_clean_replaces_characters_the_pdf_font_lacks():
    assert clean("a → b ≥ c") == "a -> b >= c"
    assert "?" in clean("日本") and clean("“quoted” – ok") == "“quoted” – ok"


CHART_TITLES = ["Overall risk", "Revenue and net income", "Profit margins", "Price with 50-day", "relative strength index", "Tone of recent stories",
                "Sentiment by day", "Risk by category", "What lowered reliability", "Fall from the previous peak", "Possible price range"]


def test_pdf_draws_charts_from_the_stored_analyses():
    st = run()
    pdf = build_pdf(ticker="AAPL", market="NASDAQ", company="Apple Inc.", request="Full research on AAPL", run_at=None, result=_result(st), analyses=st["results"])
    text = _text(pdf)
    missing = [t for t in CHART_TITLES if t not in text]
    assert not missing, missing


def test_charts_are_skipped_when_an_analysis_is_missing():
    st = run()
    partial = {k: v for k, v in st["results"].items() if k != "News"}
    text = _text(build_pdf(ticker="AAPL", market="NASDAQ", company="Apple Inc.", request="x", run_at=None, result=_result(st), analyses=partial))
    assert "Tone of recent stories" not in text and "Price with 50-day" in text
    no_risk = {k: v for k, v in st["results"].items() if k != "Risk"}
    assert "Overall risk" not in _text(build_pdf(ticker="AAPL", market="NASDAQ", company="Apple Inc.", request="x", run_at=None, result=_result(st), analyses=no_risk))


def test_chart_builders_tolerate_empty_or_partial_data():
    from app.supervisor import charts
    for agent in ("Fundamental", "Technical", "News", "Risk"):
        assert charts.figures_for(agent, {}) == [] and charts.figures_for(agent, None) == []
    assert charts.figures_for("News", {"counts": {"positive": 3}, "timeline": [{"date": "2026-01-01", "score": None}]})  # a single-category donut still draws
    assert charts.revenue_income_bars({"series": {"revenue": {"2020": None}}, "years": ["2020"]}) is None
    assert charts.nice_ticks(5, 5)
