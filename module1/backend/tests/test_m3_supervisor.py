"""Milestone 3: Supervisor (LangGraph) routing, bounded retries, validation, conflicts, Report Generation Agent, exports, persistence."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

import app.agents.report as report_mod
import app.supervisor as sup
from app.agents import run_agent as real_run_agent
from app.agents.output_checks import check_output
from app.agents.schemas import AGENT_ORDER, AgentOutput, Conflict, FundamentalOutput, NewsOutput, TechnicalOutput
from app.catalog import lookup
from app.config import settings
from app.database import SessionLocal
from app.market_data import MarketDataError
from app.models import AgentResult, ResearchTask
from app import report_export

NOW = datetime.now(timezone.utc)
STOCK = lookup("AAPL", "NASDAQ")


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(settings, "agent_retry_backoff_seconds", 0.0)
    monkeypatch.setattr(settings, "llm_provider", "none")


class Sleeps(list):
    def __call__(self, s):
        self.append(s)


def supervise(**kw):
    sleeps = Sleeps()
    kw.setdefault("max_retries", 2)
    res = sup.run_supervisor(STOCK, "1Y", sleep=sleeps, **kw)
    return res, sleeps


def flaky(monkeypatch, name, fail_times, kind="crash"):
    """Make `name` fail `fail_times` times and then work. Returns the call counter."""
    calls = {"n": 0}

    def fake(agent, ctx, results=None):
        if agent != name:
            return real_run_agent(agent, ctx, results)
        calls["n"] += 1
        if calls["n"] <= fail_times:
            cls = {"news": NewsOutput, "technical": TechnicalOutput, "fundamental": FundamentalOutput}[name]
            return cls(ticker=ctx.stock.ticker, market=ctx.stock.market, generated_at=NOW, summary="provider error", status="Failed" if kind == "crash" else "Unavailable",
                       error="boom")
        return real_run_agent(agent, ctx, results)
    monkeypatch.setattr(sup, "run_agent", fake)
    return calls


# ------------------------------------------------------------------------------------------------ routing
def test_happy_path_plan_routing_and_trace():
    res, sleeps = supervise()
    assert res.outcome == "ready" and res.error is None and res.plan == list(AGENT_ORDER) and sleeps == []
    assert [k for k, v in res.results.items()] == list(AGENT_ORDER) and all(v.status == "Completed" and v.attempts == 1 for v in res.results.values())
    nodes = [t["node"] for t in res.trace]
    assert nodes[0] == "plan" and nodes[1] == "fetch_data" and nodes[-2:] == ["consolidate", "report"]
    ran = [t["agent"] for t in res.trace if t["node"] == "run_agent"]
    assert ran == list(AGENT_ORDER) and ran[-1] == "risk"                      # risk runs last: it reads the other three
    assert [t["step"] for t in res.trace] == list(range(1, len(res.trace) + 1))
    assert nodes.count("validate") == 4 and "retry" not in nodes


def test_graph_is_a_real_langgraph_state_graph():
    from langgraph.graph.state import CompiledStateGraph
    g = sup.build_graph(sup.Run(STOCK, "1Y"))
    assert isinstance(g, CompiledStateGraph)
    assert {"plan", "fetch_data", "dispatch", "run_agent", "validate", "retry", "consolidate", "report"} <= set(g.get_graph().nodes)


# ------------------------------------------------------------------------------------------- retries
def test_failed_agent_is_retried_with_exponential_backoff_then_succeeds(monkeypatch):
    monkeypatch.setattr(settings, "agent_retry_backoff_seconds", 0.5)
    calls = flaky(monkeypatch, "news", 2)
    res, sleeps = supervise()
    assert calls["n"] == 3 and res.results["news"].attempts == 3 and res.results["news"].status == "Completed"
    assert sleeps == [0.5, 1.0]                                                # back-off doubles
    assert [t["node"] for t in res.trace].count("retry") == 2 and res.outcome == "ready"


def test_retries_are_bounded_and_the_gap_is_not_invented(monkeypatch):
    calls = flaky(monkeypatch, "news", 99)
    res, sleeps = supervise(max_retries=2)
    n = res.results["news"]
    assert calls["n"] == 3 and n.attempts == 3 and n.status == "Failed" and n.articles == [] and len(sleeps) == 2     # 1 try + 2 retries, then stop
    assert res.outcome == "ready"                                              # news is not a core analysis: the report is still written
    sec = res.report["sections"]["news"]
    assert sec["status"] == "Failed" and sec["attempts"] == 3 and sec["findings"] == [] and sec["tables"] == []
    assert any("News and sentiment is failed after 3 attempt(s)" in x and "Nothing was estimated or invented" in x for x in res.report["limitations"])
    assert "not available: news and sentiment" in res.report["executive_summary"]["text"].lower()


def test_zero_retries_means_one_attempt(monkeypatch):
    calls = flaky(monkeypatch, "news", 99)
    res, sleeps = supervise(max_retries=0)
    assert calls["n"] == 1 and sleeps == [] and res.results["news"].attempts == 1


def test_unavailable_because_of_provider_error_is_retried_but_not_enough_data_is_not(monkeypatch):
    calls = flaky(monkeypatch, "news", 1, kind="unavailable")
    res, _ = supervise()
    assert calls["n"] == 2 and res.results["news"].status == "Completed"

    def no_data(agent, ctx, results=None):                                      # "Unavailable" with no provider error = not enough data
        if agent == "technical":
            return TechnicalOutput(ticker="AAPL", market="NASDAQ", generated_at=NOW, summary="needs more data", status="Unavailable")
        return real_run_agent(agent, ctx, results)
    monkeypatch.setattr(sup, "run_agent", no_data)
    res, sleeps = supervise()
    assert res.results["technical"].attempts == 1 and res.results["technical"].status == "Unavailable" and sleeps == []


def test_a_crashing_agent_is_retried_through_the_real_runner(monkeypatch):
    import app.agents.technical as tech
    n = {"i": 0}
    orig = tech.run

    def boom(ctx):
        n["i"] += 1
        if n["i"] == 1:
            raise RuntimeError("transient")
        return orig(ctx)
    monkeypatch.setattr(tech, "run", boom)
    res, _ = supervise()
    assert res.results["technical"].status == "Completed" and res.results["technical"].attempts == 2


def test_price_fetch_failure_is_retried_then_stops_without_a_report(monkeypatch):
    calls = {"n": 0}

    def down(*a, **k):
        calls["n"] += 1
        raise MarketDataError("provider down")
    monkeypatch.setattr(sup, "build_context", down)
    res, sleeps = supervise(max_retries=2)
    assert calls["n"] == 3 and sleeps == [0.0, 0.0] and res.outcome == "failed" and "provider down" in res.error
    assert res.report is None and res.results == {}
    assert [t["status"] for t in res.trace if t["node"] == "fetch_data"] == ["Failed"] * 3


def test_non_provider_data_errors_are_not_retried(monkeypatch):
    calls = {"n": 0}

    def bad(*a, **k):
        calls["n"] += 1
        raise ValueError("price data failed validation")
    monkeypatch.setattr(sup, "build_context", bad)
    res, _ = supervise()
    assert calls["n"] == 1 and res.outcome == "failed"


def test_profile_failure_only_limits_the_overview(monkeypatch):
    def nope(_):
        raise MarketDataError("no profile")
    monkeypatch.setattr(sup, "fetch_profile", nope)
    res, _ = supervise()
    assert res.outcome == "ready" and "company profile could not be retrieved" in res.report["overview"]["note"]
    assert any("profile could not be retrieved" in x for x in res.report["limitations"])


def test_report_is_withheld_when_neither_core_analysis_completes(monkeypatch):
    def fake(agent, ctx, results=None):
        if agent in ("technical", "fundamental"):
            cls = TechnicalOutput if agent == "technical" else FundamentalOutput
            return cls(ticker="AAPL", market="NASDAQ", generated_at=NOW, summary="x", status="Failed", error="down")
        return real_run_agent(agent, ctx, results)
    monkeypatch.setattr(sup, "run_agent", fake)
    res, _ = supervise()
    assert res.outcome == "failed" and res.report is None and "no report was written" in res.error
    assert res.results["technical"].attempts == 3


def test_one_core_analysis_failing_still_gives_a_report(monkeypatch):
    def fake(agent, ctx, results=None):
        if agent == "fundamental":
            return FundamentalOutput(ticker="AAPL", market="NASDAQ", generated_at=NOW, summary="x", status="Unavailable", error="no statements")
        return real_run_agent(agent, ctx, results)
    monkeypatch.setattr(sup, "run_agent", fake)
    res, _ = supervise()
    assert res.outcome == "ready" and res.report["sections"]["fundamental"]["status"] == "Unavailable"
    assert any("no statements" in x for x in res.report["limitations"])
    assert res.report["workflow"]["agents"]["fundamental"]["attempts"] == 3


# ------------------------------------------------------------------------------------------- validation
def completed(name):
    from app.agents import build_context
    return real_run_agent(name, build_context(STOCK, "1Y"))


def test_valid_outputs_pass_validation():
    from app.agents import build_context, run_all
    out = run_all(build_context(STOCK, "1Y"))
    for name, o in out.items():
        assert check_output(name, o, "AAPL", "NASDAQ") == []


def test_validation_catches_bad_outputs():
    t = completed("technical")
    bad = t.model_copy(update={"indicators": {**t.indicators, "rsi_14": 150.0}})
    assert any("RSI 150" in p for p in check_output("technical", bad, "AAPL", "NASDAQ"))
    assert any("not MSFT" in p for p in check_output("technical", t, "MSFT", "NASDAQ"))
    assert "does not match its output schema" in check_output("risk", t, "AAPL", "NASDAQ")[0]      # a technical output is not a valid risk output
    assert any("no data source" in p for p in check_output("technical", t.model_copy(update={"sources": []}), "AAPL", "NASDAQ"))
    assert any("non-finite" in p for p in check_output("technical", t.model_copy(update={"indicators": {**t.indicators, "sma_20": float("nan")}}), "AAPL", "NASDAQ"))
    r = completed("risk")
    assert any("wrong sign" in p for p in check_output("risk", r.model_copy(update={"metrics": {**r.metrics, "max_drawdown_pct": 12.0}}), "AAPL", "NASDAQ"))
    n = completed("news")
    assert any("do not add up" in p for p in check_output("news", n.model_copy(update={"counts": {"Positive": 99, "Negative": 0, "Neutral": 0}}), "AAPL", "NASDAQ"))
    f = completed("fundamental")
    ratios = [r.model_copy(update={"value": None, "reason_unavailable": None}) if i == 0 else r for i, r in enumerate(f.ratios)]
    assert any("without a reason" in p for p in check_output("fundamental", f.model_copy(update={"ratios": ratios}), "AAPL", "NASDAQ"))


def test_supervisor_rejects_invalid_output_and_retries_it(monkeypatch):
    n = {"i": 0}

    def fake(agent, ctx, results=None):
        out = real_run_agent(agent, ctx, results)
        if agent == "technical":
            n["i"] += 1
            if n["i"] == 1:
                return out.model_copy(update={"indicators": {**out.indicators, "rsi_14": 500.0}})
        return out
    monkeypatch.setattr(sup, "run_agent", fake)
    res, _ = supervise()
    assert res.results["technical"].status == "Completed" and res.results["technical"].attempts == 2
    assert any(t["node"] == "validate" and "REJECTED" in t["message"] for t in res.trace)


def test_invalid_output_that_never_gets_fixed_is_marked_failed_and_excluded(monkeypatch):
    def fake(agent, ctx, results=None):
        out = real_run_agent(agent, ctx, results)
        return out.model_copy(update={"indicators": {**out.indicators, "rsi_14": 500.0}}) if agent == "technical" else out
    monkeypatch.setattr(sup, "run_agent", fake)
    res, _ = supervise()
    t = res.results["technical"]
    assert t.status == "Failed" and "failed validation" in t.error and t.attempts == 3
    sec = res.report["sections"]["technical"]
    assert sec["status"] == "Failed" and sec["tables"] == [] and sec["validation_issues"]


# --------------------------------------------------------------------------------------------- conflicts
def test_risk_conflicts_are_carried_into_the_report():
    res, _ = supervise()
    risk = res.results["risk"]
    assert all(any(c.description == rc.description for c in res.conflicts) for rc in risk.conflicts)
    assert all(c["raised_by"] in ("risk", "supervisor") for c in res.report["conflicts"])


def _out(cls, **kw):
    return cls(ticker="AAPL", market="NASDAQ", generated_at=NOW, summary="s", **kw)


def test_supervisor_cross_checks_when_risk_is_unavailable():
    from app.agents.schemas import RatioItem, RiskOutput, SourceRef
    src = [SourceRef(name="x", retrieved_at=NOW, synthetic=False)]
    f = _out(FundamentalOutput, ratios=[RatioItem(key="net_income_growth_yoy", name="g", value=-0.3, unit="%", formula="f")], sources=src, latest_period="2025-03-31")
    t = _out(TechnicalOutput, bias="upward", sources=src)
    risk = _out(RiskOutput, status="Unavailable")
    cs = sup.find_conflicts({"fundamental": f, "technical": t, "risk": risk})
    assert any(c.raised_by == "supervisor" and c.between == ["technical", "fundamental"] and "profitability is declining" in c.description for c in cs)


def test_mixed_real_and_synthetic_data_is_flagged_and_conflicts_are_deduplicated():
    from app.agents.schemas import SourceRef
    real = [SourceRef(name="r", retrieved_at=NOW, synthetic=False)]
    synth = [SourceRef(name="s", retrieved_at=NOW, synthetic=True)]
    t, n = _out(TechnicalOutput, sources=real), _out(NewsOutput, sources=synth)
    cs = sup.find_conflicts({"technical": t, "news": n})
    assert len(cs) == 1 and "Mixed data quality" in cs[0].description and "news use SYNTHETIC" in cs[0].description
    from app.agents.schemas import RiskOutput
    dup = [Conflict(between=["a", "b"], description="same"), Conflict(between=["a", "b"], description="same")]
    assert len(sup.find_conflicts({"risk": _out(RiskOutput, conflicts=dup)})) == 1


def test_stale_financials_are_flagged_against_current_prices():
    f = _out(FundamentalOutput, latest_period="2021-03-31")
    assert any("2021" in c.description and "may not reflect recent results" in c.description for c in sup.find_conflicts({"fundamental": f}))


# ------------------------------------------------------------------------------------- report content
def test_report_has_every_required_section_sources_limitations_and_labels():
    res, _ = supervise()
    r = res.report
    assert list(r["sections"]) == list(AGENT_ORDER) and r["overview"]["facts"] and r["conflicts"] is not None
    assert r["executive_summary"]["kind"] == "interpretation" and r["generator"] == "rule-based" and r["disclaimer"]
    assert {"fact", "calculated", "interpretation"} == set(r["legend"])
    kinds = {f["kind"] for s in r["sections"].values() for f in s["findings"]}
    assert kinds == {"fact", "calculated", "interpretation"}
    assert r["sources"] and all(s["name"] and s["retrieved_at"] and s["used_by"] for s in r["sources"])     # source + timestamp
    assert any(s["synthetic"] for s in r["sources"]) and any("SYNTHETIC" in x for x in r["limitations"])
    assert {"price data", "company overview", "risk"} <= {u for s in r["sources"] for u in s["used_by"]}
    assert r["workflow"]["max_retries"] == 2 and r["workflow"]["trace"]
    heads = next(t for t in r["sections"]["news"]["tables"] if t["title"] == "Headlines")
    assert all(row[3] and row[4] for row in heads["rows"])                                                  # dates + link-or-reason on every headline


def test_report_numbers_come_from_the_analyses():
    res, _ = supervise()
    r = res.report
    risk = res.results["risk"]
    assert f"{risk.metrics['annualised_volatility_pct']:.2f}%" in r["executive_summary"]["text"].replace(" ", "") or \
        f"{risk.metrics['annualised_volatility_pct']:.2f}" in r["executive_summary"]["text"]
    assert f"{res.ctx.bars[-1].close:,.2f}" in r["executive_summary"]["text"]


def test_report_for_an_nse_stock_uses_inr():
    res = sup.run_supervisor(lookup("TCS", "NSE"), "6M", sleep=Sleeps())
    assert res.report["currency"] == "INR" and "INR" in res.report["executive_summary"]["text"]


# --------------------------------------------------------------------------------------- LLM guard-rails
class FakeLLM:
    def __init__(self, text, status=200):
        self.text, self.status = text, status

    def __call__(self, url, **kw):
        outer = self

        class R:
            def raise_for_status(s):
                if outer.status >= 400:
                    raise RuntimeError(f"HTTP {outer.status}")

            def json(s):
                return {"content": [{"type": "text", "text": outer.text}]}
        return R()


FACTS = {"deterministic_summary": "Closed at 674.99 USD, -19.8% over 1 year. Risk is High (volatility 24.49%).", "conflicts": ["x"]}


def test_llm_is_off_by_default_and_needs_a_key(monkeypatch):
    assert report_mod.llm_summary(FACTS, post=FakeLLM("anything")) == (None, None)
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    text, why = report_mod.llm_summary(FACTS, post=FakeLLM("x"))
    assert text is None and "ANTHROPIC_API_KEY" in why


def test_llm_summary_is_accepted_only_when_grounded_and_not_advice(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "k")
    ok, why = report_mod.llm_summary(FACTS, post=FakeLLM("The stock closed at 674.99 USD, down 19.8% over the year, and the risk level is High."))
    assert ok and why is None
    t, why = report_mod.llm_summary(FACTS, post=FakeLLM("The stock closed at 674.99 USD and could reach 900 USD."))
    assert t is None and "number that is not in the analysis" in why
    t, why = report_mod.llm_summary(FACTS, post=FakeLLM("Closed at 674.99 USD. We recommend you buy."))
    assert t is None and "investment advice" in why
    t, why = report_mod.llm_summary(FACTS, post=FakeLLM("", 200))
    assert t is None and "empty" in why
    t, why = report_mod.llm_summary(FACTS, post=FakeLLM("x", 500))
    assert t is None and "rule-based summary is shown instead" in why


def test_numbers_are_grounded_helper():
    assert report_mod.numbers_are_grounded("up 19.8%", "-19.8") and report_mod.numbers_are_grounded("about 20", "19.8")
    assert not report_mod.numbers_are_grounded("up 25%", "-19.8")


def test_report_falls_back_to_rule_based_summary_when_llm_output_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "k")
    monkeypatch.setattr(report_mod.httpx, "post", FakeLLM("Great stock, buy now, target 9999."))
    res, _ = supervise()
    es = res.report["executive_summary"]
    assert res.report["generator"] == "rule-based" and "rejected" in es["note"] and "buy now" not in es["text"]


# ------------------------------------------------------------------------------------------- exports
def test_markdown_export_contains_everything_with_labels_and_links():
    res, _ = supervise()
    md = report_export.to_markdown(res.report)
    for needle in ("# Apple Inc. (AAPL)", "## Executive summary", "## Company overview", "## 1. Fundamental analysis", "## 2. Technical analysis",
                   "## 3. News and sentiment", "## 4. Risk assessment", "## Conflicting findings", "## Sources and retrieval times",
                   "## Data limitations and uncertainty", "**[FACT]**", "**[CALCULATED]**", "**[INTERPRETATION]**", "(SYNTHETIC)", "retrieved 20"):
        assert needle in md, needle
    assert report_export.filename(res.report, "md") == "AAPL_1Y_research_report.md"


def test_markdown_marks_failed_analyses_as_not_available(monkeypatch):
    flaky(monkeypatch, "news", 99)
    res, _ = supervise()
    assert "Nothing was estimated or invented in its place." in report_export.to_markdown(res.report)


def test_pdf_export_is_a_valid_multipage_pdf_even_with_unusual_characters():
    res, _ = supervise()
    res.report["executive_summary"]["text"] += " Price → ₹2,000 ≥ target ≈ 5 & <tag> 中文"
    pdf = report_export.to_pdf(res.report)
    assert pdf[:5] == b"%PDF-" and pdf.rstrip().endswith(b"%%EOF") and len(pdf) > 8000


# --------------------------------------------------------------------------------- API + persistence
def start(client, ticker="MSFT", market="NASDAQ", period="1Y"):
    return client.post("/api/research", json={"ticker": ticker, "market": market, "analysis_period": period}).json()["task_id"]


def test_task_stores_agent_results_supervisor_row_and_consolidated_report(user_client):
    tid = start(user_client)
    task = user_client.get(f"/api/research/{tid}").json()
    assert task["status"] == "Completed" and task["report_available"]
    rep = user_client.get(f"/api/research/{tid}/report").json()
    c = rep["content"]
    assert c["report"]["ticker"] == "MSFT" and set(c["report"]["sections"]) == set(AGENT_ORDER) and rep["summary"] == c["report"]["executive_summary"]["text"]
    assert c["statistics"]["data_points"] and c["price_history"] and set(c["agents"]) == set(AGENT_ORDER)
    with SessionLocal() as db:
        rows = {r.agent_name: r for r in db.scalars(select(AgentResult).where(AgentResult.task_id == tid))}
    assert set(rows) == {*AGENT_ORDER, "supervisor"} and all(r.status == "Completed" for r in rows.values())
    sv = rows["supervisor"].output
    assert sv["plan"] == list(AGENT_ORDER) and sv["outcome"] == "ready" and any(t["node"] == "report" for t in sv["trace"])
    assert rows["news"].output["attempts"] == 1


def test_downloads_markdown_and_pdf(user_client, make_client):
    tid = start(user_client)
    md = user_client.get(f"/api/research/{tid}/report.md")
    assert md.status_code == 200 and md.headers["content-type"].startswith("text/markdown") and "MSFT_1Y_research_report.md" in md.headers["content-disposition"]
    assert "## Executive summary" in md.text
    pdf = user_client.get(f"/api/research/{tid}/report.pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf" and pdf.content[:5] == b"%PDF-"
    other = make_client("eve@example.com")                                    # downloads are private to the owner
    assert other.get(f"/api/research/{tid}/report.pdf").status_code == 404 and other.get(f"/api/research/{tid}/report.md").status_code == 404


def test_downloads_require_login_and_a_finished_report(client, user_client, monkeypatch):
    assert type(client)(client.app).get("/api/research/1/report.pdf").status_code == 401
    assert user_client.get("/api/research/99999/report.md").status_code == 404
    with SessionLocal() as db:                                                # a task that has no report yet
        t = ResearchTask(user_id=user_client.get("/api/auth/me").json()["user"]["user_id"], ticker="AAPL", company_name="Apple", market="NASDAQ", analysis_period="1Y", status="Processing")
        db.add(t)
        db.commit()
        tid = t.task_id
    assert user_client.get(f"/api/research/{tid}/report.pdf").status_code == 409


def test_old_style_report_without_consolidated_document_gives_a_clear_404(user_client):
    from app.models import ResearchReport
    uid = user_client.get("/api/auth/me").json()["user"]["user_id"]
    with SessionLocal() as db:
        t = ResearchTask(user_id=uid, ticker="AAPL", company_name="Apple", market="NASDAQ", analysis_period="1Y", status="Completed")
        db.add(t)
        db.flush()
        db.add(ResearchReport(task_id=t.task_id, title="old", summary="old", content={"statistics": {}}))
        db.commit()
        tid = t.task_id
    r = user_client.get(f"/api/research/{tid}/report.pdf")
    assert r.status_code == 404 and "run the research again" in r.json()["detail"]


def test_task_with_unreachable_data_fails_cleanly_and_the_supervisor_row_explains_why(user_client, monkeypatch):
    import app.market_data as md
    monkeypatch.setattr(settings, "market_data_provider", "yahoo")
    monkeypatch.setattr(md.httpx, "get", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    tid = start(user_client, "AAPL")
    t = user_client.get(f"/api/research/{tid}").json()
    assert t["status"] == "Failed" and "offline" in t["error_message"] and not t["report_available"]
    with SessionLocal() as db:
        rows = db.scalars(select(AgentResult).where(AgentResult.task_id == tid)).all()
    assert [r.agent_name for r in rows] == ["supervisor"] and rows[0].status == "Failed" and rows[0].output["outcome"] == "failed"
    assert [t["status"] for t in rows[0].output["trace"] if t["node"] == "fetch_data"] == ["Failed"] * 3      # 1 try + 2 retries


def test_failed_news_provider_still_produces_a_report_with_news_unavailable(user_client, monkeypatch):
    import app.news_data as nd
    monkeypatch.setattr(settings, "news_provider", "yahoo")
    monkeypatch.setattr(settings, "announcements_provider", "none")
    monkeypatch.setattr(nd.httpx, "get", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no internet")))
    tid = start(user_client)
    rep = user_client.get(f"/api/research/{tid}/report").json()["content"]["report"]
    assert rep["sections"]["news"]["status"] == "Unavailable" and rep["sections"]["news"]["attempts"] == 3
    assert rep["sections"]["news"]["tables"] == [] and any("no internet" in x for x in rep["limitations"])
    with SessionLocal() as db:
        news = db.scalar(select(AgentResult).where(AgentResult.task_id == tid, AgentResult.agent_name == "news"))
    assert news.status == "Unavailable" and news.output["attempts"] == 3


# ------------------------------------------------------------------------------- market-watch strip
def test_market_watch_strip_is_labelled_cached_and_not_logged_as_research(user_client, monkeypatch):
    import app.routers.market as mk
    from app.models import SourceDocument
    mk._watch_cache.clear()
    j = user_client.get("/api/stocks/watch?market=NSE").json()
    assert j["market"] == "NSE" and j["currency"] == "INR" and len(j["items"]) == 6 and j["skipped"] == []
    assert j["source"]["synthetic"] is True and "SYNTHETIC" in j["source"]["name"]                # demo data is always labelled
    it = j["items"][0]
    assert it["ticker"] == "RELIANCE" and it["price"] > 0 and it["change_pct"] == pytest.approx((it["price"] / (it["price"] - it["change"]) - 1) * 100, abs=0.05)
    with SessionLocal() as db:
        assert db.scalars(select(SourceDocument)).all() == []                                        # display-only: no research source rows
    calls = {"n": 0}
    orig = mk.fetch_ohlcv
    monkeypatch.setattr(mk, "fetch_ohlcv", lambda *a, **k: (calls.__setitem__("n", calls["n"] + 1), orig(*a, **k))[1])
    user_client.get("/api/stocks/watch?market=NSE")
    assert calls["n"] == 0                                                                           # served from the 60s cache


def test_market_watch_reports_skipped_symbols_and_requires_login(client, user_client, monkeypatch):
    import app.routers.market as mk
    mk._watch_cache.clear()
    orig = mk.fetch_ohlcv

    def flaky_fetch(stock, period):
        if stock.ticker == "TCS":
            raise MarketDataError("provider down")
        return orig(stock, period)
    monkeypatch.setattr(mk, "fetch_ohlcv", flaky_fetch)
    j = user_client.get("/api/stocks/watch?market=NSE").json()
    assert len(j["items"]) == 5 and j["skipped"][0]["ticker"] == "TCS" and "provider down" in j["skipped"][0]["reason"]
    assert user_client.get("/api/stocks/watch?market=LSE").status_code == 422
    assert type(client)(client.app).get("/api/stocks/watch").status_code == 401
    mk._watch_cache.clear()
    monkeypatch.setattr(mk, "fetch_ohlcv", lambda *a, **k: (_ for _ in ()).throw(MarketDataError("all down")))
    j = user_client.get("/api/stocks/watch?market=NSE").json()
    assert j["items"] == [] and j["source"] is None and len(j["skipped"]) == 6 and ("NSE", settings.market_data_provider) not in mk._watch_cache
