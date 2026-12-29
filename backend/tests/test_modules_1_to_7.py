import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models.user import User
from app.schemas.market_data import (
    CompanyProfile,
    DataQualityReport,
    FinancialStatementsData,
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
from app.services.langgraph_supervisor import FinCrewLangGraphSupervisor
from app.services.market_data import (
    calculate_rsi,
    compute_technical_indicators,
    extract_financial_statements,
    validate_and_clean_history_df,
)
from app.services.market_data_cache import MarketDataCache
from app.services.research_orchestrator import ResearchOrchestrator

client = TestClient(app)


# ==============================================================================
# MODULE 1: Persisted User Preferences Across Logout & Login
# ==============================================================================
def test_module1_persisted_user_preferences_and_session_period():
    run_id = uuid.uuid4().hex[:8]
    email = f"pref_user_{run_id}@fincrew.com"
    pwd = "StrongPass@2026"

    try:
        reg = client.post(
            "/api/auth/register",
            json={
                "full_name": "Preference Tester",
                "email": email,
                "password": pwd,
                "confirm_password": pwd,
            },
        )
        assert reg.status_code == 201

        login1 = client.post("/api/auth/login", json={"email": email, "password": pwd})
        assert login1.status_code == 200
        tok1 = login1.json()["access_token"]
        h1 = {"Authorization": f"Bearer {tok1}"}

        # Default preferences
        prefs_init = client.get("/api/auth/preferences", headers=h1)
        assert prefs_init.status_code == 200
        assert prefs_init.json() == {"default_market": "US", "analysis_period": "1y"}

        # Update to Indian market & 2y window
        prefs_upd = client.put(
            "/api/auth/preferences",
            json={"default_market": "IN", "analysis_period": "2y"},
            headers=h1,
        )
        assert prefs_upd.status_code == 200
        assert prefs_upd.json() == {"default_market": "IN", "analysis_period": "2y"}

        # Invalid period rejected
        bad_pref = client.put(
            "/api/auth/preferences",
            json={"analysis_period": "10y"},
            headers=h1,
        )
        assert bad_pref.status_code == 422

        # Logout and log back in -> preferences remain persisted
        assert client.post("/api/auth/logout", headers=h1).status_code == 200
        login2 = client.post("/api/auth/login", json={"email": email, "password": pwd})
        assert login2.status_code == 200
        tok2 = login2.json()["access_token"]
        h2 = {"Authorization": f"Bearer {tok2}"}

        prefs_after = client.get("/api/auth/preferences", headers=h2)
        assert prefs_after.status_code == 200
        assert prefs_after.json() == {"default_market": "IN", "analysis_period": "2y"}

        # Creating research session inherits saved 2y period when omitted
        sess_res = client.post("/api/research/sessions", json={"ticker": "RELIANCE.NS"}, headers=h2)
        assert sess_res.status_code == 201
        assert sess_res.json()["analysis_period"] == "2y"

        # Explicit period overrides default cleanly
        sess_6m = client.post(
            "/api/research/sessions",
            json={"ticker": "TCS.NS", "analysis_period": "6mo"},
            headers=h2,
        )
        assert sess_6m.status_code == 201
        assert sess_6m.json()["analysis_period"] == "6mo"
    finally:
        db = SessionLocal()
        try:
            u = db.query(User).filter(User.email == email).first()
            if u:
                db.delete(u)
                db.commit()
        finally:
            db.close()


# ==============================================================================
# MODULE 2: OHLCV Validation, Financial Statements & Period Cache
# ==============================================================================
def test_module2_ohlcv_duplicate_negative_and_inconsistency_validation():
    dates = pd.to_datetime(["2026-01-01", "2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"])
    df = pd.DataFrame(
        {
            "Open": [100.0, 101.0, -5.0, 104.0, 106.0],
            "High": [102.0, 103.0, 101.0, 105.0, 100.0],  # Row 5 has High < Low/Close!
            "Low": [99.0, 100.0, 95.0, 102.0, 104.0],
            "Close": [101.0, 102.0, 98.0, 103.0, 105.0],
            "Volume": [1000, 1200, 500, -50, 1800],  # Row 4 has negative volume!
        },
        index=dates,
    )

    cleaned, quality = validate_and_clean_history_df(df, period="6mo")
    assert quality.duplicate_dates_found == 1
    assert quality.duplicate_dates_removed == 1
    assert quality.invalid_price_or_volume_bars == 2  # row 3 (-5 Open) + row 4 (-50 Volume)
    assert quality.inconsistent_ohlc_bars == 1  # row 5 (High=100 < Close=105/Low=104)
    assert quality.validated_history_bars == 2
    assert len(cleaned) == 2
    assert quality.analysis_period == "6mo"
    assert quality.data_source == "Yahoo Finance (yfinance)"


def test_module2_extract_financial_statements_and_period_cache():
    mock_ticker = MagicMock()
    cols = pd.to_datetime(["2026-03-31", "2025-03-31"])
    mock_ticker.income_stmt = pd.DataFrame(
        {
            cols[0]: [120_000_000.0, 30_000_000.0, 20_000_000.0],
            cols[1]: [100_000_000.0, 25_000_000.0, 16_000_000.0],
        },
        index=["Total Revenue", "Operating Income", "Net Income"],
    )
    mock_ticker.balance_sheet = pd.DataFrame(
        {
            cols[0]: [80_000_000.0, 10_000_000.0, 25_000_000.0, 2_000_000.0],
            cols[1]: [70_000_000.0, 12_000_000.0, 20_000_000.0, 2_000_000.0],
        },
        index=["Stockholders Equity", "Total Debt", "Cash And Cash Equivalents", "Ordinary Shares Number"],
    )
    mock_ticker.cashflow = pd.DataFrame(
        {
            cols[0]: [24_000_000.0, -4_000_000.0, 20_000_000.0],
            cols[1]: [19_000_000.0, -3_000_000.0, 16_000_000.0],
        },
        index=["Operating Cash Flow", "Capital Expenditure", "Free Cash Flow"],
    )

    stmts = extract_financial_statements(mock_ticker, statement_currency="USD")
    assert stmts.periods_available == 2
    assert len(stmts.income_statement) == 2
    assert stmts.income_statement[0]["total_revenue"] == 120_000_000.0
    assert stmts.balance_sheet[0]["stockholders_equity"] == 80_000_000.0
    assert stmts.cash_flow[0]["free_cash_flow"] == 20_000_000.0

    # Cache isolates 6mo vs 1y cleanly
    cache = MarketDataCache(default_ttl_seconds=60)
    d1 = StockMarketData(
        ticker="AAPL",
        company_name="Apple Inc.",
        analysis_period="1y",
        fetched_at=datetime.now(timezone.utc).isoformat(),
        profile=CompanyProfile(ticker="AAPL", company_name="Apple Inc."),
        price=PriceSummary(current_price=300.0, currency="USD"),
        fundamentals=FundamentalMetrics(),
        technicals=TechnicalIndicators(),
    )
    d6m = d1.model_copy(update={"analysis_period": "6mo", "price": PriceSummary(current_price=295.0, currency="USD")})
    cache.set("AAPL", d1, period="1y")
    cache.set("AAPL", d6m, period="6mo")
    assert cache.get("AAPL", period="1y").price.current_price == 300.0
    assert cache.get("AAPL", period="6mo").price.current_price == 295.0


# ==============================================================================
# MODULE 3: Financial Analysis Agent Self-Calculations, Statements & Peers
# ==============================================================================
def test_module3_financial_agent_computes_pe_pb_roe_statements_and_peers():
    stmts = FinancialStatementsData(
        income_statement=[
            {"period": "2026-03-31", "total_revenue": 220_000_000.0, "operating_income": 55_000_000.0, "net_income": 40_000_000.0},
            {"period": "2025-03-31", "total_revenue": 180_000_000.0, "operating_income": 42_000_000.0, "net_income": 30_000_000.0},
        ],
        balance_sheet=[
            {"period": "2026-03-31", "stockholders_equity": 200_000_000.0, "total_debt": 50_000_000.0, "total_cash": 90_000_000.0, "current_assets": 120_000_000.0, "current_liabilities": 60_000_000.0},
        ],
        cash_flow=[{"period": "2026-03-31", "free_cash_flow": 32_000_000.0}],
        statement_currency="INR",
        periods_available=2,
    )
    data = StockMarketData(
        ticker="TCS.NS",
        company_name="Tata Consultancy Services",
        fetched_at=datetime.now(timezone.utc).isoformat(),
        profile=CompanyProfile(ticker="TCS.NS", company_name="Tata Consultancy Services", sector="Technology", beta=0.75),
        price=PriceSummary(current_price=2400.0, market_cap=8_000_000_000.0, currency="INR"),
        fundamentals=FundamentalMetrics(
            eps=120.0,               # Computed P/E = 2400 / 120 = 20.0
            book_value_per_share=300.0,  # Computed P/B = 2400 / 300 = 8.0
            net_income=40_000_000.0,     # Computed ROE = 40M / 200M = 0.20 (20.0%)
            stockholders_equity=200_000_000.0,
            total_revenue=220_000_000.0,
            profit_margins=0.1818,
            operating_margins=0.25,
            gross_margins=0.45,
            debt_to_equity=25.0,
            total_debt=50_000_000.0,
            total_cash=90_000_000.0,
            free_cash_flow=32_000_000.0,
        ),
        financial_statements=stmts,
        peer_comparison=[
            {"ticker": "INFY.NS", "company_name": "Infosys", "pe_ratio": 18.0, "price_to_book": 5.0, "roe": 0.28},
        ],
        technicals=TechnicalIndicators(),
    )

    out = FinancialAnalysisAgent.analyze(data)
    sup = out.supporting_data
    assert sup["pe_calculated"] == 20.0
    assert sup["pb_calculated"] == 8.0
    assert sup["roe_calculated"] == 0.20
    assert sup["yoy_revenue_change_pct"] == 22.22
    assert sup["yoy_earnings_change_pct"] == 33.33
    assert sup["net_debt"] == -40_000_000.0
    assert sup["current_ratio"] == 2.0
    assert len(sup["historical_comparison"]) == 2
    assert sup["peer_comparison"]["peer_avg_pe"] == 18.0
    assert any("ROE" in f and "20.0%" in f for f in out.key_findings)
    assert any("INFY.NS" in f for f in out.key_findings)


# ==============================================================================
# MODULE 4: Wilder RSI, EMA, MACD, Volatility & Technical Conditions Math
# ==============================================================================
def test_module4_technical_calculations_match_reference_and_detect_conditions():
    dates = pd.date_range(end="2026-12-20", periods=220, freq="B")
    # Oscillating uptrend -> golden/MACD behavior + final volume spike
    close_vals = [100.0 + i * 0.25 + np.sin(i / 6.0) * 3.0 for i in range(220)]
    vols = [1_000_000] * 219 + [2_500_000]  # 2.5x unusual spike on final bar
    df = pd.DataFrame(
        {
            "Open": [c - 0.5 for c in close_vals],
            "High": [c + 1.5 for c in close_vals],
            "Low": [c - 1.5 for c in close_vals],
            "Close": close_vals,
            "Volume": vols,
        },
        index=dates,
    )

    tech = compute_technical_indicators(df, {})
    s = df["Close"]
    # Independent pandas reference calculations
    ref_sma50 = round(float(s.rolling(50).mean().iloc[-1]), 2)
    ref_ema12 = round(float(s.ewm(span=12, adjust=False, min_periods=12).mean().iloc[-1]), 2)
    ref_ema20 = round(float(s.ewm(span=20, adjust=False, min_periods=20).mean().iloc[-1]), 2)
    ref_ema26 = round(float(s.ewm(span=26, adjust=False, min_periods=26).mean().iloc[-1]), 2)
    ref_ema50 = round(float(s.ewm(span=50, adjust=False, min_periods=50).mean().iloc[-1]), 2)

    delta = s.diff()
    ag = delta.clip(lower=0).ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    al = (-delta.clip(upper=0)).ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    ref_wilder_rsi = round(float((100.0 - 100.0 / (1.0 + ag / al)).iloc[-1]), 2)

    macd_line = s.ewm(span=12, adjust=False, min_periods=12).mean() - s.ewm(span=26, adjust=False, min_periods=26).mean()
    macd_sig = macd_line.ewm(span=9, adjust=False, min_periods=9).mean()
    ref_vol = round(float(s.pct_change().dropna().std(ddof=1) * np.sqrt(252) * 100.0), 2)
    ref_mdd = round(abs(float(((s / s.cummax()) - 1.0).min())) * 100.0, 2)

    assert tech.sma_50 == ref_sma50
    assert tech.ema_12 == ref_ema12
    assert tech.ema_20 == ref_ema20
    assert tech.ema_26 == ref_ema26
    assert tech.ema_50 == ref_ema50
    assert tech.rsi_14 == ref_wilder_rsi
    assert tech.macd_line == round(float(macd_line.iloc[-1]), 4)
    assert tech.macd_signal == round(float(macd_sig.iloc[-1]), 4)
    assert tech.annualized_volatility_pct == ref_vol
    assert tech.max_drawdown_pct == ref_mdd

    # Verify TechnicalAnalysisAgent detects unusual volume & conditions
    market_data = StockMarketData(
        ticker="AAPL",
        company_name="Apple Inc.",
        fetched_at=datetime.now(timezone.utc).isoformat(),
        profile=CompanyProfile(ticker="AAPL", company_name="Apple Inc."),
        price=PriceSummary(current_price=close_vals[-1], currency="USD"),
        fundamentals=FundamentalMetrics(),
        technicals=tech,
    )
    out = TechnicalAnalysisAgent.analyze(market_data)
    assert out.supporting_data["unusual_volume"]["status"] == "UNUSUAL_HIGH_VOLUME"
    assert any("volume spike" in cond.lower() for cond in out.detected_conditions)


# ==============================================================================
# MODULE 5: Sentiment Event Classification & Conflicting News
# ==============================================================================
def test_module5_sentiment_event_classification_and_conflicting_news():
    data = StockMarketData(
        ticker="AAPL",
        company_name="Apple Inc.",
        fetched_at=datetime.now(timezone.utc).isoformat(),
        profile=CompanyProfile(ticker="AAPL", company_name="Apple Inc."),
        price=PriceSummary(current_price=300.0, currency="USD"),
        fundamentals=FundamentalMetrics(),
        technicals=TechnicalIndicators(),
        earnings_calendar={"Earnings Date": ["2027-01-29"]},
        official_announcements=[
            {
                "title": "Official Press Release: Board Approves Dividend",
                "publisher": "Business Wire",
                "link": "https://businesswire.com/pr1",
                "published_at": "2026-12-20T10:00:00Z",
            }
        ],
        news=[
            NewsArticle(
                title="Company Beats Q4 Earnings Estimates on Record Revenue",
                summary="Strong quarterly results drove profit growth.",
                publisher="Business Wire",
                link="https://businesswire.com/1",
                published_at="2026-12-20T10:00:00Z",
                source_type="OFFICIAL_ANNOUNCEMENT",
            ),
            NewsArticle(
                title="Regulators Launch Antitrust Investigation and Fine Threat",
                summary="Regulatory probe and lawsuit headwinds weigh on outlook.",
                publisher="Reuters",
                link="https://reuters.com/2",
                published_at="2026-12-19T12:00:00Z",
            ),
            NewsArticle(
                title="Board Announces Strategic Acquisition and Merger Expansion",
                summary="Growth partnership boosts market leadership.",
                publisher="Bloomberg",
                link="https://bloomberg.com/3",
                published_at="2026-12-18T14:00:00Z",
            ),
            NewsArticle(
                title="Mixed Guidance Leaves Analyst Consensus Uncertain After Drop",
                summary="Profit warning and weak demand create uncertain outlook.",
                publisher="WSJ",
                link="https://wsj.com/4",
                published_at="2026-12-17T09:00:00Z",
            ),
        ],
    )

    out = SentimentAnalysisAgent.analyze(data)
    assert out.conflicting_news_detected is True
    assert out.event_breakdown["EARNINGS"] >= 1
    assert out.event_breakdown["MA_ACQUISITION"] >= 1
    assert out.event_breakdown["REGULATORY"] >= 1
    assert len(out.uncertainty_flags) >= 2
    assert any(a.event_category == "REGULATORY" for a in out.articles)
    assert any(a.event_category == "MA_ACQUISITION" for a in out.articles)
    assert any("earnings event" in f.lower() for f in out.key_findings)


# ==============================================================================
# MODULE 6: Context-Aware Risk Agent (Upstream Agents, Drawdown, Conflicts, Scenarios)
# ==============================================================================
def test_module6_risk_agent_evaluates_upstream_agents_conflicts_and_scenarios():
    stale_time = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
    bars = [
        {"date": "2026-11-01", "close": 100.0},
        {"date": "2026-11-02", "close": 120.0},
        {"date": "2026-11-03", "close": 90.0},   # 25% drawdown from peak 120
        {"date": "2026-11-04", "close": 96.0},
    ]
    data = StockMarketData(
        ticker="RELIANCE.NS",
        company_name="Reliance Industries",
        fetched_at=stale_time,
        profile=CompanyProfile(ticker="RELIANCE.NS", company_name="Reliance Industries", sector="Energy", beta=1.5),
        price=PriceSummary(current_price=1250.0, currency="INR"),
        fundamentals=FundamentalMetrics(pe_ratio=12.0, debt_to_equity=170.0, free_cash_flow=-50_000_000.0),
        technicals=TechnicalIndicators(
            sma_50=1320.0,
            sma_200=1350.0,
            rsi_14=28.0,
            trend_signal="BEARISH",
            support_level=1150.0,
            recent_history=bars,
        ),
        news=[NewsArticle(title="Record growth surge", publisher="ET", link="https://et.example/1")],
    )

    mkt_out = MarketResearchAgent.analyze(data)
    fin_out = FinancialAnalysisAgent.analyze(data)
    tech_out = TechnicalAnalysisAgent.analyze(data)
    sent_out = SentimentAnalysisAgent.analyze(data)

    risk_out = RiskAnalysisAgent.analyze(
        data,
        market_output=mkt_out,
        financial_output=fin_out,
        technical_output=tech_out,
        sentiment_output=sent_out,
    )

    assert risk_out.max_drawdown_pct == 25.0
    assert risk_out.historical_volatility_pct is not None
    assert len(risk_out.sector_risks) >= 1 and "crude oil" in risk_out.sector_risks[0].lower()
    # Conflicting findings: UNDERVALUED vs BEARISH trend & BULLISH sentiment vs BEARISH trend
    assert any("Fundamental vs Technical Conflict" in c for c in risk_out.conflicting_findings)
    assert any("Sentiment vs Technical Conflict" in c for c in risk_out.conflicting_findings)
    # Outdated snapshot warning
    assert any("outdated" in lim.lower() for lim in risk_out.data_limitations)
    # Three stress scenarios in INR
    assert set(risk_out.scenarios.keys()) == {"base_case", "bear_case", "severe_stress_case"}
    assert "₹" in risk_out.bear_case_scenario and "$" not in risk_out.bear_case_scenario


# ==============================================================================
# MODULE 7: Genuine LangGraph StateGraph Orchestration, Bounded Retries & Conflicts
# ==============================================================================
def test_module7_langgraph_bounded_retry_recovery_and_conflict_explanation():
    data = StockMarketData(
        ticker="AAPL",
        company_name="Apple Inc.",
        fetched_at=datetime.now(timezone.utc).isoformat(),
        profile=CompanyProfile(ticker="AAPL", company_name="Apple Inc.", sector="Technology", beta=1.1),
        price=PriceSummary(current_price=190.0, currency="USD"),
        fundamentals=FundamentalMetrics(pe_ratio=11.0, profit_margins=0.25, debt_to_equity=30.0, free_cash_flow=10_000_000.0),  # UNDERVALUED
        technicals=TechnicalIndicators(sma_50=205.0, sma_200=210.0, rsi_14=38.0, trend_signal="BEARISH", support_level=175.0, resistance_level=215.0),
        news=[NewsArticle(title="Record surge beat guidance", publisher="WSJ", link="https://wsj.example/1")],
    )

    # Flaky Financial agent fails ONCE, then succeeds on LangGraph bounded retry #1
    valid_fin_output = FinancialAnalysisAgent.analyze(data)
    flaky_financial_agent = MagicMock()
    flaky_financial_agent.analyze.side_effect = [
        RuntimeError("Transient upstream calc hiccup"),
        valid_fin_output,
    ]

    supervisor = FinCrewLangGraphSupervisor(
        financial_agent=flaky_financial_agent,
        market_data_service=lambda ticker, period="1y": data,
        max_retries=2,
    )
    final_state = supervisor.invoke({"session_id": 999, "ticker": "AAPL", "analysis_period": "1y"})

    assert flaky_financial_agent.analyze.call_count == 2
    assert final_state["agent_status"]["financial_analysis"] == "COMPLETED"
    assert final_state["agent_retry_counts"]["financial_analysis"] == 1
    assert final_state["validation_passed"] is True
    assert final_state["agent_timings_ms"]["market_research"] >= 0.0
    assert any(step["node"] == "retry_failed_agents" for step in final_state["execution_trace"])
    # Conflict detected because Financial is UNDERVALUED while Technical is BEARISH
    assert any(c["type"] == "FUNDAMENTAL_VS_TECHNICAL" for c in final_state["detected_conflicts"])
    assert "Supervisor Conflict & Limitations Review" in final_state["consensus_decision"]["executive_summary"]


def test_module7_langgraph_bounded_retry_stops_at_max_retries_and_persists_db():
    run_id = uuid.uuid4().hex[:8]
    email = f"lg_user_{run_id}@fincrew.com"
    pwd = "StrongPass@2026"

    data = StockMarketData(
        ticker="MSFT",
        company_name="Microsoft Corporation",
        fetched_at=datetime.now(timezone.utc).isoformat(),
        profile=CompanyProfile(ticker="MSFT", company_name="Microsoft Corporation", sector="Technology", beta=1.0),
        price=PriceSummary(current_price=420.0, currency="USD"),
        fundamentals=FundamentalMetrics(pe_ratio=28.0, profit_margins=0.30, debt_to_equity=35.0, free_cash_flow=20_000_000.0),
        technicals=TechnicalIndicators(sma_50=400.0, sma_200=380.0, rsi_14=55.0, trend_signal="BULLISH"),
        news=[],
    )

    always_failing_sentiment = MagicMock()
    always_failing_sentiment.analyze.side_effect = RuntimeError("Persistent sentiment failure")

    try:
        client.post(
            "/api/auth/register",
            json={"full_name": "LG Tester", "email": email, "password": pwd, "confirm_password": pwd},
        )
        tok = client.post("/api/auth/login", json={"email": email, "password": pwd}).json()["access_token"]
        headers = {"Authorization": f"Bearer {tok}"}

        sess_res = client.post("/api/research/sessions", json={"ticker": "MSFT"}, headers=headers)
        session_id = sess_res.json()["id"]

        db = SessionLocal()
        try:
            orch = ResearchOrchestrator(
                sentiment_agent=always_failing_sentiment,
                market_data_service=lambda ticker, period="1y": data,
                max_retries=2,
            )
            report = orch.run(session_id=session_id, db=db)

            # 1 initial call + 2 bounded retries = exactly 3 calls
            assert always_failing_sentiment.analyze.call_count == 3
            assert report is not None
            assert report.data_source == "Yahoo Finance (yfinance)"
            assert report.data_fetched_at is not None
            assert report.supervisor_data is not None
            assert report.supervisor_data["orchestrator"] == "LangGraph StateGraph Supervisor"
            assert report.supervisor_data["agent_retry_counts"]["sentiment_analysis"] == 2
            assert report.supervisor_data["agent_status"]["sentiment_analysis"] == "FAILED_DEGRADED"
            assert any(c["type"] == "PARTIAL_AGENT_COVERAGE" for c in report.supervisor_data["detected_conflicts"])
        finally:
            db.close()
    finally:
        db = SessionLocal()
        try:
            u = db.query(User).filter(User.email == email).first()
            if u:
                db.delete(u)
                db.commit()
        finally:
            db.close()
