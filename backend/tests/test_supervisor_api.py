"""API tests for Modules 6 and 7 (no network: the Module 3-5 agents and the price download are replaced with stubs that return
made-up test data). They check login, privacy, validation, background execution, retries, 'unavailable' handling and persistence."""
import os
import tempfile
import time

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test_supervisor.db"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.database import ResearchTask, SessionLocal, utcnow  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import risk, supervisor  # noqa: E402
from app.supervisor_core import AgentError  # noqa: E402

FUND = {"name": "Acme Corporation", "sector": "Technology", "industry": "Software", "source": "Yahoo Finance", "symbol": "ACME",
        "source_url": "https://finance.yahoo.com/quote/ACME", "retrieved_at": "2026-11-19T01:00:00Z", "content_hash": "abc",
        "annual": [{"period_end": "2025-12-31", "net_margin": 20.0, "net_income": 50.0, "revenue_growth": 8.0, "net_income_growth": 4.0, "debt_to_equity": 0.4,
                    "interest_coverage": 12.0, "current_ratio": 1.8, "operating_cash_flow": 60.0, "free_cash_flow": 40.0},
                   {"period_end": "2026-12-31", "net_margin": 9.0, "net_income": 30.0, "revenue_growth": 8.0, "net_income_growth": -40.0, "debt_to_equity": 0.4,
                    "interest_coverage": 12.0, "current_ratio": 1.8, "operating_cash_flow": 60.0, "free_cash_flow": 40.0}],
        "key_ratios": [{"key": "roe"}], "insights": [], "valuation": [], "issues": [], "completeness_pct": 90}
TECH = {"verdict": {"label": "Upward trend", "score": 0.6, "bullish": 6, "bearish": 1, "neutral": 2}, "conditions": [{"id": "x"}], "as_of": "2026-11-18",
        "latest_close": 100.0, "source": "Yahoo Finance", "symbol": "ACME", "source_url": "https://finance.yahoo.com/quote/ACME", "retrieved_at": "2026-11-19T01:00:00Z",
        "content_hash": "def", "warnings": [], "series": [{"date": "2026-11-18"}]}
NEWS = {"items": [{"title": "Acme wins contract", "url": "https://example.com/a", "source_type": "media", "published_at_iso": "2026-11-18T08:00:00Z"}],
        "overall": {"label": "Positive", "score": 70, "limited_data": True}, "stats": {"total": 1, "official": 0, "conflict_level": "Low"},
        "sources": [{"name": "Google News", "status": "ok"}], "conflicts": {"level": "Low"}, "retrieved_at": "2026-11-19T01:00:00Z", "company": "Acme Corporation"}
state = {"news_fails": 0, "calls": []}


def fake_agent(name, req, user_id):
    state["calls"].append(name)
    if name == "news" and state["news_fails"]:
        raise AgentError("No news source could be reached", True)
    out = {"fundamental": FUND, "technical": TECH, "news": NEWS}[name]
    return {k: v for k, v in out.items() if k != "series"}


def fake_prices(db, symbol, market, user_id):
    d = pd.bdate_range(end=pd.Timestamp.utcnow().tz_localize(None).normalize(), periods=520)
    close = 100 * np.cumprod(1 + np.random.default_rng(7).normal(0.0004, 0.012, 520))
    return pd.DataFrame({"date": d, "close": close}), {"source": "Yahoo Finance", "retrieved_at": "2026-11-19T01:00:00Z", "from_cache": False}, None


def signup(c, email):
    r = c.post("/api/auth/register", json={"full_name": "Test User", "email": email, "password": "password123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def wait_done(c, h, task_id, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        d = c.get(f"/api/supervisor/tasks/{task_id}", headers=h).json()
        if not d["running"]:
            return d
        time.sleep(0.2)
    raise AssertionError("task did not finish")


def setup(monkeypatch, news_fails=0):
    state.update(news_fails=news_fails, calls=[])
    monkeypatch.setattr(supervisor, "_call_agent", fake_agent)
    monkeypatch.setattr(risk, "load_prices", fake_prices)
    monkeypatch.setenv("AGENT_RETRY_DELAY", "0")
    monkeypatch.setenv("AGENT_MAX_RETRIES", "2")


def test_full_run_is_stored_private_and_shows_the_conflict(monkeypatch):
    setup(monkeypatch)
    with TestClient(app) as c:
        assert c.post("/api/supervisor/tasks", json={"ticker": "ACME", "market": "NASDAQ"}).status_code == 401
        h = signup(c, "sup1@example.com")
        r = c.post("/api/supervisor/tasks", headers=h, json={"ticker": "acme", "market": "NASDAQ", "period": "1y", "news_days": 30})
        assert r.status_code == 202, r.text
        tid = r.json()["task_id"]
        d = wait_done(c, h, tid)
        assert d["task"]["status"] == "completed" and d["report_trigger"]["complete"]
        assert [a["status"] for a in d["agents"]] == ["completed"] * 4 and d["orchestrator"]
        assert d["risk"]["price_risk"]["available"] and d["risk"]["agents"][0]["status"] == "completed"
        assert any(x["id"] == "tech_up_profit_down" for x in d["risk"]["conflicts"])
        assert d["agents"][1]["summary"]["verdict"] == "Upward trend" and d["source_count"] >= 3
        src = c.get(f"/api/supervisor/tasks/{tid}/sources", headers=h).json()
        assert {s["source_type"] for s in src} == {"market_data", "financial_statements", "news"}
        out = c.get(f"/api/supervisor/tasks/{tid}/agents/news", headers=h).json()
        assert out["output"]["items"][0]["url"] == "https://example.com/a"
        assert len(c.get("/api/supervisor/tasks", headers=h).json()) == 1
        h2 = signup(c, "sup2@example.com")                                  # another user cannot see it
        assert c.get(f"/api/supervisor/tasks/{tid}", headers=h2).status_code == 404
        assert c.get(f"/api/supervisor/tasks/{tid}/sources", headers=h2).status_code == 404
        assert c.get("/api/supervisor/tasks", headers=h2).json() == []


def test_failed_news_agent_is_retried_then_marked_unavailable(monkeypatch):
    setup(monkeypatch, news_fails=99)
    with TestClient(app) as c:
        h = signup(c, "sup3@example.com")
        tid = c.post("/api/supervisor/tasks", headers=h, json={"ticker": "ACME", "market": "NASDAQ"}).json()["task_id"]
        d = wait_done(c, h, tid)
        news = [a for a in d["agents"] if a["agent"] == "news"][0]
        assert news["status"] == "unavailable" and news["attempts"] == 3 and "No news source" in news["reason"]
        assert state["calls"].count("news") == 3
        assert d["task"]["status"] == "completed" and d["report_trigger"]["missing_agents"] == ["news"] and not d["report_trigger"]["complete"]
        assert c.get(f"/api/supervisor/tasks/{tid}/agents/news", headers=h).status_code == 404       # no output was invented
        assert any(g["agent"] == "news" and g["severity"] == "error" for g in d["risk"]["data_gaps"])


def test_validation_and_orphaned_tasks(monkeypatch):
    setup(monkeypatch)
    with TestClient(app) as c:
        h = signup(c, "sup4@example.com")
        assert c.post("/api/supervisor/tasks", headers=h, json={"ticker": "bad symbol!", "market": "NASDAQ"}).status_code == 400
        assert c.post("/api/supervisor/tasks", headers=h, json={"ticker": "ACME", "market": "LSE"}).status_code == 422
        assert c.post("/api/supervisor/tasks", headers=h, json={"ticker": "ACME", "market": "NASDAQ", "news_days": 1}).status_code == 422
        uid = c.get("/api/auth/me", headers=h).json()["user_id"]
        with SessionLocal() as db:                                         # a task left 'processing' by a restarted server
            t = ResearchTask(user_id=uid, ticker="OLD", market="NASDAQ", requested_period="1y", status="processing", created_at=utcnow())
            db.add(t)
            db.commit()
            old = t.task_id
        assert c.get(f"/api/supervisor/tasks/{old}", headers=h).json()["task"]["status"] == "failed"


def test_risk_endpoint_reports_agents_not_run_instead_of_inventing(monkeypatch):
    monkeypatch.setattr(risk, "load_prices", fake_prices)
    with TestClient(app) as c:
        assert c.get("/api/risk/ACME?market=NASDAQ").status_code == 401
        h = signup(c, "risk1@example.com")
        r = c.get("/api/risk/ACME?market=NASDAQ", headers=h)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["price_risk"]["available"] and j["scenarios"]["available"] and j["reliability"]["level"] == "Low"
        assert [a["status"] for a in j["agents"]] == ["not_run"] * 3 and "Run the Fundamental Analysis page" in j["agents"][0]["reason"]
        assert not j["financial_risks"]["available"] and j["conflicts"] == []
        assert c.get("/api/risk/bad%20symbol?market=NASDAQ", headers=h).status_code == 400


def test_report_is_generated_automatically_downloadable_and_private(monkeypatch):
    setup(monkeypatch)
    with TestClient(app) as c:
        h = signup(c, "rep1@example.com")
        tid = c.post("/api/supervisor/tasks", headers=h, json={"ticker": "ACME", "market": "NASDAQ"}).json()["task_id"]
        d = wait_done(c, h, tid)
        assert d["report"]["available"] and d["report"]["error"] is None            # built before the task was marked finished
        rep = c.get(f"/api/reports/tasks/{tid}", headers=h)
        assert rep.status_code == 200, rep.text
        r = rep.json()
        assert r["title"] == "Research report: Acme Corporation (ACME)" and r["completeness"]["pct"] == 100 and len(r["sources"]) >= 3
        assert [s["id"] for s in r["sections"]][:2] == ["overview", "fundamental"] and "no AI" in r["generator"]
        md = c.get(f"/api/reports/tasks/{tid}/download?format=md", headers=h)
        assert md.status_code == 200 and md.headers["content-type"].startswith("text/markdown") and "attachment" in md.headers["content-disposition"]
        assert "## Executive summary" in md.text and "Price trend is up but profitability is declining" in md.text
        try:
            import reportlab  # noqa: F401
            pdf = c.get(f"/api/reports/tasks/{tid}/download?format=pdf", headers=h)
            assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-" and pdf.headers["content-type"] == "application/pdf"
        except ImportError:
            assert c.get(f"/api/reports/tasks/{tid}/download?format=pdf", headers=h).status_code == 501
        assert c.get(f"/api/reports/tasks/{tid}/download?format=docx", headers=h).status_code == 422
        assert [x["task_id"] for x in c.get("/api/reports", headers=h).json()] == [tid]
        old = c.get(f"/api/research/{tid}/report", headers=h)                      # the Module 1 report page shows the same report
        assert old.status_code == 200 and old.json()["report"].startswith("# Research report") and old.json()["summary"]
        assert c.post(f"/api/reports/tasks/{tid}", headers=h).status_code == 201     # regenerate
        h2 = signup(c, "rep2@example.com")
        assert c.get(f"/api/reports/tasks/{tid}", headers=h2).status_code == 404
        assert c.get(f"/api/reports/tasks/{tid}/download?format=md", headers=h2).status_code == 404
        assert c.post(f"/api/reports/tasks/{tid}", headers=h2).status_code == 404
        assert c.get("/api/reports", headers=h2).json() == []
        assert c.get(f"/api/reports/tasks/{tid}").status_code == 401


def test_report_marks_an_unavailable_agent_instead_of_inventing_it(monkeypatch):
    setup(monkeypatch, news_fails=99)
    with TestClient(app) as c:
        h = signup(c, "rep3@example.com")
        tid = c.post("/api/supervisor/tasks", headers=h, json={"ticker": "ACME", "market": "NASDAQ"}).json()["task_id"]
        wait_done(c, h, tid)
        r = c.get(f"/api/reports/tasks/{tid}", headers=h).json()
        news = [s for s in r["sections"] if s["id"] == "news"][0]
        assert not news["available"] and r["completeness"]["missing"] == ["news"] and r["completeness"]["pct"] == 75
        assert "No news source could be reached" in news["blocks"][0]["text"]
        assert all(s["type"] != "news" for s in r["sources"])


def test_report_needs_a_supervisor_task(monkeypatch):
    setup(monkeypatch)
    with TestClient(app) as c:
        h = signup(c, "rep4@example.com")
        uid = c.get("/api/auth/me", headers=h).json()["user_id"]
        with SessionLocal() as db:                                                   # a Module 1 data-collection request: no analyses
            t = ResearchTask(user_id=uid, ticker="PLAIN", market="NASDAQ", requested_period="1y", status="completed", created_at=utcnow())
            db.add(t)
            db.commit()
            plain = t.task_id
        assert c.post(f"/api/reports/tasks/{plain}", headers=h).status_code == 409
        assert c.get(f"/api/reports/tasks/{plain}", headers=h).status_code == 404


def test_evaluation_metrics_are_measured_private_and_exportable(monkeypatch):
    setup(monkeypatch, news_fails=0)
    with TestClient(app) as c:
        assert c.get("/api/evaluation").status_code == 401
        h = signup(c, "ev1@example.com")
        empty = c.get("/api/evaluation", headers=h).json()
        assert empty["operational"]["available"] is False and empty["tasks"] == []          # nothing is invented before any task exists
        tid = c.post("/api/supervisor/tasks", headers=h, json={"ticker": "ACME", "market": "NASDAQ"}).json()["task_id"]
        wait_done(c, h, tid)
        d = c.get("/api/evaluation", headers=h).json()
        op = d["operational"]
        assert op["available"] and op["tasks"] == 1 and op["task_completion_rate"] == 100.0 and op["report"]["generated"] == 1
        assert op["per_agent"]["news"]["completed"] == 1 and op["operational_cost"]["model_cost_usd"] == 0.0
        assert [t["task_id"] for t in d["tasks"]] == [tid]
        ev = c.get(f"/api/evaluation/tasks/{tid}", headers=h)
        assert ev.status_code == 200, ev.text
        e = ev.json()
        assert e["task_id"] == tid and set(e["calculation_accuracy"]["groups"]) == {"fundamental", "technical", "risk"}
        assert e["calculation_accuracy"]["groups"]["risk"]["available"]            # the risk figures are recomputed from the stored prices
        assert e["citations"]["available"] and e["report_completeness"]["available"]
        md = c.get("/api/evaluation/export", headers=h)
        assert md.status_code == 200 and "attachment" in md.headers["content-disposition"] and "# Testing and evaluation results" in md.text
        h2 = signup(c, "ev2@example.com")                                              # another user sees none of it
        assert c.get(f"/api/evaluation/tasks/{tid}", headers=h2).status_code == 404
        assert c.get("/api/evaluation", headers=h2).json()["operational"]["available"] is False


def test_evaluation_counts_an_unavailable_agent(monkeypatch):
    setup(monkeypatch, news_fails=99)
    with TestClient(app) as c:
        h = signup(c, "ev3@example.com")
        tid = c.post("/api/supervisor/tasks", headers=h, json={"ticker": "ACME", "market": "NASDAQ"}).json()["task_id"]
        wait_done(c, h, tid)
        op = c.get("/api/evaluation", headers=h).json()["operational"]
        assert op["per_agent"]["news"]["unavailable"] == 1 and op["full_completion_rate"] == 0.0
        assert op["error_recovery"]["agent_runs_needing_retry"] == 1 and op["error_recovery"]["recovered"] == 0 and op["error_recovery"]["gave_up"] == 1


# ---------------------------------------------------------------- AI wording, logging headers, readiness
def _fake_model(monkeypatch, report_answer=None, fail=False):
    from app import llm

    def generate(system, prompt, max_tokens=4096, http=None):
        if fail:
            raise llm.LLMError("The language model could not be reached.")
        usage = {"calls": 1, "prompt_tokens": 1000, "output_tokens": 100, "cost_usd": 0.002}
        if "REQUEST:" in prompt:
            return {"data": {"interpretation": "The user wants a general review of the company.", "focus": {"news": "Check the filings first."}}, "model": "fake-model", "usage": usage}
        return {"data": report_answer or {"summary": [{"text": "The analyses point in somewhat different directions, so they should be read together.", "refs": []},
                                                      {"text": "Several inputs are limited, which lowers confidence in the combined picture.", "refs": []}], "sections": {}},
                "model": "fake-model", "usage": usage}
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "generate", generate)
    monkeypatch.setattr(llm, "status", lambda: {"configured": True, "enabled": True, "active": True, "model": "fake-model"})


def test_report_and_plan_use_the_model_and_cost_is_measured(monkeypatch):
    setup(monkeypatch, news_fails=0)
    _fake_model(monkeypatch)
    with TestClient(app) as c:
        h = signup(c, "ai1@example.com")
        assert c.get("/api/supervisor/ai", headers=h).json()["active"] is True
        tid = c.post("/api/supervisor/tasks", headers=h, json={"ticker": "ACME", "market": "NASDAQ", "question": "Is it financially healthy?"}).json()["task_id"]
        d = wait_done(c, h, tid)
        assert d["ai_plan"]["used"] and any(s.get("focus") for s in d["plan"])
        rep = c.get(f"/api/reports/tasks/{tid}", headers=h).json()
        assert rep["ai"]["used"] and rep["executive_summary"][0]["kind"] == "ai" and any(x["kind"] == "ai" for x in rep["legend"])
        assert "AI-generated" in c.get(f"/api/reports/tasks/{tid}/download?format=md", headers=h).text
        op = c.get("/api/evaluation", headers=h).json()["operational"]["operational_cost"]
        assert op["tasks_with_ai"] == 1 and op["llm_calls"] == 2 and op["model_cost_usd"] == 0.004
        assert c.get(f"/api/evaluation/tasks/{tid}", headers=h).json()["ai_text"]["available"] is True
        plain = c.post(f"/api/reports/tasks/{tid}?ai=false", headers=h).json()
        assert plain["ai"]["used"] is False and not any(s["kind"] == "ai" for s in plain["executive_summary"])


def test_model_failure_never_breaks_the_task_or_report(monkeypatch):
    setup(monkeypatch, news_fails=0)
    _fake_model(monkeypatch, fail=True)
    with TestClient(app) as c:
        h = signup(c, "ai2@example.com")
        tid = c.post("/api/supervisor/tasks", headers=h, json={"ticker": "ACME", "market": "NASDAQ"}).json()["task_id"]
        d = wait_done(c, h, tid)
        assert d["task"]["status"] == "completed" and d["ai_plan"]["used"] is False
        rep = c.get(f"/api/reports/tasks/{tid}", headers=h).json()
        assert rep["ai"]["used"] is False and "could not be reached" in rep["ai"]["reason"] and rep["generator"].startswith("Rule-based report builder")


def test_security_headers_request_id_and_readiness():
    with TestClient(app) as c:
        r = c.get("/health/ready")
        assert r.status_code == 200 and r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY" and r.headers["x-request-id"]
        assert c.get("/api/evaluation").status_code == 401


def test_ai_connection_test_reports_the_real_error(monkeypatch):
    from app import llm
    with TestClient(app) as c:
        h = signup(c, "ai3@example.com")
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
        r = c.post("/api/supervisor/ai/test", headers=h).json()
        assert r["ok"] is False and "No language model key" in r["message"]
        assert c.post("/api/supervisor/ai/test").status_code == 401
