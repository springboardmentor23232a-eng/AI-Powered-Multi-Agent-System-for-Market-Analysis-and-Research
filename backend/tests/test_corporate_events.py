"""
Module 5 — Task 3: Corporate Event Summarization Tests
"""

from datetime import datetime, timezone
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.agents.news_sentiment.agent import NewsSentimentAgent
from app.agents.news_sentiment.schemas import (
    FinancialNewsResponse,
    NewsArticleItem,
    OfficialAnnouncementsResponse,
    OfficialAnnouncementItem,
)


def _now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def test_corporate_event_extraction_dedup_and_facts():
    now = _now_iso()
    ann_res = OfficialAnnouncementsResponse(
        ticker="AAPL",
        company_name="Apple Inc.",
        days=30,
        limit=20,
        total_announcements=1,
        duplicates_removed=0,
        provider_used="sec_edgar",
        retrieved_at=now,
        announcements=[
            OfficialAnnouncementItem(
                ticker="AAPL",
                company_name="Apple Inc.",
                title="SEC Form 10-Q: Quarterly Financial Results",
                category="Financial results",
                description="Quarterly revenue reached $94.9 billion on October 31, 2026.",
                publishing_organization="SEC EDGAR",
                published_at=now,
                source_url="https://www.sec.gov/Archives/edgar/data/320193/10q",
                retrieved_at=now,
            )
        ],
    )
    news_res = FinancialNewsResponse(
        ticker="AAPL",
        company_name="Apple Inc.",
        days=30,
        limit=20,
        total_articles=2,
        duplicates_removed=0,
        provider_used="finnhub",
        retrieved_at=now,
        articles=[
            NewsArticleItem(
                ticker="AAPL",
                company_name="Apple Inc.",
                title="SEC Form 10-Q: Quarterly Financial Results",  # duplicate of official announcement
                summary="Duplicate news coverage.",
                source="Reuters",
                url="https://example.com/dup",
                published_at=now,
                retrieved_at=now,
            ),
            NewsArticleItem(
                ticker="AAPL",
                company_name="Apple Inc.",
                title="Apple Announces New Factory Expansion",
                summary=None,  # missing summary & figures
                source="Bloomberg",
                url="https://example.com/expansion",
                published_at=now,
                retrieved_at=now,
            ),
        ],
    )

    agent = NewsSentimentAgent()
    with (
        patch.object(agent, "retrieve_official_announcements", return_value=ann_res),
        patch.object(agent, "retrieve_financial_news", return_value=news_res),
    ):
        res = agent.summarize_corporate_events("AAPL", days=30, limit=20)

    assert res.ticker == "AAPL"
    assert res.total_events == 2
    assert res.duplicates_merged == 1

    ev1 = res.events[0]
    assert ev1.source_type == "official_announcement"
    assert ev1.event_date == "October 31, 2026"
    assert any("$94.9 billion" in f for f in ev1.key_facts)

    ev2 = res.events[1]
    assert ev2.source_type == "financial_news"
    assert ev2.event_date is None
    assert "No explicit financial figures" in ev2.key_facts[0]


def test_api_events_endpoint_auth_and_validation(client: TestClient):
    assert client.get("/api/sentiment/AAPL/events").status_code == 401

    client.post(
        "/api/auth/register",
        json={
            "full_name": "Event Tester",
            "email": "event_tester@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    client.post(
        "/api/auth/login",
        json={"email": "event_tester@example.com", "password": "Password123!"},
    )

    assert client.get("/api/sentiment/INVALID!$/events").status_code == 400

    now = _now_iso()
    mock_res = {
        "task_name": "Summarize Important Corporate Events",
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "days": 30,
        "limit": 20,
        "total_events": 1,
        "duplicates_merged": 0,
        "retrieved_at": now,
        "events": [
            {
                "event_title": "Declaration of Interim Dividend",
                "ticker": "AAPL",
                "company_name": "Apple Inc.",
                "category": "Dividends",
                "summary": "Official filing/announcement: Declaration of Interim Dividend",
                "key_facts": ["No explicit financial figures stated in source excerpt."],
                "event_date": None,
                "publication_date": now,
                "source_url": "https://www.sec.gov/Archives/edgar/data/320193/div",
                "source_type": "official_announcement",
                "evidence_status": "official_source_attributed",
            }
        ],
        "message": "Summarized 1 corporate event(s) for Apple Inc. (AAPL).",
    }
    with patch("app.agents.news_sentiment.routes.news_agent.summarize_corporate_events", return_value=mock_res):
        ok = client.get("/api/sentiment/AAPL/events?days=30&limit=20")
        assert ok.status_code == 200
        assert ok.json()["events"][0]["category"] == "Dividends"
