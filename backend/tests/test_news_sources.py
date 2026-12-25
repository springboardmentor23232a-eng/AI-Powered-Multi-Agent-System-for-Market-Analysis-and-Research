"""Parser tests for Module 5 sources. The payloads are small samples written in the real SEC / Yahoo / Google formats
(no internet); they test the parsing code, not the live services."""
from datetime import timezone

from app import news_sources as S

SEC = {"cik": "1045810", "name": "NVIDIA CORP", "filings": {"recent": {
    "accessionNumber": ["0001045810-26-000010", "0001045810-26-000009", "0001045810-26-000008", "0001045810-26-000007"],
    "filingDate": ["2026-11-20", "2026-11-19", "2026-11-18", "2026-11-17"],
    "acceptanceDateTime": ["2026-11-20T21:05:11.000Z", "2026-11-19T13:00:00.000Z", None, "2026-11-17T09:00:00.000Z"],
    "form": ["10-Q", "8-K", "4", "8-K"],
    "items": ["", "2.02,9.01", "", "5.02"],
    "primaryDocument": ["nvda-20261026.htm", "nvda-8k.htm", "form4.xml", "nvda-8k2.htm"],
}}}


def test_parse_dt_formats():
    assert S.parse_dt(1764000000).tzinfo == timezone.utc
    assert S.parse_dt("2026-11-20T21:05:11.000Z").hour == 21
    assert S.parse_dt("2026-11-20").day == 20
    assert S.parse_dt("Wed, 02 Dec 2026 08:30:00 GMT").month == 12
    assert S.parse_dt("1764000000").year == 2025
    assert S.parse_dt(None) is None and S.parse_dt("not a date") is None


def test_sec_ticker_lookup():
    tj = {"0": {"cik_str": 1045810, "ticker": "NVDA", "title": "NVIDIA CORP"}, "1": {"cik_str": 1067983, "ticker": "BRK-B", "title": "BERKSHIRE"}}
    assert S.sec_find_company(tj, "nvda") == (1045810, "NVIDIA CORP")
    assert S.sec_find_company(tj, "BRK.B") == (1067983, "BERKSHIRE")
    assert S.sec_find_company(tj, "ZZZZ") is None


def test_sec_submissions_become_official_items_with_links_and_dates():
    items = S.parse_sec_submissions(SEC, "NVIDIA Corporation")
    assert [i["form"] for i in items] == ["10-Q", "8-K", "8-K"]            # Form 4 (insider trades) is not an announcement
    q, e, m = items
    assert q["source_type"] == "official" and q["origin"] == "sec_edgar"
    assert q["url"] == "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000010/nvda-20261026.htm"
    assert q["published_at"].hour == 21 and q["title"] == "Form 10-Q: Quarterly report"
    assert e["item_codes"] == ["2.02", "9.01"] and e["title"] == "Form 8-K: Results of Operations and Financial Condition"
    assert "Items reported: 2.02 Results of Operations" in e["summary"]
    assert m["title"] == "Form 8-K: Departure or Appointment of Directors or Officers"


def test_sec_limit_and_empty_payload():
    assert len(S.parse_sec_submissions(SEC, "N", limit=1)) == 1
    assert S.parse_sec_submissions({}, "N") == []


def test_yahoo_new_layout():
    raw = [{"id": "1", "content": {"title": "Nvidia stock jumps on new chip", "summary": "<p>Shares rose.</p>",
                                   "pubDate": "2026-12-01T14:22:00Z", "provider": {"displayName": "Reuters"},
                                   "canonicalUrl": {"url": "https://finance.yahoo.com/news/a.html"}}},
           {"content": {"title": ""}}]
    items = S.parse_yahoo_items(raw, "NVIDIA Corporation", "NVDA")
    assert len(items) == 1
    i = items[0]
    assert i["source_name"] == "Reuters" and i["origin_label"] == "Yahoo Finance" and i["summary"] == "Shares rose."
    assert i["url"].endswith("a.html") and i["published_at"].day == 1 and i["direct"] is True


def test_yahoo_old_layout_and_market_wide_flag():
    raw = [{"title": "Stock market today: Dow slides ahead of CPI", "publisher": "Yahoo Finance", "link": "https://y/b",
            "providerPublishTime": 1764000000}]
    i = S.parse_yahoo_items(raw, "NVIDIA Corporation", "NVDA")[0]
    assert i["direct"] is False and i["published_at"] is not None and i["url"] == "https://y/b"


RSS = """<?xml version="1.0"?><rss><channel>
<item><title>Nvidia wins approval to ship chips - Reuters</title><link>https://news.google.com/rss/articles/abc</link>
<pubDate>Wed, 02 Dec 2026 08:30:00 GMT</pubDate><source url="https://reuters.com">Reuters</source></item>
<item><title>Ten stocks to watch this week - Barron's</title><link>https://news.google.com/rss/articles/def</link>
<pubDate>Wed, 02 Dec 2026 09:00:00 GMT</pubDate><source url="https://barrons.com">Barron's</source></item>
</channel></rss>"""


def test_google_rss_keeps_only_stories_naming_the_company():
    items = S.parse_google_rss(RSS, "NVIDIA Corporation", "NVDA")
    assert len(items) == 1
    i = items[0]
    assert i["title"] == "Nvidia wins approval to ship chips" and i["source_name"] == "Reuters"
    assert i["origin"] == "google_news" and i["published_at"].hour == 8 and i["url"].endswith("abc")


def test_collect_reports_each_source_separately(monkeypatch):
    monkeypatch.setattr(S, "fetch_yahoo", lambda s, c: S.parse_yahoo_items([{"title": "Acme profit up", "link": "https://y/1", "providerPublishTime": 1764000000}], c, s))
    def boom(*a, **k):
        raise RuntimeError("network down")
    monkeypatch.setattr(S, "fetch_google", boom)
    items, status = S.collect("ACME.NS", "NSE", "Acme Ltd", 30, sources=["sec", "yahoo", "google"], client=object())
    by = {s["id"]: s for s in status}
    assert by["sec"]["status"] == "not_applicable" and "NSE/BSE" in by["sec"]["note"]       # honest: no official feed for India
    assert by["yahoo"]["status"] == "ok" and by["yahoo"]["count"] == 1
    assert by["google"]["status"] == "failed" and "network down" in by["google"]["error"]
    assert len(items) == 1


def test_sources_can_be_switched_off(monkeypatch):
    items, status = S.collect("ACME", "NASDAQ", "Acme", 30, sources=[], client=object())
    assert items == [] and {s["status"] for s in status} == {"disabled"}
