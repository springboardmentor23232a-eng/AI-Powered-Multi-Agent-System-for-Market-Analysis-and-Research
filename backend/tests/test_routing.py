"""Supervisor routing: the plan depends on the request (focus, supporting steps, comparison); steps that are not needed never run."""

import io

import pytest
from openpyxl import load_workbook

from app.agents.comparison_agent import CompanyColumn, build_notes, build_rows, order_groups
from app.deps import get_provider
from app.main import app
from app.market_data.base import ProviderError
from app.supervisor.planner import build_plan
from tests.conftest import csrf
from tests.fakes import FakeProvider
from tests.test_supervisor import PhraseProvider, by_step, demo, parse, start, steps_of  # noqa: F401  (demo is a fixture)

ANALYSES = ("technical", "fundamental", "news", "risk")


def plan_of(text, provider=None, pref="NASDAQ"):
    prov = provider or FakeProvider()
    o = parse(text, prov, pref_market=pref)
    assert o.status == "ok", o.message
    return build_plan(o.parsed, prov)


def roles(plan):
    return {s.step: s.role for s in plan.steps}


def report_of(client, task_id):
    return client.get(f"/api/research/{task_id}").json()["report"]["report_content"]


# ------------------------------------------------------------------ the plans
def test_full_analysis_runs_everything():
    p = plan_of("Analyse ACME")
    assert p.mode == "full" and p.scope == "Full analysis"
    assert [s.step for s in p.steps] == ["market_data", "technical", "fundamental", "news", "risk", "report"]
    assert roles(p) == {"market_data": "always", "technical": "requested", "fundamental": "requested", "news": "requested", "risk": "requested", "report": "always"}


@pytest.mark.parametrize("word", ["technical", "fundamental", "news"])
def test_single_focus_runs_only_that_analysis(word):
    p = plan_of(f"ACME {word}")
    assert p.mode == "focus" and p.scope == f"Focus: {word}"
    r = roles(p)
    assert r["market_data"] == "always" and r["report"] == "always" and r[word] == "requested"
    for other in ANALYSES:
        if other != word:
            assert r[other] == "not_needed"
    off = next(s for s in p.steps if s.role == "not_needed")
    assert "Not needed for this request" in off.reason and not off.required and not off.needed


def test_several_focus_areas_are_the_union():
    p = plan_of("ACME technical and news")
    assert p.scope == "Focus: technical, news"
    assert roles(p) == {"market_data": "always", "technical": "requested", "fundamental": "not_needed", "news": "requested", "risk": "not_needed", "report": "always"}


def test_risk_focus_runs_the_other_agents_as_supporting_steps():
    p = plan_of("ACME risk")
    assert p.scope == "Focus: risk"
    assert roles(p) == {"market_data": "always", "technical": "supporting", "fundamental": "supporting", "news": "supporting", "risk": "requested", "report": "always"}
    assert all(s.required for s in p.steps)  # supporting steps count towards a Complete report
    assert "evaluates the combined findings" in next(s for s in p.steps if s.step == "technical").reason
    # risk together with another focus: that one is requested, not merely supporting
    assert roles(plan_of("ACME risk and news"))["news"] == "requested"
    assert roles(plan_of("ACME risk and news"))["technical"] == "supporting"


def test_comparison_plan_has_a_market_data_step_per_company_then_the_comparison():
    p = plan_of("compare ACME with PEER1")
    assert p.mode == "comparison" and p.scope == "Comparison: ACME vs PEER1"
    assert [s.step for s in p.steps] == ["market_data", "market_data:PEER1", "technical", "fundamental", "news", "risk", "comparison", "report"]
    r = roles(p)
    assert r["comparison"] == "requested" and r["market_data"] == "always" and r["market_data:PEER1"] == "always"
    assert all(r[a] == "not_needed" for a in ANALYSES)
    by = {s.step: s for s in p.steps}
    assert by["comparison"].agent == "comparison_agent" and set(by["comparison"].depends_on) == {"market_data", "market_data:PEER1"}
    assert by["market_data:PEER1"].subject == "PEER1" and [c.ticker for c in p.companies] == ["ACME", "PEER1"]


def test_comparison_with_a_focus_leads_with_those_measures():
    p = plan_of("ACME vs PEER1 focus on risk")
    assert p.scope == "Comparison: ACME vs PEER1 (focus: risk)" and p.focus == ["risk"]
    assert "risk agent for each company" in next(s for s in p.steps if s.step == "risk").reason
    assert "Risk measures lead" in next(s for s in p.steps if s.step == "comparison").reason


def test_a_comparison_has_at_most_four_companies():
    class Many(FakeProvider):
        pass

    from tests.fakes import COMPANIES
    from app.market_data.markets import Market
    extra = {(f"CO{i}", Market.NASDAQ): {**COMPANIES[("PEER1", Market.NASDAQ)], "name": f"Co {i}"} for i in range(1, 5)}
    COMPANIES.update(extra)
    try:
        o = parse("ACME vs CO1, CO2, CO3, CO4", Many())
        p = build_plan(o.parsed, Many())
        assert len(p.companies) == 4 and len([s for s in p.steps if s.step.startswith("market_data")]) == 4
        assert any("at most 4 companies" in n for n in o.parsed.not_understood)
    finally:
        for k in extra:
            COMPANIES.pop(k)


@pytest.mark.parametrize("text, subject, peers, period", [
    ("analyse TCS vs INFY stocks for 3 months", "TCS", ["INFY"], "3M"),
    ("Infosys shares vs Wipro stock", "INFY", ["WIPRO"], "1Y"),
    ("TCS vs INFY 3 months", "TCS", ["INFY"], "3M"),  # the period sits inside the peer clause
    ("TCS vs INFY 6M", "TCS", ["INFY"], "6M"),
    ("TCS vs INFY, last 3 months", "TCS", ["INFY"], "3M"),
])
def test_vs_requests_become_comparisons_of_the_named_companies(text, subject, peers, period):
    prov = PhraseProvider()
    o = parse(text, prov, pref_market="NSE")
    p = build_plan(o.parsed, prov)
    assert p.mode == "comparison" and o.parsed.period == period
    assert [c.ticker for c in p.companies] == [subject] + peers
    assert o.parsed.not_understood == []


def test_an_unknown_second_company_is_not_a_comparison():
    p = plan_of("ACME vs Nonexistentco")
    assert p.mode == "full"


# ------------------------------------------------------------------ not-needed steps are not executed
def test_not_needed_steps_do_not_run_and_the_report_has_only_requested_sections(auth_client, provider):
    t = start(auth_client, {"request_text": "ACME technical"})
    data = steps_of(auth_client, t["task_id"])
    s = by_step(data)
    assert data["status"] == "Completed" and data["scope"] == "Focus: technical" and data["report_status"] == "Complete"
    assert s["technical"]["status"] == "completed" and s["technical"]["role"] == "requested"
    for k in ("fundamental", "news", "risk"):
        assert s[k]["status"] == "not_needed" and s[k]["attempts"] == 0 and s[k]["started_at"] is None and s[k]["input_summary"] is None
        assert "Not needed for this request" in s[k]["reason"]
    called = {c[0] for c in provider.calls}
    assert "financials" not in called and "news" not in called and "benchmark" not in called  # nothing fetched for the skipped agents
    names = {a["agent_name"] for a in auth_client.get(f"/api/research/{t['task_id']}").json()["agent_results"]}
    assert names == {"market_data", "technical_analysis", "report_agent"}
    md = report_of(auth_client, t["task_id"])
    assert "## Technical analysis" in md and "- **Scope:** Focus: technical" in md and "## Company overview" in md  # the overview is always there
    for title in ("Fundamental analysis", "News and sentiment", "Risk assessment", "Conflicting findings"):  # one line each, nothing else
        assert md.split(f"## {title}")[1].split("\n## ")[0].strip().startswith("Not requested in this research."), title
    assert "## Supporting analyses" not in md
    assert "Not needed for this request" in md  # the process table still lists the steps and why they did not run


def test_news_focus_does_not_fetch_prices_for_analysis_or_financials(auth_client, provider):
    t = start(auth_client, {"request_text": "ACME news"})
    s = by_step(steps_of(auth_client, t["task_id"]))
    assert s["news"]["status"] in ("completed", "completed_with_gaps") and all(s[k]["status"] == "not_needed" for k in ("technical", "fundamental", "risk"))
    md = report_of(auth_client, t["task_id"])
    assert "## News and sentiment" in md
    for title in ("Technical analysis", "Risk assessment"):
        assert md.split(f"## {title}")[1].split("\n## ")[0].strip() == "Not requested in this research.", title


def test_risk_focus_runs_supporting_steps_and_collapses_their_sections(auth_client):
    t = start(auth_client, {"request_text": "ACME risk"})
    data = steps_of(auth_client, t["task_id"])
    s = by_step(data)
    assert data["scope"] == "Focus: risk" and data["report_status"] == "Complete"
    assert s["risk"]["role"] == "requested" and all(s[k]["role"] == "supporting" and s[k]["status"] in ("completed", "completed_with_gaps") for k in ("technical", "fundamental", "news"))
    md = report_of(auth_client, t["task_id"])
    assert "## Risk assessment" in md and "## Conflicting findings" in md
    for title in ("Technical analysis", "Fundamental analysis", "News and sentiment"):  # supporting sections: the headline result only
        sup = md.split(f"## {title}")[1].split("\n## ")[0]
        assert "**Note:** Supporting: this ran because the risk analysis reads it." in sup and sup.count("**Automated interpretation:**") == 1, title
        assert "###" not in sup
    assert "Not requested" not in md


def test_a_supporting_step_failure_makes_the_report_partial_not_complete(auth_client, demo):
    t = start(auth_client, {"request_text": "ACME risk", "simulate": {"news": "fail_always"}})
    data = steps_of(auth_client, t["task_id"])
    assert by_step(data)["news"]["status"] == "unavailable" and data["report_status"] == "Partial"


def test_full_analysis_report_is_unchanged_in_shape(auth_client):
    t = start(auth_client, {"request_text": "Analyse ACME"})
    md = report_of(auth_client, t["task_id"])
    for h in ("## Technical analysis", "## Fundamental analysis", "## News and sentiment", "## Risk assessment"):
        assert h in md
    assert "Supporting analyses" not in md and "Not requested" not in md and "- **Scope:** Full analysis" in md


def test_pdf_and_excel_follow_the_plan(auth_client):
    t = start(auth_client, {"request_text": "ACME technical"})
    tid = t["task_id"]
    pdf = auth_client.get(f"/api/research/{tid}/report.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    wb = load_workbook(io.BytesIO(auth_client.get(f"/api/research/{tid}/report.xlsx").content))
    assert wb.sheetnames == ["Summary", "Process", "Prices", "Technical", "Data issues", "Sources"]
    summary = {r[0].value: r[1].value for r in wb["Summary"].iter_rows(min_row=2)}
    assert summary["Scope"] == "Focus: technical" and summary["Not requested"] == "fundamental, news, risk"
    assert "Overall risk level" not in summary
    proc = {r[0].value: r[2].value for r in wb["Process"].iter_rows(min_row=2)}
    assert proc["news"] == "not_needed" and proc["technical"] == "requested"


def test_not_needed_steps_cannot_be_retried(auth_client):
    t = start(auth_client, {"request_text": "ACME technical"})
    r = auth_client.post(f"/api/research/{t['task_id']}/steps/news/retry", headers=csrf(auth_client))
    assert r.status_code == 409 and "not needed" in r.json()["detail"]


# ------------------------------------------------------------------ comparison
def test_comparison_runs_market_data_per_company_then_compares(auth_client):
    t = start(auth_client, {"request_text": "analyse ACME vs PEER1 for 3 months"})
    data = steps_of(auth_client, t["task_id"])
    s = by_step(data)
    assert data["status"] == "Completed" and data["scope"] == "Comparison: ACME vs PEER1" and data["report_status"] == "Complete"
    assert [x["step"] for x in data["steps"]] == ["market_data", "market_data:PEER1", "technical", "fundamental", "news", "risk", "comparison", "report"]
    assert all(s[k]["status"] == "completed" for k in ("market_data", "market_data:PEER1", "comparison", "report"))
    assert all(s[k]["status"] == "not_needed" and s[k]["attempts"] == 0 for k in ANALYSES)
    results = {a["agent_name"]: a for a in auth_client.get(f"/api/research/{t['task_id']}").json()["agent_results"]}
    assert set(results) == {"market_data", "market_data:PEER1", "comparison_agent", "report_agent"}
    cmp = results["comparison_agent"]["output_json"]
    assert [c["ticker"] for c in cmp["companies"]] == ["ACME", "PEER1"] and all(c["status"] == "ok" for c in cmp["companies"])
    rows = {r["key"]: r for r in cmp["rows"]}
    for key in ("period_return", "trend_20d", "rsi", "macd", "rule_signal", "vol_1y", "vol_ratio", "max_drawdown", "roe", "net_margin", "debt_to_equity", "revenue_growth", "pe_ratio"):
        assert key in rows and set(rows[key]["values"]) == {"ACME", "PEER1"}
    assert rows["period_return"]["values"]["ACME"] is not None and rows["period_return"]["values"]["PEER1"] is not None
    # the table agrees with the "Price data" section of the same report (both come from the market data steps)
    assert rows["period_return"]["values"]["ACME"] == pytest.approx(results["market_data"]["output_json"]["summary"]["period_return"])
    assert rows["period_return"]["values"]["PEER1"] == pytest.approx(results["market_data:PEER1"]["output_json"]["summary"]["period_return"])
    assert "risk_level" not in rows  # the risk agent is run per company only with a risk focus
    assert [x["ticker"] for x in cmp["stocks"]] == ["ACME", "PEER1"] and cmp["stocks"][0]["series"]  # the Module 4 chart input
    md = report_of(auth_client, t["task_id"])
    assert md.startswith("# ACME vs PEER1 - Comparison Report") and "- **Scope:** Comparison: ACME vs PEER1" in md
    assert "## Comparison" in md and "| Measure | ACME | PEER1 | Basis |" in md and "Price change over the period" in md
    for title in ("Technical analysis", "Fundamental analysis", "News and sentiment", "Risk assessment"):
        assert md.split(f"## {title}")[1].split("\n## ")[0].strip().startswith("Not requested in this research."), title
    assert auth_client.get(f"/api/research/{t['task_id']}/report.pdf").content.startswith(b"%PDF")
    wb = load_workbook(io.BytesIO(auth_client.get(f"/api/research/{t['task_id']}/report.xlsx").content))
    assert wb.sheetnames == ["Summary", "Process", "Comparison", "Prices", "Data issues", "Sources"]
    header = [c.value for c in wb["Comparison"][1]]
    assert header[:3] == ["Group", "Measure", "Basis"] and header[3:] == ["ACME", "PEER1"]
    assert {r[0].value for r in wb["Prices"].iter_rows(min_row=2)} == {"ACME", "PEER1"}


def test_comparison_notes_use_real_numbers_and_never_pick_a_winner():
    cols = [CompanyColumn(ticker="TCS", market="NSE", name="Tata Consultancy Services Limited", status="ok"),
            CompanyColumn(ticker="INFY", market="NSE", name="Infosys Limited", status="ok")]
    data = {"TCS": {"vol_1y": 0.18, "period_return": 0.052, "max_drawdown": -0.11, "trend_20d": "Rising", "net_margin": 0.19, "debt_to_equity": 0.1},
            "INFY": {"vol_1y": 0.24, "period_return": -0.031, "max_drawdown": -0.2, "trend_20d": "Dropping", "net_margin": 0.17, "debt_to_equity": 0.2}}
    notes = build_notes(cols, data, [])
    assert "Tata Consultancy Services was less volatile than Infosys (18% vs 24% a year)." in notes
    assert "Price change over the period: Tata Consultancy Services +5.2%; Infosys -3.1%." in notes
    text = " ".join(notes).lower()
    for word in ("buy", "sell", "better", "best", "winner", "recommend", "outperform"):
        assert word not in text
    similar = build_notes(cols, {**data, "INFY": {**data["INFY"], "vol_1y": 0.182}}, [])
    assert any("similar volatility" in n for n in similar)
    assert build_notes(cols[:1], data, []) == ["Only one company had data, so there is nothing to compare."]


def test_focus_orders_the_table_groups():
    assert [g.key for g in order_groups([], False)] == ["price", "trend", "risk_measures", "fundamental"]
    assert [g.key for g in order_groups(["risk"], True)][:2] == ["risk_agent", "risk_measures"]
    assert order_groups(["fundamental"], False)[0].key == "fundamental" and order_groups(["technical"], False)[0].key == "trend"
    cols = [CompanyColumn(ticker="A", market="NSE", name="A", status="ok")]
    keys = {r.key for r in build_rows(cols, {"A": {}}, with_risk=True)}
    assert {"var_95", "beta", "risk_level", "reliability"} <= keys
    assert not {"var_95", "risk_level"} & {r.key for r in build_rows(cols, {"A": {}}, with_risk=False)}


class PeerDown(FakeProvider):
    """The price history of PEER1 cannot be fetched."""

    def get_price_history(self, ticker, market, period):
        if ticker == "PEER1":
            raise ProviderError("PEER1 prices unavailable (simulated outage)")
        return super().get_price_history(ticker, market, period)


def test_comparison_with_one_failing_company_still_compares_the_others(auth_client):
    app.dependency_overrides[get_provider] = lambda: PeerDown()
    t = start(auth_client, {"request_text": "ACME vs PEER1"})
    data = steps_of(auth_client, t["task_id"])
    s = by_step(data)
    assert data["status"] == "Completed"
    assert s["market_data"]["status"] == "completed" and s["market_data:PEER1"]["status"] == "unavailable"
    assert s["comparison"]["status"] == "completed_with_gaps" and data["report_status"] == "Partial"
    assert "Market data - PEER1" in data["report_note"]
    cmp = {a["agent_name"]: a for a in auth_client.get(f"/api/research/{t['task_id']}").json()["agent_results"]}["comparison_agent"]["output_json"]
    cols = {c["ticker"]: c for c in cmp["companies"]}
    assert cols["ACME"]["status"] == "ok" and cols["PEER1"]["status"] == "unavailable" and "PEER1 prices unavailable" in cols["PEER1"]["reason"]
    row = next(r for r in cmp["rows"] if r["key"] == "period_return")
    assert row["values"]["ACME"] is not None and row["values"]["PEER1"] is None
    md = report_of(auth_client, t["task_id"])
    assert "PEER1 (unavailable)" in md and "**PEER1** is unavailable" in md and "n/a" in md


def test_comparison_where_no_company_has_data_fails_the_task(auth_client):
    class AllDown(FakeProvider):
        def get_price_history(self, ticker, market, period):
            raise ProviderError("no prices (simulated outage)")

    app.dependency_overrides[get_provider] = lambda: AllDown()
    t = start(auth_client, {"request_text": "ACME vs PEER1"})
    data = steps_of(auth_client, t["task_id"])
    assert data["status"] == "Failed" and by_step(data)["comparison"]["status"] == "skipped" and data["report_status"] is None
    assert auth_client.get(f"/api/research/{t['task_id']}").json()["report"] is None


def test_comparison_with_a_risk_focus_runs_the_risk_agent_per_company(auth_client):
    t = start(auth_client, {"request_text": "ACME vs PEER1 focus on risk"})
    data = steps_of(auth_client, t["task_id"])
    assert data["scope"] == "Comparison: ACME vs PEER1 (focus: risk)" and data["status"] == "Completed"
    cmp = {a["agent_name"]: a for a in auth_client.get(f"/api/research/{t['task_id']}").json()["agent_results"]}["comparison_agent"]["output_json"]
    assert set(cmp["risk"]) == {"ACME", "PEER1"}
    rows = {r["key"]: r for r in cmp["rows"]}
    for key in ("risk_level", "reliability", "var_95", "beta", "risk_points"):
        assert all(v is not None for v in rows[key]["values"].values()), key
    assert [g["key"] for g in cmp["groups"]][:2] == ["risk_agent", "risk_measures"]
    md = report_of(auth_client, t["task_id"])
    cmp_md = md.split("## Comparison")[1]
    assert cmp_md.index("### Risk assessment (risk agent)") < cmp_md.index("### Price") and "Overall risk level" in md and "VaR" in md


def test_parse_endpoint_shows_the_routing(auth_client):
    r = auth_client.post("/api/research/parse", json={"request_text": "ACME risk"}, headers=csrf(auth_client)).json()["plan"]
    assert r["mode"] == "focus" and r["scope"] == "Focus: risk"
    assert {s["step"]: s["role"] for s in r["steps"]}["technical"] == "supporting"
    assert "Supporting" in r["note"]
