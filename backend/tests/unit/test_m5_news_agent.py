"""Comprehensive M5 News & Corporate Event Agent tests."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.agents.base import AgentContext
from app.agents.news import NewsAgent, event_type
from app.models import ResearchTask, SourceDocument, User
from app.schemas.agents import AgentStatus
from app.services.llm import TemplateLLM
from app.services.market_data import ProviderError
from app.services.news import Article
from tests.fakes import FakeNews, FakeProvider, article

NOW = datetime(2026, 11, 2, 12, tzinfo=timezone.utc)


def _art(title: str, url: str, publisher: str = "Reuters", days_ago: int = 1) -> Article:
    return Article(
        title=title,
        url=url,
        snippet="snippet text",
        published_at=NOW - timedelta(days=days_ago),
        publisher=publisher,
    )


def _ctx(db, market_code="NSE", ticker="INFY", news=None, filings=None, as_of=None):
    import uuid
    user = User(email=f"m5-{uuid.uuid4().hex[:8]}@example.com", password_hash="x", full_name="M5 Tester")
    db.add(user)
    db.flush()
    task = ResearchTask(user_id=user.user_id, ticker=ticker, market=market_code, status="running")
    db.add(task)
    db.flush()
    return AgentContext(
        db=db,
        market=FakeProvider(),
        news=news or FakeNews(),
        filings=filings,
        llm=TemplateLLM(),
        ticker=ticker,
        market_code=market_code,
        period="1y",
        as_of=as_of,
        task_id=task.task_id,
        now=NOW,
    )


def test_template_llm_word_boundary_negation_mixed_and_empty():
    llm = TemplateLLM()
    labels = llm.classify_sentiment([
        "HDFC Bank opens new branch in Mumbai",         # "Bank" must NOT match "ban" -> neutral
        "Company reports no growth and fails to beat",  # negated positive -> negative
        "Revenue surge offset by sharp profit drop",    # mixed (1 pos, 1 neg) -> neutral
        "",                                             # empty -> neutral
        "Infosys reports record profit growth",         # positive
    ])
    assert labels == ["neutral", "negative", "neutral", "neutral", "positive"]


def test_news_empty_and_provider_failure(db):
    res_empty = NewsAgent().run(_ctx(db, news=FakeNews(articles=[])))
    assert res_empty.status == AgentStatus.unavailable
    assert any("No news found" in lim for lim in res_empty.limitations)

    with pytest.raises(ProviderError):
        NewsAgent().run(_ctx(db, news=FakeNews(fail=True)))


def test_official_vs_secondary_speculative_and_conflicting_events(db):
    class FakeFilings:
        def fetch_filings(self, ticker: str, limit: int = 5):
            return [
                _art(
                    "Apple Form 8-K: Acquisition of AI startup announced",
                    url="https://www.sec.gov/Archives/edgar/data/320193/0001.htm",
                    publisher="SEC EDGAR",
                    days_ago=1,
                )
            ]

    items = [
        _art("Apple beats Q4 earnings estimates with strong revenue growth", "https://reuters.com/apple-q4", "Reuters", 2),
        _art("Rumour: Apple may acquire boutique chipmaker next quarter", "https://blog.example.com/apple-rumour", "Market Blog", 2),
        _art("Apple faces EU regulatory fine and antitrust probe", "https://ft.com/apple-eu", "Financial Times", 3),
        _art("Apple acquisition faces major setback and loss of key talent", "https://wsj.com/apple-acq-loss", "WSJ", 1),
        _art("Apple beats Q4 earnings estimates with strong revenue growth", "https://reuters.com/apple-q4", "Reuters", 2),
    ]
    res = NewsAgent().run(_ctx(db, market_code="NASDAQ", ticker="AAPL", news=FakeNews(articles=items), filings=FakeFilings()))
    assert res.status == AgentStatus.success
    d = res.data
    assert len(d["items"]) == 5  # 1 official + 4 unique secondary (1 duplicate URL dropped)

    official = d["items"][0]
    assert official["source_tier"] == "official"
    assert official["publisher"] == "SEC EDGAR"
    assert official["confidence"] == 0.95

    events = d["corporate_events"]
    spec = [e for e in events if e.get("is_speculative")]
    assert len(spec) == 1
    assert spec[0]["verification_status"] == "unconfirmed_speculative"
    assert spec[0]["confidence"] == 0.40
    assert any("speculative or rumour" in lim for lim in res.limitations)

    assert any(c.type.value == "FACT" for c in res.claims)
    assert db.query(SourceDocument).count() == 5


def test_conflicting_reports_explicitly_flagged(db):
    items = [
        article("Infosys acquisition brings strong growth and record win", url="https://a.com/1", days_ago=1, now=NOW),
        article("Infosys acquisition triggers steep loss and regulatory probe", url="https://b.com/2", days_ago=1, now=NOW),
    ]
    res = NewsAgent().run(_ctx(db, news=FakeNews(articles=items)))
    assert res.status == AgentStatus.success
    assert any("Conflicting reports on acquisition events" in lim for lim in res.limitations)


def test_undated_and_multi_company_articles(db):
    undated = article("TCS and Infosys win major banking deal", url="https://c.com/1", days_ago=1, now=NOW)
    undated.published_at = None
    unrelated = article("Global semiconductor index rallies on AI demand", url="https://c.com/2", days_ago=1, now=NOW)
    res = NewsAgent().run(_ctx(db, ticker="INFY", news=FakeNews(articles=[undated, unrelated])))
    assert res.status == AgentStatus.success
    assert res.data["items"][0]["published_at"] is None
    assert res.data["items"][1]["event_type"] == "market_wide"
    assert event_type("HDFC Bank reports Q2 profit growth", "HDFC Bank", "HDFCBANK") == "earnings"


def test_google_news_rss_fallback_to_bing_on_403(monkeypatch):
    import httpx
    from app.services.market_data import ProviderError
    from app.services.news import GoogleNewsRssProvider

    bing_xml = b"""<?xml version="1.0" encoding="utf-8" ?>
    <rss version="2.0" xmlns:news="http://www.bing.com/news">
      <channel>
        <item>
          <title>Bharti Airtel posts strong Q3 subscriber growth</title>
          <link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;url=https%3a%2f%2fexample.com%2fairtel-q3</link>
          <description>Subscriber additions beat estimates.</description>
          <pubDate>Fri, 08 Aug 2025 03:39:00 GMT</pubDate>
          <news:Source>Economic Times</news:Source>
        </item>
      </channel>
    </rss>"""

    seen_urls: list[str] = []
    seen_headers: list[dict] = []

    def fake_get(url, headers=None, timeout=20, follow_redirects=True):
        seen_urls.append(url)
        seen_headers.append(headers or {})
        req = httpx.Request("GET", url)
        if "news.google.com" in url:
            return httpx.Response(403, request=req)
        return httpx.Response(200, content=bing_xml, request=req)

    monkeypatch.setattr("app.services.news.httpx.get", fake_get)
    articles = GoogleNewsRssProvider().fetch("Bharti Airtel BHARTIARTL NSE stock", limit=5)

    assert len(seen_urls) == 2
    assert "news.google.com" in seen_urls[0]
    assert "bing.com/news/search" in seen_urls[1]
    assert "Mozilla/5.0" in seen_headers[0].get("User-Agent", "")
    assert len(articles) == 1
    assert articles[0].title == "Bharti Airtel posts strong Q3 subscriber growth"
    assert articles[0].url == "https://example.com/airtel-q3"
    assert articles[0].publisher == "Economic Times"

    def always_403(url, headers=None, timeout=20, follow_redirects=True):
        return httpx.Response(403, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.services.news.httpx.get", always_403)
    try:
        GoogleNewsRssProvider().fetch("Bharti Airtel")
        raise AssertionError("Expected ProviderError when both feeds return 403")
    except ProviderError as exc:
        assert "403" in str(exc)
