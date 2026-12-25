"""Module 5: news and sentiment (no network)."""

from datetime import datetime, timezone

import pytest

from app.agents.news_agent import NewsAgentError, NewsAnalysisAgent
from app.market_data.base import NewsItem, ProviderError, SourceInfo, TickerNotFoundError
from app.market_data.dataset_provider import DatasetProvider
from app.market_data.markets import Market
from app.market_data.yfinance_provider import YFinanceProvider, parse_yahoo_news_item
from app.news.conflicts import detect_conflicts
from app.news.events import find_uncertainty, tag_events
from app.news.relevance import filter_and_dedupe, lead_sentence, short_company_name, split_by_prominence
from app.news.announcements import analyze_announcements, is_official_release
from app.news.figures import extract_figures
from app.news.sentiment import LexiconSentiment
from app.news.summary import first_sentence
from app.news.types import AnalyzedNewsItem, SentimentResult
from app.workflow.pdf_report import build_pdf
from tests.conftest import csrf
from tests.fakes import FAKE_NEWS, FakeProvider

SCORER = LexiconSentiment()


def _new_format():
    return {
        "id": "abc-123",
        "content": {
            "id": "abc-123", "contentType": "STORY", "title": "Infosys wins <b>big</b> deal",
            "summary": "Infosys announced a  multi-year contract.", "pubDate": "2026-12-08T11:18:00Z",
            "provider": {"displayName": "Business Wire"},
            "canonicalUrl": {"url": "https://finance.yahoo.com/a"}, "clickThroughUrl": {"url": "https://finance.yahoo.com/b"},
            "finance": {"stockTickers": [{"symbol": "INFY"}, {"symbol": "INFY.NS"}]},
        },
    }


def _old_format():
    return {"uuid": "old-1", "title": "Apple shares rise", "publisher": "Reuters", "link": "https://example.com/old",
            "providerPublishTime": 1_765_000_000, "relatedTickers": ["AAPL"]}


@pytest.fixture(autouse=True)
def _lexicon_by_default(monkeypatch):
    """Keep sentiment expectations stable whether or not the trained model file exists."""
    monkeypatch.setattr("app.agents.news_agent.get_sentiment_model", lambda: LexiconSentiment())


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """yf.Search is blocked unless a test patches it itself (these tests must never use the network)."""
    class Blocked:
        def __init__(self, *a, **k):
            raise RuntimeError("network access is blocked in tests")

    monkeypatch.setattr("app.market_data.yfinance_provider.yf.Search", Blocked)


# ----- parsing -----
def test_parse_new_yahoo_format():
    n = parse_yahoo_news_item(_new_format(), "press_release")
    assert n.id == "abc-123" and n.title == "Infosys wins big deal"  # html stripped
    assert n.publisher == "Business Wire" and n.url == "https://finance.yahoo.com/a"
    assert n.published_at == datetime(2026, 12, 8, 11, 18, tzinfo=timezone.utc)
    assert n.content_type == "press_release" and n.source.source_type == "press_release"
    assert n.source.published_at == n.published_at and len(n.source.content_hash) == 64
    assert n.related_tickers == ["INFY", "INFY.NS"] and n.summary == "Infosys announced a multi-year contract."


def test_parse_old_yahoo_format():
    n = parse_yahoo_news_item(_old_format())
    assert n.id == "old-1" and n.publisher == "Reuters" and n.url == "https://example.com/old"
    assert n.published_at.tzinfo is not None and n.published_at.year == 2025
    assert n.related_tickers == ["AAPL"] and n.content_type == "news"


def test_parse_keeps_items_without_link_or_date_but_never_invents_them():
    no_link = _new_format()
    no_link["content"]["canonicalUrl"] = no_link["content"]["clickThroughUrl"] = None
    n = parse_yahoo_news_item(no_link)
    assert n.url is None and n.published_at is not None and n.source.url is None
    n2 = parse_yahoo_news_item(_old_format() | {"providerPublishTime": None})
    assert n2.published_at is None and n2.url == "https://example.com/old" and n2.source.published_at is None


def test_parse_drops_untitled_items_and_videos():
    video = _new_format()
    video["content"]["contentType"] = "VIDEO"
    for raw in (video, {}, None, _old_format() | {"title": ""}):
        assert parse_yahoo_news_item(raw) is None


def test_yfinance_provider_merges_tabs_and_dedupes(monkeypatch):
    calls = []

    class FakeTicker:
        def __init__(self, symbol):
            self.symbol = symbol

        def get_news(self, count=10, tab="news"):
            calls.append((self.symbol, tab))
            return [_new_format()] if tab == "press releases" else [_old_format(), _new_format()]

    monkeypatch.setattr("app.market_data.yfinance_provider.yf.Ticker", FakeTicker)
    items = YFinanceProvider().get_news("INFY", Market.NSE, limit=10)
    assert {c[1] for c in calls} == {"news", "press releases"} and calls[0][0] == "INFY.NS"
    assert [i.id for i in items] == ["abc-123", "old-1"]  # same id in both tabs once; newest first
    assert items[0].content_type == "press_release"


def test_yfinance_provider_errors(monkeypatch):
    class Boom:
        def __init__(self, symbol): ...
        def get_news(self, count=10, tab="news"):
            raise RuntimeError("rate limited")

    class BoomSearch:
        def __init__(self, *a, **k):
            raise RuntimeError("rate limited")

    monkeypatch.setattr("app.market_data.yfinance_provider.yf.Ticker", Boom)
    monkeypatch.setattr("app.market_data.yfinance_provider.yf.Search", BoomSearch)
    with pytest.raises(ProviderError, match="News download failed"):
        YFinanceProvider().get_news("AAPL", Market.NASDAQ)


def test_search_fallback_when_ticker_has_few_items(monkeypatch):
    searched = []

    class FakeTicker:
        def __init__(self, symbol): ...
        def get_news(self, count=10, tab="news"):
            return []  # nothing under the ticker, as is common for NSE

        def get_info(self):
            return {"longName": "Infosys Limited"}

    class FakeSearch:
        def __init__(self, query, **kw):
            searched.append((query, kw.get("news_count")))
            self.news = [_old_format() | {"relatedTickers": ["INFY"]}]

    monkeypatch.setattr("app.market_data.yfinance_provider.yf.Ticker", FakeTicker)
    monkeypatch.setattr("app.market_data.yfinance_provider.yf.Search", FakeSearch)
    items = YFinanceProvider().get_news("INFY", Market.NSE)
    assert searched == [("Infosys Limited", 20)] and [i.id for i in items] == ["old-1"]


def test_no_search_fallback_when_ticker_has_enough_items(monkeypatch):
    many = [_old_format() | {"uuid": f"u{i}", "link": f"https://example.com/{i}"} for i in range(4)]

    class FakeTicker:
        def __init__(self, symbol): ...
        def get_news(self, count=10, tab="news"):
            return many if tab == "news" else []

    class NoSearch:
        def __init__(self, *a, **k):
            raise AssertionError("search must not run")

    monkeypatch.setattr("app.market_data.yfinance_provider.yf.Ticker", FakeTicker)
    monkeypatch.setattr("app.market_data.yfinance_provider.yf.Search", NoSearch)
    assert len(YFinanceProvider().get_news("AAPL", Market.NASDAQ)) == 4


def test_empty_everywhere_is_empty_not_an_error(monkeypatch):
    class FakeTicker:
        def __init__(self, symbol): ...
        def get_news(self, count=10, tab="news"):
            return []
        def get_info(self):
            return {}

    class FakeSearch:
        def __init__(self, *a, **k):
            self.news = []

    monkeypatch.setattr("app.market_data.yfinance_provider.yf.Ticker", FakeTicker)
    monkeypatch.setattr("app.market_data.yfinance_provider.yf.Search", FakeSearch)
    assert YFinanceProvider().get_news("INFY", Market.NSE) == []


# ----- relevance and de-duplication -----
def test_relevance_filter_and_dedupe():
    kept, removed = filter_and_dedupe(FAKE_NEWS, "ACME", "Acme Corp")
    assert {i.id for i in kept} == {"n1", "n2", "n3", "n4", "n5", "n6", "n9", "n10", "n12", "n13", "n14"}
    reasons = {i.id: r for i, r in removed}
    assert reasons["n8"] == "not about the stock"
    assert reasons["n7"] == "duplicate" and reasons["n11"] == "duplicate"  # same URL w/ tracking query; near-identical title
    assert [i.published_at for i in kept] == sorted((i.published_at for i in kept), reverse=True)


def test_relevance_drops_market_roundups_and_matches_by_name():
    def item(i, title, tickers):
        return NewsItem(id=i, title=title, url=f"https://x.test/{i}", published_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                        related_tickers=tickers, source=SourceInfo(provider="t", source_type="news", title=title))

    roundup = item("r", "Asian ADRs edge lower", ["NIO", "KEP", "NCTY", "NOAH", "LPL", "WIT", "INFY", "SE"])
    by_name = item("m", "Infosys wins AI contract", [])
    by_related = item("t", "IT services outlook improves", ["INFY.NS"])
    other = item("o", "Wipro results due", ["WIT"])
    peers = item("p", "Amdocs up 1.3% since last earnings report", ["DOX", "INFY", "WIT", "CTSH"])
    kept, _ = filter_and_dedupe([roundup, by_name, by_related, other, peers], "INFY", "Infosys Limited")
    assert {i.id for i in kept} == {"m", "t"}
    assert short_company_name("Infosys Limited") == "Infosys" and short_company_name("Apple Inc.") == "Apple"


# ----- sentiment -----
@pytest.mark.parametrize("title,label", [
    ("Acme beats estimates as profit jumps", "positive"),
    ("Acme misses estimates and shares plunge", "negative"),
    ("Acme names new chief financial officer", "neutral"),
    ("Acme does not see growth this year", "negative"),  # negation flips a positive term
    ("Acme sees no loss on the deal", "positive"),  # negation flips a negative term
    ("Acme fails to grow revenue", "negative"),
    ("Shares did not fall after the probe news", "neutral"),  # 'not fall' positive vs 'probe' negative
    ("Acme growth returns but margins decline", "neutral"),
])
def test_sentiment_labels(title, label):
    r = SCORER.predict(title)
    assert r.label == label, (title, r)
    assert -1 <= r.score <= 1


def test_sentiment_negation_and_terms():
    r = SCORER.predict("Acme does not see growth")
    t = r.matched_terms[0]
    assert (t.term, t.polarity, t.negated) == ("growth", -1, True)
    assert SCORER.predict("Acme sees growth").matched_terms[0].negated is False
    assert SCORER.predict("").label == "neutral" and SCORER.predict("").score == 0 and SCORER.predict("").matched_terms == []
    # a clause break stops negation: "no" does not reach across the comma
    assert SCORER.predict("No comment, profits surge").matched_terms[0].negated is False


def test_sentiment_model_can_be_replaced():
    class Always:
        method = "trained model"
        description = "stub"

        def predict(self, text):
            return SentimentResult(label="negative", score=-0.5)

    out = NewsAnalysisAgent(FakeProvider(), sentiment=Always()).run("ACME", Market.NASDAQ)
    assert {i.sentiment.label for i in out.items} == {"negative"}
    assert out.sentiment_method == "trained model" and out.sentiment_model == "stub"


def test_missing_link_or_date_is_flagged_not_invented():
    class NoMeta(FakeProvider):
        def get_news(self, ticker, market, limit=20):
            items = super().get_news(ticker, market, limit)
            return [items[0].model_copy(update={"url": None}), items[1].model_copy(update={"published_at": None})]

    out = NewsAnalysisAgent(NoMeta()).run("ACME", Market.NASDAQ)
    assert len(out.items) == 2
    assert any("without a source link" in g for g in out.data_gaps) and any("without a publication date" in g for g in out.data_gaps)
    assert {i.url is None for i in out.items} == {True, False} and {i.published_at is None for i in out.items} == {True, False}


# ----- events and uncertainty -----
@pytest.mark.parametrize("title,event", [
    ("Acme beats estimates as quarterly profit jumps", "earnings"),
    ("Acme to acquire Widget Labs for $500 million", "acquisition"),
    ("Regulator opens probe into Acme", "regulatory"),
    ("Acme announces quarterly dividend of $0.25 per share", "dividend_buyback"),
    ("Acme CEO steps down", "management_change"),
    ("Acme signs partnership with Globex", "deal_partnership"),
    ("Acme raises full-year outlook", "guidance"),
])
def test_event_tagging(title, event):
    assert event in tag_events(title)


def test_event_tagging_has_no_false_positives():
    assert tag_events("Acme unveils a new logo") == []
    assert tag_events("Apple and Amazon Are the Best-Performing Stocks This Year. Here's the Better Buy for 2027") == []
    assert tag_events("Is Mastercard One of the Best Payment Stocks to Buy for 2027?") == []
    assert "acquisition" in tag_events("Berkshire buys stake in Acme") and "acquisition" in tag_events("Acme in talks to buy Silica")
    assert tag_events("Acme stock climbs") == []  # event words must be in the headline, not an unrelated summary
    assert "earnings" not in tag_events("Acme announces quarterly dividend")


def test_uncertainty_flag():
    assert find_uncertainty("Acme reportedly in talks to buy Silica, sources said") == ["reportedly", "in talks", "sources said"]
    assert find_uncertainty("Acme shares could fall")  == ["could"]
    assert find_uncertainty("Acme is likely to raise prices") == ["likely"]
    assert find_uncertainty("Acme may face delays") == ["may"]
    assert find_uncertainty("Acme reports results on May 5") == []  # the month is not 'may'
    assert find_uncertainty("Acme beats estimates") == []


# ----- conflicts -----
def _analysed(**kw):
    base = dict(id="x", title="t", url="https://x.test", published_at=datetime(2026, 1, 10, tzinfo=timezone.utc),
                sentiment=SentimentResult(label="neutral", score=0), events=["earnings"])
    item = base | kw
    item.setdefault("figures", extract_figures(item["title"]))
    return AnalyzedNewsItem(**item)


def test_conflict_opposite_sentiment_within_window():
    pos = _analysed(id="a", sentiment=SentimentResult(label="positive", score=0.5))
    neg = _analysed(id="b", sentiment=SentimentResult(label="negative", score=-0.5),
                    published_at=datetime(2026, 1, 15, tzinfo=timezone.utc))
    c = detect_conflicts([pos, neg])
    assert [(x.kind, x.event, set(x.item_ids)) for x in c] == [("opposite_sentiment", "earnings", {"a", "b"})]
    far = neg.model_copy(update={"published_at": datetime(2026, 1, 30, tzinfo=timezone.utc)})
    assert detect_conflicts([pos, far]) == []  # more than 7 days apart
    other = neg.model_copy(update={"events": ["guidance"]})
    assert detect_conflicts([pos, other]) == []  # different event types


def test_conflict_different_figures():
    a = _analysed(id="a", events=["acquisition"], title="Acme to buy Widget for $500 million")
    b = _analysed(id="b", events=["acquisition"], title="Acme to buy Widget for $2 billion")
    same = _analysed(id="c", events=["acquisition"], title="Acme buys Widget in $500 million deal")
    assert [c.kind for c in detect_conflicts([a, b])] == ["different_figures"]
    assert detect_conflicts([a, same]) == []
    c = detect_conflicts([a, b])[0]
    assert [i.url for i in c.items] == ["https://x.test", "https://x.test"] and all(i.published_at for i in c.items)


def test_conflicts_only_compare_items_that_name_the_stock():
    a = _analysed(id="a", title="Acme beats estimates, profit up 12%", sentiment=SentimentResult(label="positive", score=0.5))
    b = _analysed(id="b", title="Globex misses estimates, profit down 4%", sentiment=SentimentResult(label="negative", score=-0.5))
    assert len(detect_conflicts([a, b])) == 2  # no stock given: everything is compared (sentiment + figures)
    assert detect_conflicts([a, b], "ACME", "Acme Corp") == []  # Globex is a different company
    c = _analysed(id="c", title="Acme misses estimates, profit down 4%", sentiment=SentimentResult(label="negative", score=-0.5))
    assert {x.kind for x in detect_conflicts([a, b, c], "ACME", "Acme Corp")} == {"opposite_sentiment", "different_figures"}


def test_conflicts_never_compare_undated_items():
    pos = _analysed(id="a", sentiment=SentimentResult(label="positive", score=0.5))
    neg = _analysed(id="b", sentiment=SentimentResult(label="negative", score=-0.5), published_at=None)
    assert detect_conflicts([pos, neg]) == []


# ----- key figures and announcements -----
def test_key_figures():
    f = extract_figures("Acme Q2 FY2026: EPS of $1.52, profit up 12% to $120 million; Rs 10 crore buyback")
    assert [m.value for m in f.money] == [1.52, 1.2e8, 1e8]
    assert [p.value for p in f.percentages] == [12.0]
    assert f.eps[0].value == 1.52 and f.eps[0].text.startswith("EPS")
    assert f.periods == ["Q2 FY2026"] or set(f.periods) >= {"Q2"}
    assert extract_figures("₹500 crore deal").money[0].value == 5e9
    assert extract_figures("a $2 billion offer").money[0].value == 2e9
    assert extract_figures("Acme names new CFO").is_empty()
    assert "second quarter" in extract_figures("results for the second quarter").periods[0].lower()


def test_first_sentence_never_returns_a_fragment():
    assert first_sentence("Acme won a deal. More text follows.") == "Acme won a deal."
    assert first_sentence("Asian equities were edging lower Tuesday morning, d") is None
    assert first_sentence(None) is None


def test_announcement_analysis_uses_only_the_release():
    out = NewsAnalysisAgent(FakeProvider()).run("ACME", Market.NASDAQ, "Acme Corp")
    ann = {a.item.id: a for a in out.announcements}
    assert set(ann) == {"n6", "n12"}  # only press releases
    a = ann["n12"]
    assert a.event == "earnings" and a.item.url == "https://example.com/news/n12" and a.item.published_at
    assert a.summary == "Acme Corp today reported second quarter results, with EPS of $1.52 and revenue growth of 9%."
    assert [f.value for f in a.figures.eps] == [1.52] and a.sentiment.label == "positive"
    assert "expectations" in a.why_it_matters
    assert ann["n6"].event == "dividend_buyback" and ann["n6"].summary == "Acme Corp announces quarterly dividend of $0.25 per share"
    assert [x.item.id for x in out.announcements] == ["n6", "n12"]  # newest first
    assert analyze_announcements([i for i in out.items if i.content_type == "news"]) == []


# ----- agent -----
def test_agent_output_only_contains_retrieved_items():
    out = NewsAnalysisAgent(FakeProvider()).run("ACME", Market.NASDAQ, company_name="Acme Corp")
    retrieved = {n.url: n for n in FAKE_NEWS}
    assert out.status == "available" and out.generated_by == "rule-based"
    assert out.retrieved_count == 14 and out.removed_count == 3 and len(out.items) == 10
    assert out.sentiment_method == "lexicon" and "word lists" in out.sentiment_model
    for i in out.items:  # nothing invented: every item, link and date comes from the provider
        src = retrieved[i.url]
        assert (i.title, i.published_at, i.publisher) == (src.title, src.published_at, src.publisher)
    ids = {i.id for i in out.items}
    for e in out.event_summaries:
        assert set(e.item_ids) <= ids and e.latest_headline in {i.title for i in out.items}
        assert e.summary.startswith(e.label) and e.key_sentence in e.summary
        assert {s.id for s in e.sources} == set(e.item_ids) and all(s.url and s.published_at for s in e.sources)
        assert e.why_it_matters
    earnings = next(e for e in out.event_summaries if e.event == "earnings")
    assert earnings.item_count == 3 and earnings.latest_date == "2025-06-27" and earnings.first_date == "2025-06-12"
    assert earnings.date_range == "12-27 Jun 2025" and "(12-27 Jun 2025)" in earnings.summary
    acq = next(e for e in out.event_summaries if e.event == "acquisition")
    assert acq.key_sentence == "Acme Corp said the acquisition is expected to boost its cloud business." or acq.key_sentence.startswith("Acme reportedly")
    assert "growth, debt and integration risk" in acq.why_it_matters
    o = out.overall
    assert (o.positive, o.negative, o.neutral, o.total) == (4, 2, 4, 10) and o.label == "mixed"
    assert o.latest_date == "2025-06-27" and o.earliest_date == "2025-06-10" and o.date_range == "10-27 Jun 2025"
    assert [u.id for u in out.uncertain_items] == ["n4"] and out.uncertain_count == 1
    assert any(set(c.item_ids) == {"n1", "n2"} for c in out.conflicts)
    assert any(set(c.item_ids) == {"n3", "n4"} and c.kind == "different_figures" for c in out.conflicts)
    n4 = next(i for i in out.items if i.id == "n4")
    assert n4.uncertain and "reportedly" in n4.uncertain_phrases
    assert next(i for i in out.items if i.id == "n6").content_type == "press_release"  # issued by Acme itself
    assert len(out.sources) == 10 and all(s.url and s.published_at for s in out.sources)
    assert out.disclaimer == "News sentiment is an automated reading of headlines, not investment advice."


def test_empty_news_is_unavailable_and_not_padded():
    out = NewsAnalysisAgent(FakeProvider()).run("RELIANCE", Market.NSE)
    assert out.status == "unavailable" and out.items == [] and out.sources == [] and out.announcements == []
    assert out.overall.label == "unavailable" and out.event_summaries == [] and out.conflicts == []
    assert "No recent news found on Yahoo Finance for RELIANCE" in out.data_gaps


def test_agent_errors():
    with pytest.raises(NewsAgentError) as e:
        NewsAnalysisAgent(FakeProvider()).run("NOPE", Market.NASDAQ)
    assert e.value.not_found

    class Down(FakeProvider):
        def get_news(self, *a, **k):
            raise ProviderError("offline")

    with pytest.raises(NewsAgentError, match="offline") as e2:
        NewsAnalysisAgent(Down()).run("ACME", Market.NASDAQ)
    assert not e2.value.not_found


def test_dataset_provider_has_clean_news_error():
    p = DatasetProvider.__new__(DatasetProvider)
    with pytest.raises(TickerNotFoundError, match="The NIFTY-50 dataset has no news"):
        p.get_news("INFY", Market.NSE)


# ----- endpoint -----
def test_news_endpoint_requires_auth(client):
    assert client.get("/api/market/ACME/news", params={"market": "NASDAQ"}).status_code == 401


def test_news_endpoint(auth_client):
    r = auth_client.get("/api/market/acme/news", params={"market": "NASDAQ", "limit": 20})
    assert r.status_code == 200
    body = r.json()
    assert body["agent"] == "news_analysis" and body["ticker"] == "ACME" and len(body["items"]) == 10
    assert all(i["url"] and i["published_at"] for i in body["items"])
    # nothing is stored for a plain lookup
    assert auth_client.get("/api/research").json() == []
    assert auth_client.get("/api/market/RELIANCE/news", params={"market": "NSE"}).json()["status"] == "unavailable"
    assert auth_client.get("/api/market/NOPE/news", params={"market": "NASDAQ"}).status_code == 404
    assert auth_client.get("/api/market/ACME/news", params={"market": "NASDAQ", "limit": 0}).status_code == 422
    assert auth_client.get("/api/market/bad ticker!/news", params={"market": "NASDAQ"}).status_code == 422


def test_news_endpoint_provider_failure_is_502(auth_client, provider):
    provider.get_news = lambda *a, **k: (_ for _ in ()).throw(ProviderError("offline"))
    assert auth_client.get("/api/market/ACME/news", params={"market": "NASDAQ"}).status_code == 502


def _pdf_text(data: bytes) -> str:
    """Text of every page of a generated PDF (pymupdf if installed, else skip the text assertions)."""
    fitz = pytest.importorskip("fitz")
    return " ".join(p.get_text() for p in fitz.open(stream=data, filetype="pdf"))


# ----- research workflow and report -----
def test_research_task_includes_news(auth_client):
    task = auth_client.post("/api/research", json={"ticker": "ACME", "market": "NASDAQ"}, headers=csrf(auth_client)).json()
    detail = auth_client.get(f"/api/research/{task['task_id']}").json()
    assert detail["status"] == "Completed", detail["error_message"]
    agents = {a["agent_name"]: a for a in detail["agent_results"]}
    assert agents["news_analysis"]["status"] == "completed"
    assert len(agents["news_analysis"]["output_json"]["items"]) == 10

    news_src = [s for s in detail["source_documents"] if s["source_type"] in ("news", "press_release", "third_party_release")]
    assert len(news_src) == 10 and all(s["published_at"] and s["source_url"] for s in news_src)
    assert {s["source_type"] for s in news_src} == {"news", "press_release", "third_party_release"}

    md = detail["report"]["report_content"]
    assert "## News and sentiment" in md and "overall reading: mixed" in md
    assert "- [2025-06-27] Acme misses estimates as quarterly profit slumps to $95 million - Bloomberg (https://example.com/news/n2) \u00b7 negative \u00b7 earnings" in md
    assert "**Calculated:**" in md and "**Automated interpretation" in md and "**Fact** = taken from the source" in md
    assert "### Official announcements" in md and "Summary from the release: Acme Corp today reported second quarter results" in md
    assert "EPS $1.52" in md and "Why it may matter to investors:" in md and "Sources: 25 Jun 2025 https://example.com/news/n4; 24 Jun 2025 https://example.com/news/n3" in md
    assert "official press release" in md and "third-party release" in md and "unconfirmed" in md and "**Conflict:**" in md and "**Unconfirmed:**" in md
    assert "not investment advice" in md
    assert "## Research process" in md and "The Supervisor Agent (Module 7) is not" not in md and "News and sentiment (Module 5)" not in md
    assert "(https://example.com/news/n1)" in md.split("## Sources")[1]  # news items are cited [S#], so they are listed under Sources (Module 8)

    pdf = auth_client.get(f"/api/research/{task['task_id']}/report.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    import re

    text = _pdf_text(pdf.content)
    assert "News and sentiment" in text and "Fact = taken from the source" in re.sub(r"\s+", " ", text)
    assert "Calculated" in text and "Automated interpretation" in text and "https://example.com/news/n2" in text
    assert "27 Jun 2025" in text and "not investment advice" in text


def test_research_without_news_marks_it_unavailable(auth_client):
    task = auth_client.post("/api/research", json={"ticker": "RELIANCE", "market": "NSE"}, headers=csrf(auth_client)).json()
    detail = auth_client.get(f"/api/research/{task['task_id']}").json()
    assert detail["status"] == "Completed"
    news = next(a for a in detail["agent_results"] if a["agent_name"] == "news_analysis")
    assert news["status"] == "completed" and news["output_json"]["items"] == []
    md = detail["report"]["report_content"]
    assert "No recent news found on Yahoo Finance for RELIANCE" in md
    assert not [s for s in detail["source_documents"] if s["source_type"] in ("news", "press_release", "third_party_release")]


def test_research_news_failure_does_not_fail_the_task(auth_client, provider):
    def boom(*a, **k):
        raise ProviderError("offline")

    provider.get_news = boom
    task = auth_client.post("/api/research", json={"ticker": "ACME", "market": "NASDAQ"}, headers=csrf(auth_client)).json()
    detail = auth_client.get(f"/api/research/{task['task_id']}").json()
    assert detail["status"] == "Completed"
    assert next(a for a in detail["agent_results"] if a["agent_name"] == "news_analysis")["status"] == "failed"
    assert "News analysis unavailable" in detail["report"]["report_content"]


# ----- /api/sources -----
def test_sources_endpoint_requires_auth(client):
    assert client.get("/api/sources").status_code == 401


def test_sources_empty_state(auth_client):
    assert auth_client.get("/api/sources").json() == []


def test_sources_only_returns_the_current_users_sources(client):
    from tests.conftest import login, register

    register(client, email="a@example.com")
    login(client, email="a@example.com")
    ta = client.post("/api/research", json={"ticker": "ACME", "market": "NASDAQ"}, headers=csrf(client)).json()
    client.post("/api/auth/logout")
    register(client, email="b@example.com")
    login(client, email="b@example.com")
    assert client.get("/api/sources").json() == []  # B has run nothing, and sees none of A's sources
    tb = client.post("/api/research", json={"ticker": "RELIANCE", "market": "NSE"}, headers=csrf(client)).json()

    rows = client.get("/api/sources").json()
    assert rows and {r["task_id"] for r in rows} == {tb["task_id"]} and ta["task_id"] != tb["task_id"]
    assert {r["ticker"] for r in rows} == {"RELIANCE"} and not [r for r in rows if r["source_type"] in ("news", "press_release", "third_party_release")]

    client.post("/api/auth/logout")
    login(client, email="a@example.com")
    mine = client.get("/api/sources").json()
    assert {r["task_id"] for r in mine} == {ta["task_id"]} and {r["ticker"] for r in mine} == {"ACME"}
    assert {"task_id", "ticker", "market", "company_name", "source_url", "published_at", "retrieved_at"} <= set(mine[0])


def test_sources_type_filter(auth_client):
    auth_client.post("/api/research", json={"ticker": "ACME", "market": "NASDAQ"}, headers=csrf(auth_client))
    news = auth_client.get("/api/sources", params={"type": "news"}).json()
    assert len(news) == 10 and {r["source_type"] for r in news} == {"news", "press_release", "third_party_release"}
    assert all(r["published_at"] and r["source_url"] for r in news)
    prices = auth_client.get("/api/sources", params={"type": "prices"}).json()
    assert prices and {r["source_type"] for r in prices} == {"price_history"}
    assert {r["source_type"] for r in auth_client.get("/api/sources", params={"type": "financials"}).json()} == {"financial_statements"}
    assert {r["source_type"] for r in auth_client.get("/api/sources", params={"type": "profile"}).json()} == {"company_profile"}
    assert auth_client.get("/api/sources", params={"type": "press_release"}).json()[0]["source_type"] == "press_release"
    assert auth_client.get("/api/sources", params={"type": "nonsense"}).status_code == 422


# ----- trained sentiment model (notebook 04) -----
@pytest.fixture
def fresh_model_cache():
    from app.ml import registry

    registry._load.cache_clear()
    yield registry
    registry._load.cache_clear()


def test_trained_model_loads_and_predicts_a_valid_label(fresh_model_cache):
    from app.news.sentiment import TrainedSentiment, get_sentiment_model

    loaded = fresh_model_cache.load_news_sentiment()
    assert loaded is not None, "run notebooks/04_news_sentiment.ipynb to create news_sentiment.joblib"
    _pipeline, info = loaded
    assert info.algorithm and 0.5 < info.test_accuracy <= 1
    model = get_sentiment_model()
    assert isinstance(model, TrainedSentiment) and model.method == "trained model" and info.algorithm in model.description
    for text in ("Operating profit rose to EUR 13 mn from EUR 8 mn.", "The company posted a net loss and cut its outlook.",
                 "The annual meeting will be held on 5 April.", ""):
        r = model.predict(text)
        assert r.label in {"positive", "negative", "neutral"} and -1 <= r.score <= 1
        assert r.explanation.startswith("Trained model:")
    r = model.predict("Acme does not expect revenue growth this year.")
    assert r.matched_terms and r.matched_terms[0].negated  # the lexicon words still explain the result


def test_agent_reports_the_trained_model_when_used(fresh_model_cache):
    from app.news.sentiment import get_sentiment_model

    out = NewsAnalysisAgent(FakeProvider(), sentiment=get_sentiment_model()).run("ACME", Market.NASDAQ)
    assert out.sentiment_method == "trained model" and out.items
    assert {i.sentiment.label for i in out.items} <= {"positive", "negative", "neutral"}


def test_falls_back_to_lexicon_when_model_file_is_missing(fresh_model_cache, monkeypatch, tmp_path):
    from app.news.sentiment import get_sentiment_model

    monkeypatch.setattr(fresh_model_cache, "MODEL_DIR", tmp_path)
    fresh_model_cache._load.cache_clear()
    assert fresh_model_cache.load_news_sentiment() is None
    model = get_sentiment_model()
    assert isinstance(model, LexiconSentiment) and model.method == "lexicon"
    out = NewsAnalysisAgent(FakeProvider(), sentiment=model).run("ACME", Market.NASDAQ)
    assert out.sentiment_method == "lexicon"


def test_falls_back_to_lexicon_when_model_file_is_corrupt(fresh_model_cache, monkeypatch, tmp_path):
    from app.news.sentiment import get_sentiment_model

    (tmp_path / "news_sentiment.joblib").write_bytes(b"not a model")
    (tmp_path / "news_sentiment.json").write_text("{}")
    monkeypatch.setattr(fresh_model_cache, "MODEL_DIR", tmp_path)
    fresh_model_cache._load.cache_clear()
    assert isinstance(get_sentiment_model(), LexiconSentiment)


# ----- official announcements vs third-party releases -----
def _release(title, publisher, summary=None):
    return NewsItem(id="r", title=title, publisher=publisher, url="https://x.test/r", summary=summary,
                    published_at=datetime(2026, 1, 1, tzinfo=timezone.utc), content_type="press_release",
                    source=SourceInfo(provider="t", source_type="press_release", title=title))


@pytest.mark.parametrize("title,publisher,summary,official", [
    ("Apple announces new MacBook lineup", "Business Wire", None, True),
    ("Infosys reports third quarter results", "PR Newswire", None, True),
    ("Infosys and TITAN Group Enter Strategic Collaboration", "Business Wire", None, True),
    ("Quarterly update", "Apple Inc.", None, True),  # the publisher is the company
    ("Results declared", "GlobeNewswire", "BENGALURU, Dec 8, 2026--Infosys (NSE: INFY), a leader, today announced results.", True),
    ("Smart Glasses Market Forecast to 2030, Profiling Meta Platforms, Google, Apple, Samsung", "GlobeNewswire",
     "DUBLIN, Dec. 09, 2026 (GLOBE NEWSWIRE) -- The \"Smart Glasses Market\" report has been added.", False),
    ("Why Apple's announcement matters", "Benzinga", None, False),
    ("Wearables Market Outlook: Apple and Samsung lead", "Business Wire", "A research firm says Apple leads.", False),
])
def test_official_release_detection(title, publisher, summary, official):
    company, ticker = ("Infosys Limited", "INFY") if "Infosys" in title + (summary or "") else ("Apple Inc.", "AAPL")
    assert is_official_release(_release(title, publisher, summary), ticker, company) is official


def test_third_party_releases_are_not_official_announcements():
    out = NewsAnalysisAgent(FakeProvider()).run("ACME", Market.NASDAQ, "Acme Corp")
    by_id = {i.id: i for i in out.items}
    assert by_id["n6"].content_type == "press_release" and by_id["n12"].content_type == "press_release"
    assert by_id["n13"].content_type == "third_party_release"
    assert {a.item.id for a in out.announcements} == {"n6", "n12"}  # n13 is NOT an official announcement
    assert by_id["n13"].events == []  # not an event at the company, so not event-tagged
    assert all("n13" not in e.item_ids for e in out.event_summaries)
    src = {s.url: s for s in out.sources}
    assert src["https://example.com/news/n13"].source_type == "third_party_release"
    assert src["https://example.com/news/n12"].source_type == "press_release"


def test_no_official_announcements_says_so_and_never_fakes_one():
    class OnlyThirdParty(FakeProvider):
        def get_news(self, ticker, market, limit=20):
            return [n for n in super().get_news(ticker, market, limit) if n.id in {"n13", "n1"}]

    from app.workflow.report import build_report

    out = NewsAnalysisAgent(OnlyThirdParty()).run("ACME", Market.NASDAQ, "Acme Corp")
    assert out.announcements == [] and {i.content_type for i in out.items} == {"news", "third_party_release"}
    md, _s, _l = build_report("ACME", "NASDAQ", "1Y", "Acme Corp", None, None, {}, [], news=out.model_dump(mode="json"))
    assert "### Official announcements" in md and "No official company announcements in the retrieved news." in md
    assert "third-party release" in md


# ----- prominence: only items that name the stock count -----
def test_lead_sentence():
    assert lead_sentence("Acme won. More text.") == "Acme won."
    assert lead_sentence("Cut off before a full stop, Acme is") == "Cut off before a full stop, Acme is"
    assert lead_sentence(None) == ""


def test_split_by_prominence():
    def n(i, title, summary=None):
        return NewsItem(id=i, title=title, summary=summary, url=f"https://x.test/{i}",
                        published_at=datetime(2026, 1, 1, tzinfo=timezone.utc), related_tickers=["ACME"],
                        source=SourceInfo(provider="t", source_type="news", title=title))

    in_title = n("a", "Acme beats estimates")
    by_ticker = n("t", "Chip stocks rally", "ACME led the gains. Others followed.")
    in_lead = n("b", "Stocks to watch", "Acme Corp is hiring. Globex is not.")
    second = n("c", "Stocks to watch", "Globex is hiring. Acme Corp is not.")
    none = n("d", "Stocks to watch", None)
    about, passing = split_by_prominence([in_title, by_ticker, in_lead, second, none], "ACME", "Acme Corp")
    assert [i.id for i in about] == ["a", "t", "b"] and [i.id for i in passing] == ["c", "d"]


def test_passing_mentions_are_excluded_from_counts_sentiment_events_and_conflicts():
    out = NewsAnalysisAgent(FakeProvider()).run("ACME", Market.NASDAQ, "Acme Corp")
    assert "n14" not in {i.id for i in out.items}
    assert [m.id for m in out.also_mentions] == ["n14"] and out.also_mentions[0].url and out.also_mentions[0].published_at
    assert out.subject == "Acme"
    assert out.overall.total == 10 and out.overall.negative == 2  # n14's "plunge" is not counted
    assert all("n14" not in e.item_ids for e in out.event_summaries)
    assert all("n14" not in c.item_ids for c in out.conflicts)
    assert all(s.url != "https://example.com/news/n14" for s in out.sources)
    assert any("only mention Acme in passing" in g for g in out.data_gaps)


def test_only_passing_mentions_means_unavailable():
    class OnlyPassing(FakeProvider):
        def get_news(self, ticker, market, limit=20):
            return [n for n in super().get_news(ticker, market, limit) if n.id == "n14"]

    out = NewsAnalysisAgent(OnlyPassing()).run("ACME", Market.NASDAQ, "Acme Corp")
    assert out.status == "unavailable" and out.items == [] and out.overall.label == "unavailable"
    assert [m.id for m in out.also_mentions] == ["n14"]
    assert "No recent news found on Yahoo Finance for ACME" in out.data_gaps


def test_report_lists_passing_mentions_separately(auth_client):
    task = auth_client.post("/api/research", json={"ticker": "ACME", "market": "NASDAQ"}, headers=csrf(auth_client)).json()
    md = auth_client.get(f"/api/research/{task['task_id']}").json()["report"]["report_content"]
    head, _, tail = md.partition("### Also mentions Acme (not counted in sentiment, events or conflicts)")
    assert tail and "Five software stocks analysts like for 2026" in tail and "https://example.com/news/n14" in tail
    assert "Five software stocks" not in head  # not among the counted items
    assert "### Official announcements" in md and "Acme Corp announces quarterly dividend" in md
    assert "No official company announcements" not in md


def test_agent_looks_up_the_company_name_when_not_given():
    fake = FakeProvider()
    out = NewsAnalysisAgent(fake).run("ACME", Market.NASDAQ)  # no company_name passed
    assert out.subject == "Acme" and len(out.items) == 10 and ("profile", "ACME", Market.NASDAQ) in fake.calls

    class NoProfile(FakeProvider):
        def get_profile(self, *a, **k):
            raise ProviderError("offline")

    degraded = NewsAnalysisAgent(NoProfile()).run("ACME", Market.NASDAQ)  # falls back to the ticker alone
    assert degraded.subject == "ACME" and degraded.items == [] and len(degraded.also_mentions) >= 1


# ----- Data sources: what each stored source covers (data_as_of) -----
def test_providers_record_what_the_data_covers():
    from app.market_data.markets import AnalysisPeriod
    from app.market_data.validation import validate_price_history

    fake = FakeProvider()
    hist = fake.get_price_history("ACME", Market.NASDAQ, AnalysisPeriod.ONE_MONTH)
    assert hist.source.data_as_of == hist.bars[-1].date == "2025-06-30"
    fin = fake.get_financials("ACME", Market.NASDAQ)
    assert fin.source.data_as_of == "2024-12-31"  # latest statement period
    assert fake.get_profile("ACME", Market.NASDAQ).source.data_as_of is None  # a live snapshot, no period
    # a trailing invalid bar is cleaned away, and the stored source reflects the cleaned data
    bad = hist.model_copy(update={"bars": [*hist.bars, hist.bars[-1].model_copy(update={"date": "2025-07-01", "close": -5.0})]})
    cleaned, _ = validate_price_history(bad)
    assert cleaned.source.data_as_of == cleaned.bars[-1].date and cleaned.source.data_as_of <= "2025-07-01"
    assert hist.source.data_as_of == "2025-06-30"  # the original source is not mutated


def test_sources_endpoint_returns_data_as_of_and_published_at(auth_client):
    auth_client.post("/api/research", json={"ticker": "ACME", "market": "NASDAQ"}, headers=csrf(auth_client))
    rows = auth_client.get("/api/sources").json()
    by_type: dict[str, list] = {}
    for r in rows:
        by_type.setdefault(r["source_type"], []).append(r)
    assert {r["data_as_of"] for r in by_type["price_history"]} == {"2025-06-30"}
    assert {r["data_as_of"] for r in by_type["financial_statements"]} == {"2024-12-31"}
    assert {r["data_as_of"] for r in by_type["company_profile"]} == {None}
    for kind in ("news", "press_release", "third_party_release"):
        assert by_type[kind] and all(r["published_at"] and r["data_as_of"] is None for r in by_type[kind])
    assert all(r["published_at"] is None for t in ("price_history", "financial_statements", "company_profile") for r in by_type[t])


def test_undated_news_is_stored_without_a_date_and_flagged(auth_client, provider):
    original = provider.get_news

    def undated(ticker, market, limit=20):
        items = original(ticker, market, limit)
        first = items[0].model_copy(update={"published_at": None})
        first.source = first.source.model_copy(update={"published_at": None})  # as the Yahoo parser would build it
        return [first, *items[1:]]

    provider.get_news = undated
    task = auth_client.post("/api/research", json={"ticker": "ACME", "market": "NASDAQ"}, headers=csrf(auth_client)).json()
    detail = auth_client.get(f"/api/research/{task['task_id']}").json()
    news = next(a for a in detail["agent_results"] if a["agent_name"] == "news_analysis")["output_json"]
    assert any("without a publication date" in g for g in news["data_gaps"])  # the data-gap flag stays
    rows = auth_client.get("/api/sources", params={"type": "news"}).json()
    undated_rows = [r for r in rows if r["published_at"] is None]
    assert len(undated_rows) == 1 and all(r["published_at"] for r in rows if r not in undated_rows)


def test_old_databases_get_the_data_as_of_column(tmp_path):
    import sqlite3

    from sqlalchemy import inspect

    from app import database

    url = f"sqlite:///{tmp_path / 'old.db'}"
    con = sqlite3.connect(tmp_path / "old.db")
    con.execute("CREATE TABLE source_documents (source_id INTEGER PRIMARY KEY, task_id INTEGER, source_type VARCHAR(32), "
                "title VARCHAR(500), source_url VARCHAR(1000), published_at DATETIME, retrieved_at DATETIME, content_hash VARCHAR(64))")
    con.execute("INSERT INTO source_documents VALUES (1, 1, 'price_history', 'old row', NULL, NULL, '2026-01-01 00:00:00', 'x')")
    con.commit()
    con.close()
    database.init_engine(url)
    database.create_tables()
    database.create_tables()  # running it again is harmless
    assert "data_as_of" in {c["name"] for c in inspect(database.engine).get_columns("source_documents")}
    with database.engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT title, data_as_of FROM source_documents").fetchall() == [("old row", None)]
