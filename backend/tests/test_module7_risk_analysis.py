import math
from datetime import datetime, timedelta, timezone
from typing import Any
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine, ensure_multi_agent_research_schema
from app.dependencies import get_current_user
from app.main import app
from app.models import ResearchTask, User
from app.services.risk_analysis import RiskAnalysisService


def _make_price_frame(prices: list[Any], start_date: datetime | None = None) -> pd.DataFrame:
    base_dt = start_date or (datetime.now(timezone.utc) - timedelta(days=len(prices) + 5))
    dates = pd.bdate_range(start=base_dt.strftime("%Y-%m-%d"), periods=len(prices))
    return pd.DataFrame({
        "_primary_price": prices,
        "Close": prices,
        "_dt": dates,
        "_date_str": [d.strftime("%Y-%m-%d") for d in dates],
    })


def _healthy_fundamental(ticker: str = "AAPL"):
    return {
        "meta": {"ticker": ticker, "latest_financial_year": datetime.now(timezone.utc).year - 1, "dataset_source": "Yahoo Finance", "generated_at": datetime.now(timezone.utc).isoformat()},
        "company_overview": {"ticker": ticker, "company_name": "Apple Inc." if ticker == "AAPL" else f"{ticker} Corp", "sector": "Technology", "industry": "Consumer Electronics"},
        "revenue_and_earnings": {"trend": "consistently increasing", "table": [{"year": 2024, "net_income": 90000.0}, {"year": 2025, "net_income": 98000.0}], "summary": "Revenue growing steadily."},
        "profitability_analysis": {"table": [{"year": 2024, "net_profit_margin_percent": 24.0}, {"year": 2025, "net_profit_margin_percent": 25.5}], "latest_metrics": {"net_profit_margin_percent": 25.5, "roe_percent": 45.0, "roa_percent": 18.0}},
        "debt_and_financial_stability": {"latest_metrics": {"current_ratio": 1.6, "debt_to_equity_ratio": 0.5, "operating_cash_flow": 110000.0}, "weaknesses": []},
        "ml_financial_health_classification": {"status": "success", "predicted_class": "Healthy"},
        "data_quality_audit": {"company_level": {"missing_values_count": 0, "audit_summary": "Complete"}},
        "overall_fundamental_assessment": {"verdict": "Strong Fundamental Health", "financial_health_status": "Healthy", "synopsis": "Strong margins and cash flow.", "key_strengths": ["Strong ROE (45%) and cash generation"], "key_risks_and_weaknesses": []},
    }


def _weak_fundamental():
    return {
        "meta": {"ticker": "TEST", "latest_financial_year": datetime.now(timezone.utc).year - 1, "dataset_source": "Yahoo Finance", "generated_at": datetime.now(timezone.utc).isoformat()},
        "company_overview": {"ticker": "TEST", "company_name": "Test Corp", "sector": "Industrials", "industry": "Machinery"},
        "revenue_and_earnings": {"trend": "consistently decreasing", "table": [{"year": 2024, "net_income": 500.0}, {"year": 2025, "net_income": -120.0}], "summary": "Contracting revenue and bottom-line loss."},
        "profitability_analysis": {"table": [{"year": 2024, "net_profit_margin_percent": 6.0}, {"year": 2025, "net_profit_margin_percent": -2.5}], "latest_metrics": {"net_profit_margin_percent": -2.5, "roe_percent": -4.0, "roa_percent": -1.5}},
        "debt_and_financial_stability": {"latest_metrics": {"current_ratio": 0.72, "debt_to_equity_ratio": 2.6, "operating_cash_flow": -150.0}, "weaknesses": ["High leverage"]},
        "ml_financial_health_classification": {"status": "success", "predicted_class": "High Risk", "explanation": "Elevated debt and negative cash flow."},
        "data_quality_audit": {"company_level": {"missing_values_count": 0}},
        "overall_fundamental_assessment": {"verdict": "Elevated Fundamental Risk", "financial_health_status": "High Risk", "synopsis": "Negative profitability and high leverage.", "key_strengths": [], "key_risks_and_weaknesses": ["Negative margin and elevated leverage"]},
    }


def _technical_report(trend: str = "Upward Trend", forecast_outlook: str = "Positive", rsi_cond: str = "Neutral", ticker: str = "AAPL"):
    return {
        "meta": {"ticker": ticker, "currency": "USD", "retrieval_timestamp": datetime.now(timezone.utc).isoformat()},
        "volatility": {"is_stable": True, "classification": "Relatively Stable", "latest_annualized_volatility": 18.0},
        "technical_signals": {"overall_trend": trend, "rsi_condition": rsi_cond, "explanation": f"Indicators reflect {trend}."},
        "forecast": {"status": "ready", "horizon": 21, "forecast_outlook": forecast_outlook, "expected_direction": f"{forecast_outlook} Estimate (+2.0%)"},
    }


def _news_report(overall_sent: str = "Neutral", adverse: bool = False, ticker: str = "AAPL"):
    now_iso = datetime.now(timezone.utc).isoformat()
    news_items = []
    if adverse:
        news_items.append({
            "headline": "Company Faces Antitrust Lawsuit and Margin Crunch",
            "description": "Regulatory countersuit filed seeking injunction.",
            "event_category": "Regulatory Developments",
            "event_subtype": "Legal Dispute / Litigation",
            "sentiment": "negative",
            "sentiment_evidence": "Legal/litigation risk.",
            "source_name": "Reuters",
            "published_display": "2026-12-10 10:00 UTC",
            "source_url": "https://reuters.example.com/suit",
        })
    return {
        "meta": {"ticker": ticker, "sector": "Technology", "retrieved_at": now_iso, "generated_at": now_iso, "feed_availability_summary": {"is_partial_coverage": False, "failed_or_unavailable_sources": []}},
        "sentiment_overview": {"overall_sentiment": overall_sent, "net_sentiment_score": -0.5 if adverse else (0.4 if "Positive" in overall_sent else 0.0), "total_items_analyzed": max(1, len(news_items)), "executive_summary": f"{overall_sent} media tone."},
        "official_announcements": [],
        "news_articles": news_items,
        "peer_and_industry_news": [],
        "conflicts_and_uncertainties": {"conflict_count": 0},
    }


# ---------------------------------------------------------------------------
# 1. Independent Verification of Volatility & Maximum Drawdown Math + Bad Data
# ---------------------------------------------------------------------------
def test_volatility_and_max_drawdown_exact_math_and_invalid_price_handling():
    svc = RiskAnalysisService()
    # Clean sequence with known peak 120 -> trough 90 -> MDD = ((90 - 120) / 120)*100 = -25.00%
    raw_prices = [100.0, None, -5.0, float("nan"), 110.0, 120.0, 96.0, 90.0, 108.0, 112.0, 114.0, 116.0, 115.0, 118.0]
    df = _make_price_frame(raw_prices)

    vol = svc.calculate_historical_volatility(df, currency="USD")
    mdd = svc.calculate_maximum_drawdown(df, currency="USD")

    valid_prices = [p for p in raw_prices if p is not None and not (isinstance(p, float) and math.isnan(p)) and p > 0]
    expected_returns = [(valid_prices[i] - valid_prices[i - 1]) / valid_prices[i - 1] for i in range(1, len(valid_prices))]
    mean_r = sum(expected_returns) / len(expected_returns)
    var_r = sum((r - mean_r) ** 2 for r in expected_returns) / (len(expected_returns) - 1)
    expected_daily_std_pct = math.sqrt(var_r) * 100.0
    expected_ann_vol_pct = math.sqrt(var_r) * math.sqrt(252) * 100.0

    assert vol["status"] == "ready"
    assert vol["trading_days_analyzed"] == len(valid_prices)
    assert vol["return_observations"] == len(expected_returns)
    assert abs(vol["daily_volatility_percent"] - expected_daily_std_pct) < 1e-3
    assert abs(vol["annualized_volatility_percent"] - expected_ann_vol_pct) < 0.02

    assert mdd["status"] == "ready"
    assert mdd["peak_price"] == 120.0
    assert mdd["trough_price"] == 90.0
    assert mdd["maximum_drawdown_percent"] == -25.0
    assert mdd["drawdown_magnitude_percent"] == 25.0
    assert mdd["peak_date"] < mdd["trough_date"]


# ---------------------------------------------------------------------------
# 2. Complete Multi-Agent Reports (Low Risk vs High Risk)
# ---------------------------------------------------------------------------
def test_complete_agents_low_risk_and_high_risk_scoring():
    svc = RiskAnalysisService()
    # Low-volatility upward prices (~0.5% daily moves) -> Low Risk
    stable_prices = [100.0 * (1.003 ** i) for i in range(35)]
    low_rep = svc.analyze_stock(
        ticker="AAPL",
        market="NASDAQ",
        fundamental_report=_healthy_fundamental(),
        technical_report=_technical_report("Upward Trend", "Positive"),
        news_report=_news_report("Positive", adverse=False),
        price_payload={"frame": _make_price_frame(stable_prices), "currency": "USD", "latest_trading_date": datetime.now(timezone.utc).strftime("%Y-%m-%d")},
    )
    assert low_rep["overall_risk_assessment"]["category"] == "Low Risk"
    assert low_rep["overall_risk_assessment"]["normalized_risk_score"] < 35.0
    assert low_rep["missing_or_outdated_info"]["completeness_score_percent"] == 100.0

    # High-volatility deep-drawdown prices + weak fundamentals + negative news -> High Risk
    volatile_prices = [100, 120, 95, 115, 70, 88, 60, 75, 58, 72, 55, 68, 52, 65, 50, 62, 54, 67, 51, 64, 53, 66, 52, 60, 50]
    high_rep = svc.analyze_stock(
        ticker="TEST",
        market="NYSE",
        fundamental_report=_weak_fundamental(),
        technical_report=_technical_report("Downward Trend", "Negative"),
        news_report=_news_report("Negative", adverse=True),
        price_payload={"frame": _make_price_frame(volatile_prices), "currency": "USD", "latest_trading_date": datetime.now(timezone.utc).strftime("%Y-%m-%d")},
    )
    assert high_rep["overall_risk_assessment"]["category"] == "High Risk"
    assert high_rep["overall_risk_assessment"]["normalized_risk_score"] >= 65.0
    assert len(high_rep["financial_risks"]["risks"]) >= 4
    assert len(high_rep["sector_and_business_risks"]["risks"]) >= 1


# ---------------------------------------------------------------------------
# 3. Missing Single Agents (Fundamental / Technical / News)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("missing_agent", ["fundamental", "technical", "news"])
def test_missing_single_agent_evaluates_remaining_pillars_honestly(missing_agent):
    svc = RiskAnalysisService()
    prices = [100.0 + (i % 4) * 1.5 for i in range(30)]
    kwargs = {
        "ticker": "MSFT",
        "market": "NASDAQ",
        "fundamental_report": None if missing_agent == "fundamental" else _healthy_fundamental(),
        "technical_report": None if missing_agent == "technical" else _technical_report("Upward Trend", "Positive"),
        "news_report": None if missing_agent == "news" else _news_report("Positive", adverse=False),
        "price_payload": {"frame": _make_price_frame(prices), "currency": "USD", "latest_trading_date": datetime.now(timezone.utc).strftime("%Y-%m-%d")},
    }
    rep = svc.analyze_stock(**kwargs)
    assert rep["overall_risk_assessment"]["category"] in {"Low Risk", "Moderate Risk", "High Risk"}
    assert rep["missing_or_outdated_info"]["completeness_score_percent"] == 75.0
    assert any(missing_agent in m["source"].lower() for m in rep["missing_or_outdated_info"]["missing_agents"])


# ---------------------------------------------------------------------------
# 4. Cross-Agent Conflicts (All 3 Canonical Conflict Examples + Non-Conflict)
# ---------------------------------------------------------------------------
def test_cross_agent_conflict_detection_cases():
    svc = RiskAnalysisService()
    prices = [100.0 + i * 0.5 for i in range(30)]
    pp = {"frame": _make_price_frame(prices), "currency": "USD", "latest_trading_date": datetime.now(timezone.utc).strftime("%Y-%m-%d")}

    # Example 1: Technical upward vs Weak/declining Fundamentals
    c1 = svc.analyze_stock("EX1", "NYSE", fundamental_report=_weak_fundamental(), technical_report=_technical_report("Upward Trend", "Positive"), news_report=_news_report("Neutral"), price_payload=pp)
    assert any(set(c["agents_involved"]) == {"Fundamental Analysis Agent", "Technical Analysis Agent"} for c in c1["conflicting_findings"]["conflicts"])

    # Example 2: Healthy Fundamentals vs Negative News
    c2 = svc.analyze_stock("EX2", "NYSE", fundamental_report=_healthy_fundamental(), technical_report=_technical_report("Mixed Signals", "Mixed"), news_report=_news_report("Negative", adverse=True), price_payload=pp)
    assert any(set(c["agents_involved"]) == {"Fundamental Analysis Agent", "News & Sentiment Agent"} for c in c2["conflicting_findings"]["conflicts"])

    # Example 3: Positive News vs Downward Technical
    c3 = svc.analyze_stock("EX3", "NYSE", fundamental_report=_healthy_fundamental(), technical_report=_technical_report("Downward Trend", "Negative"), news_report=_news_report("Positive", adverse=False), price_payload=pp)
    assert any(set(c["agents_involved"]) == {"News & Sentiment Agent", "Technical Analysis Agent"} for c in c3["conflicting_findings"]["conflicts"])

    # Non-conflict: Neutral News + Healthy Fundamentals + Upward Technical -> 0 conflicts
    nc = svc.analyze_stock("OK1", "NASDAQ", fundamental_report=_healthy_fundamental(), technical_report=_technical_report("Upward Trend", "Positive"), news_report=_news_report("Neutral", adverse=False), price_payload=pp)
    assert nc["conflicting_findings"]["conflict_count"] == 0


# ---------------------------------------------------------------------------
# 5. Outdated Research Data, Insufficient Prices, and Invalid Market Data
# ---------------------------------------------------------------------------
def test_outdated_data_insufficient_prices_and_invalid_market_data():
    svc = RiskAnalysisService()
    now = datetime.now(timezone.utc)
    stale_price_dt = (now - timedelta(days=15)).strftime("%Y-%m-%d")
    stale_tech_ts = (now - timedelta(days=12)).isoformat()
    stale_news_ts = (now - timedelta(days=14)).isoformat()
    stale_fund = _healthy_fundamental()
    stale_fund["meta"]["latest_financial_year"] = 2023
    stale_fund["meta"]["generated_at"] = (now - timedelta(days=110)).isoformat()

    stale_tech = _technical_report()
    stale_tech["meta"]["retrieval_timestamp"] = stale_tech_ts
    stale_news = _news_report("Neutral")
    stale_news["meta"]["retrieved_at"] = stale_news_ts

    prices = [100.0 + i * 0.4 for i in range(25)]
    rep = svc.analyze_stock(
        "OLD1", "NASDAQ",
        fundamental_report=stale_fund,
        technical_report=stale_tech,
        news_report=stale_news,
        price_payload={"frame": _make_price_frame(prices), "currency": "USD", "latest_trading_date": stale_price_dt},
        reference_now=now,
    )
    out_sources = {o["source"] for o in rep["missing_or_outdated_info"]["outdated_items"]}
    assert "Historical Market Data" in out_sources
    assert "Fundamental Analysis Report" in out_sources
    assert "Underlying Financial Statements" in out_sources
    assert "Technical Analysis Report" in out_sources
    assert "News & Sentiment Report" in out_sources

    # Insufficient historical price data (< 10 sessions) -> Insufficient Data
    short_rep = svc.analyze_stock(
        "SHORT", "NASDAQ",
        fundamental_report=_healthy_fundamental(),
        technical_report=_technical_report(),
        news_report=_news_report(),
        price_payload={"frame": _make_price_frame([100.0, 101.0, 99.5, 102.0]), "currency": "USD", "latest_trading_date": now.strftime("%Y-%m-%d")},
    )
    assert short_rep["overall_risk_assessment"]["category"] == "Insufficient Data"

    # Fewer than 2 analytical agents -> Insufficient Data (even with 30 days of prices)
    no_agents_rep = svc.analyze_stock(
        "EMPTY", "NASDAQ",
        price_payload={"frame": _make_price_frame(prices), "currency": "USD", "latest_trading_date": now.strftime("%Y-%m-%d")},
    )
    assert no_agents_rep["overall_risk_assessment"]["category"] == "Insufficient Data"

    # Invalid / failed market retrieval -> safe Insufficient Data without exception
    with patch("app.services.risk_analysis.get_technical_service") as mock_tech:
        mock_tech.return_value.fetch_historical_data.side_effect = LookupError("Invalid ticker XYZBAD on NASDAQ")
        invalid_rep = svc.analyze_stock("XYZBAD", "NASDAQ", fundamental_report=_healthy_fundamental(), technical_report=_technical_report())
    assert invalid_rep["overall_risk_assessment"]["category"] == "Insufficient Data"
    assert invalid_rep["historical_volatility"]["status"] == "insufficient_data"
    assert invalid_rep["maximum_drawdown"]["status"] == "insufficient_data"


# ---------------------------------------------------------------------------
# 6. Multi-Agent Research Integration + User Isolation + /api/risk/analyze
# ---------------------------------------------------------------------------
@pytest.fixture
def risk_users():
    Base.metadata.create_all(bind=engine)
    ensure_multi_agent_research_schema(engine)
    db = SessionLocal()
    try:
        out = []
        for uid, email, name in [("m6-risk-a", "m6a@example.com", "Risk User A"), ("m6-risk-b", "m6b@example.com", "Risk User B")]:
            u = db.query(User).filter(User.id == uid).first()
            if not u:
                u = User(id=uid, full_name=name, email=email, password_hash="x", auth_provider="local", is_active=True, created_at=datetime.now(timezone.utc))
                db.add(u)
                db.commit()
                db.refresh(u)
            db.query(ResearchTask).filter(ResearchTask.user_id == uid).delete(synchronize_session=False)
            db.commit()
            out.append(u)
        yield out[0], out[1]
    finally:
        db.close()


@patch("app.services.risk_analysis.get_technical_service")
@patch("app.routers.research.news_sentiment_service")
@patch("app.routers.research.get_technical_service")
@patch("app.routers.research.get_fundamental_agent")
def test_risk_research_session_order_and_user_isolation(mock_fund, mock_tech_res, mock_news, mock_tech_risk, risk_users):
    user_a, user_b = risk_users
    prices = [100.0 + (i * 0.4) - (i % 3) * 0.2 for i in range(40)]
    hist_payload = {
        "ticker": "INFY",
        "market": "NSE",
        "provider_symbol": "INFY.NS",
        "company_name": "Infosys Limited",
        "currency": "INR",
        "exchange": "NSI",
        "frame": _make_price_frame(prices),
        "retrieval_timestamp": datetime.now(timezone.utc),
    }
    mock_fund.return_value.run_analysis.return_value = _healthy_fundamental("INFY")
    mock_tech_res.return_value.analyze_stock.return_value = _technical_report("Upward Trend", "Positive", ticker="INFY")
    mock_news.analyze_stock.return_value = _news_report("Positive", adverse=False, ticker="INFY")
    mock_tech_risk.return_value.fetch_historical_data.return_value = hist_payload

    try:
        app.dependency_overrides[get_current_user] = lambda: user_a
        client_a = TestClient(app)

        # Pass risk FIRST to confirm backend sorts execution so risk runs LAST after siblings
        res = client_a.post("/api/research/start", json={
            "company_name": "Infosys Limited",
            "ticker": "INFY",
            "market": "NSE",
            "analysis_period": "1 Year",
            "agents": ["risk", "news", "fundamental", "technical"],
        })
        assert res.status_code == 201
        data = res.json()
        assert data["requested_agents"] == ["fundamental", "technical", "news", "risk"]
        assert data["status"] == "completed"
        assert data["risk_status"] == "completed"
        assert data["risk_report_available"] is True

        rep_res = client_a.get(f"/api/research/{data['id']}/report/risk")
        assert rep_res.status_code == 200
        rep = rep_res.json()
        assert rep["overall_risk_assessment"]["category"] == "Low Risk"
        assert rep["missing_or_outdated_info"]["completeness_score_percent"] == 100.0

        # /api/risk/analyze picks up User A's completed reports on INFY NSE
        direct_a = client_a.get("/api/risk/analyze", params={"ticker": "INFY", "market": "NSE", "period": "6 Months"})
        assert direct_a.status_code == 200
        assert direct_a.json()["missing_or_outdated_info"]["completeness_score_percent"] == 100.0

        # User B isolation: User B has NO completed research on INFY NSE -> Insufficient Data (cannot read User A's reports!)
        app.dependency_overrides[get_current_user] = lambda: user_b
        client_b = TestClient(app)
        assert client_b.get(f"/api/research/{data['id']}/report/risk").status_code == 404
        direct_b = client_b.get("/api/risk/analyze", params={"ticker": "INFY", "market": "NSE", "period": "6 Months"})
        assert direct_b.status_code == 200
        assert direct_b.json()["overall_risk_assessment"]["category"] == "Insufficient Data"
        assert len(direct_b.json()["missing_or_outdated_info"]["available_agents"]) == 0
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 7. Live Multi-Stock Market Risk Calculation Check (INFY NSE, AAPL NASDAQ, KO NYSE)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("ticker,market", [("INFY", "NSE"), ("AAPL", "NASDAQ"), ("KO", "NYSE")])
def test_live_market_volatility_and_drawdown_across_exchanges(ticker, market):
    svc = RiskAnalysisService()
    rep = svc.analyze_stock(
        ticker=ticker,
        market=market,
        period="6 Months",
        fundamental_report=_healthy_fundamental(),
        technical_report=_technical_report("Upward Trend", "Positive"),
        news_report=_news_report("Neutral"),
    )
    assert rep["historical_volatility"]["status"] == "ready"
    assert rep["historical_volatility"]["annualized_volatility_percent"] > 0
    assert rep["maximum_drawdown"]["status"] == "ready"
    assert rep["maximum_drawdown"]["maximum_drawdown_percent"] <= 0
    assert rep["overall_risk_assessment"]["category"] in {"Low Risk", "Moderate Risk", "High Risk"}
