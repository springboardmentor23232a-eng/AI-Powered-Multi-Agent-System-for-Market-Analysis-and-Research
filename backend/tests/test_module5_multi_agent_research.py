import uuid
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine, ensure_multi_agent_research_schema
from app.dependencies import get_current_user
from app.main import app
from app.models import ResearchAgentExecution, ResearchReport, ResearchTask, User


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=engine)
    ensure_multi_agent_research_schema(engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def isolated_users(db_session):
    def _ensure(uid: str, email: str, name: str):
        user = db_session.query(User).filter(User.id == uid).first()
        if not user:
            user = User(
                id=uid,
                full_name=name,
                email=email,
                password_hash="hashed-test-pw",
                auth_provider="local",
                is_active=True,
                created_at=datetime.now(timezone.utc),
            )
            db_session.add(user)
            db_session.commit()
            db_session.refresh(user)
        return user

    user_a = _ensure("m5-user-a", "m5.usera@example.com", "MultiAgent User A")
    user_b = _ensure("m5-user-b", "m5.userb@example.com", "MultiAgent User B")
    # Clean tasks for deterministic test isolation
    db_session.query(ResearchTask).filter(ResearchTask.user_id.in_([user_a.id, user_b.id])).delete(synchronize_session=False)
    db_session.commit()
    return user_a, user_b


@pytest.fixture
def make_client():
    def _factory(user: User):
        app.dependency_overrides[get_current_user] = lambda: user
        return TestClient(app)

    yield _factory
    app.dependency_overrides.clear()


def _fake_fundamental_report(ticker: str = "AAPL"):
    return {
        "meta": {"ticker": ticker, "is_dataset_company": True},
        "company_overview": {"ticker": ticker, "company_name": f"{ticker} Corp"},
        "overall_fundamental_assessment": {"synopsis": f"Fundamental health synopsis for {ticker}."},
        "ml_financial_health_classification": {"predicted_class": "Healthy", "disclaimer": "Test disclaimer"},
    }


def _fake_technical_report(ticker: str = "AAPL"):
    return {
        "meta": {
            "ticker": ticker,
            "market": "NASDAQ",
            "company_name": f"{ticker} Corp",
            "currency": "USD",
            "price_basis": "Adj Close",
            "latest_trading_date": "2026-12-02",
            "latest_trading_date_formatted": "02 Dec 2026",
            "latest_actual_price": 350.0,
        },
        "latest_indicators": {"sma_20": 345.0, "sma_50": 330.0, "rsi_14": 58.0, "rsi_condition": "Neutral"},
        "volatility": {"is_stable": True, "classification": "Relatively Stable", "forecast_horizon": 21, "latest_annualized_volatility": 22.5},
        "technical_signals": {
            "overall_trend": "Upward Trend",
            "explanation": "Bullish consensus",
            "plain_language": {
                "display_trend": "Positive trend",
                "summary": "Recent price movements suggest a positive trend.",
                "positive_reasons": ["Recent buying momentum is positive."],
                "caution_reasons": [],
                "warnings": [],
            },
        },
        "forecast": {
            "status": "ready",
            "horizon": 21,
            "expected_direction": "Upward Estimate (+1.50%)",
            "plain_summary": "Steady recent trading supports a 21-day estimate.",
            "final_predicted_price": 355.25,
            "points": [{"step": 1, "date": "2026-12-03", "formatted_date": "03 Dec 2026", "predicted_price": 351.0, "predicted_daily_change_percent": 0.28, "cumulative_change_percent": 0.28}],
        },
        "combined_chart": [
            {"date": "2026-12-02", "formatted_date": "02 Dec 2026", "actual_price": 350.0, "forecast_price": 350.0, "segment": "Actual"},
            {"date": "2026-12-03", "formatted_date": "03 Dec 2026", "actual_price": None, "forecast_price": 351.0, "segment": "Predicted"},
        ],
    }


# ---------------------------------------------------------------------------
# Scenario 1: Fundamental only selected -> completes successfully
# ---------------------------------------------------------------------------
@patch("app.routers.research.get_fundamental_agent")
def test_1_fundamental_only_completes(mock_fund_cls, isolated_users, make_client):
    user_a, _ = isolated_users
    mock_fund_cls.return_value.run_analysis.return_value = _fake_fundamental_report("AAPL")
    client = make_client(user_a)

    res = client.post("/api/research/start", json={
        "company_name": "Apple Inc.",
        "ticker": "AAPL",
        "market": "NASDAQ",
        "analysis_period": "1 Year",
        "agents": ["fundamental"],
    })
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == "completed"
    assert data["fundamental_status"] == "completed"
    assert data["technical_status"] == "not_requested"
    assert data["fundamental_report_available"] is True
    assert data["technical_report_available"] is False


# ---------------------------------------------------------------------------
# Scenario 2: Technical only selected -> completes successfully
# ---------------------------------------------------------------------------
@patch("app.routers.research.get_technical_service")
def test_2_technical_only_completes(mock_tech_cls, isolated_users, make_client):
    user_a, _ = isolated_users
    mock_tech_cls.return_value.analyze_stock.return_value = _fake_technical_report("AAPL")
    client = make_client(user_a)

    res = client.post("/api/research/start", json={
        "company_name": "Apple Inc.",
        "ticker": "AAPL",
        "market": "NASDAQ",
        "analysis_period": "6 Months",
        "agents": ["technical"],
    })
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == "completed"
    assert data["fundamental_status"] == "not_requested"
    assert data["technical_status"] == "completed"
    assert data["fundamental_report_available"] is False
    assert data["technical_report_available"] is True


# ---------------------------------------------------------------------------
# Scenarios 3 & 4: Both selected -> Fundamental finishes first (remains in_progress);
# Technical finishes second -> overall becomes completed
# ---------------------------------------------------------------------------
@patch("app.routers.research.get_technical_service")
@patch("app.routers.research.get_fundamental_agent")
def test_3_and_4_both_selected_intermediate_in_progress_then_completed(
    mock_fund_cls, mock_tech_cls, isolated_users, make_client, db_session
):
    from app.routers.research import execute_single_agent

    user_a, _ = isolated_users
    mock_fund_cls.return_value.run_analysis.return_value = _fake_fundamental_report("MSFT")
    mock_tech_cls.return_value.analyze_stock.return_value = _fake_technical_report("MSFT")
    client = make_client(user_a)

    # Create session with async_execution=True? No, manually invoke steps to inspect exact mid-run DB state!
    with patch("app.routers.research._background_execute_agents") as mock_bg:
        create_res = client.post("/api/research/start", json={
            "company_name": "Microsoft Corp",
            "ticker": "MSFT",
            "market": "NASDAQ",
            "analysis_period": "1 Year",
            "agents": ["fundamental", "technical"],
            "async_execution": True,
        })
        assert create_res.status_code == 201
        task_id = create_res.json()["id"]
        assert create_res.json()["status"] == "in_progress"
        assert mock_bg.called

    # Step 3: Fundamental completes while Technical is pending & not actively running -> 'partially_completed'
    execute_single_agent(db_session, task_id, "fundamental")
    mid_res = client.get(f"/api/research/{task_id}")
    assert mid_res.status_code == 200
    mid = mid_res.json()
    assert mid["fundamental_status"] == "completed"
    assert mid["technical_status"] == "pending"
    assert mid["status"] == "partially_completed"
    # Completed Fundamental report is already viewable while Technical is pending!
    assert mid["fundamental_report_available"] is True
    assert mid["technical_report_available"] is False

    # Step 4: Technical finishes second -> overall becomes completed!
    execute_single_agent(db_session, task_id, "technical")
    done_res = client.get(f"/api/research/{task_id}")
    assert done_res.status_code == 200
    done = done_res.json()
    assert done["fundamental_status"] == "completed"
    assert done["technical_status"] == "completed"
    assert done["status"] == "completed"
    assert done["fundamental_report_available"] is True
    assert done["technical_report_available"] is True


# ---------------------------------------------------------------------------
# Scenario 5: Fundamental succeeds & Technical fails -> Partially Failed
# Scenario 8: Retry failed Technical -> Fundamental remains intact!
# ---------------------------------------------------------------------------
@patch("app.routers.research.get_technical_service")
@patch("app.routers.research.get_fundamental_agent")
def test_5_and_8_partial_failure_and_independent_technical_retry(
    mock_fund_cls, mock_tech_cls, isolated_users, make_client
):
    user_a, _ = isolated_users
    mock_fund_cls.return_value.run_analysis.return_value = _fake_fundamental_report("AAPL")
    mock_tech_cls.return_value.analyze_stock.side_effect = LookupError("Yahoo Finance temporarily unavailable.")
    client = make_client(user_a)

    res = client.post("/api/research/start", json={
        "company_name": "Apple Inc.",
        "ticker": "AAPL",
        "market": "NASDAQ",
        "analysis_period": "1 Year",
        "agents": ["fundamental", "technical"],
    })
    assert res.status_code == 201
    data = res.json()
    task_id = data["id"]
    assert data["status"] == "partially_completed"
    assert data["fundamental_status"] == "completed"
    assert data["technical_status"] == "failed"
    assert data["fundamental_report_available"] is True
    assert data["technical_report_available"] is False
    assert "unavailable" in (data["technical_error"] or "")

    # Completed Fundamental report must still open cleanly while Technical is failed!
    f_rep = client.get(f"/api/research/{task_id}/report/fundamental")
    assert f_rep.status_code == 200
    assert f_rep.json()["meta"]["ticker"] == "AAPL"
    assert client.get(f"/api/research/{task_id}/report/technical").status_code == 404

    # Reset Fundamental mock call count and fix Technical mock -> Retry ONLY Technical!
    mock_fund_cls.return_value.run_analysis.reset_mock()
    mock_tech_cls.return_value.analyze_stock.side_effect = None
    mock_tech_cls.return_value.analyze_stock.return_value = _fake_technical_report("AAPL")

    retry_res = client.post(f"/api/research/{task_id}/retry/technical")
    assert retry_res.status_code == 200
    retried = retry_res.json()
    assert retried["status"] == "completed"
    assert retried["fundamental_status"] == "completed"
    assert retried["technical_status"] == "completed"
    assert retried["fundamental_report_available"] is True
    assert retried["technical_report_available"] is True
    # Fundamental was NEVER rerun or overwritten!
    mock_fund_cls.return_value.run_analysis.assert_not_called()
    assert client.get(f"/api/research/{task_id}/report/fundamental").json()["overall_fundamental_assessment"]["synopsis"] == "Fundamental health synopsis for AAPL."
    assert client.get(f"/api/research/{task_id}/report/technical").json()["technical_signals"]["plain_language"]["display_trend"] == "Positive trend"


# ---------------------------------------------------------------------------
# Scenario 6: Technical succeeds & Fundamental fails -> Partially Completed
# ---------------------------------------------------------------------------
@patch("app.routers.research.get_technical_service")
@patch("app.routers.research.get_fundamental_agent")
def test_6_technical_succeeds_fundamental_fails_partially_completed(
    mock_fund_cls, mock_tech_cls, isolated_users, make_client
):
    user_a, _ = isolated_users
    mock_fund_cls.return_value.run_analysis.side_effect = ValueError("No financial statements available.")
    mock_tech_cls.return_value.analyze_stock.return_value = _fake_technical_report("ZOMATO")
    client = make_client(user_a)

    res = client.post("/api/research/start", json={
        "company_name": "Zomato",
        "ticker": "ZOMATO",
        "market": "NSE",
        "analysis_period": "6 Months",
        "agents": ["fundamental", "technical"],
    })
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == "partially_completed"
    assert data["fundamental_status"] == "failed"
    assert data["technical_status"] == "completed"
    assert data["fundamental_report_available"] is False
    assert data["technical_report_available"] is True

    # Opening Technical succeeds; opening Fundamental fails clearly
    t_rep = client.get(f"/api/research/{data['id']}/report/technical")
    assert t_rep.status_code == 200
    assert t_rep.json()["meta"]["ticker"] == "ZOMATO"
    assert client.get(f"/api/research/{data['id']}/report/fundamental").status_code == 404


# ---------------------------------------------------------------------------
# Scenario 7: Both fail -> Failed
# ---------------------------------------------------------------------------
@patch("app.routers.research.get_technical_service")
@patch("app.routers.research.get_fundamental_agent")
def test_7_both_agents_fail_marks_session_failed(
    mock_fund_cls, mock_tech_cls, isolated_users, make_client
):
    user_a, _ = isolated_users
    mock_fund_cls.return_value.run_analysis.side_effect = ValueError("Fundamental data unavailable.")
    mock_tech_cls.return_value.analyze_stock.side_effect = LookupError("Ticker not found.")
    client = make_client(user_a)

    res = client.post("/api/research/start", json={
        "company_name": "Invalid Corp",
        "ticker": "BAD999",
        "market": "NASDAQ",
        "agents": ["fundamental", "technical"],
    })
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == "failed"
    assert data["fundamental_status"] == "failed"
    assert data["technical_status"] == "failed"


# ---------------------------------------------------------------------------
# Scenarios 9, 10, 11: Separate report retrieval, History persistence & User Isolation
# ---------------------------------------------------------------------------
@patch("app.routers.research.get_technical_service")
@patch("app.routers.research.get_fundamental_agent")
def test_9_10_11_separate_reports_persistence_and_user_isolation(
    mock_fund_cls, mock_tech_cls, isolated_users, make_client
):
    user_a, user_b = isolated_users
    mock_fund_cls.return_value.run_analysis.return_value = _fake_fundamental_report("INFY")
    mock_tech_cls.return_value.analyze_stock.return_value = _fake_technical_report("INFY")

    client_a = make_client(user_a)
    res = client_a.post("/api/research/start", json={
        "company_name": "Infosys Ltd",
        "ticker": "INFY",
        "market": "NSE",
        "agents": ["fundamental", "technical"],
    })
    assert res.status_code == 201
    tid = res.json()["id"]

    # Scenario 9 & 10: Correct report returned per agent (never mixed!)
    f_rep = client_a.get(f"/api/research/{tid}/report/fundamental").json()
    t_rep = client_a.get(f"/api/research/{tid}/report/technical").json()
    assert "overall_fundamental_assessment" in f_rep
    assert "forecast" not in f_rep
    assert "forecast" in t_rep
    assert "overall_fundamental_assessment" not in t_rep

    # Scenario 11: Refresh Research History persists status and isolation across users
    hist_a = client_a.get("/api/research/history").json()
    match = next((r for r in hist_a if r["id"] == tid), None)
    assert match is not None
    assert match["status"] == "completed"
    assert match["fundamental_status"] == "completed"
    assert match["technical_status"] == "completed"

    client_b = make_client(user_b)
    assert client_b.get("/api/research/history").json() == []
    assert client_b.get(f"/api/research/{tid}/report/fundamental").status_code == 404
    assert client_b.get(f"/api/research/{tid}/report/technical").status_code == 404
    assert client_b.post(f"/api/research/{tid}/retry/technical").status_code == 404


# ---------------------------------------------------------------------------
# Scenario 12: Older Fundamental-only history records remain accessible after migration
# ---------------------------------------------------------------------------
def test_12_legacy_fundamental_only_history_accessible_after_migration(isolated_users, make_client, db_session):
    user_a, _ = isolated_users
    legacy_tid = str(uuid.uuid4())
    # Simulate an older record created before ResearchAgentExecution existed
    db_session.add(ResearchTask(
        id=legacy_tid,
        user_id=user_a.id,
        company_name="Legacy Apple Inc.",
        ticker="AAPL",
        market="NASDAQ",
        analysis_period="1 Year",
        status="completed",
        completed_at=datetime.now(timezone.utc),
    ))
    db_session.flush()
    db_session.add(ResearchReport(
        task_id=legacy_tid,
        summary="Legacy Fundamental Synopsis",
        report_content=_fake_fundamental_report("AAPL"),
        limitations="Legacy note",
    ))
    db_session.commit()

    # Run idempotent schema/data backfill
    ensure_multi_agent_research_schema(engine)

    client_a = make_client(user_a)
    hist = client_a.get("/api/research/history").json()
    legacy = next((r for r in hist if r["id"] == legacy_tid), None)
    assert legacy is not None
    assert legacy["status"] == "completed"
    assert legacy["fundamental_status"] == "completed"
    assert legacy["technical_status"] == "not_requested"
    assert legacy["fundamental_report_available"] is True
    assert legacy["technical_report_available"] is False

    # Fundamental report opens via both legacy & new agent routes
    assert client_a.get(f"/api/research/{legacy_tid}/report").status_code == 200
    assert client_a.get(f"/api/research/{legacy_tid}/report/fundamental").status_code == 200
    assert client_a.get(f"/api/research/{legacy_tid}/report/technical").status_code == 404
