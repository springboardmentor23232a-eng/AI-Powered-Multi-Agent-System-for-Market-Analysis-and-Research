"""News and Sentiment Analysis Agent with offline news and filings."""

from datetime import UTC, datetime, timedelta

import pytest

from app.agents.news import NewsSentimentAgent
from app.models.enums import AgentStatus, Market
from app.services.filings import Filing
from app.services.market_data import MarketDataService
from tests.conftest import API
from tests.fake_market import FakeFilings, FakeMarketProvider, story


@pytest.fixture()
def provider():
    return FakeMarketProvider()


@pytest.fixture()
def filings():
    return FakeFilings()


@pytest.fixture()
def agent(provider, filings):
    return NewsSentimentAgent(MarketDataService(provider, cache_seconds=0), filings)


def titles(result):
    return [a.title for a in result.articles]


def test_relevance_age_and_duplicates(agent):
    result = agent.run("INFY", Market.NSE)
    assert result.status == AgentStatus.SUCCESS
    assert result.articles_found == 6
    # market wrap (does not name Infosys) and the 60-day-old story are excluded; the duplicate is merged
    assert result.articles_used == 3
    assert result.articles_excluded == 2
    assert not any("Global markets" in t for t in titles(result))
    probe = next(a for a in result.articles if "probe" in a.title)
    # Both outlets are kept; which copy is shown first depends on publication time.
    assert {probe.publisher, *probe.also_reported_by} == {"Test Wire", "Other Wire"}
    assert len(probe.also_reported_by) == 1


def test_each_story_is_scored_and_explained(agent):
    result = agent.run("INFY", Market.NSE)
    by_title = {a.title.split(" ", 1)[1]: a for a in result.articles}
    good = by_title["quarterly profit rose 12% and beat estimates"]
    assert good.sentiment == "positive" and "profit rose (+)" in good.sentiment_reasons
    assert good.events[0] == "earnings"
    bad = by_title["faces regulatory probe over data practices"]
    assert bad.sentiment == "negative" and bad.events[0] == "legal_regulatory"
    talks = by_title["in talks to acquire a software startup, sources said"]
    assert talks.uncertain and "in talks" in talks.uncertainty_terms
    assert talks.events[0] == "merger_acquisition"
    for a in result.articles:
        assert a.url.startswith("https://") and a.published_at.tzinfo is not None


def test_overall_counts_and_timeline(agent):
    result = agent.run("INFY", Market.NSE)
    assert result.counts == {"positive": 1, "neutral": 1, "negative": 1}
    assert -1 <= result.average_score <= 1
    assert result.overall_sentiment in {"positive", "neutral", "negative"}
    assert sum(point.articles for point in result.timeline) == 3
    assert [p.date for p in result.timeline] == sorted(p.date for p in result.timeline)
    assert "not a price forecast" in result.summary
    assert "82.1%" in result.method


def test_recent_news_weighs_more(agent, provider):
    provider.news_override["TCS.NS"] = [
        story("TCS profit rose sharply", 0),
        story("TCS profit fell sharply", 20),
    ]
    result = agent.run("TCS", Market.NSE)
    assert result.counts == {"positive": 1, "neutral": 0, "negative": 1}
    assert result.average_score > 0  # today's good news outweighs 20-day-old bad news
    assert result.overall_sentiment == "positive"


def test_headline_mentions_count_more_than_summary_mentions(agent, provider):
    provider.news_override["TCS.NS"] = [
        story("Indian IT stocks: margins fell sharply", 0, "TCS and peers were hit."),  # summary only, negative
        story("TCS profit rose", 0),  # headline, positive
    ]
    result = agent.run("TCS", Market.NSE)
    assert {a.relevance for a in result.articles} == {"headline", "summary"}
    assert result.average_score > 0


def test_conflicting_reports_are_flagged(agent, provider):
    provider.news_override["WIPRO.NS"] = [
        story("Wipro quarterly profit beat estimates", 1),
        story("Wipro quarterly revenue missed estimates", 2),
    ]
    result = agent.run("WIPRO", Market.NSE)
    assert len(result.conflicts) == 1
    conflict = result.conflicts[0]
    assert conflict.topic == "Earnings / results"
    assert "beat" in conflict.positive_title and "missed" in conflict.negative_title


def test_neutral_stories_never_make_a_positive_verdict(agent, provider):
    provider.news_override["TCS.NS"] = [story("TCS signs agreement with a bank", 0), story("TCS opens office", 1)]
    result = agent.run("TCS", Market.NSE)
    assert result.counts["positive"] == result.counts["negative"] == 0
    assert result.overall_sentiment == "neutral"
    assert any(i.code == "few_articles" for i in result.data_issues)


def test_no_relevant_news_is_unavailable_not_invented(agent, provider):
    provider.news_override["TCS.NS"] = [story("Oil prices steady", 0), story("Rupee closes flat", 1)]
    result = agent.run("TCS", Market.NSE)
    assert result.status == AgentStatus.UNAVAILABLE
    assert result.articles == [] and result.overall_sentiment == "insufficient_data"
    assert "Nothing is invented" in result.summary
    assert result.articles_found == 2


def test_indian_stocks_say_official_source_is_missing(agent, filings):
    result = agent.run("INFY", Market.NSE)
    assert any(i.code == "no_official_source" for i in result.data_issues)
    assert filings.calls == []  # SEC is never asked about NSE stocks


def test_us_filings_are_added_as_official(agent, filings):
    today = datetime.now(UTC).date()
    filings.filings["AAPL"] = [Filing(form="8-K", filed_on=today - timedelta(days=5),
                                      title="8-K: Results of operations and financial condition (item 2.02)",
                                      categories=("earnings",), url="https://www.sec.gov/Archives/x.htm")]
    result = agent.run("AAPL", Market.NASDAQ)
    official = [a for a in result.articles if a.kind == "official"]
    assert len(official) == 1 and official[0].sentiment == "neutral"
    assert result.official_filings == 1
    assert any(e.kind == "official" and e.category == "earnings" for e in result.events)
    assert any(f.kind == "fact" for f in result.findings)
    assert any("SEC" in s.provider for s in result.sources)


def test_sec_outage_is_reported(provider):
    agent = NewsSentimentAgent(MarketDataService(provider, cache_seconds=0), FakeFilings(unavailable=True))
    result = agent.run("AAPL", Market.NASDAQ)
    assert result.status == AgentStatus.SUCCESS  # news still works
    assert any(i.code == "filings_unavailable" for i in result.data_issues)


def test_news_feed_outage_with_no_filings(provider):
    provider.unavailable = True
    agent = NewsSentimentAgent(MarketDataService(provider, cache_seconds=0), FakeFilings())
    result = agent.run("AAPL", Market.NASDAQ)
    assert result.status == AgentStatus.UNAVAILABLE
    assert any(i.code == "news_unavailable" for i in result.data_issues)


def test_service_returns_news_newest_first(provider):
    items, source = MarketDataService(provider, cache_seconds=0).get_news("INFY", Market.NSE)
    assert [i.published_at for i in items] == sorted((i.published_at for i in items), reverse=True)
    assert source.url.endswith("INFY.NS/news")


# ---------- API ----------


def test_endpoint_requires_login(client):
    assert client.get(f"{API}/agents/news/NSE/INFY").status_code == 401


def test_endpoint_returns_analysis(client, auth_headers):
    response = client.get(f"{API}/agents/news/NSE/infy", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["agent"] == "news_sentiment" and body["ticker"] == "INFY"
    assert body["articles_used"] == 3
    assert {"title", "url", "published_at", "sentiment", "events", "uncertain"} <= set(body["articles"][0])


def test_endpoint_unknown_stock_is_unavailable(client, auth_headers):
    body = client.get(f"{API}/agents/news/NSE/NOSUCHCO", headers=auth_headers).json()
    assert body["status"] == "unavailable"
