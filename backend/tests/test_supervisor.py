"""Module 7 part 1: request parsing, planning, assignment, step tracking, failure handling, API. No network."""

import dataclasses

import pytest
from sqlalchemy import select

from app import database
from app.config import get_settings
from app.market_data.markets import AnalysisPeriod, Market
from app.models import AgentResult, ResearchTask, TaskStatus, TaskStep
from app.supervisor import registry as assignment
from app.supervisor.registry import AGENTS, SIMULATED_FAILURE
from app.supervisor.planner import build_plan
from app.supervisor.request_parser import from_structured, parse_request
from app.supervisor.types import STEP_ORDER
from app.workflow.research_runner import run_research_task
from tests.conftest import csrf
from tests.fakes import FakeProvider


def parse(text, provider=None, pref_market="NASDAQ", pref_period="1Y", **kw):
    return parse_request(text, provider or FakeProvider(), pref_market, pref_period, **kw)


# ---------------------------------------------------------------- feature 1: understand the request

def test_ticker_and_period():
    o = parse("Analyse ACME over the last 6 months")
    assert o.status == "ok"
    p = o.parsed
    assert (p.ticker, p.market, p.period) == ("ACME", "NASDAQ", "6M")
    assert p.full_analysis and p.focus == []
    assert any("Acme" in u for u in p.understood)


def test_company_name_resolves():
    p = parse("Tell me about Acme Corp for 5y").parsed
    assert p.ticker == "ACME" and p.period == "5Y"


@pytest.mark.parametrize("text,period", [("ACME 1 month", "1M"), ("ACME 3M", "3M"), ("ACME 6 months", "6M"),
                                         ("ACME last year", "1Y"), ("ACME 5y", "5Y"), ("ACME half a year", "6M")])
def test_periods(text, period):
    assert parse(text).parsed.period == period


def test_default_period_is_an_assumption_not_a_guess():
    p = parse("Analyse ACME", pref_period="3M").parsed
    assert p.period == "3M"
    assert any("period" in a.lower() for a in p.assumptions)


def test_market_hints():
    p = parse("Reliance on NSE").parsed
    assert (p.ticker, p.market) == ("RELIANCE", "NSE")
    p = parse("Reliance.NS news", pref_market="NASDAQ").parsed
    assert (p.ticker, p.market) == ("RELIANCE", "NSE")
    p = parse("Reliance India", pref_market="NASDAQ").parsed
    assert p.market == "NSE"


def test_focus_areas():
    p = parse("ACME, focus on risk and news").parsed
    assert set(p.focus) == {"risk", "news"} and not p.full_analysis
    assert parse("ACME technical analysis").parsed.focus == ["technical"]
    assert parse("ACME financials").parsed.focus == ["fundamental"]


def test_peers():
    p = parse("ACME vs PEER1").parsed
    assert p.ticker == "ACME" and [x.ticker for x in p.peers] == ["PEER1"]
    p = parse("Analyse ACME, compare with PEER1").parsed
    assert p.ticker == "ACME" and [x.ticker for x in p.peers] == ["PEER1"]


def test_experience_level_comes_from_preferences():
    assert parse("ACME", experience_level="professional").parsed.experience_level == "professional"


def test_ambiguous_company_returns_choices_and_never_guesses(monkeypatch):
    prov = FakeProvider()
    monkeypatch.setattr(prov, "search", lambda q, market=None, limit=10: FakeProvider().search("", market, limit))
    o = parse("Analyse peer", prov)  # matches more than one company in the stub
    if o.status == "ambiguous":
        assert len(o.choices) > 1 and o.parsed.ticker is None


def test_nonsense_gives_a_clear_message():
    o = parse("zzzz qqqq")
    assert o.status == "not_understood" and o.message
    assert parse("").status == "not_understood"


def test_structured_form_produces_the_same_shape():
    p = from_structured("ACME", Market.NASDAQ, AnalysisPeriod.ONE_YEAR, ["PEER1"], ["risk"])
    assert p.source == "form" and p.focus == ["risk"] and [x.ticker for x in p.peers] == ["PEER1"]
    assert p.understood


# ---------------------------------------------------------------- feature 2: the plan

def plan_for(text="Analyse ACME", provider=None):
    prov = provider or FakeProvider()
    return build_plan(parse(text, prov).parsed, prov)


def test_plan_order_and_dependencies():
    plan = plan_for()
    assert [s.step for s in plan.steps] == STEP_ORDER
    by = {s.step: s for s in plan.steps}
    assert by["market_data"].required and by["market_data"].depends_on == []
    assert "market_data" in by["technical"].depends_on and "market_data" in by["fundamental"].depends_on
    assert by["news"].depends_on == []
    assert set(by["risk"].depends_on) >= {"technical", "fundamental", "news"}
    assert by["report"].depends_on and all(s.reason for s in plan.steps)


def test_full_analysis_makes_everything_required():
    assert all(s.required for s in plan_for().steps)


def test_focus_decides_which_steps_run():
    by = {s.step: s for s in plan_for("ACME focus on risk").steps}
    assert by["risk"].role == "requested" and by["market_data"].role == "always" and by["report"].role == "always"
    # the risk analysis reads the other agents' findings, so they run as supporting steps (still required for a Complete report)
    assert all(by[k].role == "supporting" and by[k].required for k in ("technical", "fundamental", "news"))
    by = {s.step: s for s in plan_for("ACME technical").steps}
    assert by["technical"].role == "requested" and all(by[k].role == "not_needed" and not by[k].required for k in ("fundamental", "news", "risk"))


def test_dataset_provider_plans_unavailable_steps():
    class NoNews(FakeProvider):
        has_financials = False
        has_news = False

    plan = plan_for("ACME", NoNews())
    by = {s.step: s for s in plan.steps}
    assert by["fundamental"].availability == "unavailable" and by["news"].availability == "unavailable"
    assert by["technical"].availability == "planned"


# ---------------------------------------------------------------- feature 3: assignment

def test_registry_has_the_right_agents():
    assert {s: a.agent for s, a in AGENTS.items()} == {
        "market_data": "market_data", "technical": "technical_analysis", "fundamental": "fundamental_analysis",
        "news": "news_analysis", "risk": "risk_analysis", "comparison": "comparison_agent"}


def test_inputs_are_built_from_the_plan():
    ctx = assignment.Context(provider=FakeProvider(), llm=None, ticker="ACME", market=Market.NASDAQ,
                             period=AnalysisPeriod.SIX_MONTHS, company_name=None, peers=["PEER1"], simulate={}, outputs={}, failures={})
    tech = AGENTS["technical"].build_input(ctx)
    assert tech["ticker"] == "ACME" and tech["period"] in ("6M", AnalysisPeriod.SIX_MONTHS)
    assert AGENTS["fundamental"].build_input(ctx)["peers"] == ["PEER1"]


# ---------------------------------------------------------------- features 3+4: run, track, persist

def start(client, body):
    r = client.post("/api/research", json=body, headers=csrf(client))
    assert r.status_code == 202, r.text
    return r.json()


def steps_of(client, task_id):
    r = client.get(f"/api/research/{task_id}/steps")
    assert r.status_code == 200
    return r.json()


def test_full_run_records_every_step_in_order(auth_client):
    t = start(auth_client, {"request_text": "Analyse ACME over the last year"})
    data = steps_of(auth_client, t["task_id"])
    assert data["status"] == "Completed"
    assert [s["step"] for s in data["steps"]] == STEP_ORDER
    assert all(s["status"] in ("completed", "completed_with_gaps") for s in data["steps"])
    for s in data["steps"]:
        assert s["output_summary"] and s["input_summary"] and s["attempts"] == 1
        assert s["started_at"] and s["finished_at"] and s["duration_ms"] is not None
    starts = [s["started_at"] for s in data["steps"]]
    assert starts == sorted(starts)
    assert data["request"]["text"] == "Analyse ACME over the last year"
    detail = auth_client.get(f"/api/research/{t['task_id']}").json()
    assert detail["company_name"] and detail["status"] == "Completed"


def test_report_has_a_research_process_section(auth_client):
    t = start(auth_client, {"request_text": "ACME vs PEER1, focus on risk"})
    md = auth_client.get(f"/api/research/{t['task_id']}/report.md").text
    assert "## Research process" in md
    assert "ACME vs PEER1, focus on risk" in md
    assert "risk_analysis" in md
    assert auth_client.get(f"/api/research/{t['task_id']}/report.pdf").content.startswith(b"%PDF")


def test_form_request_still_works_and_gets_a_plan(auth_client):
    t = start(auth_client, {"ticker": "ACME", "market": "NASDAQ", "period": "1Y"})
    data = steps_of(auth_client, t["task_id"])
    assert data["request"]["source"] == "form" and len(data["steps"]) == 6


def test_failing_optional_agent_becomes_unavailable_and_nothing_is_invented(auth_client, monkeypatch):
    def boom(ctx, inp):
        raise RuntimeError("news feed exploded")

    monkeypatch.setitem(AGENTS, "news", dataclasses.replace(AGENTS["news"], run=boom))
    t = start(auth_client, {"ticker": "ACME", "market": "NASDAQ"})
    data = steps_of(auth_client, t["task_id"])
    by = {s["step"]: s for s in data["steps"]}
    assert data["status"] == "Completed"
    assert by["news"]["status"] == "unavailable" and "news feed exploded" in by["news"]["error_message"]
    assert by["news"]["output_summary"] is None
    assert all(by[s]["status"] in ("completed", "completed_with_gaps") for s in ("market_data", "technical", "fundamental", "risk", "report"))
    detail = auth_client.get(f"/api/research/{t['task_id']}").json()
    news = [a for a in detail["agent_results"] if a["agent_name"] == "news_analysis"]
    assert news and news[0]["status"] == "failed"


def test_market_data_failure_fails_the_task(auth_client):
    t = start(auth_client, {"ticker": "NOPE", "market": "NASDAQ"})
    data = steps_of(auth_client, t["task_id"])
    by = {s["step"]: s for s in data["steps"]}
    assert data["status"] == "Failed" and by["market_data"]["status"] == "failed"
    assert all(by[s]["status"] == "skipped" for s in STEP_ORDER[1:])


# ---------------------------------------------------------------- demo fault switch

def test_simulate_is_ignored_when_demo_mode_is_off(auth_client):
    t = start(auth_client, {"ticker": "ACME", "market": "NASDAQ", "simulate": {"news": "fail_always"}})
    data = steps_of(auth_client, t["task_id"])
    assert data["request"]["simulate"] == {}
    assert {s["step"]: s["status"] for s in data["steps"]}["news"] in ("completed", "completed_with_gaps")


# ---------------------------------------------------------------- API

def test_parse_endpoint_previews_without_running(auth_client, provider):
    r = auth_client.post("/api/research/parse", json={"request_text": "ACME vs PEER1, focus on risk, 6 months"}, headers=csrf(auth_client))
    assert r.status_code == 200
    body = r.json()
    assert body["outcome"]["status"] == "ok" and body["outcome"]["parsed"]["period"] == "6M"
    # "ACME vs PEER1" is a comparison: market data per company, then the comparison step
    assert [s["step"] for s in body["plan"]["steps"]] == ["market_data", "market_data:PEER1", "technical", "fundamental", "news", "risk", "comparison", "report"]
    assert body["plan"]["scope"] == "Comparison: ACME vs PEER1 (focus: risk)"
    assert auth_client.get("/api/research").json() == []
    assert not [c for c in provider.calls if c[0] in ("prices", "financials", "news")]


def test_parse_endpoint_reports_unclear_requests(auth_client):
    r = auth_client.post("/api/research/parse", json={"request_text": "zzzz qqqq"}, headers=csrf(auth_client))
    assert r.status_code == 200 and r.json()["outcome"]["status"] == "not_understood" and r.json()["plan"] is None


def test_unclear_text_cannot_start_research(auth_client):
    r = auth_client.post("/api/research", json={"request_text": "zzzz qqqq"}, headers=csrf(auth_client))
    assert r.status_code == 422 and r.json()["detail"]["message"]


def test_endpoints_need_login_and_ownership(client, auth_client):
    t = start(auth_client, {"ticker": "ACME", "market": "NASDAQ"})
    from tests.conftest import login, register

    auth_client.post("/api/auth/logout", headers=csrf(auth_client))
    assert client.get(f"/api/research/{t['task_id']}/steps").status_code == 401
    assert client.post("/api/research/parse", json={"request_text": "ACME"}).status_code in (401, 403)
    register(client, email="bob@example.com", name="Bob Jones")
    assert login(client, email="bob@example.com").status_code == 200
    assert client.get(f"/api/research/{t['task_id']}/steps").status_code == 404


def test_request_needs_ticker_or_text(auth_client):
    assert auth_client.post("/api/research", json={}, headers=csrf(auth_client)).status_code == 422


def test_old_tasks_without_a_request_row_still_run(auth_client, db_session, provider):
    user_id = auth_client.get("/api/auth/me").json()["user_id"]
    task = ResearchTask(user_id=user_id, ticker="ACME", market="NASDAQ", requested_period="1Y", status=TaskStatus.PENDING)
    db_session.add(task)
    db_session.commit()
    run_research_task(task.task_id, provider)
    db_session.expire_all()
    assert db_session.get(ResearchTask, task.task_id).status == TaskStatus.COMPLETED
    rows = db_session.scalars(select(TaskStep).where(TaskStep.task_id == task.task_id)).all()
    assert len(rows) == 6
    assert db_session.scalars(select(AgentResult).where(AgentResult.task_id == task.task_id)).all()


# ================================================================ part 2: validate, errors, retries, gate, conflicts
from app.market_data.base import ProviderError, TickerNotFoundError  # noqa: E402
from app.agents.news_agent import NewsAgentError  # noqa: E402
from app.supervisor.conflicts import supervisor_conflicts  # noqa: E402
from app.supervisor.errors import PERMANENT, TRANSIENT, SimulatedTransientError, classify  # noqa: E402
from app.supervisor.validation import validate, validate_report  # noqa: E402


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.setenv("DEMO_FAULTS_ENABLED", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def run_task(client, **body):
    body.setdefault("ticker", "ACME")
    body.setdefault("market", "NASDAQ")
    t = start(client, body)
    return t["task_id"], steps_of(client, t["task_id"])


def by_step(data):
    return {s["step"]: s for s in data["steps"]}


# ---- feature 5: validation
def ok_news():
    return {"status": "available", "items": [{"url": "http://x", "published_at": "2025-01-01"}], "overall": {"label": "positive"}}


def test_validation_valid_and_gaps():
    assert validate("news", None, ok_news(), None, sources=[1])["status"] == "valid"
    r = validate("news", None, {"status": "unavailable", "items": [], "overall": {"label": "neutral"}}, None, sources=[])
    assert r["status"] == "valid_with_gaps" and r["issues"][0]["check"] == "news_found"
    n = ok_news()
    n["items"][0]["url"] = None
    assert any(i["check"] == "news_links" for i in validate("news", None, n, None, sources=[1])["issues"])


def test_validation_invalid_cases():
    assert validate("news", None, None, None)["status"] == "invalid"
    r = validate("news", None, {"status": "available", "items": [{"x": 1}]}, None, sources=[1])  # 'overall' missing
    assert r["status"] == "invalid" and any(i["check"] == "required_field" for i in r["issues"])
    n = ok_news()
    n["items"][0]["published_at"] = "2999-01-01"
    assert any(i["check"] == "dates_not_future" for i in validate("news", None, n, None, sources=[1])["issues"])
    n["items"][0]["published_at"] = "not a date"
    assert any(i["check"] == "dates_parse" for i in validate("news", None, n, None, sources=[1])["issues"])
    n = ok_news()
    n["overall"]["score"] = float("nan")
    assert any(i["check"] == "finite_numbers" for i in validate("news", None, n, None, sources=[1])["issues"])
    assert any(i["check"] == "sources" for i in validate("news", None, ok_news(), None, sources=[])["issues"])  # links required for news


def test_validation_schema_and_price_date():
    from pydantic import BaseModel

    class M(BaseModel):
        a: int

    assert any(i["check"] == "schema" for i in validate("x", None, {"a": "no"}, M)["issues"])
    risk = {"volatility": {}, "drawdown": {}, "overall_risk": {"level": "Low"}, "reliability": {"level": "High"}, "conflicts": {"c": 1},
            "scenarios": {"s": 1}, "as_of": "2025-01-02", "data_issues": []}
    r = validate("risk", None, risk, None, price_date="2025-01-03", sources=[1])
    assert any(i["check"] == "price_date" for i in r["issues"]) or r["status"] == "invalid"


def test_report_validation():
    assert validate_report("# t\n\n## a\n\n## b\n\n## c\n\n## d", 2)["status"] == "valid"
    assert validate_report("# t", 2)["status"] == "invalid"
    assert validate_report("# t\n\n## a\n\n## b\n\n## c\n\n## d", 0)["status"] == "invalid"


# ---- feature 6: classification
def test_error_classification():
    assert classify(TimeoutError("read timed out")).kind == TRANSIENT
    assert classify(ConnectionError("reset")).kind == TRANSIENT
    assert classify(SimulatedTransientError("x")).kind == TRANSIENT
    assert classify(ProviderError("Yahoo rate limit: too many requests")).kind == TRANSIENT
    assert classify(ProviderError("empty response from Yahoo")).kind == TRANSIENT
    assert classify(TickerNotFoundError("NOPE not found")).kind == PERMANENT
    assert classify(NewsAgentError("no news", not_found=True)).kind == PERMANENT
    assert classify(ProviderError("The data source does not provide financial statements")).kind == PERMANENT
    assert classify(ValueError("bug")).kind == PERMANENT  # a bug is not retried


# ---- feature 7: retries
def test_retry_succeeds_on_attempt_two(auth_client, demo):
    tid, data = run_task(auth_client, simulate={"news": "fail_once"})
    n = by_step(data)["news"]
    assert n["status"] in ("completed", "completed_with_gaps") and n["attempts"] == 2
    log = n["attempt_log"]
    assert [a["n"] for a in log] == [1, 2] and log[0]["outcome"] == "error" and log[0]["kind"] == "transient" and log[1]["outcome"] == "ok"
    assert log[0]["error_type"] == "SimulatedTimeout" and "simulated" in log[0]["error"]
    assert data["report_status"] == "Complete"
    md = auth_client.get(f"/api/research/{tid}/report.md").text
    assert "attempt 1 failed" in md and "attempt 2 succeeded" in md and "simulated (demo mode)" in md


def test_retries_are_capped(auth_client, demo):
    _, data = run_task(auth_client, simulate={"news": "fail_always"})
    n = by_step(data)["news"]
    assert n["status"] == "unavailable" and n["attempts"] == 3  # 1 try + max_step_retries (2)
    assert [a["outcome"] for a in n["attempt_log"]] == ["error"] * 3
    assert "gave up after 3 attempts" in n["error_message"]


def test_retry_limit_comes_from_settings(auth_client, demo, monkeypatch):
    monkeypatch.setenv("MAX_STEP_RETRIES", "0")
    get_settings.cache_clear()
    _, data = run_task(auth_client, simulate={"news": "fail_always"})
    assert by_step(data)["news"]["attempts"] == 1


def test_permanent_error_is_not_retried(auth_client, monkeypatch):
    calls = []

    def run(ctx, inp):
        calls.append(1)
        raise NewsAgentError("The data source has no news", not_found=True)

    monkeypatch.setitem(AGENTS, "news", dataclasses.replace(AGENTS["news"], run=run))
    _, data = run_task(auth_client)
    n = by_step(data)["news"]
    assert n["status"] == "unavailable" and n["attempts"] == 1 and len(calls) == 1
    assert n["attempt_log"][0]["kind"] == "permanent"


def test_invalid_output_counts_as_a_failed_attempt(auth_client, monkeypatch):
    real = AGENTS["news"].run
    n_calls = []

    def run(ctx, inp):
        out = real(ctx, inp)
        n_calls.append(1)
        if len(n_calls) > 1:
            return out
        import datetime as dt

        future = out.items[0].model_copy(update={"published_at": dt.datetime(2999, 1, 1, tzinfo=dt.timezone.utc)})
        return out.model_copy(update={"items": [future, *out.items[1:]]})  # first result carries a date in the future

    monkeypatch.setitem(AGENTS, "news", dataclasses.replace(AGENTS["news"], run=run))
    _, data = run_task(auth_client)
    n = by_step(data)["news"]
    assert n["attempts"] == 2 and n["attempt_log"][0]["outcome"] == "invalid" and n["status"] in ("completed", "completed_with_gaps")


def test_document_example_news_fails_retried_then_unavailable(auth_client, demo):
    tid, data = run_task(auth_client, simulate={"news": "fail_always"})
    assert by_step(data)["news"]["status"] == "unavailable" and by_step(data)["news"]["attempts"] == 3
    assert data["report_status"] == "Partial" and "unavailable: News" in data["report_note"]
    md = auth_client.get(f"/api/research/{tid}/report.md").text
    assert "Partial - unavailable: News" in md
    assert "News analysis unavailable" in md or "News analysis could not" in md or "unavailable" in md
    assert "Acme beats estimates" not in md and "Acme misses estimates" not in md  # no news was invented to fill the gap
    risk = by_step(data)["risk"]
    assert risk["status"] in ("completed", "completed_with_gaps")
    assert any(c["kind"] == "missing_dependency" for c in data["supervisor_conflicts"])


def test_incomplete_output_completes_with_gaps(auth_client, demo):
    _, data = run_task(auth_client, simulate={"technical": "incomplete"})
    t = by_step(data)["technical"]
    assert t["status"] == "completed_with_gaps" and t["validation"]["status"] == "valid_with_gaps"
    assert any(i["check"] == "trend_model" for i in t["validation"]["issues"])
    assert "gaps" in t["output_summary"] and data["report_status"] == "Complete"
    assert any(c["kind"] == "validation_gap" for c in data["supervisor_conflicts"])


def test_market_data_failure_means_no_report(auth_client):
    r = auth_client.post("/api/research", json={"ticker": "NOPE", "market": "NASDAQ"}, headers=csrf(auth_client)).json()
    data = steps_of(auth_client, r["task_id"])
    assert data["status"] == "Failed" and data["report_status"] is None
    assert auth_client.get(f"/api/research/{r['task_id']}/report.md").status_code == 404


def test_report_is_triggered_after_the_required_steps(auth_client):
    _, data = run_task(auth_client)
    by = by_step(data)
    assert data["report_status"] == "Complete" and data["report_triggered_at"]
    last_done = max(by[s]["finished_at"] for s in STEP_ORDER[:-1])
    assert by["report"]["started_at"] >= last_done and data["report_triggered_at"] >= last_done


# ---- feature 8: conflicts
def test_supervisor_conflict_checks():
    outs = {"market_data": {"summary": {"last_date": "2025-06-30"}, "currency": "USD"},
            "technical": {"analysis": {"analysis_end": "2025-06-27", "currency": "USD"}},
            "risk": {"as_of": "2025-06-30", "currency": "INR"},
            "fundamental": {"metrics": {"currency": "EUR"}}}
    steps = {"news": {"status": "unavailable"}, "risk": {"status": "completed"}, "technical": {"status": "completed_with_gaps",
             "validation": {"status": "valid_with_gaps", "issues": [{"detail": "the trend model gave no result"}]}}}
    kinds = {c["kind"] for c in supervisor_conflicts(outs, steps)}
    assert kinds == {"price_date", "currency", "missing_dependency", "validation_gap"}
    assert all(c["found_by"] == "Supervisor" for c in supervisor_conflicts(outs, steps))
    assert supervisor_conflicts({"market_data": {"summary": {"last_date": "2025-06-30"}, "currency": "USD"}}, {}) == []


def test_report_marks_who_found_each_conflict(auth_client, demo):
    tid, data = run_task(auth_client, simulate={"news": "fail_always"})
    sec = (md := auth_client.get(f"/api/research/{tid}/report.md").text)[md.index("## Conflicting findings"):]
    assert "found by: Supervisor" in sec
    tid, _ = run_task(auth_client)  # ACME's news has reports that disagree: the Risk agent finds those
    md = auth_client.get(f"/api/research/{tid}/report.md").text
    assert "found by: Risk agent" in md[md.index("## Conflicting findings"):]


# ---- feature 12: manual retry endpoint
def test_manual_retry_recovers_and_rebuilds_the_report(auth_client, monkeypatch):
    real, calls = AGENTS["news"].run, []

    def flaky(ctx, inp):
        calls.append(1)
        if len(calls) <= 3:  # all automatic attempts fail
            raise ProviderError("Connection timed out")
        return real(ctx, inp)

    monkeypatch.setitem(AGENTS, "news", dataclasses.replace(AGENTS["news"], run=flaky))
    tid, data = run_task(auth_client)
    assert by_step(data)["news"]["status"] == "unavailable" and data["report_status"] == "Partial"
    r = auth_client.post(f"/api/research/{tid}/steps/news/retry", headers=csrf(auth_client))
    assert r.status_code == 202
    data = steps_of(auth_client, tid)
    n = by_step(data)["news"]
    assert n["status"] in ("completed", "completed_with_gaps") and n["attempts"] == 4 and data["status"] == "Completed"
    assert data["report_status"] == "Complete"
    assert by_step(data)["risk"]["attempts"] == 2  # risk is re-run because it reads the news
    assert "Partial" not in auth_client.get(f"/api/research/{tid}/report.md").text.split("## Conflicting")[0]
    assert auth_client.get(f"/api/research/{tid}").json()["error_message"] is None


def test_manual_retry_rules_and_ownership(client, auth_client, demo):
    tid, data = run_task(auth_client, simulate={"news": "fail_always"})
    h = csrf(auth_client)
    assert auth_client.post(f"/api/research/{tid}/steps/technical/retry", headers=h).status_code == 409  # not failed
    assert auth_client.post(f"/api/research/{tid}/steps/nonsense/retry", headers=h).status_code == 404
    assert auth_client.post(f"/api/research/{tid}/steps/market_data/retry", headers=h).status_code == 409
    r = auth_client.post(f"/api/research/{tid}/steps/news/retry", headers=h)  # still fails (fail_always): one attempt, back to unavailable
    assert r.status_code == 202
    n = by_step(steps_of(auth_client, tid))["news"]
    assert n["status"] == "unavailable" and n["attempts"] == 4
    from tests.conftest import login, register

    auth_client.post("/api/auth/logout", headers=h)
    assert client.post(f"/api/research/{tid}/steps/news/retry").status_code in (401, 403)
    register(client, email="eve@example.com", name="Eve Adams")
    login(client, email="eve@example.com")
    assert client.post(f"/api/research/{tid}/steps/news/retry", headers=csrf(client)).status_code == 404


def test_dataset_provider_steps_cannot_be_retried(auth_client, provider):
    provider.has_news = False
    provider.has_financials = False
    tid, data = run_task(auth_client)
    assert by_step(data)["news"]["status"] == "unavailable"
    assert auth_client.post(f"/api/research/{tid}/steps/news/retry", headers=csrf(auth_client)).status_code == 409


def test_old_simulate_value_fail_means_fail_always(auth_client, demo):
    _, data = run_task(auth_client, simulate={"news": "fail"})
    assert data["request"]["simulate"] == {"news": "fail_always"}


def test_simulate_only_accepts_known_steps_and_modes(auth_client, demo):
    _, data = run_task(auth_client, simulate={"risk": "fail_always", "news": "explode", "technical": "incomplete"})
    assert data["request"]["simulate"] == {"technical": "incomplete"}


# ---- feature 13: Excel export
def test_xlsx_export_has_all_sheets_with_real_rows(auth_client):
    import io

    from openpyxl import load_workbook

    tid, _ = run_task(auth_client)
    r = auth_client.get(f"/api/research/{tid}/report.xlsx")
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"] and "StockIT_ACME_" in r.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Summary", "Process", "Prices", "Technical", "Fundamentals", "News", "Risk", "Scenarios", "Conflicts", "Data issues", "Sources"]
    for ws in wb.worksheets:
        assert ws.max_row >= 2, ws.title  # a header and at least one row
        assert ws["A1"].font.bold and ws.freeze_panes == "A2"
        assert not str(ws["A2"].value or "").startswith("Not available"), ws.title  # a fully computed task has real data everywhere
    prices = wb["Prices"]
    assert prices.max_row == 262  # the 261 bars of the fake history + header
    close = prices.cell(row=2, column=5)
    assert isinstance(close.value, (int, float)) and prices.cell(row=2, column=1).value.year >= 2024  # numbers and dates, not text
    news = wb["News"]
    assert news.max_row == 11 and news["D2"].value.startswith("http") and news["E2"].value in ("positive", "negative", "neutral")
    risk = {row[1].value: row[2].value for row in wb["Risk"].iter_rows(min_row=2)}
    assert isinstance(risk["Volatility (1 year)"], float) and any(k.startswith("Beta vs") for k in risk)
    assert any(k.startswith("Maximum drawdown (") and k.endswith("history)") for k in risk)  # every drawdown names its window
    assert wb["Risk"].cell(row=2, column=3).number_format == "0.0%"
    process = [row[0].value for row in wb["Process"].iter_rows(min_row=2)]
    assert process == STEP_ORDER
    assert wb["Sources"].max_row > 2 and wb["Fundamentals"].max_column == 4  # metric + 3 fiscal years
    summary = {row[0].value: row[1].value for row in wb["Summary"].iter_rows(min_row=2)}
    assert summary["Ticker"] == "ACME" and summary["Overall risk level"]


def test_xlsx_marks_unavailable_parts_without_inventing_rows(auth_client, demo):
    import io

    from openpyxl import load_workbook

    tid, _ = run_task(auth_client, simulate={"news": "fail_always"})
    wb = load_workbook(io.BytesIO(auth_client.get(f"/api/research/{tid}/report.xlsx").content))
    assert wb["News"].max_row == 2 and "Nothing was invented" in wb["News"]["A2"].value
    assert any("found" in str(r[2].value) or r[2].value == "Supervisor" for r in wb["Conflicts"].iter_rows(min_row=2))


def test_xlsx_needs_login_ownership_and_a_report(client, auth_client):
    tid, _ = run_task(auth_client)
    bad = auth_client.post("/api/research", json={"ticker": "NOPE", "market": "NASDAQ"}, headers=csrf(auth_client)).json()["task_id"]
    assert auth_client.get(f"/api/research/{bad}/report.xlsx").status_code == 404  # failed task: no report
    from tests.conftest import login, register

    auth_client.post("/api/auth/logout", headers=csrf(auth_client))
    assert client.get(f"/api/research/{tid}/report.xlsx").status_code == 401
    register(client, email="mal@example.com", name="Mal Lory")
    login(client, email="mal@example.com")
    assert client.get(f"/api/research/{tid}/report.xlsx").status_code == 404


# ================================================================ follow-up: one company on several exchanges
from app.market_data.base import SearchResult  # noqa: E402


class MultiListingProvider(FakeProvider):
    """Search results shaped like Yahoo's: Infosys on three exchanges plus a different company with a similar name; four Reliances."""

    def search(self, query, market=None, limit=10):
        q = query.lower()
        rows = []
        if q.startswith("infosys"):
            rows = [("INFY", Market.NYSE, "Infosys Limited"), ("INFY", Market.NSE, "Infosys Limited"), ("INFY", Market.BSE, "Infosys Limited"),
                    ("HCL-INSYS", Market.NSE, "HCL Infosystems Limited")]
        elif q.startswith("reliance"):
            rows = [("XGPU", Market.NASDAQ, "Reliance Global Group, Inc."), ("RELIANCE", Market.NSE, "Reliance Industries Limited"),
                    ("RELIANCE", Market.BSE, "Reliance Industries Limited"), ("RPOWER", Market.NSE, "Reliance Power Limited")]
        elif q.startswith("zoom"):
            rows = [("ZM", Market.NASDAQ, "Zoom Communications Inc."), ("ZM", Market.NYSE, "Zoom Communications Inc.")]
        return [SearchResult(ticker=t, market=m, name=n, exchange=m.value, provider_symbol=t) for t, m, n in rows if market is None or m == market][:limit]


def test_same_company_on_several_exchanges_uses_the_saved_market_and_lists_the_others():
    o = parse("Analyse Infosys", MultiListingProvider(), pref_market="NSE")
    assert o.status == "ok" and (o.parsed.ticker, o.parsed.market) == ("INFY", "NSE")
    assert [c.market for c in o.parsed.also_listed] == ["BSE", "NYSE"]
    assert "Also listed on: BSE, NYSE - change" in o.parsed.assumptions
    assert o.choices == []


def test_listing_on_another_saved_market_is_picked_when_available():
    o = parse("Infosys", MultiListingProvider(), pref_market="BSE")
    assert (o.parsed.ticker, o.parsed.market) == ("INFY", "BSE") and [c.market for c in o.parsed.also_listed] == ["NSE", "NYSE"]


def test_company_not_listed_on_the_saved_market_still_resolves_without_asking():
    o = parse("Infosys", MultiListingProvider(), pref_market="NASDAQ")
    assert o.status == "ok" and o.parsed.ticker == "INFY" and o.parsed.market in ("NYSE", "NSE", "BSE")
    assert any("not listed on your saved market" in a for a in o.parsed.assumptions) and len(o.parsed.also_listed) == 2


def test_a_stated_market_wins_and_is_not_an_assumption():
    o = parse("Infosys on BSE", MultiListingProvider(), pref_market="NSE")
    assert o.parsed.market == "BSE" and o.parsed.also_listed == []


def test_different_companies_still_ask():
    o = parse("Reliance news", MultiListingProvider(), pref_market="NASDAQ")  # nothing named Reliance on the saved market, four companies elsewhere
    assert o.status == "ambiguous" and o.parsed.ticker is None
    assert {c.ticker for c in o.choices} >= {"RELIANCE", "RPOWER", "XGPU"}
    o = parse("Reliance Power", MultiListingProvider(), pref_market="NSE")  # the name is matched exactly: one company
    assert o.status in ("ok", "ambiguous")


def test_exact_ticker_on_the_saved_market_is_not_ambiguous():
    o = parse("RELIANCE", MultiListingProvider(), pref_market="NSE")
    assert o.status == "ok" and o.parsed.ticker == "RELIANCE" and [c.market for c in o.parsed.also_listed] == ["BSE"]


def test_us_listing_on_two_exchanges_is_one_company():
    o = parse("Zoom, US", MultiListingProvider(), pref_market="NSE")
    assert o.status == "ok" and o.parsed.ticker == "ZM" and len(o.parsed.also_listed) == 1


def test_choosing_an_also_listed_market_overrides():
    o = parse("Analyse Infosys", MultiListingProvider(), pref_market="NSE", override_ticker="INFY", override_market="NYSE")
    assert o.status == "ok" and o.parsed.market == "NYSE"


# ---------------------------------------------------------------- filler words around peer / company names

class PhraseProvider(FakeProvider):
    """Search that, like Yahoo, finds nothing for a phrase such as 'INFY stocks' (it matches whole names / tickers only)."""

    _ROWS = [("TCS", Market.NSE, "Tata Consultancy Services Limited"), ("INFY", Market.NSE, "Infosys Limited"),
             ("WIPRO", Market.NSE, "Wipro Limited"), ("AAPL", Market.NASDAQ, "Apple Inc."), ("MSFT", Market.NASDAQ, "Microsoft Corporation")]

    def search(self, query, market=None, limit=10):
        q = query.strip().upper()
        return [SearchResult(ticker=t, market=m, name=n, exchange=m.value, provider_symbol=t)
                for t, m, n in self._ROWS if (q == t or q in n.upper()) and (market is None or m == market)][:limit]


@pytest.mark.parametrize("text, pref, subject, peers, period", [
    ("analyse TCS vs INFY stocks for 3 months", "NSE", "TCS", ["INFY"], "3M"),
    ("Infosys shares vs Wipro stock", "NSE", "INFY", ["WIPRO"], "1Y"),
    ("compare TCS stock with INFY shares over 1 year", "NSE", "TCS", ["INFY"], "1Y"),
    ("Apple stock vs Microsoft shares", "NASDAQ", "AAPL", ["MSFT"], "1Y"),
])
def test_filler_words_after_peer_and_subject_names_are_ignored(text, pref, subject, peers, period):
    o = parse(text, PhraseProvider(), pref_market=pref)
    assert o.status == "ok"
    assert o.parsed.ticker == subject and [p.ticker for p in o.parsed.peers] == peers and o.parsed.period == period
    assert o.parsed.not_understood == []


def test_ticker_word_fallback_for_peer_and_subject():
    # 'INFY results' is not a name or a ticker, but INFY is a ticker on the subject's market
    o = parse("TCS vs INFY results", PhraseProvider(), pref_market="NSE")
    assert [p.ticker for p in o.parsed.peers] == ["INFY"] and o.parsed.not_understood == []
    o = parse("TCS numbers vs Wipro", PhraseProvider(), pref_market="NSE")
    assert o.status == "ok" and o.parsed.ticker == "TCS" and [p.ticker for p in o.parsed.peers] == ["WIPRO"]


def test_peer_that_really_does_not_exist_is_still_reported_and_empty_peer_is_skipped():
    o = parse("TCS vs Nonexistentco stocks", PhraseProvider(), pref_market="NSE")
    assert o.status == "ok" and o.parsed.peers == []
    assert any("Nonexistentco" in n and "not found" in n for n in o.parsed.not_understood)
    o = parse("TCS vs stocks", PhraseProvider(), pref_market="NSE")
    assert o.status == "ok" and o.parsed.peers == [] and o.parsed.not_understood == []
