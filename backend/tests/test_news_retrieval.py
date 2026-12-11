"""
Module 5 — Task 1: Financial News Retrieval Tests
"""

from datetime import datetime, timezone
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.agents.news_sentiment.agent import NewsSentimentAgent
from app.agents.news_sentiment.providers import NewsProviderError, NewsProviderRegistry
from app.shared.schemas.stock import StockOverviewResponse


class _MockRegistry(NewsProviderRegistry):
    def __init__(self, items=None, provider_name="mock_provider", error=None):
        self._items = items or []
        self._provider_name = provider_name
        self._error = error

    def retrieve(self, ticker: str, company_name: str, days: int = 7, limit: int = 20):
        if self._error is not None:
            raise self._error
        return self._items, self._provider_name


def _now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def test_news_retrieval_success_and_deduplication():
    now = _now_iso()
    raw = [
        {
            "title": "Apple Launches New AI Chip",
            "summary": "Apple announced next-gen silicon.",
            "source": "Reuters",
            "url": "https://example.com/apple-chip?utm_source=test",
            "published_at": now,
        },
        {
            "title": "Apple Launches New AI Chip",
            "summary": "Duplicate by URL & title.",
            "source": "Reuters",
            "url": "https://example.com/apple-chip",
            "published_at": now,
        },
        {
            "title": "Apple Expands Services Revenue",
            "summary": None,
            "source": "Bloomberg",
            "url": "https://example.com/apple-services",
            "published_at": now,
        },
    ]
    agent = NewsSentimentAgent(registry=_MockRegistry(items=raw, provider_name="finnhub"))
    mock_overview = StockOverviewResponse(ticker="AAPL", company_name="Apple Inc.", retrieved_at=now)

    with patch("app.agents.news_sentiment.agent.get_company_overview", return_value=mock_overview):
        res = agent.retrieve_financial_news("aapl", days=7, limit=20)

    assert res.ticker == "AAPL"
    assert res.company_name == "Apple Inc."
    assert res.provider_used == "finnhub"
    assert res.total_articles == 2
    assert res.duplicates_removed == 1
    assert res.articles[0].retrieved_at
    assert res.articles[0].url.startswith("https://")


def test_news_retrieval_empty_results():
    agent = NewsSentimentAgent(registry=_MockRegistry(items=[], provider_name="yfinance"))
    mock_overview = StockOverviewResponse(ticker="INFY.NS", company_name="Infosys Limited", retrieved_at=_now_iso())

    with patch("app.agents.news_sentiment.agent.get_company_overview", return_value=mock_overview):
        res = agent.retrieve_financial_news("INFY.NS", days=7, limit=10)

    assert res.total_articles == 0
    assert res.articles == []
    assert "No recent financial news" in (res.message or "")


def test_api_news_endpoint_authenticated_and_errors(client: TestClient):
    # Unauthenticated rejected
    unauth = client.get("/api/sentiment/AAPL/news")
    assert unauth.status_code == 401

    # Register & login
    client.post(
        "/api/auth/register",
        json={
            "full_name": "News Tester",
            "email": "news_tester@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    client.post(
        "/api/auth/login",
        json={"email": "news_tester@example.com", "password": "Password123!"},
    )

    # Invalid ticker rejected
    bad_ticker = client.get("/api/sentiment/INVALID!$/news")
    assert bad_ticker.status_code == 400

    # Provider timeout / error -> 502
    with patch(
        "app.agents.news_sentiment.routes.news_agent.retrieve_financial_news",
        side_effect=NewsProviderError("Finnhub request timed out after 10.0s."),
    ):
        err_res = client.get("/api/sentiment/AAPL/news?days=7&limit=10")
        assert err_res.status_code == 502

    # Successful API response
    now = _now_iso()
    mock_payload = {
        "task_name": "Retrieve Recent Financial News from Permitted Sources",
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "days": 7,
        "limit": 10,
        "total_articles": 1,
        "duplicates_removed": 0,
        "provider_used": "yfinance",
        "retrieved_at": now,
        "articles": [
            {
                "ticker": "AAPL",
                "company_name": "Apple Inc.",
                "title": "Apple Q4 Update",
                "summary": "Quarterly update summary.",
                "source": "Yahoo Finance",
                "url": "https://finance.yahoo.com/news/apple-q4",
                "published_at": now,
                "retrieved_at": now,
            }
        ],
        "message": "Retrieved 1 financial news article(s) for Apple Inc. (AAPL) via yfinance.",
    }
    with patch(
        "app.agents.news_sentiment.routes.news_agent.retrieve_financial_news",
        return_value=mock_payload,
    ):
        ok_res = client.get("/api/sentiment/AAPL/news?days=7&limit=10")
        assert ok_res.status_code == 200
        body = ok_res.json()
        assert body["ticker"] == "AAPL"
        assert body["total_articles"] == 1
        assert body["articles"][0]["title"] == "Apple Q4 Update"
