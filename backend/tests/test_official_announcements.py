"""
Module 5 — Task 2: Official Company Announcement Analysis Tests
"""

from datetime import datetime, timezone
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.agents.news_sentiment.agent import NewsSentimentAgent, classify_announcement_category
from app.agents.news_sentiment.announcement_providers import AnnouncementProviderRegistry
from app.agents.news_sentiment.providers import NewsProviderError
from app.shared.schemas.stock import StockOverviewResponse


class _MockAnnouncementRegistry(AnnouncementProviderRegistry):
    def __init__(self, items=None, provider_name="nse_india", error=None):
        self._items = items or []
        self._provider_name = provider_name
        self._error = error

    def retrieve(self, ticker: str, company_name: str, days: int = 30, limit: int = 20):
        if self._error is not None:
            raise self._error
        return self._items, self._provider_name


def _now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def test_announcement_category_classification_all_categories():
    assert classify_announcement_category("Audited Financial Results for Q4", None, "10-K") == "Financial results"
    assert classify_announcement_category("Q3 Earnings Release & Conference Call") == "Earnings announcements"
    assert classify_announcement_category("Intimation of Board Meeting") == "Board meetings"
    assert classify_announcement_category("Declaration of Interim Dividend") == "Dividends"
    assert classify_announcement_category("Scheme of Amalgamation and Merger") == "Mergers and acquisitions"
    assert classify_announcement_category("Appointment of Chief Financial Officer (CFO)") == "Management changes"
    assert classify_announcement_category("Disclosure under Regulation 30 SEBI", None, "8-K") == "Regulatory disclosures"
    assert classify_announcement_category("General Investor Presentation Update") == "Other corporate announcements"


def test_official_announcements_retrieval_dedup_and_missing_fields():
    now = _now_iso()
    raw = [
        {
            "title": "Declaration of Interim Dividend",
            "description": None,  # missing optional description handled cleanly
            "publishing_organization": "National Stock Exchange of India (NSE)",
            "published_at": now,
            "source_url": "https://www.nseindia.com/api/ann/123.pdf?ref=1",
        },
        {
            "title": "Declaration of Interim Dividend",
            "description": "Duplicate entry",
            "publishing_organization": "National Stock Exchange of India (NSE)",
            "published_at": now,
            "source_url": "https://www.nseindia.com/api/ann/123.pdf",
        },
        {
            "title": "Intimation of Board Meeting",
            "description": "Board meeting scheduled.",
            "publishing_organization": "National Stock Exchange of India (NSE)",
            "published_at": now,
            "source_url": "https://www.nseindia.com/api/ann/124.pdf",
        },
    ]

    agent = NewsSentimentAgent(announcement_registry=_MockAnnouncementRegistry(items=raw, provider_name="nse_india"))
    mock_overview = StockOverviewResponse(ticker="INFY.NS", company_name="Infosys Limited", retrieved_at=now)

    with patch("app.agents.news_sentiment.agent.get_company_overview", return_value=mock_overview):
        res = agent.retrieve_official_announcements("INFY.NS", days=30, limit=20)

    assert res.ticker == "INFY.NS"
    assert res.company_name == "Infosys Limited"
    assert res.provider_used == "nse_india"
    assert res.total_announcements == 2
    assert res.duplicates_removed == 1
    cats = {a.category for a in res.announcements}
    assert "Dividends" in cats
    assert "Board meetings" in cats


def test_api_announcements_endpoint_auth_validation_and_errors(client: TestClient):
    # Unauthenticated rejected
    assert client.get("/api/sentiment/AAPL/announcements").status_code == 401

    client.post(
        "/api/auth/register",
        json={
            "full_name": "Ann Tester",
            "email": "ann_tester@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    client.post(
        "/api/auth/login",
        json={"email": "ann_tester@example.com", "password": "Password123!"},
    )

    # Invalid ticker rejected
    assert client.get("/api/sentiment/INVALID!$/announcements").status_code == 400

    # Provider error -> 502
    with patch(
        "app.agents.news_sentiment.routes.news_agent.retrieve_official_announcements",
        side_effect=NewsProviderError("SEC EDGAR request timed out."),
    ):
        assert client.get("/api/sentiment/AAPL/announcements").status_code == 502

    # Success
    now = _now_iso()
    mock_res = {
        "task_name": "Analyze Official Company Announcements",
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "days": 30,
        "limit": 20,
        "total_announcements": 1,
        "duplicates_removed": 0,
        "provider_used": "sec_edgar",
        "retrieved_at": now,
        "announcements": [
            {
                "ticker": "AAPL",
                "company_name": "Apple Inc.",
                "title": "SEC Form 8-K: Current Report",
                "category": "Regulatory disclosures",
                "description": "Official 8-K filing.",
                "publishing_organization": "U.S. Securities and Exchange Commission (SEC EDGAR)",
                "published_at": now,
                "source_url": "https://www.sec.gov/Archives/edgar/data/320193/000032019324000001",
                "retrieved_at": now,
            }
        ],
        "message": "Retrieved 1 official announcement(s) for Apple Inc. (AAPL) via sec_edgar.",
    }
    with patch(
        "app.agents.news_sentiment.routes.news_agent.retrieve_official_announcements",
        return_value=mock_res,
    ):
        ok = client.get("/api/sentiment/AAPL/announcements?days=30&limit=20")
        assert ok.status_code == 200
        assert ok.json()["announcements"][0]["category"] == "Regulatory disclosures"
