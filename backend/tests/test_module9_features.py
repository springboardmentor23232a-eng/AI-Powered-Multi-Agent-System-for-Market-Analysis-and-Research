import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from app.database import SessionLocal
from app.main import app
from app.models.research import ResearchSession
from app.models.user import User
from app.models.watchlist import WatchlistItem
from app.schemas.market_data import (
    CompanyProfile,
    FundamentalMetrics,
    NewsArticle,
    PriceSummary,
    StockMarketData,
    TechnicalIndicators,
)
from app.services.agents.financial_analysis_agent import FinancialAnalysisAgent
from app.services.agents.market_research_agent import MarketResearchAgent
from app.services.agents.risk_analysis_agent import RiskAnalysisAgent
from app.services.agents.sentiment_analysis_agent import SentimentAnalysisAgent
from app.services.agents.technical_analysis_agent import TechnicalAnalysisAgent
from app.services.market_data import compute_technical_indicators
from app.services.report_exporter import ReportExporter
from app.services.research_orchestrator import ResearchOrchestrator
from app.services.stock_search import search_stocks

client = TestClient(app)


def _build_market_data(ticker: str = "RELIANCE.NS", currency: str = "INR") -> StockMarketData:
    bars = [
        {
            "date": f"2026-10-{10 + i:02d}",
            "open": 1300.0 + i,
            "high": 1315.0 + i,
            "low": 1290.0 + i,
            "close": 1310.0 + i,
            "volume": 5000000 + i * 10000,
            "sma_50": 1280.0 + i * 0.5,
            "sma_200": 1240.0 + i * 0.2,
            "rsi_14": 58.0 + (i % 5),
        }
        for i in range(10)
    ]
    return StockMarketData(
        ticker=ticker,
        company_name="Reliance Industries Limited" if currency == "INR" else "Apple Inc.",
        fetched_at=datetime.now(timezone.utc).isoformat(),
        profile=CompanyProfile(
            ticker=ticker,
            company_name="Reliance Industries Limited" if currency == "INR" else "Apple Inc.",
            sector="Energy" if currency == "INR" else "Technology",
            industry="Oil & Gas Integrated" if currency == "INR" else "Consumer Electronics",
            country="India" if currency == "INR" else "United States",
            beta=1.08,
            business_summary="Diversified enterprise operations.",
        ),
        price=PriceSummary(
            current_price=1350.0,
            previous_close=1340.0,
            day_change=10.0,
            day_change_percent=0.75,
            market_cap=18_000_000_000_000.0 if currency == "INR" else 3_000_000_000_000.0,
            currency=currency,
        ),
        fundamentals=FundamentalMetrics(
            pe_ratio=24.5,
            forward_pe=21.0,
            price_to_book=2.3,
            profit_margins=0.09,
            operating_margins=0.14,
            revenue_growth=0.12,
            debt_to_equity=42.0,
            free_cash_flow=-120_000_000.0,
        ),
        technicals=TechnicalIndicators(
            sma_50=1300.0,
            sma_200=1250.0,
            rsi_14=59.2,
            trend_signal="BULLISH",
            price_change_30d_pct=3.4,
            price_change_90d_pct=8.1,
            support_level=1260.0,
            resistance_level=1390.0,
            recent_history=bars,
        ),
        news=[
            NewsArticle(
                title="Company Posts Record Quarterly Profit Growth",
                summary="Strong margin expansion boosted bottom-line results.",
                publisher="Economic Times",
                link="https://economictimes.indiatimes.com/example-article",
                published_at="2026-12-10T09:30:00Z",
            ),
            NewsArticle(
                title="Regulatory Probe Sparks Market Caution",
                summary=None,
                publisher="Reuters",
                link="javascript:alert(1)",  # unsafe URL must be sanitized to None
                published_at="2026-12-09T11:00:00Z",
            ),
        ],
        has_full_data=True,
    )


def test_inr_and_usd_currency_formatting_across_all_agents():
    """Verify INR (₹) and USD ($) are formatted properly across SMA and all specialist messages."""
    inr_data = _build_market_data("RELIANCE.NS", "INR")
    usd_data = _build_market_data("AAPL", "USD")

    # Technical agent SMA & channel findings
    inr_tech = TechnicalAnalysisAgent.analyze(inr_data)
    assert any("₹1350.00" in f and "₹1300.00" in f and "₹1250.00" in f for f in inr_tech.key_findings)
    assert all("$" not in f for f in inr_tech.key_findings)
    assert "$" not in inr_tech.analysis
    assert "₹" in inr_tech.analysis
    assert inr_tech.supporting_data["currency"] == "INR"
    assert len(inr_tech.supporting_data["ohlcv_history"]) == 10

    usd_tech = TechnicalAnalysisAgent.analyze(usd_data)
    assert any("$1350.00" in f and "$1300.00" in f and "$1250.00" in f for f in usd_tech.key_findings)
    assert "₹" not in usd_tech.analysis
    assert usd_tech.supporting_data["currency"] == "USD"

    # Market, Financial & Risk agents
    inr_mkt = MarketResearchAgent.analyze(inr_data)
    assert any("₹" in f and "(INR)" in f for f in inr_mkt.key_findings)

    inr_fin = FinancialAnalysisAgent.analyze(inr_data)
    assert any("₹-120,000,000" in f for f in inr_fin.key_findings)

    inr_risk = RiskAnalysisAgent.analyze(inr_data)
    assert "₹" in inr_risk.bear_case_scenario
    assert "$" not in inr_risk.bear_case_scenario


def test_compute_technical_indicators_ohlcv_and_no_fabrication():
    """Verify OHLCV + SMA-50/SMA-200 + RSI-14 series computation without fabrication."""
    dates = pd.date_range(end="2026-12-12", periods=60)
    df = pd.DataFrame(
        {
            "Open": [100.0 + i for i in range(60)],
            "High": [102.0 + i for i in range(60)],
            "Low": [99.0 + i for i in range(60)],
            "Close": [101.0 + i for i in range(60)],
            "Volume": [10000 + i * 100 for i in range(60)],
        },
        index=dates,
    )
    tech = compute_technical_indicators(df, {})
    assert len(tech.recent_history) == 60
    first_bar = tech.recent_history[0]
    last_bar = tech.recent_history[-1]
    assert first_bar["sma_50"] is None  # not fabricated when < 50 bars
    assert first_bar["sma_200"] is None
    assert last_bar["sma_50"] is not None
    assert last_bar["sma_200"] is None  # only 60 bars provided -> SMA-200 stays None
    assert last_bar["rsi_14"] is not None
    assert last_bar["open"] is not None and last_bar["high"] is not None and last_bar["low"] is not None


def test_sentiment_agent_preserves_summaries_and_safe_source_links():
    """Verify SentimentAnalysisAgent retains title, summary, publisher, safe URL, date, and classification."""
    data = _build_market_data("AAPL", "USD")
    out = SentimentAnalysisAgent.analyze(data)

    assert len(out.articles) == 2
    a1 = out.articles[0]
    assert a1.title == "Company Posts Record Quarterly Profit Growth"
    assert a1.summary == "Strong margin expansion boosted bottom-line results."
    assert a1.publisher == "Economic Times"
    assert a1.link == "https://economictimes.indiatimes.com/example-article"
    assert a1.published_at == "2026-12-10T09:30:00Z"
    assert a1.sentiment == "BULLISH"

    a2 = out.articles[1]
    assert a2.summary is None
    assert a2.link is None  # unsafe javascript: link rejected
    assert a2.sentiment == "BEARISH"
    assert len(out.supporting_data["articles"]) == 2


@patch("app.services.stock_search.yf.Search")
def test_stock_search_curated_and_live_yfinance_results(mock_yf_search):
    """Verify stock search supports US & Indian queries, curated companies, and live Yahoo results."""
    mock_instance = MagicMock()
    mock_instance.quotes = [
        {
            "symbol": "TATAPOWER.NS",
            "shortname": "TATA POWER CO.",
            "longname": "The Tata Power Company Limited",
            "exchange": "NSI",
            "quoteType": "EQUITY",
            "sectorDisp": "Utilities",
        },
        {
            "symbol": "TATA=F",
            "shortname": "Future",
            "quoteType": "FUTURE",
            "exchange": "CME",
        },
    ]
    mock_yf_search.return_value = mock_instance

    results = search_stocks(query="Tata", market="IN", limit=10)
    tickers = [r.ticker for r in results]
    assert "TCS.NS" in tickers
    assert "TATAMOTORS.NS" in tickers
    assert "TATAPOWER.NS" in tickers
    assert "TATA=F" not in tickers
    for r in results:
        assert r.market == "IN"
        assert r.currency == "INR"


@patch("app.services.stock_search.yf.Search")
def test_expanded_indian_stock_catalog_searchable(mock_yf_search):
    """Verify all 10 expanded Indian NSE stocks are searchable by company name and ticker with INR."""
    mock_instance = MagicMock()
    mock_instance.quotes = []
    mock_yf_search.return_value = mock_instance

    expected_pairs = [
        ("Axis Bank", "AXISBANK.NS"),
        ("Kotak", "KOTAKBANK.NS"),
        ("Bajaj Finance", "BAJFINANCE.NS"),
        ("Larsen", "LT.NS"),
        ("Maruti", "MARUTI.NS"),
        ("Sun Pharma", "SUNPHARMA.NS"),
        ("Titan", "TITAN.NS"),
        ("Hindustan Unilever", "HINDUNILVR.NS"),
        ("Airtel", "BHARTIARTL.NS"),
        ("Asian Paints", "ASIANPAINT.NS"),
    ]
    for query, expected_ticker in expected_pairs:
        hits = search_stocks(query=query, market="IN", limit=12)
        match = next((h for h in hits if h.ticker == expected_ticker), None)
        assert match is not None, f"{expected_ticker} not returned for query {query!r}"
        assert match.market == "IN"
        assert match.currency == "INR"
        assert match.exchange == "NSE"
        assert match.is_curated is True


@patch("app.services.stock_search.yf.Search")
def test_expanded_us_stock_catalog_searchable_no_duplicates(mock_yf_search):
    """Verify Amazon, Meta, Broadcom, Berkshire Hathaway, and JPMorgan are searchable in USD without duplicates."""
    mock_instance = MagicMock()
    mock_instance.quotes = []
    mock_yf_search.return_value = mock_instance

    all_us = search_stocks(query="", market="US", limit=25)
    us_tickers = [item.ticker for item in all_us]
    assert len(us_tickers) == len(set(us_tickers))  # No duplicates (e.g. AMZN once)

    expected_us = [
        ("Amazon", "AMZN"),
        ("Meta", "META"),
        ("Broadcom", "AVGO"),
        ("Berkshire", "BRK-B"),
        ("JPMorgan", "JPM"),
    ]
    for query, expected_ticker in expected_us:
        hits = search_stocks(query=query, market="US", limit=12)
        match = next((h for h in hits if h.ticker == expected_ticker), None)
        assert match is not None, f"{expected_ticker} not returned for query {query!r}"
        assert match.market == "US"
        assert match.currency == "USD"
        assert match.is_curated is True


@patch("app.services.stock_search.yf.Search")
def test_stock_search_handles_network_errors_gracefully(mock_yf_search):
    """Verify stock search falls back gracefully to curated catalog if Yahoo Search fails."""
    mock_yf_search.side_effect = RuntimeError("Yahoo Search temporarily unavailable")
    results = search_stocks(query="Reliance", market="IN", limit=10)
    assert len(results) == 1
    assert results[0].ticker == "RELIANCE.NS"


def test_end_to_end_watchlist_search_and_chart_persistence_with_cleanup():
    """
    Tests authenticated Watchlist CRUD, ownership isolation, Stock Search HTTP endpoint,
    and historical OHLCV + News persistence in PostgreSQL, cleaning up ephemeral test data cleanly.
    """
    run_id = uuid.uuid4().hex[:8]
    u1_email = f"mod9_u1_{run_id}@fincrew.com"
    u2_email = f"mod9_u2_{run_id}@fincrew.com"
    pwd = "StrongPass@2026"

    try:
        # Register & login User 1 and User 2
        assert client.post("/api/auth/register", json={"full_name": "Mod9 U1", "email": u1_email, "password": pwd, "confirm_password": pwd}).status_code == 201
        assert client.post("/api/auth/register", json={"full_name": "Mod9 U2", "email": u2_email, "password": pwd, "confirm_password": pwd}).status_code == 201

        t1 = client.post("/api/auth/login", json={"email": u1_email, "password": pwd}).json()["access_token"]
        t2 = client.post("/api/auth/login", json={"email": u2_email, "password": pwd}).json()["access_token"]
        h1 = {"Authorization": f"Bearer {t1}"}
        h2 = {"Authorization": f"Bearer {t2}"}

        # 1. Unauthenticated watchlist rejected
        assert client.get("/api/watchlist").status_code == 401
        assert client.get("/api/stocks/search?q=AAPL").status_code == 401

        # 2. Save US and Indian stocks to User 1's watchlist
        res_us = client.post("/api/watchlist", json={"ticker": "AAPL", "company_name": "Apple Inc."}, headers=h1)
        assert res_us.status_code == 201
        us_item = res_us.json()
        assert us_item["ticker"] == "AAPL"
        assert us_item["market"] == "US"

        res_in = client.post("/api/watchlist", json={"ticker": "RELIANCE.NS"}, headers=h1)
        assert res_in.status_code == 201
        in_item = res_in.json()
        assert in_item["ticker"] == "RELIANCE.NS"
        assert in_item["market"] == "IN"
        assert in_item["company_name"] == "Reliance Industries"

        # 3. Duplicate prevention
        dup = client.post("/api/watchlist", json={"ticker": "RELIANCE.NS"}, headers=h1)
        assert dup.status_code == 409

        # 4. List watchlist isolation
        list_u1 = client.get("/api/watchlist", headers=h1).json()
        list_u2 = client.get("/api/watchlist", headers=h2).json()
        assert list_u1["total"] == 2
        assert list_u2["total"] == 0

        # 5. Cross-user delete forbidden
        assert client.delete(f"/api/watchlist/{in_item['id']}", headers=h2).status_code == 403

        # 6. Owner delete succeeds
        assert client.delete(f"/api/watchlist/{in_item['id']}", headers=h1).status_code == 200
        assert client.get("/api/watchlist", headers=h1).json()["total"] == 1

        # 7. Authenticated Stock Search endpoint
        with patch("app.services.stock_search.yf.Search") as mock_search:
            mock_search.return_value = MagicMock(quotes=[])
            sr = client.get("/api/stocks/search?q=Infosys&market=IN", headers=h1)
            assert sr.status_code == 200
            sr_json = sr.json()
            assert sr_json["total"] >= 1
            assert sr_json["results"][0]["ticker"] == "INFY.NS"
            assert sr_json["results"][0]["currency"] == "INR"

        # 8. Persist OHLCV chart data + News articles in PostgreSQL via Orchestrator
        db = SessionLocal()
        try:
            u1 = db.query(User).filter(User.email == u1_email).first()
            sess = ResearchSession(user_id=u1.id, ticker="RELIANCE.NS", status="PENDING")
            db.add(sess)
            db.commit()
            db.refresh(sess)

            orchestrator = ResearchOrchestrator(market_data_service=lambda _: _build_market_data("RELIANCE.NS", "INR"))
            report = orchestrator.run(session_id=sess.id, db=db)
            assert report is not None

            rep_res = client.get(f"/api/research/sessions/{sess.id}/report", headers=h1)
            assert rep_res.status_code == 200
            rep_json = rep_res.json()
            assert len(rep_json["technical_data"]["supporting_data"]["ohlcv_history"]) == 10
            assert rep_json["technical_data"]["supporting_data"]["currency"] == "INR"
            assert len(rep_json["sentiment_data"]["articles"]) == 2
            assert rep_json["sentiment_data"]["articles"][0]["link"] == "https://economictimes.indiatimes.com/example-article"

            # Verify Markdown & HTML exports contain source link & INR
            md_res = client.get(f"/api/research/sessions/{sess.id}/export?format=markdown", headers=h1)
            assert md_res.status_code == 200
            assert "https://economictimes.indiatimes.com/example-article" in md_res.text
            assert "₹" in md_res.text
        finally:
            db.close()

    finally:
        # Clean up ephemeral test users (cascades to sessions, reports, watchlist_items)
        db = SessionLocal()
        try:
            db.query(User).filter(User.email.in_([u1_email, u2_email])).delete(synchronize_session=False)
            db.commit()
        finally:
            db.close()


def test_module9_live_6agent_langgraph_telemetry_persistence():
    """Verify genuine 6-agent LangGraph workflow_telemetry (including Supervisor) persists on success and failure."""
    run_id = uuid.uuid4().hex[:8]
    u_email = f"mod9_tele_{run_id}@fincrew.com"
    pwd = "StrongMod9Password@2026"

    try:
        assert client.post("/api/auth/register", json={"full_name": "Tele Tester", "email": u_email, "password": pwd, "confirm_password": pwd}).status_code == 201
        tok = client.post("/api/auth/login", json={"email": u_email, "password": pwd}).json()["access_token"]
        headers = {"Authorization": f"Bearer {tok}"}

        db = SessionLocal()
        try:
            u = db.query(User).filter(User.email == u_email).first()
            sess_ok = ResearchSession(user_id=u.id, ticker="AAPL", status="PENDING", analysis_period="1y")
            sess_fail = ResearchSession(user_id=u.id, ticker="INVALID999", status="PENDING", analysis_period="1y")
            db.add_all([sess_ok, sess_fail])
            db.commit()
            db.refresh(sess_ok)
            db.refresh(sess_fail)

            # 1. Completed run emits 6-agent telemetry including supervisor
            mock_llm = lambda *a, **kw: '{"company_overview_interpretation": "Mocked test AI overview interpretation.", "fundamental_interpretation": "Mocked test AI fundamental interpretation.", "technical_interpretation": "Mocked test AI technical interpretation.", "sentiment_interpretation": "Mocked test AI sentiment interpretation.", "risk_interpretation": "Mocked test AI risk interpretation.", "conflicting_findings_explanation": "Mocked test conflict note.", "executive_summary": "Mocked test AI executive summary.", "overall_interpretation": "Mocked test AI overall interpretation.", "key_strengths": ["Strong"], "key_weaknesses": ["Moderate"], "opportunities": ["Growth"], "key_risks": ["Volatility"], "recommendation_rationale": "Mocked rationale.", "confidence_explanation": "Mocked confidence."}'
            orch_ok = ResearchOrchestrator(market_data_service=lambda *a, **kw: _build_market_data("AAPL", "USD"), llm_caller=mock_llm)
            rep = orch_ok.run(session_id=sess_ok.id, db=db)
            assert rep is not None

            detail = client.get(f"/api/research/sessions/{sess_ok.id}", headers=headers)
            assert detail.status_code == 200
            tele = detail.json()["workflow_telemetry"]
            assert tele is not None
            assert tele["current_node"] == "supervisor_synthesize"
            assert set(tele["agent_status"].keys()) == {
                "market_research",
                "financial_analysis",
                "technical_analysis",
                "sentiment_analysis",
                "risk_analysis",
                "supervisor",
            }
            assert all(v == "COMPLETED" for v in tele["agent_status"].values())
            assert len(tele["execution_trace"]) >= 6

            # 2. Failed data acquisition records FAILED telemetry cleanly without crash
            def _raise_err(*args, **kwargs):
                raise ValueError("Invalid ticker symbol 'INVALID999': not found")

            orch_fail = ResearchOrchestrator(market_data_service=_raise_err, max_retries=0)
            rep_fail = orch_fail.run(session_id=sess_fail.id, db=db)
            assert rep_fail is None

            fail_detail = client.get(f"/api/research/sessions/{sess_fail.id}", headers=headers)
            assert fail_detail.status_code == 200
            assert fail_detail.json()["status"] == "FAILED"
            assert fail_detail.json()["workflow_telemetry"]["agent_status"]["supervisor"] == "FAILED"
        finally:
            db.close()
    finally:
        db = SessionLocal()
        try:
            db.query(User).filter(User.email == u_email).delete(synchronize_session=False)
            db.commit()
        finally:
            db.close()


def test_module9_2y_chart_history_ema20_ema50_and_macd_indicators():
    """Verify 2Y (~480 bars) OHLCV series retains >365 bars and authentic EMA-12/20/26/50 + MACD + RSI-14."""
    dates = pd.bdate_range("2025-01-01", periods=480)
    closes = [100.0 + i * 0.25 + ((i % 7) - 3) * 0.4 for i in range(480)]
    hist = pd.DataFrame(
        {
            "Open": [c - 0.5 for c in closes],
            "High": [c + 1.2 for c in closes],
            "Low": [c - 1.1 for c in closes],
            "Close": closes,
            "Volume": [1_500_000 + i * 1000 for i in range(480)],
        },
        index=dates,
    )
    ind = compute_technical_indicators(hist, {})
    assert len(ind.recent_history) == 480
    last_bar = ind.recent_history[-1]
    assert last_bar["ema_12"] is not None
    assert last_bar["ema_20"] is not None
    assert last_bar["ema_26"] is not None
    assert last_bar["ema_50"] is not None
    assert last_bar["sma_50"] is not None
    assert last_bar["sma_200"] is not None
    assert last_bar["rsi_14"] is not None
    assert last_bar["macd_line"] is not None
    assert last_bar["macd_signal"] is not None
    assert last_bar["macd_histogram"] is not None

    # Short history must NOT fabricate SMA-200
    short_ind = compute_technical_indicators(hist.iloc[:30], {})
    assert short_ind.recent_history[-1]["sma_200"] is None


def test_module9_history_filters_recommendations_pagination_and_watchlist_login_persistence():
    """Verify GET /api/research/sessions market/status/date/search filters, recommendation column, pagination, and watchlist persistence across logout/login."""
    run_id = uuid.uuid4().hex[:8]
    u_email = f"mod9_hist_{run_id}@fincrew.com"
    pwd = "StrongMod9Password@2026"

    try:
        assert client.post("/api/auth/register", json={"full_name": "Hist Tester", "email": u_email, "password": pwd, "confirm_password": pwd}).status_code == 201
        tok1 = client.post("/api/auth/login", json={"email": u_email, "password": pwd}).json()["access_token"]
        h1 = {"Authorization": f"Bearer {tok1}"}

        # Watchlist saved before logout persists after fresh login
        wl_add = client.post("/api/watchlist", json={"ticker": "TCS.NS"}, headers=h1)
        assert wl_add.status_code == 201
        assert client.post("/api/auth/logout", headers=h1).status_code == 200
        tok2 = client.post("/api/auth/login", json={"email": u_email, "password": pwd}).json()["access_token"]
        h2 = {"Authorization": f"Bearer {tok2}"}
        wl_after = client.get("/api/watchlist", headers=h2).json()
        assert wl_after["total"] == 1
        assert wl_after["items"][0]["ticker"] == "TCS.NS"

        # Seed multiple completed US/IN + failed sessions
        db = SessionLocal()
        try:
            u = db.query(User).filter(User.email == u_email).first()
            s_us = ResearchSession(user_id=u.id, ticker="AAPL", company_name="Apple Inc.", status="COMPLETED", analysis_period="1y")
            s_in = ResearchSession(user_id=u.id, ticker="RELIANCE.NS", company_name="Reliance Industries", status="COMPLETED", analysis_period="1y")
            s_fail = ResearchSession(user_id=u.id, ticker="WIPRO.NS", company_name="Wipro", status="FAILED", error_message="Timeout")
            db.add_all([s_us, s_in, s_fail])
            db.commit()
            db.refresh(s_us)
            db.refresh(s_in)
            db.refresh(s_fail)

            mock_llm = lambda *a, **kw: '{"company_overview_interpretation": "Mocked test AI overview interpretation.", "fundamental_interpretation": "Mocked test AI fundamental interpretation.", "technical_interpretation": "Mocked test AI technical interpretation.", "sentiment_interpretation": "Mocked test AI sentiment interpretation.", "risk_interpretation": "Mocked test AI risk interpretation.", "conflicting_findings_explanation": "Mocked test conflict note.", "executive_summary": "Mocked test AI executive summary.", "overall_interpretation": "Mocked test AI overall interpretation.", "key_strengths": ["Strong"], "key_weaknesses": ["Moderate"], "opportunities": ["Growth"], "key_risks": ["Volatility"], "recommendation_rationale": "Mocked rationale.", "confidence_explanation": "Mocked confidence."}'
            ResearchOrchestrator(market_data_service=lambda *a, **kw: _build_market_data("AAPL", "USD"), llm_caller=mock_llm).run(session_id=s_us.id, db=db)
            ResearchOrchestrator(market_data_service=lambda *a, **kw: _build_market_data("RELIANCE.NS", "INR"), llm_caller=mock_llm).run(session_id=s_in.id, db=db)
        finally:
            db.close()

        # Market=IN returns both Indian sessions; recommendation populated on COMPLETED
        in_res = client.get("/api/research/sessions?market=IN", headers=h2).json()
        assert in_res["total"] == 2
        assert all(item["ticker"].endswith(".NS") for item in in_res["sessions"])
        completed_in = [item for item in in_res["sessions"] if item["status"] == "COMPLETED"]
        assert len(completed_in) == 1
        assert completed_in[0]["recommendation"] is not None
        assert completed_in[0]["confidence_score"] is not None

        # Market=US returns AAPL only
        us_res = client.get("/api/research/sessions?market=US", headers=h2).json()
        assert us_res["total"] == 1
        assert us_res["sessions"][0]["ticker"] == "AAPL"

        # Status=FAILED filter returns WIPRO.NS only
        fail_res = client.get("/api/research/sessions?status=FAILED", headers=h2).json()
        assert fail_res["total"] == 1
        assert fail_res["sessions"][0]["ticker"] == "WIPRO.NS"

        # Search query q=Reliance
        q_res = client.get("/api/research/sessions?q=Reliance", headers=h2).json()
        assert q_res["total"] == 1
        assert q_res["sessions"][0]["ticker"] == "RELIANCE.NS"

        # Pagination limit/offset non-overlapping
        page1 = client.get("/api/research/sessions?limit=2&offset=0", headers=h2).json()
        page2 = client.get("/api/research/sessions?limit=2&offset=2", headers=h2).json()
        assert page1["total"] == 3
        ids1 = {s["id"] for s in page1["sessions"]}
        ids2 = {s["id"] for s in page2["sessions"]}
        assert len(ids1) == 2 and len(ids2) == 1 and ids1.isdisjoint(ids2)

        # Future date_from excludes all current sessions
        date_empty = client.get("/api/research/sessions?date_from=2099-01-01", headers=h2).json()
        assert date_empty["total"] == 0
    finally:
        db = SessionLocal()
        try:
            db.query(User).filter(User.email == u_email).delete(synchronize_session=False)
            db.commit()
        finally:
            db.close()


def test_issue2_banking_metrics_and_dividend_yield_normalization():
    """
    Regression for Issue 2:
    - Never scale Yahoo percentage dividendYield (e.g. 0.74 -> 0.74%, 0.49 -> 0.49%) by 100x into 74% / 49%.
    - Suppress false 0.0% gross margin & EBITDA Unavailable on banking stocks cleanly as Not Applicable.
    - Preserve valid margins & dividend yields for non-bank Indian and US equities.
    """
    from app.models.research import ResearchReport
    from app.services.market_data import fetch_stock_market_data
    from app.services.report_exporter import _format_dividend_yield_pct

    # Legacy & normalized dividend yield unit checks
    assert _format_dividend_yield_pct(0.72) == "0.72%"
    assert _format_dividend_yield_pct(0.0074) == "0.74%"
    assert _format_dividend_yield_pct(0.015) == "1.50%"
    assert _format_dividend_yield_pct(0.49) == "0.49%"
    assert _format_dividend_yield_pct(2.19) == "2.19%"

    dates = pd.bdate_range("2026-01-01", periods=30)
    hist_df = pd.DataFrame(
        {
            "Open": [1600.0] * 30,
            "High": [1630.0] * 30,
            "Low": [1590.0] * 30,
            "Close": [1620.0] * 30,
            "Volume": [5_000_000] * 30,
        },
        index=dates,
    )

    mock_bank = MagicMock()
    mock_bank.info = {
        "shortName": "ICICI Bank Limited",
        "sector": "Financial Services",
        "industry": "Banks - Regional",
        "currency": "INR",
        "currentPrice": 1620.0,
        "previousClose": 1610.0,
        "trailingPE": 20.18,
        "priceToBook": 2.98,
        "returnOnEquity": 0.1493,
        "profitMargins": 0.2784,
        "operatingMargins": 0.2995,
        "grossMargins": 0.0,
        "ebitda": None,
        "totalRevenue": 2_234_071_181_000.0,
        "netIncomeToCommon": 490_000_000_000.0,
        "dividendYield": 0.74,
        "trailingAnnualDividendYield": 0.00735,
    }
    mock_bank.history.return_value = hist_df
    mock_bank.news = []
    mock_bank.calendar = {}
    mock_bank.income_stmt = pd.DataFrame()
    mock_bank.balance_sheet = pd.DataFrame()
    mock_bank.cashflow = pd.DataFrame()

    with patch("app.services.market_data.yf.Ticker", return_value=mock_bank):
        bank_data = fetch_stock_market_data("ICICIBANK.NS", period="1y")

    assert bank_data.fundamentals.gross_margins is None
    assert bank_data.fundamentals.ebitda is None
    assert bank_data.fundamentals.dividend_yield == 0.0074

    fin_out = FinancialAnalysisAgent.analyze(bank_data)
    assert fin_out.supporting_data["is_financial_institution"] is True
    assert "gross_margins" in fin_out.supporting_data["inapplicable_metrics"]
    assert "ebitda" in fin_out.supporting_data["inapplicable_metrics"]
    assert not any("Gross Margin: 0.0%" in f for f in fin_out.key_findings)

    # Markdown exporter displays Banking Not Applicable & 0.74% (never 74.00% or 0.0%)
    dummy_rep = ResearchReport(
        id=1,
        session_id=1,
        ticker="ICICIBANK.NS",
        company_name="ICICI Bank Limited",
        current_price=1620.0,
        target_price=1685.1,
        recommendation="STRONG_BUY",
        confidence_score=0.89,
        executive_summary="Committee summary.",
        fundamental_data={
            **fin_out.model_dump(),
            "market_research": {
                "sector": "Financial Services",
                "industry": "Banks - Regional",
                "currency": "INR",
                "key_findings": [],
            },
        },
        technical_data={"trend_direction": "BULLISH", "momentum_state": "NEUTRAL", "supporting_data": {}, "key_findings": []},
        sentiment_data={"sentiment_label": "NEUTRAL", "sentiment_score": 0.0, "news_sample_size": 0, "key_findings": []},
        risk_data={"risk_level": "LOW", "risk_score": 2.9, "supporting_data": {}, "key_findings": []},
        created_at=datetime.now(timezone.utc),
    )
    md_out = ReportExporter.export_markdown(dummy_rep)
    assert "**Gross Margin" not in md_out or "Not Applicable (Banking)" in md_out
    assert "**EBITDA:** Not Applicable (Banking)" in md_out
    assert "**Dividend Yield:** 0.74%" in md_out
    assert "74.00%" not in md_out

    # Non-bank Indian stock (RELIANCE.NS) retains authentic gross margin and percentage dividendYield
    mock_rel = MagicMock()
    mock_rel.info = {
        "shortName": "Reliance Industries Limited",
        "sector": "Energy",
        "industry": "Oil & Gas Refining & Marketing",
        "currency": "INR",
        "currentPrice": 1350.0,
        "previousClose": 1340.0,
        "grossMargins": 0.32,
        "ebitda": 1_868_889_980_928.0,
        "dividendYield": 0.49,
        "trailingAnnualDividendYield": 0.0,
    }
    mock_rel.history.return_value = hist_df
    mock_rel.news = []
    mock_rel.calendar = {}
    mock_rel.income_stmt = pd.DataFrame()
    mock_rel.balance_sheet = pd.DataFrame()
    mock_rel.cashflow = pd.DataFrame()

    with patch("app.services.market_data.yf.Ticker", return_value=mock_rel):
        rel_data = fetch_stock_market_data("RELIANCE.NS", period="1y")

    assert rel_data.fundamentals.gross_margins == 0.32
    assert rel_data.fundamentals.ebitda == 1_868_889_980_928.0
    assert rel_data.fundamentals.dividend_yield == 0.0049


def test_issue3_dashboard_and_history_count_reconciliation():
    """
    Regression for Issue 3: Verify Dashboard (/api/research/analytics/summary) and Research History
    (/api/research/sessions) report matching total, completed, pending, and failed counts
    initially and after session deletion.
    """
    run_id = uuid.uuid4().hex[:8]
    u_email = f"issue3_reconcile_{run_id}@fincrew.com"
    pwd = "StrongMod9Password@2026"

    try:
        assert client.post("/api/auth/register", json={"full_name": "Reconcile Tester", "email": u_email, "password": pwd, "confirm_password": pwd}).status_code == 201
        tok = client.post("/api/auth/login", json={"email": u_email, "password": pwd}).json()["access_token"]
        headers = {"Authorization": f"Bearer {tok}"}

        db = SessionLocal()
        try:
            u = db.query(User).filter(User.email == u_email).first()
            s1 = ResearchSession(user_id=u.id, ticker="AAPL", company_name="Apple Inc.", status="PENDING")
            s2 = ResearchSession(user_id=u.id, ticker="ICICIBANK.NS", company_name="ICICI Bank", status="PENDING")
            s3 = ResearchSession(user_id=u.id, ticker="WIPRO.NS", company_name="Wipro", status="FAILED", error_message="Test fail")
            s4 = ResearchSession(user_id=u.id, ticker="MSFT", company_name="Microsoft", status="PENDING")
            db.add_all([s1, s2, s3, s4])
            db.commit()
            db.refresh(s1)
            db.refresh(s2)
            db.refresh(s3)

            mock_llm = lambda *a, **kw: '{"company_overview_interpretation": "Mocked test AI overview interpretation.", "fundamental_interpretation": "Mocked test AI fundamental interpretation.", "technical_interpretation": "Mocked test AI technical interpretation.", "sentiment_interpretation": "Mocked test AI sentiment interpretation.", "risk_interpretation": "Mocked test AI risk interpretation.", "conflicting_findings_explanation": "Mocked test conflict note.", "executive_summary": "Mocked test AI executive summary.", "overall_interpretation": "Mocked test AI overall interpretation.", "key_strengths": ["Strong"], "key_weaknesses": ["Moderate"], "opportunities": ["Growth"], "key_risks": ["Volatility"], "recommendation_rationale": "Mocked rationale.", "confidence_explanation": "Mocked confidence."}'
            ResearchOrchestrator(market_data_service=lambda *a, **kw: _build_market_data("AAPL", "USD"), llm_caller=mock_llm).run(session_id=s1.id, db=db)
            ResearchOrchestrator(market_data_service=lambda *a, **kw: _build_market_data("ICICIBANK.NS", "INR"), llm_caller=mock_llm).run(session_id=s2.id, db=db)
            del_id = s3.id
        finally:
            db.close()

        analytics = client.get("/api/research/analytics/summary", headers=headers).json()
        history = client.get("/api/research/sessions?limit=100", headers=headers).json()

        assert analytics["total_sessions"] == history["total"] == 4
        assert analytics["status_counts"]["completed"] == len([s for s in history["sessions"] if s["status"] == "COMPLETED"]) == 2
        assert analytics["status_counts"]["failed"] == len([s for s in history["sessions"] if s["status"] == "FAILED"]) == 1
        assert analytics["status_counts"]["pending"] == len([s for s in history["sessions"] if s["status"] == "PENDING"]) == 1

        # After deleting failed session, analytics and history still match identically
        assert client.delete(f"/api/research/sessions/{del_id}", headers=headers).status_code == 200
        analytics_after = client.get("/api/research/analytics/summary", headers=headers).json()
        history_after = client.get("/api/research/sessions?limit=100", headers=headers).json()
        assert analytics_after["total_sessions"] == history_after["total"] == 3
        assert analytics_after["status_counts"]["completed"] == 2
        assert analytics_after["status_counts"]["failed"] == 0
    finally:
        db = SessionLocal()
        try:
            db.query(User).filter(User.email == u_email).delete(synchronize_session=False)
            db.commit()
        finally:
            db.close()
