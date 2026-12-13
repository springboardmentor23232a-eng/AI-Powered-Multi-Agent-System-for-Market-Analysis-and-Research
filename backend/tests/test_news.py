import json
from datetime import datetime, timedelta, timezone

import pytest

from app.agents import news as nw
from app.services import market_data as md

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


def ago(days):
    return NOW - timedelta(days=days)


def item(title, days=1, publisher="Reuters", summary="", url=None, name="n"):
    return {"id": nw._item_id(title, publisher), "title": title, "summary": summary, "publisher": publisher,
            "url": url if url is not None else f"https://example.test/{abs(hash((title, publisher))) % 10**8}",
            "published": ago(days), "source_type": "news"}


SOURCES_OK = [{"name": "Yahoo Finance news", "kind": "news", "status": "ok", "count": 0, "detail": ""}]


def report(items, filings=(), sources=None, name="Acme Corp", ticker="ACME", days=30, market="NASDAQ"):
    return nw.build_report(ticker, market, name, list(items), list(filings), sources or SOURCES_OK, days, NOW)


# ---------- provider data ----------
def test_yahoo_new_shape_is_normalised_and_cleaned():
    raw = {"id": "1", "content": {"title": "Acme <b>beats</b> estimates", "summary": "Profit &amp; sales rose.",
                                  "pubDate": "2026-12-05T14:30:00Z", "provider": {"displayName": "Reuters"},
                                  "canonicalUrl": {"url": "https://example.test/a"}}}
    n = nw.normalize_yahoo(raw)
    assert n["title"] == "Acme beats estimates" and n["summary"] == "Profit & sales rose."
    assert n["publisher"] == "Reuters" and n["url"] == "https://example.test/a"
    assert n["published"] == datetime(2026, 12, 5, 14, 30, tzinfo=timezone.utc)


def test_yahoo_old_shape_and_bad_data():
    n = nw.normalize_yahoo({"title": "Old style", "publisher": "CNBC", "link": "https://example.test/o",
                            "providerPublishTime": 1764936000})
    assert n["publisher"] == "CNBC" and n["published"] == datetime(2025, 12, 5, 12, 0, tzinfo=timezone.utc)
    assert nw.normalize_yahoo({"title": ""}) is None and nw.normalize_yahoo("x") is None
    bad = nw.normalize_yahoo({"title": "Unsafe link", "link": "javascript:alert(1)"})
    assert bad["url"] is None and bad["published"] is None          # no link and no date are never invented


def SEC_SUB():
    return {"filings": {"recent": {
        "accessionNumber": ["0000320193-26-000100", "0000320193-26-000099", "0000320193-26-000098", "0000320193-25-000001"],
        "form": ["8-K", "4", "8-K", "10-Q"],
        "filingDate": ["2026-12-03", "2026-12-02", "2026-11-20", "2025-01-02"],
        "acceptanceDateTime": ["2026-12-03T21:15:00.000Z", "2026-12-02T21:00:00.000Z", "2026-11-20T13:00:00.000Z", "2025-01-02T10:00:00.000Z"],
        "items": ["2.02,9.01", "", "5.02", ""],
        "primaryDocument": ["a8k.htm", "form4.xml", "b8k.htm", "q.htm"],
    }}}


def test_sec_filings_parse_filter_and_map():
    f = nw.parse_sec_filings(SEC_SUB(), 320193, ago(30), limit=10)
    assert [x["form"] for x in f] == ["8-K", "8-K"]                # Form 4 skipped, the 2025 10-Q is too old
    assert f[0]["event"] == "earnings" and f[1]["event"] == "leadership"
    assert f[0]["url"] == "https://www.sec.gov/Archives/edgar/data/320193/000032019326000100/a8k.htm"
    assert "Item 2.02" in f[0]["summary"] and f[0]["source_type"] == "official"
    assert nw.parse_sec_filings({}, 1, ago(30)) == []


# ---------- sentiment ----------
def test_sentiment_labels():
    assert nw.score_sentiment("Acme beats estimates as profit jumps")["label"] == "positive"
    assert nw.score_sentiment("Acme shares plunge after fraud probe")["label"] == "negative"
    assert nw.score_sentiment("Acme to hold annual meeting on Tuesday")["label"] == "neutral"
    s = nw.score_sentiment("Profit jumps but company warns of slowdown")
    assert s["label"] == "neutral" and s["mixed_tone"] is True


def test_negation_flips_words_and_phrases():
    assert nw.score_sentiment("Acme sees no decline in demand")["label"] == "positive"
    assert nw.score_sentiment("Acme fails to beat estimates")["label"] == "negative"
    assert nw.score_sentiment("Acme beats estimates")["score"] == 2
    assert "beats estimates (+2)" in nw.score_sentiment("Acme beats estimates")["reasons"]


# ---------- events and uncertainty ----------
def test_event_detection():
    assert nw.detect_events("Acme reports Q3 earnings, beats estimates") == ["earnings"]
    assert "acquisition" in nw.detect_events("Acme to acquire rival for $2 billion")
    assert "regulatory" in nw.detect_events("Sebi fines Acme over disclosure lapses")
    assert "regulatory" in nw.detect_events("SEC opens probe into Acme")
    assert "regulatory" not in nw.detect_events("Results arrive in a few sec after launch")      # "sec" in lower case is not the SEC
    assert "leadership" in nw.detect_events("Acme CEO resigns after ten years")
    assert "contract" in nw.detect_events("Acme wins $1 billion contract")
    assert "dividend" in nw.detect_events("Acme declares dividend and buyback")
    assert nw.detect_events("Acme earnings beat; analysts raise price targets") == ["earnings", "analyst"]
    assert nw.detect_events("Acme opens a new office in Pune") == []
    assert "earnings" in nw.detect_events("Acme beats estimates as quarterly profit jumps")
    assert "earnings" in nw.detect_events("Acme misses forecasts, shares fall")


def test_uncertainty_detection():
    assert len(nw.detect_uncertainty("Acme reportedly in talks to acquire rival")) == 2
    assert nw.detect_uncertainty("Acme could sell its cloud unit") != []
    assert nw.detect_uncertainty("Acme may cut jobs") != []
    assert nw.detect_uncertainty("Acme will report results in May") == []         # the month, not the word
    assert nw.detect_uncertainty("Acme completes acquisition") == []


def test_company_name_matching():
    pats = nw._company_patterns("TCS.NS", "Tata Consultancy Services Limited")
    hit = lambda t: any(p.search(t) for p in pats)
    assert hit("TCS wins a new deal") and hit("Tata Consultancy Services posts results") and hit("Tata Consultancy bags order")
    assert not hit("Tata Motors sales rise")
    assert any(p.search("Apple unveils iPhone") for p in nw._company_patterns("AAPL", "Apple Inc."))


# ---------- grouping and conflicts ----------
def test_same_story_from_two_publishers_counts_once():
    items = [item("Acme to acquire Beta Corp for $2 billion", 1, "Reuters"),
             item("Acme to acquire Beta Corp in $2 billion deal", 1, "Bloomberg"),
             item("Acme opens new factory in Texas", 2, "CNBC")]
    for i in items:
        i["events"], i["sentiment"], i["uncertain_reasons"], i["mentions_company"] = [], {"label": "neutral"}, [], True
    stories = nw.group_stories(items)
    assert len(stories) == 2
    deal = next(s for s in stories if "acquire" in s["title"])
    assert deal["sources_count"] == 2 and len(deal["also_reported_by"]) == 1


def test_conflicting_reports_are_found_inside_the_window_only():
    good = item("Acme earnings beat estimates and profit jumps", 2, "Reuters")
    bad = item("Acme earnings miss estimates as losses widen", 3, "Bloomberg")
    r = report([good, bad])
    assert len(r["conflicts"]) == 1 and r["conflicts"][0]["event"] == "earnings"
    assert {r["conflicts"][0]["positive"]["publisher"], r["conflicts"][0]["negative"]["publisher"]} == {"Reuters", "Bloomberg"}
    far = report([good, item("Acme earnings miss estimates as losses widen", 20, "Bloomberg")])
    assert far["conflicts"] == []


# ---------- the report ----------
def sample_news():
    return [
        item("Acme beats estimates as quarterly profit jumps", 1, "Reuters", "Revenue rose 12% on strong cloud demand."),
        item("Acme to acquire Beta Corp for $2 billion", 2, "Bloomberg", "The board approved the deal."),
        item("Acme reportedly in talks to buy Gamma Ltd", 3, "The Information"),
        item("SEC opens probe into Acme accounting", 4, "WSJ", "Shares fall in early trading."),
        item("Acme shares slide as analysts downgrade stock", 5, "CNBC"),
        item("Acme announces new office opening", 6, "Mint"),
        item("Market wrap: stocks end mixed", 2, "AP", "Indexes were little changed."),            # does not name Acme
    ]


def test_full_report_shape_and_content():
    r = report(sample_news())
    json.dumps(r)
    a = r["assessment"]
    assert a["counts"] == {"positive": 1, "neutral": 3, "negative": 2, "total_relevant": 6}
    assert a["key"] == "neutral" and r["status"] == "ok"
    kinds = {e["type"] for e in r["events"]}
    assert {"earnings", "acquisition", "regulatory"} <= kinds
    for e in r["events"]:
        assert e["url"] and e["published_at"] and e["source"] and e["why_it_matters"]
    for i in r["items"]:
        assert i["url"] and i["published_at"] and i["publisher"]
    assert any("not name the company" in n for n in r["data_notes"])
    assert any("talks" in " ".join(u["reasons"]) for u in r["uncertain"])
    deal = next(e for e in r["events"] if e["type"] == "acquisition" and "Beta" in e["headline"])
    assert deal["uncertain"] is True and "no official announcement" in " ".join(x for u in r["uncertain"] for x in u["reasons"])


def test_labels_need_enough_news():
    assert nw._label({"positive": 1, "neutral": 0, "negative": 0, "total_relevant": 2})[0] == "insufficient"
    assert nw._label({"positive": 2, "neutral": 0, "negative": 2, "total_relevant": 4})[0] == "mixed"
    assert nw._label({"positive": 4, "neutral": 1, "negative": 0, "total_relevant": 5})[0] == "positive"
    assert nw._label({"positive": 1, "neutral": 2, "negative": 0, "total_relevant": 3})[0] == "neutral"      # one story is not a trend
    assert nw._label({"positive": 0, "neutral": 1, "negative": 3, "total_relevant": 4})[0] == "negative"
    assert nw._label({"positive": 1, "neutral": 3, "negative": 0, "total_relevant": 4})[0] == "neutral"


def test_undated_old_and_future_items_are_left_out_not_guessed():
    undated = item("Acme news without a date", 1); undated["published"] = None
    future = item("Acme future dated item", -10)
    old = item("Acme old news from last year", 200)
    r = report([undated, future, old, item("Acme profit jumps", 1)])
    assert [i["title"] for i in r["items"]] == ["Acme profit jumps"]
    text = " ".join(r["data_notes"])
    assert "no publication date" in text and "future" in text and "outside the last 30 days" in text


def test_no_news_gives_empty_status_and_invents_nothing():
    r = report([])
    assert r["status"] == "empty" and r["items"] == [] and r["events"] == [] and r["announcements"] == []
    assert "Nothing was made up" in r["assessment"]["summary"]
    assert r["assessment"]["key"] == "insufficient"


def test_all_sources_failed_means_unavailable():
    failed = [{"name": "Yahoo Finance news", "kind": "news", "status": "failed", "count": 0, "detail": "timeout"},
              {"name": "SEC EDGAR filings", "kind": "official", "status": "failed", "count": 0, "detail": "refused"}]
    r = report([], sources=failed)
    assert r["status"] == "unavailable" and r["items"] == []
    assert "Nothing was made up" in r["assessment"]["summary"] and any("timeout" in n for n in r["data_notes"])


def test_official_filings_become_events_and_announcements():
    filings = nw.parse_sec_filings(SEC_SUB(), 320193, ago(30))
    r = report([item("Acme earnings beat estimates", 3, "Reuters", "Profit jumped.")], filings)
    official = [e for e in r["events"] if e["source_type"] == "official"]
    assert official and official[0]["sentiment"] == "not scored" and official[0]["url"].startswith("https://www.sec.gov/")
    earn = next(e for e in r["events"] if e["type"] == "earnings" and e["source_type"] == "news")
    assert earn["confirmed_by_filing"] is True
    assert len(r["announcements"]) == 2


# ---------- the entry point (network pieces replaced) ----------
def test_analyze_statuses(monkeypatch):
    monkeypatch.setattr(md, "get_profile", lambda t: {"profile": {"company_name": "Acme Corp"}})
    raw = [{"content": {"title": "Acme profit jumps", "pubDate": nw._iso(ago(1)), "provider": {"displayName": "Reuters"},
                        "canonicalUrl": {"url": "https://example.test/x"}}}]
    monkeypatch.setattr(nw, "_fetch_yahoo", lambda t, count=40: raw)
    monkeypatch.setattr(nw, "_fetch_yahoo_press", lambda t, count=20: [])
    monkeypatch.setattr(nw, "_fetch_filings", lambda t, since: (nw.parse_sec_filings(SEC_SUB(), 1, ago(30)), True))
    r = nw.analyze("ACMEUS1", "NASDAQ", 30)
    assert r["status"] == "ok" and len(r["items"]) == 1 and len(r["announcements"]) == 2
    assert [s["status"] for s in r["sources"]] == ["ok", "ok", "ok"]

    called = []
    monkeypatch.setattr(nw, "_fetch_filings", lambda t, since: called.append(t) or ([], True))
    r = nw.analyze("ACMEIN1.NS", "NSE", 30)
    assert called == [] and r["status"] == "partial" and r["sources"][1]["status"] == "not_available"
    assert r["sources"][2]["name"] == "Company press releases" and r["sources"][2]["status"] == "ok"

    def boom(*a, **k):
        raise RuntimeError("network down")
    monkeypatch.setattr(nw, "_fetch_yahoo", boom)
    monkeypatch.setattr(nw, "_fetch_yahoo_press", boom)
    monkeypatch.setattr(nw, "_fetch_filings", boom)
    r = nw.analyze("ACMEUS2", "NASDAQ", 30)
    assert r["status"] == "unavailable" and r["items"] == [] and r["sources"][0]["detail"] == "network down"


# ---------- company press releases (official announcements for any market) ----------
def press_raw(title, days, publisher="Business Wire", summary=""):
    return {"content": {"title": title, "summary": summary, "pubDate": nw._iso(ago(days)) if days is not None else None,
                        "provider": {"displayName": publisher}, "canonicalUrl": {"url": f"https://example.test/pr/{abs(hash(title)) % 10**6}"}}}


def test_press_releases_are_parsed_filtered_and_typed():
    raw = [press_raw("Acme to acquire Beta Corp in all-cash deal", 2),
           press_raw("Acme announces fourth quarter earnings date", 40),          # outside the window
           press_raw("Acme undated release", None),                                # no date, never guessed
           {"title": ""}]
    out = nw.parse_press_releases(raw, ago(30), NOW)
    assert len(out) == 1
    p = out[0]
    assert p["form"] == "Press release" and p["source_type"] == "official" and p["publisher"] == "Business Wire"
    assert p["event"] == "acquisition" and p["url"].startswith("https://example.test/pr/")
    assert nw.parse_press_releases(None, ago(30), NOW) == []


def test_press_releases_become_official_events_without_sentiment():
    pr = nw.parse_press_releases([press_raw("Acme reports record quarterly revenue and raises guidance", 1)], ago(30), NOW)
    r = report([item("Acme profit jumps", 2, "Reuters")], pr)
    ev = [e for e in r["events"] if e["source_type"] == "official"]
    assert ev and ev[0]["source"] == "Business Wire" and ev[0]["sentiment"] == "not scored" and ev[0]["type"] == "earnings"
    assert r["announcements"][0]["form"] == "Press release" and r["announcements"][0]["publisher"] == "Business Wire"


def test_analyze_adds_press_releases_for_indian_stocks_and_does_not_double_count(monkeypatch):
    monkeypatch.setattr(md, "get_profile", lambda t: {"profile": {"company_name": "Acme Corp"}})
    same = press_raw("Acme wins $1 billion contract", 1)
    monkeypatch.setattr(nw, "_fetch_yahoo", lambda t, count=40: [same, press_raw("Acme shares rise on strong demand", 2, "Reuters")])
    monkeypatch.setattr(nw, "_fetch_yahoo_press", lambda t, count=20: [same])
    r = nw.analyze("ACMEIN2.NS", "NSE", 30)
    assert [i["title"] for i in r["items"]] == ["Acme shares rise on strong demand"]      # the release is not also news
    assert len(r["announcements"]) == 1 and r["sources"][2]["count"] == 1


def test_press_release_source_failure_does_not_break_the_report(monkeypatch):
    monkeypatch.setattr(md, "get_profile", lambda t: {"profile": {"company_name": "Acme Corp"}})
    monkeypatch.setattr(nw, "_fetch_yahoo", lambda t, count=40: [press_raw("Acme profit jumps", 1, "Reuters")])

    def unsupported(*a, **k):
        raise md.ProviderError("This yfinance version cannot fetch press releases. Update yfinance to use them.")
    monkeypatch.setattr(nw, "_fetch_yahoo_press", unsupported)
    r = nw.analyze("ACMEIN3.NS", "NSE", 30)
    assert r["status"] == "partial" and len(r["items"]) == 1
    assert r["sources"][2]["status"] == "failed" and any("press releases" in n for n in r["data_notes"])
