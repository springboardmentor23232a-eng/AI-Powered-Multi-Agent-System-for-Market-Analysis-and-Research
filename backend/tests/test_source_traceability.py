"""
Module 5 — Task 6: Source Links & Publication Dates Validation Tests
"""

from datetime import datetime, timezone
from unittest.mock import patch

from app.agents.news_sentiment.agent import NewsSentimentAgent
from app.agents.news_sentiment.providers import NewsProviderRegistry
from app.agents.news_sentiment.source_utils import validate_source_url, normalize_publication_date
from app.shared.schemas.stock import StockOverviewResponse


class _MockNewsReg(NewsProviderRegistry):
    def __init__(self, items):
        self._items = items

    def retrieve(self, ticker: str, company_name: str, days: int = 7, limit: int = 20):
        return self._items, "mock_news"


def test_validate_source_url_allows_http_https_and_rejects_unsafe():
    assert validate_source_url("https://www.sec.gov/Archives/edgar/10q.htm") == "https://www.sec.gov/Archives/edgar/10q.htm"
    assert validate_source_url("http://example.com/news") == "http://example.com/news"
    assert validate_source_url("javascript:alert(1)") is None
    assert validate_source_url("data:text/html,<script>") is None
    assert validate_source_url("ftp://example.com/file") is None
    assert validate_source_url("not-a-valid-url") is None
    assert validate_source_url("") is None


def test_normalize_publication_date_preserves_timezone_and_handles_missing():
    assert normalize_publication_date("2026-12-05T10:30:00+05:30") == "2026-12-05T10:30:00+05:30"
    assert normalize_publication_date("2026-12-05T05:00:00Z") == "2026-12-05T05:00:00Z"
    assert normalize_publication_date(None) is None
    assert normalize_publication_date("invalid-date") is None


def test_agent_rejects_unsafe_urls_and_preserves_missing_dates():
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    raw = [
        {"title": "Unsafe Link", "url": "javascript:alert(1)", "source": "Bad", "published_at": now},
        {"title": "Valid Link Missing Date", "url": "https://example.com/valid", "source": "Reuters", "published_at": None},
    ]
    agent = NewsSentimentAgent(registry=_MockNewsReg(raw))
    mock_overview = StockOverviewResponse(ticker="AAPL", company_name="Apple Inc.", retrieved_at=now)
    with patch("app.agents.news_sentiment.agent.get_company_overview", return_value=mock_overview):
        res = agent.retrieve_financial_news("AAPL", days=7, limit=20)

    assert res.total_articles == 1
    assert res.articles[0].url == "https://example.com/valid"
    assert res.articles[0].published_at is None
