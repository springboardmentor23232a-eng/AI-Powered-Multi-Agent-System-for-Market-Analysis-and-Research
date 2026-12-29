import json
import uuid
from datetime import datetime, timezone
from unittest.mock import patch
import httpx
import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models.research import ResearchReport, ResearchSession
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
from app.services.ai_report_generator import AIReportGenerator, LLMSectionInterpretations
from app.services.report_exporter import ReportExporter
from app.services.research_orchestrator import ResearchOrchestrator

client = TestClient(app)


VALID_LLM_DICT = {
    "company_overview_interpretation": "Reliance Industries operates across digital services, retail, and O2C segments on NSE in INR.",
    "fundamental_interpretation": "Margins and ROE remain healthy while elevated capex keeps net debt moderate relative to EBITDA.",
    "technical_interpretation": "Price trading above SMA-50 with neutral RSI-14 and positive MACD histogram signals constructive momentum.",
    "sentiment_interpretation": "Recent earnings and telecom ARPU commentary support a moderately bullish news flow alongside regulatory caution.",
    "risk_interpretation": "Historical annualized volatility and severe-stress drawdown highlight energy margin sensitivity and market beta exposure.",
    "conflicting_findings_explanation": "Valuation premiums partially offset constructive technical momentum, warranting disciplined sizing.",
    "executive_summary": "AI synthesis confirms a constructive Buy posture anchored in diversified cash generation and momentum.",
    "overall_interpretation": "Across five specialist evaluations, fundamental resilience aligns with steady technical trend support despite minor valuation conflicts.",
    "key_strengths": ["Diversified Jio and Retail EBITDA engines", "Constructive SMA-50 trend support"],
    "key_weaknesses": ["Capital intensity weighs on near-term free cash flow"],
    "opportunities": ["Telecom tariff expansion and new energy commercialization"],
    "key_risks": ["Refining margin compression in a global slowdown"],
    "recommendation_rationale": "The Buy consensus balances durable segment growth against moderate valuation multiplicity.",
    "confidence_explanation": "High data completeness and aligned fundamental-technical signals support the computed confidence score.",
}


def _mock_market_data(ticker: str = "RELIANCE.NS", currency: str = "INR") -> StockMarketData:
    price_val = 2945.50 if currency == "INR" else 224.80
    return StockMarketData(
        ticker=ticker,
        company_name="Reliance Industries Limited" if currency == "INR" else "Apple Inc.",
        market="IN" if currency == "INR" else "US",
        data_source="Yahoo Finance (yfinance)",
        analysis_period="1y",
        fetched_at="2026-12-21T10:30:00Z",
        profile=CompanyProfile(
            ticker=ticker,
            company_name="Reliance Industries Limited" if currency == "INR" else "Apple Inc.",
            sector="Energy" if currency == "INR" else "Technology",
            industry="Oil & Gas Integrated" if currency == "INR" else "Consumer Electronics",
            country="India" if currency == "INR" else "United States",
            website="https://www.ril.com" if currency == "INR" else "https://www.apple.com",
            beta=1.08,
            business_summary="Diversified enterprise with market leadership.",
        ),
        price=PriceSummary(
            current_price=price_val,
            previous_close=price_val * 0.99,
            day_change=price_val * 0.01,
            day_change_percent=1.01,
            fifty_two_week_high=price_val * 1.15,
            fifty_two_week_low=price_val * 0.80,
            market_cap=19_500_000_000_000 if currency == "INR" else 3_400_000_000_000,
            currency=currency,
        ),
        fundamentals=FundamentalMetrics(
            pe_ratio=26.4,
            forward_pe=23.1,
            price_to_book=2.4,
            return_on_equity=0.145,
            profit_margins=0.112,
            operating_margins=0.168,
            gross_margins=0.34,
            debt_to_equity=42.5,
            current_ratio=1.18,
            free_cash_flow=420_000_000_000 if currency == "INR" else 95_000_000_000,
            total_cash=1_100_000_000_000 if currency == "INR" else 65_000_000_000,
            total_debt=2_800_000_000_000 if currency == "INR" else 100_000_000_000,
            total_revenue=9_100_000_000_000 if currency == "INR" else 390_000_000_000,
            ebitda=1_650_000_000_000 if currency == "INR" else 135_000_000_000,
            dividend_yield=0.004,
            eps=111.5,
            book_value=1227.3,
        ),
        financial_statements=FinancialStatementsData(
            currency=currency,
            income_statement=[
                {"period": "2026-03-31", "total_revenue": 9_100_000_000_000, "net_income": 790_000_000_000},
                {"period": "2025-03-31", "total_revenue": 8_400_000_000_000, "net_income": 710_000_000_000},
            ],
            balance_sheet=[
                {"period": "2026-03-31", "total_assets": 17_000_000_000_000, "total_debt": 2_800_000_000_000, "stockholders_equity": 7_900_000_000_000}
            ],
            cash_flow=[
                {"period": "2026-03-31", "operating_cash_flow": 1_300_000_000_000, "free_cash_flow": 420_000_000_000}
            ],
        ),
        technicals=TechnicalIndicators(
            sma_50=price_val * 0.96,
            sma_200=price_val * 0.90,
            ema_12=price_val * 0.985,
            ema_20=price_val * 0.975,
            ema_26=price_val * 0.97,
            ema_50=price_val * 0.96,
            rsi_14=57.8,
            macd_line=18.4,
            macd_signal=14.2,
            macd_histogram=4.2,
            annualized_volatility_pct=21.5,
            price_change_30d_pct=4.2,
            price_change_90d_pct=9.1,
            trend_signal="BULLISH",
            support_level=price_val * 0.93,
            resistance_level=price_val * 1.08,
            history_bars_analyzed=250,
            detected_conditions=["GOLDEN_CROSS", "BULLISH_MACD_CROSSOVER"],
            ohlcv_history=[
                {"date": "2026-12-19", "open": price_val * 0.98, "high": price_val, "low": price_val * 0.97, "close": price_val * 0.99, "volume": 4500000},
                {"date": "2026-12-20", "open": price_val * 0.99, "high": price_val * 1.01, "low": price_val * 0.98, "close": price_val, "volume": 5100000},
            ],
        ),
        news=[
            NewsArticle(
                title="Reliance posts steady retail and digital margin expansion",
                summary="Consolidated EBITDA rose led by Jio subscriber additions and retail footprint gains.",
                publisher="Economic Times",
                link="https://economictimes.indiatimes.com/reliance-earnings",
                published_at="2026-12-20T09:15:00Z",
                source_type="NEWS",
                event_category="EARNINGS",
                sentiment="BULLISH",
            ),
            NewsArticle(
                title="Refining crack spreads face temporary regulatory tax review",
                summary="Analysts note windfall levy adjustments could trim near-term downstream upside.",
                publisher="LiveMint",
                link=None,
                published_at="2026-12-19T14:00:00Z",
                source_type="REGULATORY",
                event_category="REGULATORY",
                sentiment="BEARISH",
            ),
        ],
        data_quality=DataQualityReport(
            is_valid=True,
            missing_fields=["forward_eps"],
            validation_warnings=[],
            duplicate_dates_removed=0,
            invalid_rows_removed=0,
        ),
        has_full_data=True,
    )


def _register_and_login(prefix: str):
    run_id = uuid.uuid4().hex[:8]
    email = f"{prefix}_{run_id}@fincrew.com"
    pwd = "StrongPass@2026"
    reg = client.post(
        "/api/auth/register",
        json={"full_name": f"Tester {prefix}", "email": email, "password": pwd, "confirm_password": pwd},
    )
    assert reg.status_code == 201
    login = client.post("/api/auth/login", json={"email": email, "password": pwd})
    assert login.status_code == 200
    return email, {"Authorization": f"Bearer {login.json()['access_token']}"}


def _cleanup_users(emails):
    db = SessionLocal()
    try:
        for email in emails:
            user = db.query(User).filter(User.email == email).first()
            if user:
                sessions = db.query(ResearchSession).filter(ResearchSession.user_id == user.id).all()
                for sess in sessions:
                    db.query(ResearchReport).filter(ResearchReport.session_id == sess.id).delete()
                db.query(ResearchSession).filter(ResearchSession.user_id == user.id).delete()
                db.delete(user)
        db.commit()
    finally:
        db.close()


# ==============================================================================
# TEST 1–9: Structured Sections A–G, Provenance Separation & Immutability
# ==============================================================================
def test_module8_sections_provenance_separation_and_immutability():
    # Test adversarial LLM output attempting extra fields or altered text does NOT mutate quantitative metrics
    adversarial_payload = dict(VALID_LLM_DICT)
    adversarial_payload["recommendation"] = "STRONG_SELL"
    adversarial_payload["current_price"] = 1.00
    adversarial_payload["pe_ratio"] = 999.0

    result = AIReportGenerator.generate(
        ticker="RELIANCE.NS",
        company_name="Reliance Industries Limited",
        market="IN",
        currency="INR",
        exchange="NSE",
        analysis_period="1y",
        current_price=2945.50,
        target_price=3240.00,
        recommendation="BUY",
        confidence_score=0.81,
        executive_summary_facts="1. Market Research: Energy leader.\n2. Fundamentals: Sound balance sheet.",
        fundamental_data={
            "valuation_status": "FAIRLY_VALUED",
            "financial_health_score": 82,
            "profitability_grade": "A",
            "solvency_risk": "LOW",
            "supporting_data": {"pe_ratio": 26.4, "price_to_book": 2.4, "return_on_equity": 0.145, "total_revenue": 9100000000000},
            "key_findings": ["Strong EBITDA"],
            "warnings_and_limitations": [],
        },
        market_research_data={
            "sector": "Energy",
            "industry": "Oil & Gas Integrated",
            "market_cap_category": "Mega Cap",
            "confidence_level": 0.85,
            "supporting_data": {"country": "India", "market_cap": 19500000000000, "beta": 1.08},
            "key_findings": ["Market leadership"],
        },
        technical_data={
            "trend_direction": "BULLISH",
            "momentum_state": "NEUTRAL",
            "key_support": 2739.3,
            "key_resistance": 3181.1,
            "supporting_data": {"rsi_14": 57.8, "sma_50": 2827.6, "ema_12": 2901.3, "macd_line": 18.4, "annualized_volatility_pct": 21.5},
            "key_findings": ["Above SMA-50"],
        },
        sentiment_data={
            "sentiment_label": "MODERATELY_BULLISH",
            "sentiment_score": 0.42,
            "news_sample_size": 2,
            "conflicting_news_detected": True,
            "positive_catalysts": ["Jio ARPU"],
            "negative_concerns": ["Windfall levy review"],
            "articles": [
                {
                    "title": "Reliance earnings gain",
                    "summary": "Consolidated profit beat estimates.",
                    "publisher": "Economic Times",
                    "link": "https://economictimes.indiatimes.com/reliance-earnings",
                    "published_at": "2026-12-20T09:15:00Z",
                    "sentiment": "BULLISH",
                }
            ],
            "warnings_and_limitations": [],
        },
        risk_data={
            "risk_level": "MEDIUM",
            "risk_score": 5.2,
            "conflicting_findings": [{"type": "SENTIMENT_MIXED", "summary": "Mixed policy headlines", "explanation": "Bullish earnings vs regulatory review"}],
            "scenarios": {"base_case": {"expected_move": "+8%"}, "bear_case": {"expected_move": "-14%"}, "severe_stress_case": {"expected_move": "-28%"}},
            "supporting_data": {"annualized_volatility_pct": 21.5, "max_drawdown_pct": -16.4},
            "primary_risk_factors": ["Margin cyclicality"],
            "data_limitations": ["Provider field forward_eps missing."],
        },
        supervisor_data={
            "agent_status": {"fundamental": "COMPLETED", "technical": "COMPLETED"},
            "data_quality": {"missing_fields": ["forward_eps"], "validation_warnings": []},
            "detected_conflicts": [
                {"type": "SIGNAL_DIVERGENCE", "severity": "MODERATE", "summary": "Valuation premium vs bullish momentum", "explanation": "P/E 26.4x tempers breakout chase."}
            ],
        },
        data_source="Yahoo Finance (yfinance)",
        data_fetched_at="2026-12-21T10:30:00Z",
        llm_caller=lambda sys_p, usr_p, cfg: json.dumps(adversarial_payload),
    )

    assert result["ai_status"] == "COMPLETED"
    assert result["schema_version"] == "module8.v1"
    assert result["data_fetched_at"] == "2026-12-21T10:30:00Z"

    sections = result["report_sections"]
    assert set(sections.keys()) == {
        "A_company_overview",
        "B_fundamental_analysis",
        "C_technical_analysis",
        "D_news_and_sentiment",
        "E_risk_assessment",
        "F_conflicting_findings",
        "G_final_ai_interpretation",
    }

    # Verify strict 3-way provenance separation per section & immutability
    sec_a = sections["A_company_overview"]
    assert sec_a["factual_data"]["current_price"] == 2945.50
    assert sec_a["factual_data"]["exchange"] == "NSE"
    assert sec_a["factual_data"]["currency"] == "INR"
    assert sec_a["factual_data"]["data_fetched_at"] == "2026-12-21T10:30:00Z"
    assert "Reliance Industries" in sec_a["ai_interpretation"]

    sec_b = sections["B_fundamental_analysis"]
    assert sec_b["calculated_metrics"]["pe_ratio"] == 26.4  # NOT overwritten by 999.0!
    assert sec_b["ai_interpretation"] == VALID_LLM_DICT["fundamental_interpretation"]

    sec_c = sections["C_technical_analysis"]
    assert sec_c["calculated_metrics"]["rsi_14"] == 57.8
    assert sec_c["calculated_metrics"]["ema_12"] == 2901.3
    assert sec_c["calculated_metrics"]["macd_line"] == 18.4

    sec_d = sections["D_news_and_sentiment"]
    assert sec_d["factual_data"]["articles"][0]["url"] == "https://economictimes.indiatimes.com/reliance-earnings"
    assert sec_d["factual_data"]["articles"][0]["published_at"] == "2026-12-20T09:15:00Z"

    sec_e = sections["E_risk_assessment"]
    assert sec_e["calculated_metrics"]["risk_score"] == 5.2
    assert sec_e["calculated_metrics"]["max_drawdown_pct"] == -16.4

    sec_f = sections["F_conflicting_findings"]
    assert len(sec_f["factual_data"]["conflicts"]) == 1
    assert sec_f["ai_interpretation"] == VALID_LLM_DICT["conflicting_findings_explanation"]

    sec_g = sections["G_final_ai_interpretation"]
    assert sec_g["calculated_metrics"]["consensus_recommendation"] == "BUY"  # NOT overwritten by STRONG_SELL!
    assert sec_g["calculated_metrics"]["confidence_score"] == 0.81
    assert sec_g["calculated_metrics"]["target_price"] == 3240.00
    assert sec_g["ai_interpretation"]["key_strengths"] == VALID_LLM_DICT["key_strengths"]

    assert len(result["supporting_sources"]) == 1
    assert any("forward_eps" in item for item in result["data_limitations_and_uncertainty"])
    assert any("1y" in item for item in result["data_limitations_and_uncertainty"])


# ==============================================================================
# TEST 10 & 11: LLM Schema Validation, Timeouts & Unconfigured Key Handling
# ==============================================================================
def test_module8_schema_validation_and_provider_failures(monkeypatch):
    # Invalid / incomplete schema rejected by Pydantic
    with pytest.raises(Exception):
        LLMSectionInterpretations.model_validate({"executive_summary": "too short"})

    # 1. Timeout handling -> ai_status == FAILED, deterministic evidence preserved, NO fake AI text
    def timeout_caller(sys_p, usr_p, cfg):
        raise httpx.ReadTimeout("Simulated LLM provider timeout")

    res_timeout = AIReportGenerator.generate(
        ticker="AAPL",
        company_name="Apple Inc.",
        market="US",
        currency="USD",
        exchange="NASDAQ",
        analysis_period="1y",
        current_price=224.80,
        target_price=250.0,
        recommendation="BUY",
        confidence_score=0.80,
        executive_summary_facts="1. Tech leader.",
        fundamental_data={},
        market_research_data={},
        technical_data={},
        sentiment_data={},
        risk_data={},
        supervisor_data={},
        data_source="Yahoo Finance (yfinance)",
        data_fetched_at="2026-12-21T10:30:00Z",
        llm_caller=timeout_caller,
    )
    assert res_timeout["ai_status"] == "FAILED"
    assert "timed out" in (res_timeout["ai_error"] or "").lower()
    assert res_timeout["report_sections"]["G_final_ai_interpretation"]["ai_interpretation"] is None
    assert res_timeout["report_sections"]["A_company_overview"]["factual_data"]["currency"] == "USD"

    # 2. Malformed / invalid JSON output -> ai_status == FAILED
    res_bad_json = AIReportGenerator.generate(
        ticker="AAPL",
        company_name="Apple Inc.",
        market="US",
        currency="USD",
        exchange="NASDAQ",
        analysis_period="1y",
        current_price=224.80,
        target_price=250.0,
        recommendation="BUY",
        confidence_score=0.80,
        executive_summary_facts="1. Tech leader.",
        fundamental_data={},
        market_research_data={},
        technical_data={},
        sentiment_data={},
        risk_data={},
        supervisor_data={},
        data_source="Yahoo Finance (yfinance)",
        data_fetched_at="2026-12-21T10:30:00Z",
        llm_caller=lambda s, u, c: "Not valid JSON at all",
    )
    assert res_bad_json["ai_status"] == "FAILED"
    assert res_bad_json["report_sections"]["G_final_ai_interpretation"]["ai_interpretation"] is None

    # 3. Real missing credentials check (honest UNAVAILABLE state)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with patch("app.services.ai_report_generator.settings.LLM_API_KEY", None), \
         patch("app.services.ai_report_generator.settings.OPENAI_API_KEY", None):
        res_unavail = AIReportGenerator.generate(
            ticker="AAPL",
            company_name="Apple Inc.",
            market="US",
            currency="USD",
            exchange="NASDAQ",
            analysis_period="1y",
            current_price=224.80,
            target_price=250.0,
            recommendation="BUY",
            confidence_score=0.80,
            executive_summary_facts="1. Tech leader.",
            fundamental_data={},
            market_research_data={},
            technical_data={},
            sentiment_data={},
            risk_data={},
            supervisor_data={},
            data_source="Yahoo Finance (yfinance)",
            data_fetched_at="2026-12-21T10:30:00Z",
        )
        assert res_unavail["ai_status"] == "UNAVAILABLE"
        assert "no API key configured" in (res_unavail["ai_error"] or "")
        assert res_unavail["report_sections"]["G_final_ai_interpretation"]["ai_interpretation"] is None


# ==============================================================================
# TEST 12–16: Orchestrator E2E Persistence, Duplicate Guard, Exports & Ownership
# ==============================================================================
def test_module8_orchestrator_api_exports_and_ownership():
    email_a, headers_a = _register_and_login("m8_owner")
    email_b, headers_b = _register_and_login("m8_other")

    try:
        # Run full ResearchOrchestrator with mocked yfinance data & mocked LLM caller
        db = SessionLocal()
        try:
            user_a = db.query(User).filter(User.email == email_a).first()
            sess = ResearchSession(
                user_id=user_a.id,
                ticker="RELIANCE.NS",
                company_name="Reliance Industries Limited",
                status="PENDING",
                analysis_period="1y",
            )
            db.add(sess)
            db.commit()
            db.refresh(sess)
            session_id = sess.id

            mock_mkt = _mock_market_data("RELIANCE.NS", "INR")
            orchestrator = ResearchOrchestrator(
                market_data_service=lambda *args, **kwargs: mock_mkt,
                llm_caller=lambda s, u, c: json.dumps(VALID_LLM_DICT),
            )
            orchestrator.run(session_id=session_id, db=db)

            # Create a second PENDING session to verify generate blocks incomplete sessions
            pending_sess = ResearchSession(
                user_id=user_a.id,
                ticker="AAPL",
                company_name="Apple Inc.",
                status="PENDING",
                analysis_period="1y",
            )
            db.add(pending_sess)
            db.commit()
            db.refresh(pending_sess)
            pending_id = pending_sess.id
        finally:
            db.close()

        # Verify GET /report returns persisted ai_report_data
        rep_res = client.get(f"/api/research/sessions/{session_id}/report", headers=headers_a)
        assert rep_res.status_code == 200
        rep_json = rep_res.json()
        assert rep_json["ai_report_data"]["ai_status"] == "COMPLETED"
        assert rep_json["ai_report_data"]["report_sections"]["G_final_ai_interpretation"]["ai_interpretation"]["executive_summary"] == VALID_LLM_DICT["executive_summary"]

        # Verify blocking PENDING session on /report/generate
        pend_gen = client.post(f"/api/research/sessions/{pending_id}/report/generate", headers=headers_a)
        assert pend_gen.status_code == 400

        # Verify duplicate-avoidance when regenerate=False (LLM caller NOT invoked again)
        with patch("app.routers.research.AIReportGenerator.generate") as mock_gen:
            dup_res = client.post(
                f"/api/research/sessions/{session_id}/report/generate",
                json={"regenerate": False},
                headers=headers_a,
            )
            assert dup_res.status_code == 200
            mock_gen.assert_not_called()

        # Verify explicit regenerate=True invokes AIReportGenerator.generate
        updated_dict = dict(VALID_LLM_DICT)
        updated_dict["executive_summary"] = "Regenerated AI narrative summary after explicit request."
        with patch("app.services.ai_report_generator.default_http_llm_caller", return_value=json.dumps(updated_dict)), \
             patch("app.services.ai_report_generator.settings.LLM_API_KEY", "sk-test-mocked-key"):
            regen_res = client.post(
                f"/api/research/sessions/{session_id}/report/generate",
                json={"regenerate": True},
                headers=headers_a,
            )
            assert regen_res.status_code == 200
            assert regen_res.json()["ai_report_data"]["report_sections"]["G_final_ai_interpretation"]["ai_interpretation"]["executive_summary"] == updated_dict["executive_summary"]

        # Verify User Isolation (403 for User B on report, generate, and exports)
        assert client.get(f"/api/research/sessions/{session_id}/report", headers=headers_b).status_code == 403
        assert client.post(f"/api/research/sessions/{session_id}/report/generate", headers=headers_b).status_code == 403
        assert client.get(f"/api/research/sessions/{session_id}/export?format=pdf", headers=headers_b).status_code == 403

        # Verify PDF Export Completeness & Valid Bytes
        pdf_res = client.get(f"/api/research/sessions/{session_id}/export?format=pdf", headers=headers_a)
        assert pdf_res.status_code == 200
        assert pdf_res.content.startswith(b"%PDF")
        assert len(pdf_res.content) > 2500

        # Verify Markdown Export Completeness (all 7 sections, provenance labels, clickable links, timestamps, limitations)
        md_res = client.get(f"/api/research/sessions/{session_id}/export?format=markdown", headers=headers_a)
        assert md_res.status_code == 200
        md_text = md_res.text
        for expected_fragment in [
            "A. Company Overview",
            "B. Fundamental Analysis",
            "C. Technical Analysis",
            "D. News and Sentiment Summary",
            "E. Risk Assessment",
            "F. Conflicting Findings",
            "G. Final AI Research Interpretation",
            "[FACTUAL DATA]",
            "[CALCULATED METRICS]",
            "[AI-GENERATED INTERPRETATION]",
            "Supporting Sources & Timestamps",
            "Data Limitations & Uncertainty",
            "https://economictimes.indiatimes.com/reliance-earnings",
            "2026-12-20T09:15:00Z",
            "Regenerated AI narrative summary after explicit request.",
        ]:
            assert expected_fragment in md_text, f"Missing in Markdown export: {expected_fragment}"

        # Verify HTML & JSON Export Compatibility
        html_res = client.get(f"/api/research/sessions/{session_id}/export?format=html", headers=headers_a)
        assert html_res.status_code == 200
        assert "AI-Generated Interpretation" in html_res.text
        assert "A. Company Overview" in html_res.text

        json_res = client.get(f"/api/research/sessions/{session_id}/export?format=json", headers=headers_a)
        assert json_res.status_code == 200
        exported_json = json_res.json()
        assert "module8_sections" in exported_json
        assert "specialist_analyses" in exported_json
        assert exported_json["metadata"]["currency"] == "INR"
    finally:
        _cleanup_users([email_a, email_b])
