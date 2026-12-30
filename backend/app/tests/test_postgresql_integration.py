"""PostgreSQL configuration safety tests, SQLite schema-parity tests, and live PostgreSQL integration tests."""

import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app.agents import supervisor
from app.config import Settings
from app.database import Base, build_engine, check_database_connection, get_db
from app.main import app
from app.models import AgentResult, ResearchReport, ResearchTask, SavedStock, SourceDocument, User, UserPreference
from app.routers import stocks as stocks_router
from app.routers import watchlist as watchlist_router
from app.services.report_service import sanitize_json_value
from app.tests.test_api_integration import _mock_market_bundle


def _resolve_postgres_test_url() -> str | None:
    """Resolve live PostgreSQL test URL from POSTGRES_TEST_URL or DATABASE_URL."""
    candidate = os.getenv("POSTGRES_TEST_URL", "").strip()
    if not candidate:
        env_db = os.getenv("DATABASE_URL", "").strip()
        if env_db.startswith(("postgresql", "postgres://")):
            candidate = env_db
    if not candidate:
        return None
    if candidate.startswith("postgres://"):
        candidate = "postgresql+psycopg://" + candidate[len("postgres://") :]
    elif candidate.startswith("postgresql://"):
        candidate = "postgresql+psycopg://" + candidate[len("postgresql://") :]
    return candidate


def test_postgresql_url_normalization_and_password_masking():
    cfg = Settings(
        database_url="postgresql://postgres:SuperSecretPass!@localhost:5432/stock_analyst"
    )
    assert cfg.effective_database_url.startswith("postgresql+psycopg://")
    assert cfg.is_postgresql is True
    assert cfg.database_backend == "postgresql"
    assert "SuperSecretPass!" not in cfg.masked_database_url
    assert "***" in cfg.masked_database_url


def test_unreachable_postgresql_does_not_fallback_to_sqlite():
    bad_cfg = Settings(
        database_url="postgresql+psycopg://postgres:badpass@127.0.0.1:59999/nonexistent"
    )
    bad_engine = build_engine(bad_cfg.effective_database_url, bad_cfg)
    try:
        with pytest.raises(RuntimeError, match="Unable to connect"):
            check_database_connection(bad_engine)
    finally:
        bad_engine.dispose()


def test_sanitize_json_for_postgresql_rejects_nan_and_infinity():
    payload = {
        "pe_ratio": float("nan"),
        "growth": float("inf"),
        "nested": [{"val": float("-inf")}, {"ok": 12.5}],
    }
    cleaned = sanitize_json_value(payload)
    assert cleaned["pe_ratio"] is None
    assert cleaned["growth"] is None
    assert cleaned["nested"][0]["val"] is None
    assert cleaned["nested"][1]["ok"] == 12.5


@pytest.fixture()
def postgres_session_factory():
    pg_url = _resolve_postgres_test_url()
    if not pg_url:
        pytest.skip(
            "POSTGRES_TEST_URL (or postgresql DATABASE_URL) is not set; skipping live PostgreSQL tests."
        )

    pg_cfg = Settings(database_url=pg_url)
    pg_engine = build_engine(pg_cfg.effective_database_url, pg_cfg)
    try:
        with pg_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        pg_engine.dispose()
        pytest.skip(f"PostgreSQL server not reachable at configured test URL ({exc}).")

    Base.metadata.create_all(bind=pg_engine)
    PgSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=pg_engine, future=True)

    try:
        yield pg_engine, PgSessionLocal
    finally:
        pg_engine.dispose()


def test_live_postgresql_end_to_end_operations(postgres_session_factory, monkeypatch):
    pg_engine, PgSessionLocal = postgres_session_factory

    # 1. Verify all 6 required tables exist in PostgreSQL
    inspector = inspect(pg_engine)
    tables = set(inspector.get_table_names())
    expected_tables = {
        "users",
        "research_tasks",
        "agent_results",
        "source_documents",
        "research_reports",
        "saved_stocks",
        "user_preferences",
    }
    assert expected_tables.issubset(tables)

    def _override_get_db():
        db = PgSessionLocal()
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        quote, history, tech_summary, financials = _mock_market_bundle("AAPL")
        monkeypatch.setattr(stocks_router, "get_stock_quote", lambda t, market=None: quote)
        monkeypatch.setattr(
            stocks_router,
            "get_stock_history",
            lambda t, period="1y", interval="1d", market=None: (history, tech_summary),
        )
        monkeypatch.setattr(
            stocks_router,
            "get_stock_financials",
            lambda t, market=None, include_peers=True: financials,
        )
        monkeypatch.setattr(watchlist_router, "get_stock_quote", lambda t, market=None: quote)
        monkeypatch.setattr(supervisor, "get_stock_quote", lambda s, m=None: quote)
        monkeypatch.setattr(
            supervisor,
            "get_stock_history",
            lambda s, period="1y", market=None: (history, tech_summary),
        )
        monkeypatch.setattr(
            supervisor,
            "get_stock_financials",
            lambda s, market=None, include_peers=True: financials,
        )
        monkeypatch.setattr(
            supervisor,
            "fetch_company_news",
            lambda s, company_name=None, market=None: {
                "ticker": s,
                "articles": [],
                "announcements": [],
                "retrieved_at": "2026-12-10T10:00:00+00:00",
                "limitations": [],
            },
        )

        with TestClient(app) as client:
            unique_email = f"pg_test_{os.getpid()}@example.com"
            reg = client.post(
                "/api/auth/register",
                json={
                    "email": unique_email,
                    "password": "StrongPgPassword123!",
                    "full_name": "PG Tester",
                },
            )
            if reg.status_code == 409:
                reg = client.post(
                    "/api/auth/login",
                    json={"email": unique_email, "password": "StrongPgPassword123!"},
                )
            assert reg.status_code in (200, 201)
            headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

            # Preferences persisted per user in PostgreSQL
            prefs = client.get("/api/auth/preferences", headers=headers)
            assert prefs.status_code == 200
            assert prefs.json()["preferred_market"] == "US"
            prefs_put = client.put(
                "/api/auth/preferences",
                headers=headers,
                json={
                    "preferred_market": "NSE",
                    "preferred_analysis_period": "2y",
                    "default_ticker": "RELIANCE.NS",
                },
            )
            assert prefs_put.status_code == 200
            assert prefs_put.json()["preferred_market"] == "NSE"

            # Watchlist add & list
            wl_add = client.post(
                "/api/watchlist",
                json={"ticker": "AAPL", "market": "NASDAQ"},
                headers=headers,
            )
            assert wl_add.status_code == 201
            wl_list = client.get("/api/watchlist", headers=headers)
            assert wl_list.status_code == 200
            assert any(item["ticker"] == "AAPL" for item in wl_list.json()["items"])

            # Research creation & persistence in PostgreSQL
            res = client.post(
                "/api/research",
                json={"ticker": "AAPL", "market": "NASDAQ", "period": "1y"},
                headers=headers,
            )
            assert res.status_code == 201
            task_id = res.json()["task_id"]
            report_id = res.json()["report"]["report_id"]

            assert client.get(f"/api/research/{task_id}", headers=headers).status_code == 200
            assert client.get(f"/api/reports/{report_id}", headers=headers).status_code == 200

            hist = client.get("/api/research/history", headers=headers)
            assert hist.status_code == 200
            assert any(item["task_id"] == task_id for item in hist.json()["items"])

            assert client.delete("/api/watchlist/AAPL", headers=headers).status_code == 200
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# SQLite-based schema parity tests (run always, no live PostgreSQL required)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def sqlite_engine(tmp_path_factory):
    """In-memory SQLite engine with all ORM tables created.  Used for schema-parity tests."""
    db_path = tmp_path_factory.mktemp("schema") / "parity.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def sqlite_session(sqlite_engine):
    Session = sessionmaker(bind=sqlite_engine, autocommit=False, autoflush=False, future=True)
    session = Session()
    try:
        yield session
        session.rollback()
    finally:
        session.close()


# ---- helpers ----

def _new_user(email: str) -> User:
    return User(email=email, password_hash="$argon2id$v=19$m=65536,t=3,p=4$hash")


def _new_task(user_id: str, ticker: str = "AAPL") -> ResearchTask:
    return ResearchTask(user_id=user_id, ticker=ticker, market="NASDAQ", requested_period="1y", status="completed")


# ---- tests ----

def test_schema_all_six_tables_exist(sqlite_engine):
    """All 6 PDF-required tables (plus user_preferences) must be present in the schema."""
    inspector = inspect(sqlite_engine)
    tables = set(inspector.get_table_names())
    required = {
        "users",
        "research_tasks",
        "agent_results",
        "source_documents",
        "research_reports",
        "saved_stocks",
        "user_preferences",
    }
    assert required.issubset(tables), f"Missing tables: {required - tables}"


def test_schema_user_email_unique_constraint(sqlite_session):
    """Email must be unique across users."""
    from sqlalchemy.exc import IntegrityError
    u1 = _new_user("dup@test.com")
    u2 = _new_user("dup@test.com")
    sqlite_session.add(u1)
    sqlite_session.flush()
    sqlite_session.add(u2)
    with pytest.raises(IntegrityError):
        sqlite_session.flush()
    sqlite_session.rollback()


def test_schema_saved_stock_unique_per_user(sqlite_session):
    """(user_id, ticker) must be unique in saved_stocks."""
    from sqlalchemy.exc import IntegrityError
    u = _new_user("wl_unique@test.com")
    sqlite_session.add(u)
    sqlite_session.flush()
    s1 = SavedStock(user_id=u.user_id, ticker="AAPL", market="NASDAQ")
    s2 = SavedStock(user_id=u.user_id, ticker="AAPL", market="NASDAQ")
    sqlite_session.add(s1)
    sqlite_session.flush()
    sqlite_session.add(s2)
    with pytest.raises(IntegrityError):
        sqlite_session.flush()
    sqlite_session.rollback()


def test_schema_cascade_delete_user_removes_tasks_and_watchlist(sqlite_session):
    """Deleting a User must cascade-delete all ResearchTasks and SavedStocks."""
    u = _new_user("cascade_user@test.com")
    sqlite_session.add(u)
    sqlite_session.flush()
    task = _new_task(u.user_id)
    stock = SavedStock(user_id=u.user_id, ticker="TSLA", market="NASDAQ")
    sqlite_session.add_all([task, stock])
    sqlite_session.flush()
    task_id = task.task_id

    sqlite_session.delete(u)
    sqlite_session.flush()

    assert sqlite_session.get(ResearchTask, task_id) is None
    remaining_stocks = sqlite_session.query(SavedStock).filter_by(user_id=u.user_id).all()
    assert remaining_stocks == []


def test_schema_cascade_delete_task_removes_agent_results_source_docs_report(sqlite_session):
    """Deleting a ResearchTask must cascade to AgentResult, SourceDocument, and ResearchReport."""
    u = _new_user("cascade_task@test.com")
    sqlite_session.add(u)
    sqlite_session.flush()
    task = _new_task(u.user_id, ticker="MSFT")
    sqlite_session.add(task)
    sqlite_session.flush()

    ar = AgentResult(task_id=task.task_id, agent_name="Fundamental Analysis", status="completed", output_json={"ok": True})
    sd = SourceDocument(task_id=task.task_id, source_type="financials", title="MSFT Financials", content_hash="abc123")
    rr = ResearchReport(task_id=task.task_id, report_content={"sections": []}, summary="Summary", limitations=[])
    sqlite_session.add_all([ar, sd, rr])
    sqlite_session.flush()
    ar_id, sd_id, rr_id = ar.result_id, sd.source_id, rr.report_id

    sqlite_session.delete(task)
    sqlite_session.flush()

    assert sqlite_session.get(AgentResult, ar_id) is None
    assert sqlite_session.get(SourceDocument, sd_id) is None
    assert sqlite_session.get(ResearchReport, rr_id) is None


def test_schema_user_data_isolation(sqlite_session):
    """User A cannot see User B's research tasks or watchlist items."""
    ua = _new_user("user_a@test.com")
    ub = _new_user("user_b@test.com")
    sqlite_session.add_all([ua, ub])
    sqlite_session.flush()

    task_a = _new_task(ua.user_id, ticker="AAPL")
    task_b = _new_task(ub.user_id, ticker="TSLA")
    stock_a = SavedStock(user_id=ua.user_id, ticker="AAPL")
    stock_b = SavedStock(user_id=ub.user_id, ticker="TSLA")
    sqlite_session.add_all([task_a, task_b, stock_a, stock_b])
    sqlite_session.flush()

    tasks_for_a = sqlite_session.query(ResearchTask).filter_by(user_id=ua.user_id).all()
    assert all(t.user_id == ua.user_id for t in tasks_for_a)
    assert not any(t.ticker == "TSLA" for t in tasks_for_a)

    stocks_for_b = sqlite_session.query(SavedStock).filter_by(user_id=ub.user_id).all()
    assert all(s.user_id == ub.user_id for s in stocks_for_b)
    assert not any(s.ticker == "AAPL" for s in stocks_for_b)


def test_schema_research_report_one_to_one_with_task(sqlite_session):
    """research_reports.task_id has a unique constraint: only one report per task."""
    from sqlalchemy.exc import IntegrityError
    u = _new_user("report_unique@test.com")
    sqlite_session.add(u)
    sqlite_session.flush()
    task = _new_task(u.user_id, ticker="NVDA")
    sqlite_session.add(task)
    sqlite_session.flush()

    r1 = ResearchReport(task_id=task.task_id, report_content={}, summary="First", limitations=[])
    r2 = ResearchReport(task_id=task.task_id, report_content={}, summary="Duplicate", limitations=[])
    sqlite_session.add(r1)
    sqlite_session.flush()
    sqlite_session.add(r2)
    with pytest.raises(IntegrityError):
        sqlite_session.flush()
    sqlite_session.rollback()


def test_schema_multiple_agent_results_per_task(sqlite_session):
    """A single task can have multiple AgentResult rows (one per agent)."""
    u = _new_user("multi_agent@test.com")
    sqlite_session.add(u)
    sqlite_session.flush()
    task = _new_task(u.user_id, ticker="GOOGL")
    sqlite_session.add(task)
    sqlite_session.flush()

    agents = ["Fundamental Analysis", "Technical Analysis", "News Analysis", "Risk Analysis"]
    for name in agents:
        sqlite_session.add(AgentResult(
            task_id=task.task_id,
            agent_name=name,
            status="completed",
            output_json={"agent": name},
        ))
    sqlite_session.flush()

    results = sqlite_session.query(AgentResult).filter_by(task_id=task.task_id).all()
    assert len(results) == 4
    assert {r.agent_name for r in results} == set(agents)


def test_schema_source_documents_multiple_per_task(sqlite_session):
    """Multiple SourceDocument rows can be attached to a single task."""
    u = _new_user("multi_src@test.com")
    sqlite_session.add(u)
    sqlite_session.flush()
    task = _new_task(u.user_id, ticker="META")
    sqlite_session.add(task)
    sqlite_session.flush()

    sources = [
        SourceDocument(task_id=task.task_id, source_type="market_data", title="Quote", content_hash="h1"),
        SourceDocument(task_id=task.task_id, source_type="financials", title="Financials", content_hash="h2"),
        SourceDocument(task_id=task.task_id, source_type="news", title="News Article 1", content_hash="h3"),
    ]
    sqlite_session.add_all(sources)
    sqlite_session.flush()

    docs = sqlite_session.query(SourceDocument).filter_by(task_id=task.task_id).all()
    assert len(docs) == 3
    assert {d.source_type for d in docs} == {"market_data", "financials", "news"}
