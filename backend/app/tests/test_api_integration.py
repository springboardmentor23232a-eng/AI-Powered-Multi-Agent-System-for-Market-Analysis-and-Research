"""API integration tests covering auth, stocks, watchlist, research persistence, and isolation."""

from app.agents import supervisor
from app.routers import stocks as stocks_router
from app.routers import watchlist as watchlist_router
from app.schemas.stock import (
    OHLCVPoint,
    StockFinancialsResponse,
    StockHistoryResponse,
    StockQuoteResponse,
)
from app.tests.conftest import make_synthetic_ohlcv_df
from app.utils.indicators import compute_technical_indicators


def _mock_market_bundle(ticker: str = "RELIANCE.NS"):
    df = make_synthetic_ohlcv_df(days=120, start_price=2800.0)
    tech_summary = compute_technical_indicators(df)
    quote = StockQuoteResponse(
        ticker=ticker,
        company_name="Reliance Industries Limited",
        exchange="NSI",
        market="NSE",
        currency="INR",
        sector="Energy",
        industry="Oil & Gas",
        current_price=2950.0,
        previous_close=2925.0,
        price_change=25.0,
        price_change_percent=0.8547,
        day_high=2965.0,
        day_low=2910.0,
        volume=6_500_000,
        market_cap=19_900_000_000_000.0,
        market_data_timestamp="2026-12-01T10:00:00+00:00",
        is_delayed_or_historical=True,
        data_freshness_note="Delayed/EOD synthetic fixture.",
        provider="yfinance",
        retrieved_at="2026-12-02T10:00:00+00:00",
        source_url=f"https://finance.yahoo.com/quote/{ticker}",
        missing_fields=[],
    )
    history = StockHistoryResponse(
        ticker=ticker,
        period="1y",
        interval="1d",
        currency="INR",
        record_count=len(df),
        ohlcv=[
            OHLCVPoint(
                date=row["date"].strftime("%Y-%m-%d"),
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=int(row["volume"]),
            )
            for _, row in df.iterrows()
        ],
        indicators=tech_summary["series"],
        provider="yfinance",
        retrieved_at="2026-12-02T10:00:00+00:00",
        market_data_timestamp="2026-12-01T10:00:00+00:00",
        source_url=f"https://finance.yahoo.com/quote/{ticker}",
        limitations=tech_summary["limitations"],
    )
    financials = StockFinancialsResponse(
        ticker=ticker,
        company_name="Reliance Industries Limited",
        currency="INR",
        market_cap=19_900_000_000_000.0,
        pe_ratio=26.4,
        pb_ratio=2.3,
        roe=0.095,
        profit_margin=0.082,
        debt_to_equity=0.42,
        revenue=9_000_000_000_000.0,
        net_income=738_000_000_000.0,
        total_debt=3_200_000_000_000.0,
        total_assets=17_000_000_000_000.0,
        total_equity=7_600_000_000_000.0,
        revenue_growth_yoy=0.08,
        net_income_growth_yoy=0.09,
        earnings_per_share=111.7,
        historical_periods=[],
        peer_comparison=[],
        missing_data=[],
        provider="yfinance",
        retrieved_at="2026-12-02T10:00:00+00:00",
        source_url=f"https://finance.yahoo.com/quote/{ticker}",
    )
    return quote, history, tech_summary, financials


def test_auth_login_me_and_protected_routes(client):
    unauth = client.get("/api/auth/me")
    assert unauth.status_code == 401

    reg = client.post(
        "/api/auth/register",
        json={"email": "user1@example.com", "password": "Password123!", "full_name": "User One"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    bad_login = client.post(
        "/api/auth/login",
        json={"email": "user1@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    good_login = client.post(
        "/api/auth/login",
        json={"email": "user1@example.com", "password": "Password123!"},
    )
    assert good_login.status_code == 200
    assert good_login.json()["user"]["email"] == "user1@example.com"

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "user1@example.com"


def test_full_research_persistence_watchlist_and_isolation(client, auth_headers, monkeypatch):
    quote, history, tech_summary, financials = _mock_market_bundle("RELIANCE.NS")

    monkeypatch.setattr(stocks_router, "get_stock_quote", lambda ticker, market=None: quote)
    monkeypatch.setattr(stocks_router, "get_stock_history", lambda ticker, period="1y", interval="1d", market=None: (history, tech_summary))
    monkeypatch.setattr(stocks_router, "get_stock_financials", lambda ticker, market=None, include_peers=True: financials)
    monkeypatch.setattr(watchlist_router, "get_stock_quote", lambda ticker, market=None: quote)

    monkeypatch.setattr(supervisor, "get_stock_quote", lambda s, m=None: quote)
    monkeypatch.setattr(supervisor, "get_stock_history", lambda s, period="1y", market=None: (history, tech_summary))
    monkeypatch.setattr(supervisor, "get_stock_financials", lambda s, market=None, include_peers=True: financials)
    # Deterministic LLM pre-flight failure (simulated transport timeout) so this
    # test never depends on a live LLM endpoint being reachable or unreachable.
    monkeypatch.setattr(
        supervisor,
        "check_llm_connectivity",
        lambda: {
            "configured": True,
            "reachable": False,
            "model": "gpt-4o-mini",
            "duration_ms": 45000.0,
            "error_category": "timeout_error",
            "error": "OpenAI API request timed out: Request timed out.",
        },
    )
    monkeypatch.setattr(
        supervisor,
        "fetch_company_news",
        lambda s, company_name=None, market=None: {
            "ticker": s,
            "articles": [
                {
                    "title": "Reliance announces retail expansion partnership",
                    "source": "Economic Times",
                    "published_at": "2026-12-01T09:00:00+00:00",
                    "url": "https://example.com/reliance",
                    "summary": "Expansion announcement.",
                }
            ],
            "retrieved_at": "2026-12-02T10:00:00+00:00",
            "limitations": [],
        },
    )

    # Stock search
    search_resp = client.get("/api/stocks/search?q=RELIANCE&market=NSE", headers=auth_headers)
    assert search_resp.status_code == 200
    assert any(item["ticker"] == "RELIANCE.NS" for item in search_resp.json()["results"])

    # Stock quote, history, financials
    assert client.get("/api/stocks/RELIANCE.NS/quote", headers=auth_headers).status_code == 200
    assert client.get("/api/stocks/RELIANCE.NS/history?period=1y", headers=auth_headers).status_code == 200
    assert client.get("/api/stocks/RELIANCE.NS/financials", headers=auth_headers).status_code == 200

    # Watchlist add, list, delete
    add_wl = client.post(
        "/api/watchlist",
        json={"ticker": "RELIANCE", "market": "NSE"},
        headers=auth_headers,
    )
    assert add_wl.status_code == 201
    assert add_wl.json()["ticker"] == "RELIANCE.NS"

    list_wl = client.get("/api/watchlist", headers=auth_headers)
    assert list_wl.status_code == 200
    assert list_wl.json()["total"] == 1

    # Run research workflow
    res = client.post(
        "/api/research",
        json={"ticker": "RELIANCE", "market": "NSE", "period": "1y"},
        headers=auth_headers,
    )
    assert res.status_code == 201
    body = res.json()
    assert body["ticker"] == "RELIANCE.NS"
    # LLM pre-flight timed out: the workflow must complete deterministically with
    # warnings instead of hanging or failing, and must not claim VALIDATED schemas.
    assert body["status"] == "completed_with_warnings"
    assert len(body["agent_results"]) == 4
    assert body["report"] is not None
    for agent_result in body["agent_results"]:
        payload = agent_result["output_json"]
        assert payload["execution_mode"] == "DETERMINISTIC_FALLBACK"
        assert payload["schema_validation_status"] == "NOT_RUN"
        assert payload["fallback_reason"]
    report_content = body["report"]["report_content"]
    if not isinstance(report_content, dict):
        report_content = report_content.model_dump()
    assert report_content["generation_mode"] == "deterministic_fallback"

    task_id = body["task_id"]
    report_id = body["report"]["report_id"]

    # Retrieve task, report, history, evaluation metrics & exports
    assert client.get(f"/api/research/{task_id}", headers=auth_headers).status_code == 200
    assert client.get(f"/api/research/{task_id}/report", headers=auth_headers).status_code == 200
    report_resp = client.get(f"/api/reports/{report_id}", headers=auth_headers)
    assert report_resp.status_code == 200
    eval_metrics = report_resp.json()["report_content"]["evaluation_metrics"]
    assert eval_metrics["agent_completion_rate_pct"] == 100.0
    assert eval_metrics["report_completeness_pct"] == 100.0
    assert eval_metrics["calculation_accuracy_pct"] == 100.0
    assert eval_metrics["response_time_seconds"] >= 0.0

    md_export = client.get(
        f"/api/reports/{report_id}/export?format=markdown", headers=auth_headers
    )
    assert md_export.status_code == 200
    assert "text/markdown" in md_export.headers["content-type"]
    assert "RELIANCE.NS" in md_export.text
    assert "## 1. Executive Summary" in md_export.text
    assert "## Overall Evaluation Metrics" in md_export.text

    pdf_export = client.get(
        f"/api/reports/{report_id}/export?format=pdf", headers=auth_headers
    )
    assert pdf_export.status_code == 200
    assert pdf_export.headers["content-type"] == "application/pdf"
    assert pdf_export.content.startswith(b"%PDF-1.4")
    assert b"%%EOF" in pdf_export.content[-32:]

    hist = client.get("/api/research/history", headers=auth_headers)
    assert hist.status_code == 200
    assert hist.json()["total"] == 1

    # Verify user isolation: another user cannot access task, report, or export
    other = client.post(
        "/api/auth/register",
        json={"email": "other@example.com", "password": "OtherPassword123!"},
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get(f"/api/research/{task_id}", headers=other_headers).status_code == 404
    assert client.get(f"/api/reports/{report_id}", headers=other_headers).status_code == 404
    assert client.get(f"/api/reports/{report_id}/export?format=pdf", headers=other_headers).status_code == 404

    # Delete watchlist item
    del_wl = client.delete("/api/watchlist/RELIANCE.NS", headers=auth_headers)
    assert del_wl.status_code == 200


def test_health_security_headers_and_error_access_controls(client, auth_headers, monkeypatch):
    from app.services.stock_service import TickerNotFoundError

    # Health check & security headers
    health = client.get("/health")
    assert health.status_code == 200
    h_json = health.json()
    assert h_json["status"] == "healthy"
    assert h_json["database_connected"] is True
    assert "database_backend" in h_json
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"

    # Unauthenticated access controls across protected endpoints
    assert client.get("/api/stocks/search?q=AAPL").status_code == 401
    assert client.post("/api/research", json={"ticker": "AAPL"}).status_code == 401
    assert client.get("/api/research/history").status_code == 401
    assert client.get("/api/watchlist").status_code == 401
    assert client.get("/api/reports/missing-id").status_code == 401

    # Duplicate registration returns 409 Conflict
    dup = client.post(
        "/api/auth/register",
        json={"email": "analyst@example.com", "password": "StrongPassword123!"},
    )
    assert dup.status_code == 409

    # Input validation error returns 422
    bad_req = client.post(
        "/api/research",
        json={"ticker": "AAPL", "market": "INVALID_MKT", "period": "1y"},
        headers=auth_headers,
    )
    assert bad_req.status_code == 422

    # Missing ticker quote returns 404
    monkeypatch.setattr(
        stocks_router,
        "get_stock_quote",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(TickerNotFoundError("Unknown ticker")),
    )
    assert client.get("/api/stocks/UNKNOWN999/quote", headers=auth_headers).status_code == 404

    # Deleting missing watchlist item returns 404
    assert client.delete("/api/watchlist/NOTINLIST", headers=auth_headers).status_code == 404


def test_watchlist_delete_accepts_base_and_suffixed_tickers(client, auth_headers, monkeypatch):
    """Deleting by the raw symbol must match rows stored with normalized tickers."""
    from app.routers import watchlist as watchlist_router

    def _quote_unavailable(_ticker, market=None):
        raise RuntimeError("quote unavailable in test")

    monkeypatch.setattr(watchlist_router, "get_stock_quote", _quote_unavailable)

    suffixed = client.post(
        "/api/watchlist", json={"ticker": "RELIANCE", "market": "NSE"}, headers=auth_headers
    )
    assert suffixed.status_code == 201
    assert suffixed.json()["ticker"] == "RELIANCE.NS"

    plain = client.post(
        "/api/watchlist", json={"ticker": "AAPL"}, headers=auth_headers
    )
    assert plain.status_code == 201
    assert plain.json()["ticker"] == "AAPL"

    listed = client.get("/api/watchlist", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 2

    # Raw symbol must resolve to the stored ".NS"-suffixed row
    del_by_base = client.delete("/api/watchlist/RELIANCE", headers=auth_headers)
    assert del_by_base.status_code == 200
    assert del_by_base.json()["ticker"] == "RELIANCE.NS"

    # Exact stored form keeps working for unsuffixed US tickers
    del_by_exact = client.delete("/api/watchlist/AAPL", headers=auth_headers)
    assert del_by_exact.status_code == 200
    assert del_by_exact.json()["ticker"] == "AAPL"

    after = client.get("/api/watchlist", headers=auth_headers)
    assert after.json()["total"] == 0


def test_duplicate_registration_race_returns_409(client, test_db_session, monkeypatch):
    """A concurrent registration that slips past the pre-check must yield 409, not a 500."""
    from app.models.user import User
    from app.routers import auth as auth_router

    email = "race@example.com"
    original_hash = auth_router.hash_password

    def hash_password_and_commit_duplicate(password):
        # Simulate a competing request inserting the same email between the
        # endpoint's existence check and its own commit.
        test_db_session.add(User(email=email, password_hash="competing-hash"))
        test_db_session.commit()
        return original_hash(password)

    monkeypatch.setattr(auth_router, "hash_password", hash_password_and_commit_duplicate)

    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": "Password123!"},
    )
    assert resp.status_code == 409
    assert "already exists" in resp.json()["detail"]


def test_duplicate_watchlist_add_race_is_idempotent(client, auth_headers, test_db_session, monkeypatch):
    """Concurrent adds of the same user+ticker must return the saved row, not a 500."""
    from app.models.user import SavedStock, User
    from app.routers import watchlist as watchlist_router

    user = test_db_session.query(User).filter(User.email == "analyst@example.com").first()
    assert user is not None

    def quote_fetch_inserts_duplicate(ticker, market=None):
        # Simulate a competing add committing between this request's existence
        # check and its own insert.
        test_db_session.add(SavedStock(user_id=user.user_id, ticker="AAPL", market="NASDAQ"))
        test_db_session.commit()
        raise RuntimeError("quote unavailable in test")

    monkeypatch.setattr(watchlist_router, "get_stock_quote", quote_fetch_inserts_duplicate)

    raced = client.post("/api/watchlist", json={"ticker": "AAPL"}, headers=auth_headers)
    assert raced.status_code == 201
    assert raced.json()["ticker"] == "AAPL"

    listed = client.get("/api/watchlist", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    # A follow-up add of the same ticker stays idempotent on the pre-existing branch
    repeat = client.post("/api/watchlist", json={"ticker": "AAPL"}, headers=auth_headers)
    assert repeat.status_code == 201
    assert listed.json()["items"][0]["saved_stock_id"] == repeat.json()["saved_stock_id"]


def test_partial_legacy_report_rows_serialize_without_500(client, auth_headers, test_db_session):
    """Report rows missing required schema sections must degrade to the raw dict, not 500."""
    from app.models.report import ResearchReport
    from app.models.research import ResearchTask
    from app.models.user import User

    user = test_db_session.query(User).filter(User.email == "analyst@example.com").first()
    assert user is not None

    task = ResearchTask(
        user_id=user.user_id,
        ticker="TEST.NS",
        market="NSE",
        requested_period="1y",
        status="completed",
    )
    test_db_session.add(task)
    test_db_session.flush()

    report = ResearchReport(
        task_id=task.task_id,
        report_content={"ticker": "TEST.NS", "executive_summary": "partial legacy content"},
        summary="partial legacy content",
        limitations=[],
    )
    test_db_session.add(report)
    test_db_session.commit()
    task_id, report_id = task.task_id, report.report_id

    task_resp = client.get(f"/api/research/{task_id}", headers=auth_headers)
    assert task_resp.status_code == 200
    assert (
        task_resp.json()["report"]["report_content"]["executive_summary"]
        == "partial legacy content"
    )

    report_endpoint = client.get(f"/api/research/{task_id}/report", headers=auth_headers)
    assert report_endpoint.status_code == 200
    assert report_endpoint.json()["report_content"]["ticker"] == "TEST.NS"

    by_id = client.get(f"/api/reports/{report_id}", headers=auth_headers)
    assert by_id.status_code == 200
    assert by_id.json()["report_content"]["executive_summary"] == "partial legacy content"


def test_user_preferences_lifecycle_update_and_validation(client, auth_headers):
    """Preferences default on first read, update on PUT, and reject invalid markets/periods."""
    unauth = client.get("/api/auth/preferences")
    assert unauth.status_code == 401

    first = client.get("/api/auth/preferences", headers=auth_headers)
    assert first.status_code == 200
    body = first.json()
    assert body["preferred_market"] == "US"
    assert body["preferred_analysis_period"] == "1y"
    assert body["default_ticker"] is None

    updated = client.put(
        "/api/auth/preferences",
        headers=auth_headers,
        json={
            "preferred_market": "NSE",
            "preferred_analysis_period": "2y",
            "default_ticker": " reliance.ns ",
        },
    )
    assert updated.status_code == 200
    upd = updated.json()
    assert upd["preferred_market"] == "NSE"
    assert upd["preferred_analysis_period"] == "2y"
    assert upd["default_ticker"] == "RELIANCE.NS"

    reread = client.get("/api/auth/preferences", headers=auth_headers)
    assert reread.status_code == 200
    assert reread.json() == upd

    invalid_market = client.put(
        "/api/auth/preferences",
        headers=auth_headers,
        json={
            "preferred_market": "LSE",
            "preferred_analysis_period": "1y",
            "default_ticker": "AAPL",
        },
    )
    assert invalid_market.status_code == 422

    invalid_period = client.put(
        "/api/auth/preferences",
        headers=auth_headers,
        json={
            "preferred_market": "BSE",
            "preferred_analysis_period": "7y",
            "default_ticker": "AAPL",
        },
    )
    assert invalid_period.status_code == 422

    invalid_ticker = client.put(
        "/api/auth/preferences",
        headers=auth_headers,
        json={
            "preferred_market": "BSE",
            "preferred_analysis_period": "1y",
            "default_ticker": "A" * 33,
        },
    )
    assert invalid_ticker.status_code == 422

    # Rejected updates must not have mutated the stored preferences
    unchanged = client.get("/api/auth/preferences", headers=auth_headers)
    assert unchanged.status_code == 200
    assert unchanged.json()["preferred_market"] == "NSE"
    assert unchanged.json()["preferred_analysis_period"] == "2y"


def test_user_preferences_are_isolated_per_user(client, auth_headers):
    """User B's preference reads/writes must never reveal or alter user A's values."""
    a_put = client.put(
        "/api/auth/preferences",
        headers=auth_headers,
        json={
            "preferred_market": "BSE",
            "preferred_analysis_period": "5y",
            "default_ticker": "TCS.BO",
        },
    )
    assert a_put.status_code == 200

    other = client.post(
        "/api/auth/register",
        json={"email": "prefs-other@example.com", "password": "PrefsOther123!"},
    )
    assert other.status_code == 201
    b_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}

    b_first = client.get("/api/auth/preferences", headers=b_headers)
    assert b_first.status_code == 200
    assert b_first.json()["preferred_market"] == "US"
    assert b_first.json()["preferred_analysis_period"] == "1y"
    assert b_first.json()["default_ticker"] is None

    b_put = client.put(
        "/api/auth/preferences",
        headers=b_headers,
        json={
            "preferred_market": "NSE",
            "preferred_analysis_period": "1mo",
            "default_ticker": "INFY.NS",
        },
    )
    assert b_put.status_code == 200

    a_after = client.get("/api/auth/preferences", headers=auth_headers)
    assert a_after.status_code == 200
    assert a_after.json()["preferred_market"] == "BSE"
    assert a_after.json()["preferred_analysis_period"] == "5y"
    assert a_after.json()["default_ticker"] == "TCS.BO"


def test_watchlist_is_cross_user_isolated(client, auth_headers, monkeypatch):
    """User B must not see or delete user A's saved stocks."""
    from app.routers import watchlist as watchlist_router

    def _quote_unavailable(_ticker, market=None):
        raise RuntimeError("quote unavailable in test")

    monkeypatch.setattr(watchlist_router, "get_stock_quote", _quote_unavailable)

    added = client.post(
        "/api/watchlist",
        json={"ticker": "AAPL"},
        headers=auth_headers,
    )
    assert added.status_code == 201
    assert added.json()["ticker"] == "AAPL"

    other = client.post(
        "/api/auth/register",
        json={"email": "watchlist-other@example.com", "password": "WatchOther123!"},
    )
    assert other.status_code == 201
    b_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}

    b_list = client.get("/api/watchlist", headers=b_headers)
    assert b_list.status_code == 200
    assert b_list.json()["total"] == 0
    assert b_list.json()["items"] == []

    b_delete = client.delete("/api/watchlist/AAPL", headers=b_headers)
    assert b_delete.status_code == 404

    a_list = client.get("/api/watchlist", headers=auth_headers)
    assert a_list.status_code == 200
    assert a_list.json()["total"] == 1
    assert a_list.json()["items"][0]["ticker"] == "AAPL"

