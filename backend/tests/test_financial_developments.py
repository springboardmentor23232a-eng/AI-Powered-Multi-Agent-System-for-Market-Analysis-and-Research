"""
Module 5 — Task 4: Important Financial Developments Tests
"""

from datetime import datetime, timezone
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.agents.news_sentiment.agent import NewsSentimentAgent
from app.agents.news_sentiment.schemas import CorporateEventsResponse, CorporateEventItem


def _now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def test_financial_developments_classification_importance_and_impact():
    now = _now_iso()
    events_res = CorporateEventsResponse(
        ticker="AAPL",
        company_name="Apple Inc.",
        days=30,
        limit=20,
        total_events=3,
        duplicates_merged=1,
        retrieved_at=now,
        events=[
            CorporateEventItem(
                event_title="Q4 Earnings Beat Expectations with Record Revenue Growth",
                ticker="AAPL",
                company_name="Apple Inc.",
                category="Earnings and financial results",
                summary="Official filing/announcement: Revenue grew 12% to $94.9 billion.",
                key_facts=["Mentioned figure: 12%", "Mentioned figure: $94.9 billion"],
                event_date="October 31, 2026",
                publication_date=now,
                source_url="https://www.sec.gov/10q",
                source_type="official_announcement",
                evidence_status="official_source_attributed",
            ),
            CorporateEventItem(
                event_title="SEC Regulatory Investigation Penalty Announced",
                ticker="AAPL",
                company_name="Apple Inc.",
                category="Regulatory developments",
                summary="Reported by financial news: Regulator issued a fine.",
                key_facts=["No explicit financial figures stated in source excerpt."],
                event_date=None,
                publication_date=now,
                source_url="https://example.com/reg-fine",
                source_type="financial_news",
                evidence_status="news_reported_unverified",
            ),
            CorporateEventItem(
                event_title="Annual Investor Day Presentation",
                ticker="AAPL",
                company_name="Apple Inc.",
                category="Other significant corporate events",
                summary="Reported by financial news: Annual Investor Day Presentation",
                key_facts=["No explicit financial figures stated in source excerpt."],
                event_date=None,
                publication_date=now,
                source_url="https://example.com/inv-day",
                source_type="financial_news",
                evidence_status="news_reported_unverified",
            ),
        ],
    )

    agent = NewsSentimentAgent()
    with patch.object(agent, "summarize_corporate_events", return_value=events_res):
        res = agent.identify_financial_developments("AAPL", days=30, limit=20)

    assert res.ticker == "AAPL"
    assert res.total_developments == 3
    assert res.duplicates_merged == 1

    d_earn = res.developments[0]
    assert d_earn.importance_level == "High"
    assert d_earn.impact_direction == "Positive"

    d_reg = res.developments[1]
    assert d_reg.importance_level == "High"
    assert d_reg.impact_direction == "Negative"

    d_other = res.developments[2]
    assert d_other.importance_level == "Low"
    assert d_other.impact_direction == "Unclear"


def test_api_developments_endpoint_auth_and_validation(client: TestClient):
    assert client.get("/api/sentiment/AAPL/developments").status_code == 401

    client.post(
        "/api/auth/register",
        json={
            "full_name": "Dev Tester",
            "email": "dev_tester@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    client.post(
        "/api/auth/login",
        json={"email": "dev_tester@example.com", "password": "Password123!"},
    )

    assert client.get("/api/sentiment/INVALID!$/developments").status_code == 400

    now = _now_iso()
    mock_res = {
        "task_name": "Identify Important Financial Developments",
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "days": 30,
        "limit": 20,
        "total_developments": 1,
        "duplicates_merged": 0,
        "retrieved_at": now,
        "developments": [
            {
                "development_title": "Acquisition of AI Startup",
                "ticker": "AAPL",
                "company_name": "Apple Inc.",
                "category": "Mergers and acquisitions",
                "description": "Official filing/announcement: Acquisition of AI Startup",
                "key_facts": ["No explicit financial figures stated in source excerpt."],
                "event_date": None,
                "publication_date": now,
                "potential_financial_impact": "Insufficient evidence in source excerpt to quantify financial impact.",
                "impact_direction": "Unclear",
                "importance_level": "High",
                "importance_rule": "High importance: 'Mergers and acquisitions' is a material financial category.",
                "source_url": "https://www.sec.gov/8k",
                "source_type": "official_announcement",
                "classification_evidence": "No explicit directional financial cues found in source excerpt.",
            }
        ],
        "message": "Identified 1 financial development(s) for Apple Inc. (AAPL).",
    }
    with patch("app.agents.news_sentiment.routes.news_agent.identify_financial_developments", return_value=mock_res):
        ok = client.get("/api/sentiment/AAPL/developments?days=30&limit=20")
        assert ok.status_code == 200
        assert ok.json()["developments"][0]["importance_level"] == "High"
