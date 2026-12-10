"""Event categories, unconfirmed wording, company relevance and SEC filing parsing."""

from datetime import UTC, datetime, timedelta

import pytest

from app.agents.news import events as ev
from app.services.filings import SecEdgarFilings, describe_filing


@pytest.mark.parametrize(
    ("text", "first"),
    [
        ("Infosys Q2 results: net profit up 5%", "earnings"),
        ("TCS to acquire Best Buy's tech centre in $300m deal", "merger_acquisition"),
        ("SEBI fines company over disclosure lapses", "legal_regulatory"),
        ("Company raises full-year revenue guidance", "earnings"),  # 'revenue' is also an earnings word
        ("Company raises full-year guidance", "guidance"),
        ("Goldman upgrades the stock, sees 30% upside", "analyst_rating"),
        ("CEO resigns after ten years", "management"),
        ("Board approves share buyback and special dividend", "capital"),
        ("Company signs partnership with Accenture", "deal"),
        ("Company to launch new plant in Gujarat", "business"),
    ],
)
def test_event_categories(text, first):
    assert ev.classify_events(text)[0] == first


def test_story_without_event_words():
    assert ev.classify_events("Five things to watch this week") == []


def test_project_is_not_guidance():
    assert "guidance" not in ev.classify_events("Company plans coal-to-gas project in Andhra Pradesh")


def test_uncertain_wording():
    assert ev.uncertainty_terms("Firm reportedly in talks to buy rival, sources said") == ["reportedly", "sources said", "in talks"]
    assert ev.uncertainty_terms("Firm reports record quarterly profit") == []


def test_company_aliases():
    assert ev.company_aliases("INFY", "Infosys Limited") == ["Infosys", "INFY"]
    assert ev.company_aliases("AAPL", "Apple Inc.")[:2] == ["Apple", "iPhone"]
    # "Tata" alone would also match Tata Motors or Tata Steel, so it is not used.
    assert "Tata" not in ev.company_aliases("TCS", "Tata Consultancy Services Limited")
    assert "Tata Consultancy Services" in ev.company_aliases("TCS", "Tata Consultancy Services Limited")
    assert ev.company_aliases("C", "Citigroup Inc.") == ["Citigroup"]  # one-letter ticker is never used


def test_mentions_rules():
    aliases = ev.company_aliases("TCS", "Tata Consultancy Services Limited")
    assert ev.mentions("TCS shares rise as AI revenue offsets slow growth", aliases)
    assert not ev.mentions("Tcs is a common abbreviation", aliases)  # tickers must be in capitals
    assert ev.mentions("tata consultancy wins a contract", aliases)  # names ignore case
    assert not ev.mentions("Tata Motors launches a new car", aliases)
    assert not ev.mentions("Infosys and Wipro gain", aliases)


# ---------- SEC filings ----------


def test_describe_8k_by_item_numbers():
    title, categories = describe_filing("8-K", "2.02,9.01")
    assert title == "8-K: Results of operations and financial condition (item 2.02)"
    assert categories == ("earnings",)
    title, categories = describe_filing("8-K", "5.02,8.01")
    assert categories == ("management", "announcement")


def test_describe_other_forms():
    assert describe_filing("10-Q", "") == ("10-Q: Quarterly report", ("earnings",))
    assert describe_filing("8-K", "") == ("8-K: Current report (material event)", ("announcement",))


def test_sec_client_parses_recent_filings(monkeypatch):
    today = datetime.now(UTC).date()
    ticker_map = {"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."}}
    submissions = {"filings": {"recent": {
        "form": ["8-K", "4", "10-Q", "8-K"],
        "filingDate": [str(today - timedelta(days=d)) for d in (2, 3, 40, 200)],
        "accessionNumber": ["0000320193-26-000101", "0000320193-26-000100", "0000320193-26-000090", "0000320193-25-000050"],
        "primaryDocument": ["a8k.htm", "form4.xml", "q.htm", "old.htm"],
        "items": ["2.02,9.01", "", "", "8.01"],
    }}}
    client = SecEdgarFilings("test-agent")
    monkeypatch.setattr(client, "_get_json", lambda url, ttl: ticker_map if "company_tickers" in url else submissions)

    filings = client.recent_filings("AAPL", days=90)
    assert [f.form for f in filings] == ["8-K", "10-Q"]  # form 4 (insider trade) skipped, 200-day-old 8-K too old
    assert filings[0].categories == ("earnings",)
    assert filings[0].url == "https://www.sec.gov/Archives/edgar/data/320193/000032019326000101/a8k.htm"
    assert filings[0].filed_on == today - timedelta(days=2)
    assert client.recent_filings("ZZZZ", days=90) == []  # not an SEC registrant


def test_sec_client_handles_share_classes(monkeypatch):
    client = SecEdgarFilings("test-agent")
    ticker_map = {"0": {"cik_str": 1067983, "ticker": "BRK-B", "title": "Berkshire Hathaway"}}
    monkeypatch.setattr(client, "_get_json", lambda url, ttl: ticker_map if "company_tickers" in url
                        else {"filings": {"recent": {}}})
    assert client._cik("BRK.B") == 1067983
