"""
Module 5 — Task 5: News Sentiment Classification Tests
"""

from datetime import datetime, timezone
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.agents.news_sentiment.agent import NewsSentimentAgent
from app.agents.news_sentiment.sentiment_engine import score_financial_text
from app.agents.news_sentiment.schemas import (
    FinancialNewsResponse,
    NewsArticleItem,
    OfficialAnnouncementsResponse,
    OfficialAnnouncementItem,
)


def _now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def test_sentiment_scoring_positive_negative_neutral_and_ambiguous():
    lbl_pos, sc_pos, conf_pos, low_pos, _, ev_pos = score_financial_text(
        "Apple Reports Record Profit Growth and Earnings Beat",
        "Strong expansion in services.",
    )
    assert lbl_pos == "Positive"
    assert sc_pos > 0.10
    assert 0.0 <= conf_pos <= 1.0
    assert low_pos is False
    assert len(ev_pos) > 0

    lbl_neg, sc_neg, conf_neg, _, _, _ = score_financial_text(
        "Company Faces Regulatory Penalty and Revenue Decline",
        "Investigation leads to fine.",
    )
    assert lbl_neg == "Negative"
    assert sc_neg < -0.10

    lbl_neu, sc_neu, _, low_neu, _, _ = score_financial_text("", None)
    assert lbl_neu == "Neutral"
    assert sc_neu == 0.0
    assert low_neu is True


def test_agent_classify_news_sentiment():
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
                title="Annual Report Filed",
                category="Financial results",
                description=None,
                publishing_organization="SEC EDGAR",
                published_at=now,
                source_url="https://www.sec.gov/10k",
                retrieved_at=now,
            )
        ],
    )
    news_res = FinancialNewsResponse(
        ticker="AAPL",
        company_name="Apple Inc.",
        days=30,
        limit=20,
        total_articles=1,
        duplicates_removed=0,
        provider_used="finnhub",
        retrieved_at=now,
        articles=[
            NewsArticleItem(
                ticker="AAPL",
                company_name="Apple Inc.",
                title="Apple Profit Surge Beats Estimates",
                summary="Record growth.",
                source="Reuters",
                url="https://example.com/beat",
                published_at=now,
                retrieved_at=now,
            )
        ],
    )

    agent = NewsSentimentAgent()
    with (
        patch.object(agent, "retrieve_official_announcements", return_value=ann_res),
        patch.object(agent, "retrieve_financial_news", return_value=news_res),
    ):
        res = agent.classify_news_sentiment("AAPL", days=30, limit=20)

    assert res.total_classified == 2
    assert res.positive_count == 1
    assert res.neutral_count == 1


def test_api_classify_endpoint_auth_and_validation(client: TestClient):
    assert client.get("/api/sentiment/AAPL/classify").status_code == 401

    client.post(
        "/api/auth/register",
        json={
            "full_name": "Sent Tester",
            "email": "sent_tester@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    client.post(
        "/api/auth/login",
        json={"email": "sent_tester@example.com", "password": "Password123!"},
    )

    assert client.get("/api/sentiment/INVALID!$/classify").status_code == 400
