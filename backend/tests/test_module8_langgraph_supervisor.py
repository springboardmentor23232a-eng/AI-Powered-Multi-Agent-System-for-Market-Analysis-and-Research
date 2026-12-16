import threading
import time
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine, ensure_multi_agent_research_schema
from app.dependencies import get_current_user
from app.main import app
from app.models import ResearchTask, User
from app.services.supervisor_graph import SupervisorGraphService, validate_agent_output


def _fake_fundamental(ticker: str = "INFY", bad: bool = False):
    if bad:
        return {"meta": {"ticker": "WRONG"}, "company_overview": {}}
    return {
        "meta": {
            "ticker": ticker,
            "reporting_basis": "annual",
            "latest_financial_year": 2025,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
        "company_overview": {
            "ticker": ticker,
            "company_name": f"{ticker} Ltd",
            "sector": "Technology",
            "industry": "IT Services",
        },
        "revenue_and_earnings": {
            "trend": "consistently increasing",
            "table": [{"year": 2024, "net_income": 1000.0}, {"year": 2025, "net_income": 1200.0}],
            "summary": "Steady growth.",
        },
        "profitability_analysis": {
            "latest_metrics": {"net_profit_margin_percent": 18.0, "roe_percent": 24.0, "roa_percent": 15.0}
        },
        "debt_and_financial_stability": {
            "latest_metrics": {"debt_to_equity_ratio": 0.25, "current_ratio": 2.1, "operating_cash_flow": 1500.0}
        },
        "ml_financial_health_classification": {"status": "success", "predicted_class": "Healthy"},
        "overall_fundamental_assessment": {
            "verdict": "Strong Fundamental Health",
            "financial_health_status": "Healthy",
            "synopsis": "Healthy balance sheet and profitability.",
            "key_risks_and_weaknesses": [],
        },
    }


def _fake_technical(ticker: str = "INFY", invalid_nan: bool = False):
    return {
        "meta": {
            "ticker": ticker,
            "currency": "INR" if ticker == "INFY" else "USD",
            "latest_actual_price": float("nan") if invalid_nan else 1550.0,
            "latest_trading_date": "2026-12-15",
            "retrieval_timestamp": datetime.now(timezone.utc).isoformat(),
        },
        "volatility": {"is_stable": True, "classification": "Relatively Stable", "latest_annualized_volatility": 17.5},
        "technical_signals": {
            "overall_trend": "Upward Trend",
            "trend_direction": "Bullish",
            "rsi_condition": "Neutral",
            "plain_language": {"summary": "Positive momentum observed across recent sessions."},
        },
        "forecast": {
            "status": "ready",
            "horizon": 21,
            "forecast_outlook": "Positive",
            "expected_direction": "Positive Estimate (+2.4%)",
        },
    }


def _fake_news(ticker: str = "INFY", sentiment: str = "Positive"):
    now_iso = datetime.now(timezone.utc).isoformat()
    return {
        "meta": {"ticker": ticker, "lookback_days": 30, "retrieved_at": now_iso, "generated_at": now_iso},
        "sentiment_overview": {
            "overall_sentiment": sentiment,
            "net_sentiment_score": 0.45 if sentiment == "Positive" else (-0.45 if sentiment == "Negative" else 0.0),
            "total_items_analyzed": 3,
            "official_announcement_count": 1,
            "news_count": 2,
            "corporate_business_sentiment": sentiment,
            "market_investor_sentiment": sentiment,
            "executive_summary": f"{sentiment} corporate media and exchange disclosure tone.",
        },
        "official_announcements": [],
        "news_articles": [],
        "peer_and_industry_news": [],
        "conflicts_and_uncertainties": {"conflict_count": 0},
    }


def _fake_risk(ticker: str = "INFY"):
    return {
        "meta": {"ticker": ticker, "generated_at": datetime.now(timezone.utc).isoformat()},
        "historical_volatility": {"status": "ready", "annualized_volatility_percent": 17.5, "classification": "Moderate"},
        "maximum_drawdown": {
            "status": "ready",
            "maximum_drawdown_percent": -12.4,
            "peak_date": "2026-04-01",
            "trough_date": "2026-06-15",
        },
        "financial_risks": {"risks": []},
        "sector_and_business_risks": {"risks": []},
        "conflicting_findings": {"conflict_count": 0, "agents_compared": ["fundamental", "technical", "news"], "conflicts": []},
        "missing_or_outdated_info": {"completeness_score_percent": 100.0, "summary_note": "All prerequisite reports present."},
        "uncertainty_and_limitations": [{"area": "Market", "detail": "Historical volatility does not guarantee future returns."}],
        "overall_risk_assessment": {
            "category": "Low Risk",
            "normalized_risk_score": 22.5,
            "data_completeness_percent": 100.0,
            "reasons": ["Healthy balance sheet and moderate volatility."],
        },
    }


@pytest.fixture
def supervisor_users():
    Base.metadata.create_all(bind=engine)
    ensure_multi_agent_research_schema(engine)
    db = SessionLocal()
    try:
        users = []
        for uid, email, name in [("m8-sup-a", "m8a@example.com", "Sup User A"), ("m8-sup-b", "m8b@example.com", "Sup User B")]:
            u = db.query(User).filter(User.id == uid).first()
            if not u:
                u = User(
                    id=uid,
                    full_name=name,
                    email=email,
                    password_hash="x",
                    auth_provider="local",
                    is_active=True,
                    created_at=datetime.now(timezone.utc),
                )
                db.add(u)
                db.commit()
                db.refresh(u)
            db.query(ResearchTask).filter(ResearchTask.user_id == uid).delete(synchronize_session=False)
            db.commit()
            users.append(u)
        yield users[0], users[1]
    finally:
        app.dependency_overrides.clear()
        db.close()


def _client_for(user: User) -> TestClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


# ---------------------------------------------------------------------------
# 1. Full 4-Agent Orchestration + Parallel Execution + Final Report APIs
# ---------------------------------------------------------------------------
@patch("app.routers.research.get_risk_service")
@patch("app.routers.research.news_sentiment_service")
@patch("app.routers.research.get_technical_service")
@patch("app.routers.research.get_fundamental_agent")
def test_1_full_four_agent_parallel_orchestration_and_final_report(
    mock_fund, mock_tech, mock_news, mock_risk, supervisor_users
):
    user_a, _ = supervisor_users
    active_lock = threading.Lock()
    active_now = 0
    max_concurrent = 0
    execution_order = []

    def _run_f(**kwargs):
        nonlocal active_now, max_concurrent
        with active_lock:
            active_now += 1
            max_concurrent = max(max_concurrent, active_now)
            execution_order.append("fundamental")
        time.sleep(0.08)
        with active_lock:
            active_now -= 1
        return _fake_fundamental("INFY")

    def _run_t(**kwargs):
        nonlocal active_now, max_concurrent
        with active_lock:
            active_now += 1
            max_concurrent = max(max_concurrent, active_now)
            execution_order.append("technical")
        time.sleep(0.08)
        with active_lock:
            active_now -= 1
        return _fake_technical("INFY")

    def _run_n(**kwargs):
        nonlocal active_now, max_concurrent
        with active_lock:
            active_now += 1
            max_concurrent = max(max_concurrent, active_now)
            execution_order.append("news")
        time.sleep(0.08)
        with active_lock:
            active_now -= 1
        return _fake_news("INFY")

    def _run_r(**kwargs):
        execution_order.append("risk")
        assert kwargs.get("fundamental_report") is not None
        assert kwargs.get("technical_report") is not None
        assert kwargs.get("news_report") is not None
        return _fake_risk("INFY")

    mock_fund.return_value.run_analysis.side_effect = _run_f
    mock_tech.return_value.analyze_stock.side_effect = _run_t
    mock_news.analyze_stock.side_effect = _run_n
    mock_risk.return_value.analyze_stock.side_effect = _run_r

    client = _client_for(user_a)
    res = client.post("/api/research/start", json={
        "company_name": "Infosys Limited",
        "ticker": "INFY",
        "market": "NSE",
        "analysis_period": "1 Year",
        "agents": ["risk", "news", "fundamental", "technical"],
    })
    assert res.status_code == 201
    task = res.json()
    assert task["status"] == "completed"
    assert task["supervisor_status"] == "completed"
    assert task["final_report_available"] is True
    # Parallel workers ran >1 agent concurrently and Risk executed strictly AFTER its siblings
    assert max_concurrent >= 2
    assert execution_order[-1] == "risk"

    sup_res = client.get(f"/api/research/{task['id']}/supervisor")
    assert sup_res.status_code == 200
    sup = sup_res.json()
    assert sup["overall_status"] == "completed"
    assert sup["execution_plan"] == ["fundamental", "technical", "news", "risk"]
    assert any(e["node"] == "final_report_generator" for e in sup["execution_trace"])

    fr_res = client.get(f"/api/research/{task['id']}/final-report")
    assert fr_res.status_code == 200
    fr = fr_res.json()
    for required_sec in (
        "stock_information",
        "fundamental_analysis",
        "technical_analysis",
        "news_and_sentiment_analysis",
        "risk_analysis",
        "conflicting_findings",
        "missing_or_unavailable_information",
        "research_limitations",
        "overall_research_summary",
    ):
        assert required_sec in fr
    assert fr["final_status"] == "completed"


# ---------------------------------------------------------------------------
# 2. Partial Selection (2 Agents) Preserves Not Requested for Unselected Agents
# ---------------------------------------------------------------------------
@patch("app.routers.research.news_sentiment_service")
@patch("app.routers.research.get_fundamental_agent")
def test_2_partial_selection_respects_not_requested_agents(mock_fund, mock_news, supervisor_users):
    user_a, _ = supervisor_users
    mock_fund.return_value.run_analysis.return_value = _fake_fundamental("AAPL")
    mock_news.analyze_stock.return_value = _fake_news("AAPL")

    client = _client_for(user_a)
    res = client.post("/api/research/start", json={
        "company_name": "Apple Inc",
        "ticker": "AAPL",
        "market": "NASDAQ",
        "agents": ["fundamental", "news"],
    })
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == "completed"
    assert data["fundamental_status"] == "completed"
    assert data["news_status"] == "completed"
    assert data["technical_status"] == "not_requested"
    assert data["risk_status"] == "not_requested"

    fr = client.get(f"/api/research/{data['id']}/final-report").json()
    assert fr["technical_analysis"]["status"] == "not_requested"
    assert fr["risk_analysis"]["status"] == "not_requested"
    assert set(fr["missing_or_unavailable_information"]["not_requested_agents"]) == {"technical", "risk"}


# ---------------------------------------------------------------------------
# 3 & 4. Automatic Retry on Transient Error + Max Retries Exhausted Behaviour
# ---------------------------------------------------------------------------
@patch("app.routers.research.news_sentiment_service")
@patch("app.routers.research.get_fundamental_agent")
def test_3_and_4_transient_retry_recovery_and_exhaustion(mock_fund, mock_news, supervisor_users):
    user_a, _ = supervisor_users
    mock_fund.return_value.run_analysis.return_value = _fake_fundamental("AAPL")
    calls = {"count": 0}

    def _flaky_once(**kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("Transient 503 timeout from upstream RSS")
        return _fake_news("AAPL")

    mock_news.analyze_stock.side_effect = _flaky_once
    client = _client_for(user_a)

    # Test 3: Fails once transiently -> LangGraph retry_controller retries automatically -> Completed with retry_count=1
    res = client.post("/api/research/start", json={
        "company_name": "Apple Inc",
        "ticker": "AAPL",
        "market": "NASDAQ",
        "agents": ["fundamental", "news"],
    })
    assert res.status_code == 201
    d = res.json()
    assert d["status"] == "completed"
    assert d["news_status"] == "completed"
    assert d["retry_counts"].get("news") == 1
    assert calls["count"] == 2

    # Test 4: Exhausts max_retries -> news marked failed cleanly without failing fundamental; final report records missing news
    mock_news.analyze_stock.side_effect = RuntimeError("Upstream feed unreachable continuously")
    res2 = client.post("/api/research/start", json={
        "company_name": "Apple Inc",
        "ticker": "AAPL",
        "market": "NASDAQ",
        "agents": ["fundamental", "news"],
    })
    assert res2.status_code == 201
    d2 = res2.json()
    assert d2["status"] == "partially_completed"
    assert d2["fundamental_status"] == "completed"
    assert d2["news_status"] == "failed"
    assert d2["retry_counts"].get("news") == 1
    fr2 = client.get(f"/api/research/{d2['id']}/final-report").json()
    assert fr2["news_and_sentiment_analysis"]["status"] == "failed"
    assert any(m["agent"] == "news" for m in fr2["missing_or_unavailable_information"]["missing_agents"])


# ---------------------------------------------------------------------------
# 5. Risk Unavailable When Prerequisite Agents Are Missing (No Fabrication)
# ---------------------------------------------------------------------------
@patch("app.routers.research.get_risk_service")
@patch("app.routers.research.get_fundamental_agent")
def test_5_risk_marked_unavailable_without_sufficient_prerequisites(mock_fund, mock_risk, supervisor_users):
    user_a, _ = supervisor_users
    mock_fund.return_value.run_analysis.return_value = _fake_fundamental("KO")

    client = _client_for(user_a)
    # Only 1 analytical sibling ('fundamental') requested alongside 'risk' -> < 2 prerequisites
    res = client.post("/api/research/start", json={
        "company_name": "Coca-Cola",
        "ticker": "KO",
        "market": "NYSE",
        "agents": ["fundamental", "risk"],
    })
    assert res.status_code == 201
    data = res.json()
    assert mock_risk.return_value.analyze_stock.call_count == 0
    assert data["fundamental_status"] == "completed"
    assert data["risk_status"] == "unavailable"
    assert data["status"] == "partially_completed"  # Never falsely 'completed' when risk is unavailable!

    fr = client.get(f"/api/research/{data['id']}/final-report").json()
    assert fr["risk_analysis"]["status"] == "unavailable"
    assert any(m["agent"] == "risk" and m["status"] == "unavailable" for m in fr["missing_or_unavailable_information"]["missing_agents"])


# ---------------------------------------------------------------------------
# 6 & 7. Partial Failure & Output Validator Rejects Corrupt/Wrong-Ticker Data
# ---------------------------------------------------------------------------
@patch("app.routers.research.get_technical_service")
@patch("app.routers.research.get_fundamental_agent")
def test_6_and_7_output_validator_rejects_corrupt_or_mismatched_outputs(mock_fund, mock_tech, supervisor_users):
    user_a, _ = supervisor_users
    # Direct validator unit checks
    assert validate_agent_output("fundamental", _fake_fundamental("AAPL", bad=True), "AAPL", "NASDAQ")["valid"] is False
    assert validate_agent_output("technical", _fake_technical("AAPL", invalid_nan=True), "AAPL", "NASDAQ")["valid"] is False
    assert validate_agent_output("fundamental", _fake_fundamental("AAPL"), "AAPL", "NASDAQ")["valid"] is True

    # End-to-end: Fundamental succeeds cleanly, Technical returns wrong-ticker output -> Technical rejected!
    mock_fund.return_value.run_analysis.return_value = _fake_fundamental("AAPL")
    mock_tech.return_value.analyze_stock.return_value = _fake_technical("MSFT")

    client = _client_for(user_a)
    res = client.post("/api/research/start", json={
        "company_name": "Apple Inc",
        "ticker": "AAPL",
        "market": "NASDAQ",
        "agents": ["fundamental", "technical"],
    })
    assert res.status_code == 201
    d = res.json()
    assert d["fundamental_status"] == "completed"
    assert d["technical_status"] == "failed"
    assert "Ticker mismatch" in (d["technical_error"] or "")
    assert d["status"] == "partially_completed"


# ---------------------------------------------------------------------------
# 8 & 9. Reuse Completed Agent + Adding New Agent Updates Final Report
# ---------------------------------------------------------------------------
@patch("app.routers.research.news_sentiment_service")
@patch("app.routers.research.get_fundamental_agent")
def test_8_and_9_reuse_completed_reports_and_add_agent_later(mock_fund, mock_news, supervisor_users):
    user_a, _ = supervisor_users
    mock_fund.return_value.run_analysis.return_value = _fake_fundamental("AAPL")
    mock_news.analyze_stock.return_value = _fake_news("AAPL", sentiment="Neutral")

    client = _client_for(user_a)
    res = client.post("/api/research/start", json={
        "company_name": "Apple Inc",
        "ticker": "AAPL",
        "market": "NASDAQ",
        "agents": ["fundamental"],
    })
    task_id = res.json()["id"]
    assert mock_fund.return_value.run_analysis.call_count == 1

    # Re-running supervisor without force_rerun reuses existing Fundamental report (call count stays 1!)
    sup_rerun = client.post(f"/api/research/{task_id}/supervisor/run")
    assert sup_rerun.status_code == 200
    assert mock_fund.return_value.run_analysis.call_count == 1

    # Now add 'news' later -> executes only 'news', preserves 'fundamental', updates consolidated Final Report
    add_res = client.post(f"/api/research/{task_id}/agents/news")
    assert add_res.status_code == 200
    assert mock_fund.return_value.run_analysis.call_count == 1
    assert mock_news.analyze_stock.call_count == 1
    updated = add_res.json()
    assert updated["status"] == "completed"
    assert updated["fundamental_status"] == "completed"
    assert updated["news_status"] == "completed"

    fr = client.get(f"/api/research/{task_id}/final-report").json()
    assert fr["fundamental_analysis"]["status"] == "completed"
    assert fr["news_and_sentiment_analysis"]["status"] == "completed"


# ---------------------------------------------------------------------------
# 10. Simulated Final Report Generation Failure Cannot Mark Session Completed
# ---------------------------------------------------------------------------
def test_10_final_report_failure_prevents_completed_state(supervisor_users):
    user_a, _ = supervisor_users
    svc = SupervisorGraphService(
        agent_runners={
            "fundamental": lambda st: _fake_fundamental("AAPL"),
        }
    )
    out = svc.run({
        "research_session_id": "sim-fr-fail",
        "user_id": user_a.id,
        "stock_symbol": "AAPL",
        "company_name": "Apple Inc",
        "exchange": "NASDAQ",
        "selected_agents": ["fundamental"],
        "agent_statuses": {"fundamental": "pending"},
        "retry_counts": {},
        "simulate_final_report_error": True,
    })
    assert out["agent_statuses"]["fundamental"] == "completed"
    assert out["final_report"] is None
    assert out["final_report_status"] == "failed"
    assert "Simulated final report generation failure" in (out.get("final_report_error") or "")

    # Also verify invalid request halts cleanly in request_validation node without invoking agents
    called = {"any": False}
    svc2 = SupervisorGraphService(agent_runners={"fundamental": lambda st: called.__setitem__("any", True) or {}})
    bad_out = svc2.run({
        "research_session_id": "sim-bad-req",
        "user_id": user_a.id,
        "stock_symbol": "",
        "exchange": "INVALID_EXCH",
        "selected_agents": [],
    })
    assert bad_out["request_valid"] is False
    assert bad_out["final_report_status"] == "validation_failed"
    assert called["any"] is False


# ---------------------------------------------------------------------------
# 11 & 12. Research History Status Accuracy + Strict User Isolation
# ---------------------------------------------------------------------------
@patch("app.routers.research.get_fundamental_agent")
def test_11_and_12_history_statuses_and_user_isolation(mock_fund, supervisor_users):
    user_a, user_b = supervisor_users
    mock_fund.return_value.run_analysis.return_value = _fake_fundamental("MSFT")
    client_a = _client_for(user_a)

    # Not Started task
    ns = client_a.post("/api/research/start", json={
        "company_name": "Microsoft",
        "ticker": "MSFT",
        "market": "NASDAQ",
        "agents": ["fundamental", "risk"],
        "defer_execution": True,
    }).json()
    assert ns["status"] == "not_started"

    # Run only pending fundamental -> risk unavailable -> partially_completed
    run_res = client_a.post(f"/api/research/{ns['id']}/run").json()
    assert run_res["fundamental_status"] == "completed"
    assert run_res["risk_status"] == "unavailable"
    assert run_res["status"] == "partially_completed"

    hist_a = client_a.get("/api/research/history").json()
    assert len(hist_a) == 1
    assert hist_a[0]["status"] == "partially_completed"
    assert hist_a[0]["final_report_available"] is True

    # User B cannot read User A's supervisor, final-report, history, or trigger User A's supervisor
    client_b = _client_for(user_b)
    assert client_b.get(f"/api/research/{ns['id']}/supervisor").status_code == 404
    assert client_b.get(f"/api/research/{ns['id']}/final-report").status_code == 404
    assert client_b.post(f"/api/research/{ns['id']}/supervisor/run").status_code == 404
    assert client_b.get("/api/research/history").json() == []
