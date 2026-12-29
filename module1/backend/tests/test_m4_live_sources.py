"""Official announcements (SEC EDGAR / BSE), live stock search and live sector peers.

Every HTTP call is replaced by a fake response: the tests never touch the network. They prove the parsing, the safety checks
(wrong BSE company is rejected, missing SEC identity is explained) and that failures become limitations, never invented data.
They do NOT prove the real servers still answer in this format - run `python -m app.tools.check_live` for that.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

import app.announcements as an
import app.live_search as ls
import app.peers as peers_mod
from app import catalog
from app.agents import build_context, run_agent
from app.catalog import Stock, lookup
from app.config import settings

NOW = datetime.now(timezone.utc)


class Resp:
    def __init__(self, payload, status=200):
        self._p, self.status_code = payload, status
        self.text = json.dumps(payload) if not isinstance(payload, str) else payload

    def json(self):
        return self._p

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def day(n):
    return (NOW - timedelta(days=n)).date().isoformat()


# ------------------------------------------------------------------------------------------------- EDGAR
def edgar_fake(extra=None):
    submissions = {"filings": {"recent": {
        "form": ["8-K", "10-Q", "4", "8-K", "10-K"],
        "filingDate": [day(5), day(40), day(41), day(60), day(400)],          # the 10-K is older than the 180-day window
        "accessionNumber": ["0000320193-26-000010", "0000320193-26-000008", "0000320193-26-000007", "0000320193-26-000005", "0000320193-25-000001"],
        "primaryDocument": ["a8k.htm", "a10q.htm", "form4.xml", "b8k.htm", "a10k.htm"],
        "items": ["2.02,9.01", "", "", "1.01,2.01", ""],
        "primaryDocDescription": ["8-K", "10-Q", "4", "8-K", "10-K"]}}}

    def get(url, **kw):
        if extra:
            extra.append((url, kw.get("headers")))
        if url == an.SEC_TICKERS:
            return Resp({"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."}})
        if "submissions/CIK0000320193" in url:
            return Resp(submissions)
        raise AssertionError(f"unexpected URL {url}")
    return get


@pytest.fixture(autouse=True)
def real_announcements(monkeypatch):
    monkeypatch.setattr(settings, "announcements_provider", "auto")
    monkeypatch.setattr(settings, "sec_user_agent", "Test Student test@example.com")
    an._cik_cache.update(at=0.0, map={})
    ls._cache.clear()


def test_edgar_lists_recent_key_filings_with_links_and_events(monkeypatch):
    calls = []
    monkeypatch.setattr(an.httpx, "get", edgar_fake(calls))
    f = an.fetch_announcements(lookup("AAPL", "NASDAQ"))
    forms = [a.form for a in f.data]
    assert forms == ["8-K", "10-Q", "8-K"]                      # Form 4 ignored (not a key form), the old 10-K is outside the window
    first = f.data[0]
    assert "Results of operations" in first.title and "earnings" in first.events and "Financial statements and exhibits" not in first.title
    assert first.url == "https://www.sec.gov/Archives/edgar/data/320193/000032019326000010/a8k.htm"
    assert set(f.data[2].events) >= {"agreement", "acquisition"}
    assert f.source == "SEC EDGAR filings" and not f.synthetic
    assert all(h["User-Agent"] == "Test Student test@example.com" for _, h in calls)   # SEC requires identification


def test_edgar_without_user_agent_explains_what_to_set(monkeypatch):
    monkeypatch.setattr(settings, "sec_user_agent", "")
    monkeypatch.setattr(an.httpx, "get", edgar_fake())
    with pytest.raises(an.AnnouncementError, match="SEC_USER_AGENT"):
        an.fetch_announcements(lookup("AAPL", "NASDAQ"))


def test_edgar_unknown_ticker_and_network_failure(monkeypatch):
    monkeypatch.setattr(an.httpx, "get", edgar_fake())
    with pytest.raises(an.AnnouncementError, match="not found in the SEC company list"):
        an.fetch_announcements(Stock("ZZZZ", "Nothing Corp", "NASDAQ"))
    an._cik_cache.update(at=0.0, map={})
    monkeypatch.setattr(an.httpx, "get", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    with pytest.raises(an.AnnouncementError, match="offline"):
        an.fetch_announcements(lookup("AAPL", "NASDAQ"))


# ---------------------------------------------------------------------------------------------------- BSE
def bse_fake(rows):
    def get(url, **kw):
        assert url == an.BSE_API and kw["params"]["strScrip"] and "bseindia.com" in kw["headers"]["Referer"]
        return Resp({"Table": rows})
    return get


RIL = [{"SLONGNAME": "RELIANCE INDUSTRIES LTD", "NEWSSUB": "Outcome of Board Meeting - quarterly results", "NEWS_DT": "2026-12-01T10:30:00",
        "CATEGORYNAME": "Board Meeting", "SUBCATNAME": "Outcome of Board Meeting", "ATTACHMENTNAME": "abc.pdf"},
       {"SLONGNAME": "RELIANCE INDUSTRIES LTD", "NEWSSUB": "Acquisition of stake in subsidiary", "NEWS_DT": "2026-11-20T09:00:00",
        "CATEGORYNAME": "Company Update", "SUBCATNAME": "Acquisition", "ATTACHMENTNAME": ""}]


def test_bse_announcements_parsed_with_attachment_link_and_ist_date(monkeypatch):
    monkeypatch.setattr(an.httpx, "get", bse_fake(RIL))
    f = an.fetch_announcements(lookup("RELIANCE", "NSE"))
    a = f.data[0]
    assert a.url == "https://www.bseindia.com/xml-data/corpfiling/AttachLive/abc.pdf" and a.source == "BSE India"
    assert a.published_at.utcoffset() == timedelta(hours=5, minutes=30)
    assert "earnings" in a.events and "acquisition" in f.data[1].events
    assert f.data[1].url.startswith("https://www.bseindia.com/corporates/ann.html")      # no attachment -> page link, never invented


def test_bse_rejects_a_scrip_code_that_belongs_to_another_company(monkeypatch):
    wrong = [{**RIL[0], "SLONGNAME": "SOME OTHER COMPANY LTD"}]
    monkeypatch.setattr(an.httpx, "get", bse_fake(wrong))
    with pytest.raises(an.AnnouncementError, match="does not match"):
        an.fetch_announcements(lookup("RELIANCE", "NSE"))


def test_bse_unknown_symbol_without_code_is_explained(monkeypatch):
    monkeypatch.setattr(an.httpx, "get", bse_fake(RIL))
    with pytest.raises(an.AnnouncementError, match="No BSE scrip code"):
        an.fetch_announcements(Stock("NEWCO", "New Company Ltd", "NSE"))
    f = an.fetch_announcements(Stock("500325", "Reliance Industries", "BSE"))             # a numeric ticker IS the scrip code
    assert len(f.data) == 2


def test_announcements_can_be_switched_off_or_demoed(monkeypatch):
    monkeypatch.setattr(settings, "announcements_provider", "none")
    with pytest.raises(an.AnnouncementError, match="switched off"):
        an.fetch_announcements(lookup("AAPL", "NASDAQ"))
    monkeypatch.setattr(settings, "announcements_provider", "demo")
    f = an.fetch_announcements(lookup("AAPL", "NASDAQ"))
    assert f.synthetic and all(a.title.startswith("[SAMPLE]") for a in f.data)


# -------------------------------------------------------------------------------------------- news agent
def test_news_agent_shows_official_announcements_next_to_headlines(monkeypatch):
    monkeypatch.setattr(settings, "news_provider", "demo")
    monkeypatch.setattr(an.httpx, "get", edgar_fake())
    n = run_agent("news", build_context(lookup("AAPL", "NASDAQ"), "1Y"))
    assert n.status == "Completed" and len(n.announcements) == 3 and n.announcements[0].form == "8-K"
    assert any(s.name == "SEC EDGAR filings" for s in n.sources)
    text = " ".join(f.text for f in n.findings)
    assert "official announcement" in text.lower() and "earnings" in text.lower()
    assert "not read" in " ".join(n.limitations)          # honest about what was (not) analysed
    assert not n.announcements_note


def test_announcement_failure_is_a_limitation_and_headlines_still_work(monkeypatch):
    monkeypatch.setattr(settings, "sec_user_agent", "")
    n = run_agent("news", build_context(lookup("AAPL", "NASDAQ"), "1Y"))
    assert n.status == "Completed" and n.articles and n.announcements == []
    assert "SEC_USER_AGENT" in n.announcements_note
    assert any("Official announcements are unavailable" in l for l in n.limitations)


def test_headline_failure_but_announcements_ok_is_partial_not_unavailable(monkeypatch):
    import app.news_data as nd
    monkeypatch.setattr(settings, "news_provider", "yahoo")
    edgar = edgar_fake()

    def get(url, **kw):   # httpx is one shared module, so a single fake routes by URL: Yahoo feed down, SEC fine
        if "feeds.finance.yahoo.com" in url:
            raise RuntimeError("feed down")
        return edgar(url, **kw)
    monkeypatch.setattr(nd.httpx, "get", get)
    n = run_agent("news", build_context(lookup("AAPL", "NASDAQ"), "1Y"))
    assert n.status == "Completed" and n.articles == [] and n.tone is None and len(n.announcements) == 3
    assert any("feed down" in l for l in n.limitations) and "No headlines" in n.summary


def test_report_contains_announcements_table(user_client, monkeypatch):
    monkeypatch.setattr(settings, "announcements_provider", "demo")      # the full workflow must stay offline in tests
    tid = user_client.post("/api/research", json={"ticker": "MSFT", "market": "NASDAQ", "analysis_period": "1Y"}).json()["task_id"]
    rep = user_client.get(f"/api/research/{tid}/report").json()
    assert "Official announcements" in json.dumps(rep)
    md = user_client.get(f"/api/research/{tid}/report.md").text
    assert "Official announcements" in md and "SAMPLE" in md


# ------------------------------------------------------------------------------------------- live search
def yahoo_search_fake(quotes):
    return lambda url, **kw: Resp({"quotes": quotes})


QUOTES = [
    {"symbol": "ZOMATO.NS", "exchange": "NSI", "quoteType": "EQUITY", "longname": "Zomato Limited"},
    {"symbol": "ZOMATO.BO", "exchange": "BSE", "quoteType": "EQUITY", "shortname": "ZOMATO"},
    {"symbol": "ZM", "exchange": "NMS", "quoteType": "EQUITY", "shortname": "Zoom Communications"},
    {"symbol": "ZOMATO-W", "exchange": "NSI", "quoteType": "MUTUALFUND", "shortname": "ignored"},
    {"symbol": "ZZZ.L", "exchange": "LSE", "quoteType": "EQUITY", "shortname": "wrong exchange"},
]


def test_live_search_maps_exchanges_and_ignores_the_rest(monkeypatch):
    monkeypatch.setattr(settings, "market_data_provider", "yahoo")
    monkeypatch.setattr(ls.httpx, "get", yahoo_search_fake(QUOTES))
    found = ls.search_live("zomato")
    assert [(s.ticker, s.market) for s in found] == [("ZOMATO", "NSE"), ("ZOMATO", "BSE"), ("ZM", "NASDAQ")]
    assert found[0].name == "Zomato Limited"
    assert [s.market for s in ls.search_live("zomato", "NSE")] == ["NSE"]


def test_live_search_is_off_for_demo_and_never_raises_when_offline(monkeypatch):
    monkeypatch.setattr(ls.httpx, "get", yahoo_search_fake(QUOTES))
    assert ls.search_live("zomato") == []                                   # demo provider: no network use at all
    monkeypatch.setattr(settings, "market_data_provider", "yahoo")
    monkeypatch.setattr(ls.httpx, "get", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    assert ls.search_live("zomato") == []


def test_unknown_ticker_resolves_through_live_search_only_when_real_data_is_on(monkeypatch):
    monkeypatch.setattr(ls.httpx, "get", yahoo_search_fake(QUOTES))
    assert lookup("ZOMATO", "NSE") is None
    with pytest.raises(ValueError, match="not a supported"):
        catalog.validate_research_request("ZOMATO", "NSE", "1Y")
    monkeypatch.setattr(settings, "market_data_provider", "yahoo")
    s = catalog.validate_research_request("ZOMATO", "NSE", "1Y")
    assert (s.ticker, s.market, s.name) == ("ZOMATO", "NSE", "Zomato Limited")
    assert lookup("TCS", "NSE").name == "Tata Consultancy Services"          # built-in list still wins, no network needed
    assert lookup("ZOMATO", "NYSE") is None                                  # right name, wrong market


def test_search_endpoint_merges_builtin_and_live_results(user_client, monkeypatch):
    monkeypatch.setattr(settings, "market_data_provider", "yahoo")
    monkeypatch.setattr(ls.httpx, "get", yahoo_search_fake(QUOTES))
    r = user_client.get("/api/stocks/search", params={"q": "zomato"}).json()
    assert [x["ticker"] for x in r] == ["ZOMATO", "ZOMATO", "ZM"]
    r = user_client.get("/api/stocks/search", params={"q": "tata", "market": "NSE"}).json()
    assert any(x["ticker"] == "TCS" for x in r)                              # built-in hit still first even though Yahoo has no 'tata'


# ---------------------------------------------------------------------------------------------- live peers
def fin(rev, ni, eq, debt):
    return {"currency": "USD", "periods": ["2024-12-31"], "income_statement": {"total_revenue": [rev], "net_income": [ni], "gross_profit": [None], "operating_income": [None]},
            "balance_sheet": {"total_assets": [None], "total_debt": [debt], "stockholders_equity": [eq], "cash": [None]},
            "cash_flow": {"operating_cash_flow": [None], "free_cash_flow": [None], "capital_expenditure": [None]},
            "per_share": {"eps": [None], "shares_outstanding": [None]}, "missing_metrics": []}


PEER_FIN = {"MSFT": fin(200, 80, 250, 50), "GOOGL": fin(300, 90, 300, 30), "AMZN": fin(500, 30, 150, 90), "BADCO": None}


def fake_peer_stack(monkeypatch, similar=("MSFT", "GOOGL", "AMZN", "BADCO", "AAPL"), mine=None):
    from app.market_data import Fetched, MarketDataError
    monkeypatch.setattr(peers_mod.httpx, "get", lambda url, **kw: Resp({"finance": {"result": [{"recommendedSymbols": [{"symbol": s} for s in similar]}]}}))

    def fake_fin(stock):
        d = mine if stock.ticker == "AAPL" else PEER_FIN.get(stock.ticker)
        if d is None:
            raise MarketDataError("no statements")
        return Fetched(d, "Yahoo Finance (annual fundamentals time-series)", "https://finance.yahoo.com", False, NOW)
    monkeypatch.setattr(peers_mod, "fetch_financials", fake_fin)
    import app.agents.fundamental as fund
    monkeypatch.setattr(fund, "fetch_financials", fake_fin)
    monkeypatch.setattr(settings, "market_data_provider", "yahoo")


def test_peer_block_has_median_members_and_skips_failing_peers(monkeypatch):
    fake_peer_stack(monkeypatch)
    block = peers_mod.live_peer_block(lookup("AAPL", "NASDAQ"), fin(400, 100, 60, 120))
    assert block["count"] == 3 and [m["company"] for m in block["members"]] == ["AMZN", "GOOGL", "MSFT"]   # BADCO dropped, AAPL itself excluded
    assert block["median"]["net_margin"] == pytest.approx(0.30) and block["company"]["net_margin"] == pytest.approx(0.25)
    assert block["company"]["debt_to_equity"] == pytest.approx(2.0) and block["year"] == 2024


def test_too_few_usable_peers_is_an_error_not_an_estimate(monkeypatch):
    fake_peer_stack(monkeypatch, similar=("MSFT", "BADCO"))
    with pytest.raises(peers_mod.PeerError, match="at least 2"):
        peers_mod.live_peer_block(lookup("AAPL", "NASDAQ"), fin(400, 100, 60, 120))


def test_indian_peers_keep_the_exchange_suffix_filter(monkeypatch):
    fake_peer_stack(monkeypatch, similar=("INFY.NS", "WIPRO.NS", "AAPL", "HCLTECH.BO"))
    assert peers_mod.similar_symbols(lookup("TCS", "NSE")) == ["INFY", "WIPRO"]


def test_fundamental_agent_uses_live_peers_for_a_company_outside_the_dataset(monkeypatch):
    c = build_context(lookup("AAPL", "NASDAQ"), "1Y")
    fake_peer_stack(monkeypatch, mine=fin(400, 100, 60, 120))
    f = run_agent("fundamental", c)
    assert f.status == "Completed" and f.peers and f.peers["count"] == 3
    assert any("peer median" in x.text for x in f.findings)
    assert any("similar companies" in s.name for s in f.sources)
    assert not any("Peer comparison is unavailable" in l for l in f.limitations)


def test_fundamental_agent_reports_when_live_peers_fail(monkeypatch):
    c = build_context(lookup("AAPL", "NASDAQ"), "1Y")
    fake_peer_stack(monkeypatch, mine=fin(400, 100, 60, 120))
    monkeypatch.setattr(peers_mod.httpx, "get", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    f = run_agent("fundamental", c)
    assert f.status == "Completed" and f.peers is None
    assert any("Peer comparison is unavailable" in l and "offline" in l for l in f.limitations)


def test_peer_stats_skip_a_half_empty_newest_column():
    d = fin(None, None, 60, 120)
    d["periods"] = ["2023-12-31", "2024-12-31", "2025-12-31"]
    d["income_statement"] = {"total_revenue": [100, 200, None], "net_income": [10, 50, None], "gross_profit": [None] * 3, "operating_income": [None] * 3}
    d["balance_sheet"] = {"total_assets": [None] * 3, "total_debt": [30, 40, 50], "stockholders_equity": [20, 100, 110], "cash": [None] * 3}
    stats, period = peers_mod.latest_stats(d)
    assert period == "2024-12-31" and stats["net_margin"] == 0.25 and stats["roe"] == 0.5 and stats["debt_to_equity"] == 0.4
    assert peers_mod.latest_stats({"periods": ["2025-12-31"], "income_statement": {"total_revenue": [None], "net_income": [None]}}) == ({k: None for k in peers_mod.KEYS}, None)


def test_live_search_uses_the_symbol_suffix_even_if_the_exchange_code_is_unexpected(monkeypatch):
    monkeypatch.setattr(settings, "market_data_provider", "yahoo")
    odd = [{"symbol": "ETERNAL.NS", "exchange": "XYZ", "quoteType": "EQUITY", "longname": "Eternal Limited"},
           {"symbol": "RELIANCE.BO", "exchange": "", "exchDisp": "Bombay", "quoteType": "EQUITY", "shortname": "RELIANCE"}]
    monkeypatch.setattr(ls.httpx, "get", yahoo_search_fake(odd))
    assert [(s.ticker, s.market) for s in ls.search_live("eternal")] == [("ETERNAL", "NSE"), ("RELIANCE", "BSE")]
