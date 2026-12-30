"""Tests for Module 10 (evaluation). The accuracy tests run the REAL Module 3, 4 and 6 engines and compare them with the independent
reference formulas in app/evaluation.py, so they double as verification of those modules' maths."""
import copy
import json
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from tests import test_report_builder as trb
from app import evaluation as ev
from app import risk_analysis as ra
from app.fundamental_analysis import analyse as fund_analyse
from app.technical_indicators import analyse_technical
from tests.test_fundamental_analysis import sample

NOW = datetime(2026, 11, 19, tzinfo=timezone.utc)


def prices(n=700, seed=11, end="2026-11-18", flat=False):
    d = pd.bdate_range(end=end, periods=n)
    close = np.full(n, 100.0) if flat else 100 * np.cumprod(1 + np.random.default_rng(seed).normal(0.0004, 0.014, n))
    return pd.DataFrame({"date": d, "open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": 1000})


def roundtrip(x):
    return json.loads(json.dumps(x, default=str))


# ---------------------------------------------------------------- calculation accuracy against the real engines
def test_fundamental_engine_agrees_with_independent_reference():
    out = roundtrip(fund_analyse(sample(), {"longName": "T", "sector": "Technology"}, None))
    r = ev.check_fundamental(out)
    assert r["available"] and r["total"] >= 20 and r["passed"] == r["total"], [c for c in r["checks"] if not c["passed"]]


def test_a_wrong_reported_ratio_is_caught():
    out = roundtrip(fund_analyse(sample(), {}, None))
    out["annual"][-1]["net_margin"] += 1.5
    out["annual"][-1]["revenue_growth"] = None
    bad = [c["name"] for c in ev.check_fundamental(out)["checks"] if not c["passed"]]
    assert any(n.startswith("net_margin") for n in bad) and any(n.startswith("revenue_growth") for n in bad)


def test_fundamental_check_unavailable_without_periods():
    assert not ev.check_fundamental(None)["available"] and not ev.check_fundamental({"annual": [], "quarterly": []})["available"]


@pytest.mark.parametrize("period", ["1mo", "3mo", "6mo", "1y", "5y"])
def test_technical_engine_agrees_with_independent_reference(period):
    df = prices()
    out = roundtrip(analyse_technical(df, period))
    r = ev.check_technical(out, df, period)
    assert r["available"] and r["total"] >= 14 and r["passed"] == r["total"], [c for c in r["checks"] if not c["passed"]]


def test_technical_check_ignores_prices_added_after_the_analysis():
    df = prices(end="2026-11-18")
    out = roundtrip(analyse_technical(df.iloc[:-30], "1y"))
    r = ev.check_technical(out, df, "1y")                       # 30 newer sessions exist now; only up to as_of are compared
    assert r["passed"] == r["total"]


def test_technical_short_and_flat_histories():
    short = prices(40)
    out = roundtrip(analyse_technical(short, "1y"))
    r = ev.check_technical(out, short, "1y")
    assert r["passed"] == r["total"]                            # indicators that need more history are unavailable on both sides
    flat = prices(300, flat=True)
    r2 = ev.check_technical(roundtrip(analyse_technical(flat, "1y")), flat, "1y")
    assert r2["passed"] == r2["total"], [c for c in r2["checks"] if not c["passed"]]


def test_tampered_indicator_is_caught():
    df = prices()
    out = roundtrip(analyse_technical(df, "1y"))
    for c in out["conditions"]:
        if c["id"] == "rsi_zone":
            c["value"] += 2.0
    out["trend"]["max_drawdown_pct"] -= 3
    bad = {c["name"] for c in ev.check_technical(out, df, "1y")["checks"] if not c["passed"]}
    assert bad == {"RSI (14)", "Maximum drawdown (%)"}


def test_risk_price_measures_agree_with_independent_reference():
    df = prices()
    risk = ra.analyse_risk(df, {}, symbol="X", now=NOW)
    r = ev.check_risk_price(risk, df)
    assert r["available"] and r["total"] == 6 and r["passed"] == 6, [c for c in r["checks"] if not c["passed"]]
    risk["price_risk"]["var"]["var95_1d_pct"] += 0.05
    assert [c["name"] for c in ev.check_risk_price(risk, df)["checks"] if not c["passed"]] == ["1-day value at risk, 95% (%)"]


def test_risk_check_unavailable_cases():
    assert not ev.check_risk_price(None, prices())["available"]
    risk = ra.analyse_risk(prices(30), {}, symbol="X", now=NOW)
    assert not ev.check_risk_price(risk, prices(30))["available"]


# ---------------------------------------------------------------- citations and completeness
def test_citation_metrics_on_a_real_report():
    rep = trb.make()
    m = ev.citation_metrics(rep)
    assert m["available"] and m["claims"] > 10 and 0 < m["cited"] <= m["claims"]
    assert m["correctness_pct"] == 100.0 and m["failed_checks"] == []
    assert m["coverage_pct"] == round(100 * m["cited"] / m["claims"], 1)
    texts = " ".join(c["text"] for c in m["uncited_claims"])
    assert "Ticker" not in texts and "Market" not in texts                 # request settings need no source
    assert "Items retrieved" in texts                                        # an aggregate of many items is reported as uncited, not hidden


def test_wrong_kind_of_source_and_wrong_headline_are_flagged():
    rep = copy.deepcopy(trb.make())
    tech = [s for s in rep["sections"] if s["id"] == "technical"][0]
    tech["blocks"][0]["rows"][1]["refs"] = [2]                             # a financial-statement source cited for a price statement
    news = [s for s in rep["sections"] if s["id"] == "news"][0]
    next(b for b in news["blocks"] if b["type"] == "bullets")["items"][0]["refs"] = [3]
    rep["sources"][2]["title"] = "A completely different headline"
    m = ev.citation_metrics(rep)
    problems = " | ".join(x["problem"] for x in m["failed_checks"])
    assert "cannot support a technical statement" in problems and "headline does not match" in problems
    assert m["correctness_pct"] < 100


def test_missing_source_number_and_missing_hash_are_flagged():
    rep = copy.deepcopy(trb.make())
    rep["sources"][0]["content_hash"] = None
    next(s for s in rep["sections"] if s["id"] == "overview")["blocks"][0]["rows"][0]["refs"] = [99]
    problems = " | ".join(x["problem"] for x in ev.citation_metrics(rep)["failed_checks"])
    assert "does not exist" in problems and "no content hash" in problems


def test_no_report_means_unavailable():
    assert not ev.citation_metrics(None)["available"] and not ev.report_completeness(None)["available"]


def test_report_completeness_structure_vs_analyses():
    full = ev.report_completeness(trb.make())
    assert full["structure_pct"] == 100.0 and full["missing_parts"] == [] and full["analyses_available_pct"] == 100
    a = trb.agents(news={"status": "unavailable", "output": None, "reason": "x"})
    part = ev.report_completeness(trb.make(a))
    assert part["structure_pct"] == 100.0 and part["analyses_available_pct"] == 75 and part["analyses_missing"] == ["news"]
    rep = copy.deepcopy(trb.make())
    rep["sections"] = [s for s in rep["sections"] if s["id"] != "conflicts"]
    rep["limitations"] = []
    m = ev.report_completeness(rep)
    assert set(m["missing_parts"]) == {"Section: conflicts", "Limitations and uncertainty"} and m["structure_pct"] < 100


# ---------------------------------------------------------------- operational metrics
def task(tid, status, secs, agents, report=True, pct=100):
    t0 = datetime(2026, 11, 19, 10, 0, 0)
    return {"task_id": tid, "status": status, "created_at": t0, "completed_at": None if status == "processing" else t0 + timedelta(seconds=secs),
            "agents": agents, "report": report, "report_pct": pct}


def ag(status, attempts=1, dur=2.0):
    return {"status": status, "attempts": attempts, "duration_s": dur}


def test_operational_metrics_hand_computed():
    ok = {n: ag("completed") for n in ev.ANALYSES}
    tasks = [task(1, "completed", 60, ok),
             task(2, "completed", 90, {**ok, "news": ag("unavailable", 3)}, pct=75),
             task(3, "failed", 30, {n: ag("unavailable") for n in ev.ANALYSES}, report=False, pct=None),
             task(4, "completed", 120, {**ok, "fundamental": ag("completed", 2, 8.0)}),
             task(5, "processing", 0, {n: ag("pending", 0, None) for n in ev.ANALYSES}, report=False, pct=None)]
    m = ev.operational(tasks)
    assert m["tasks"] == 4                                                   # the running task is not counted
    assert m["task_completion_rate"] == 75.0 and m["full_completion_rate"] == 50.0
    assert m["per_agent"]["news"]["runs"] == 4 and m["per_agent"]["news"]["completion_rate"] == 50.0
    assert m["per_agent"]["fundamental"]["mean_duration_s"] == round((2 + 2 + 2 + 8) / 4, 2)
    assert m["error_recovery"] == {**m["error_recovery"], "agent_runs_needing_retry": 2, "recovered": 1, "gave_up": 1, "recovery_rate": 50.0}
    assert m["response_time"] == {"n": 4, "mean_s": 75.0, "median_s": 75.0, "p90_s": 111.0, "min_s": 30.0, "max_s": 120.0}
    assert m["report"]["generated"] == 3 and m["report"]["mean_analyses_available_pct"] == round((100 + 75 + 100) / 3, 1)
    assert m["operational_cost"]["model_cost_usd"] == 0.0


def test_operational_recovery_rate_is_undefined_without_failures():
    ok = {n: ag("completed") for n in ev.ANALYSES}
    m = ev.operational([task(1, "completed", 50, ok)])
    assert m["error_recovery"]["recovery_rate"] is None and m["task_completion_rate"] == 100.0
    assert not ev.operational([])["available"] and not ev.operational([task(1, "processing", 0, ok)])["available"]


# ---------------------------------------------------------------- one task end to end, and the document
def test_evaluate_task_on_real_engine_outputs_passes_everything():
    df = prices()
    fund = roundtrip(fund_analyse(sample(), {"longName": "T", "sector": "Technology"}, None))
    tech = roundtrip(analyse_technical(df, "1y"))
    agents = {"fundamental": {"status": "completed", "output": fund}, "technical": {"status": "completed", "output": tech}, "news": {"status": "completed", "output": trb.NEWS}}
    risk = roundtrip(ra.analyse_risk(df, agents, symbol="T", now=NOW))
    rep = roundtrip(trb.rb.build_report(trb.TASK, agents, risk, trb.SOURCES, NOW))
    e = ev.evaluate_task(trb.TASK, agents, risk, rep, df)
    g = e["calculation_accuracy"]
    assert g["rate"] == 100.0 and g["total"] > 40 and all(v["available"] for v in g["groups"].values())
    assert e["citations"]["correctness_pct"] == 100.0 and e["report_completeness"]["structure_pct"] == 100.0


def test_evaluate_task_reports_why_a_group_was_not_checked():
    agents = {"fundamental": {"status": "unavailable", "output": None}, "technical": {"status": "unavailable", "output": None}, "news": {"status": "unavailable", "output": None}}
    e = ev.evaluate_task(trb.TASK, agents, None, None, None, prices_error="Yahoo Finance unreachable")
    g = e["calculation_accuracy"]["groups"]
    assert g["technical"]["available"] is False and "Yahoo Finance unreachable" in g["technical"]["reason"] and e["calculation_accuracy"]["rate"] is None


def test_markdown_document_lists_failures_and_limits():
    df = prices()
    out = roundtrip(analyse_technical(df, "1y"))
    out["latest_close"] += 5
    agents = {"technical": {"status": "completed", "output": out}}
    e = ev.evaluate_task({**trb.TASK, "period": "1y"}, agents, None, trb.make(), df)
    ok = {n: ag("completed") for n in ev.ANALYSES}
    md = ev.to_markdown(ev.operational([task(1, "completed", 60, ok)]), [e], NOW)
    for needle in ["# Testing and evaluation results", "## Operational metrics", "Task completion rate: 100.0%", "Failed calculation checks", "Technical: Latest close",
                   "Uncited claims", "## Limitations of this evaluation", "model cost is zero"]:
        assert needle in md, needle
    assert "No task was evaluated" in ev.to_markdown(ev.operational([]), [], NOW)


# ---------------------------------------------------------------- AI cost and AI-text check
def test_cost_is_summed_from_reported_usage_and_zero_without_the_model():
    from datetime import datetime, timedelta
    t0 = datetime(2026, 1, 1)
    base = {"status": "completed", "created_at": t0, "completed_at": t0 + timedelta(seconds=30), "agents": {}, "report": True, "report_pct": 100}
    none = ev.operational([{**base, "task_id": 1}])["operational_cost"]
    assert none["model_cost_usd"] == 0.0 and none["tasks_with_ai"] == 0
    u1 = {"calls": 2, "prompt_tokens": 3000, "output_tokens": 500, "cost_usd": 0.0075}
    u2 = {"calls": 1, "prompt_tokens": 1000, "output_tokens": 200, "cost_usd": 0.003}
    c = ev.operational([{**base, "task_id": 1, "ai_usage": u1}, {**base, "task_id": 2, "ai_usage": u2}, {**base, "task_id": 3}])["operational_cost"]
    assert c["model_cost_usd"] == 0.0105 and c["cost_per_task_usd"] == 0.0035 and c["tasks_with_ai"] == 2 and c["llm_calls"] == 3 and c["tokens"] == 4700


def test_ai_text_check_catches_a_number_that_is_not_in_the_report():
    from app import ai_narrative as ai
    from app import report_builder as rb
    rep = trb.make()
    good = {"summary": [{"text": "The technical trend is Upward trend as of 2026-11-18, with a latest close of 123.45 [1].", "refs": [1]},
                        {"text": "Net margin fell to 9.0% from 20.0%.", "refs": []}], "sections": {}}
    rep = rb.apply_narrative(rep, {"summary": good["summary"], "sections": {}, "model": "m", "usage": None})
    assert ev.ai_text_check(rep)["passed"] == 2
    rep["executive_summary"][0]["text"] = "The latest close of 999.99 shows strength."          # tampered after storage
    r = ev.ai_text_check(rep)
    assert r["available"] and r["passed"] == 1 and "999.99" in r["failed"][0]["problems"][0]
    assert ev.ai_text_check(trb.make())["available"] is False and ev.ai_text_check(None)["available"] is False
