"""
Module 5 — Task 7: Conflicting Reports & Uncertain Information Tests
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


def test_detect_conflicting_figures_and_unverified_claims():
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
                title="Apple Acquisition of AI Startup",
                category="Mergers and acquisitions",
                description="Official filing confirms acquisition value of $1.2 billion.",
                publishing_organization="SEC EDGAR",
                published_at=now,
                source_url="https://www.sec.gov/8k-acq",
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
                title="Apple Acquisition of AI Startup Reportedly Valued Higher",
                summary="People familiar with the matter say the deal is worth $1.8 billion.",
                source="TechNews",
                url="https://example.com/acq-news",
                published_at=now,
                retrieved_at=now,
            ),
            NewsArticleItem(
                ticker="AAPL",
                company_name="Apple Inc.",
                title="Unconfirmed Rumor of New Dividend",
                summary=None,
                source="MarketBlog",
                url="https://example.com/rumor",
                published_at=None,
                retrieved_at=now,
            ),
        ],
    )

    agent = NewsSentimentAgent()
    with (
        patch.object(agent, "retrieve_official_announcements", return_value=ann_res),
        patch.object(agent, "retrieve_financial_news", return_value=news_res),
    ):
        res = agent.analyze_conflicts_and_uncertainty("AAPL", days=30, limit=20)

    assert res.ticker == "AAPL"
    assert res.conflicts_count >= 1
    assert res.uncertainties_count >= 1
    statuses = {f.status for f in res.findings}
    assert "Conflicting" in statuses
    assert "Unverified" in statuses or "Insufficient evidence" in statuses


def test_api_conflicts_endpoint_auth_and_validation(client: TestClient):
    assert client.get("/api/sentiment/AAPL/conflicts").status_code == 401

    client.post(
        "/api/auth/register",
        json={
            "full_name": "Conflict Tester",
            "email": "conflict_tester@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    client.post(
        "/api/auth/login",
        json={"email": "conflict_tester@example.com", "password": "Password123!"},
    )

    assert client.get("/api/sentiment/INVALID!$/conflicts").status_code == 400


def test_equivalent_and_subset_figures_do_not_false_positive():
    from app.agents.news_sentiment.conflicts import _figures_conflict
    from app.agents.news_sentiment.events import _FIGURE_RE

    f1 = [m.strip() for m in _FIGURE_RE.findall("Deal valued at $240m.")]
    f2 = [m.strip() for m in _FIGURE_RE.findall("Official filing states $240 million.")]
    assert f1 == ["$240m"]
    assert f2 == ["$240 million"]
    assert _figures_conflict(f1, f2) is False

    # Subset: Q1 $240m and H1 $480m vs H1 $480 million
    f3 = [m.strip() for m in _FIGURE_RE.findall("Q1 revenue $240m and H1 revenue $480m.")]
    f4 = [m.strip() for m in _FIGURE_RE.findall("H1 revenue reached $480 million.")]
    assert _figures_conflict(f3, f4) is False

    # Genuine conflict: $240m vs $480m
    assert _figures_conflict(["$240m"], ["$480m"]) is True
