"""Module 5 rule tests: pure Python, no internet. The headlines below are made-up test inputs, not real reports."""
from datetime import datetime, timedelta, timezone

from app import news_rules as R
from app.news_sentiment import LexiconEngine, get_engine
from app import news_sentiment

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def mk(title, hours_ago=5.0, origin="yahoo_finance", source="Reuters", source_type="media", direct=True, form=None,
       codes=None, summary="", url=None):
    return {"title": title, "summary": summary, "url": url or f"https://example.com/{abs(hash(title))}",
            "published_at": None if hours_ago is None else NOW - timedelta(hours=hours_ago), "source_name": source,
            "source_type": source_type, "origin": origin, "origin_label": origin, "form": form, "item_codes": codes or [],
            "direct": direct}


def lex(items):
    return LexiconEngine().score(items)


def report(items, **kw):
    args = dict(company="Acme Corporation", symbol="ACME", market="NASDAQ", window_days=30, now=NOW, official_available=False)
    args.update(kw)
    return R.build_report(items, lex, **args)


# ---------------------------------------------------------------- event classification
def test_event_categories_from_keywords():
    c = lambda t: R.classify_event(t)["category"]
    assert c("Acme to acquire Widget Co in $2 billion deal") == R.MA
    assert c("SEC opens investigation into Acme accounting") == R.REG
    assert c("Acme third-quarter earnings beat estimates") == R.EARNINGS
    assert c("Acme CFO resigns after six years") == R.MGMT
    assert c("Acme announces new share buyback") == R.DIV
    assert c("Analyst upgrades Acme to buy") == R.ANALYST
    assert c("Stocks to buy now as markets wobble") == R.GENERAL          # 'to buy' alone is not an acquisition
    assert R.classify_event("Acme to acquire Widget")["cues"] == ["acquire"]


def test_sec_items_and_forms_decide_official_category():
    assert R.classify_event("Form 8-K", form="8-K", item_codes=["2.02", "9.01"])["category"] == R.EARNINGS
    assert R.classify_event("Form 8-K", form="8-K", item_codes=["5.02"])["category"] == R.MGMT
    assert R.classify_event("Form 8-K", form="8-K", item_codes=["9.01"])["category"] == R.OTHER_FILING   # exhibits never decide
    assert R.classify_event("Form 10-Q", form="10-Q")["category"] == R.EARNINGS
    assert R.classify_event("Form 8-K", form="8-K", item_codes=["2.01", "9.01"])["category"] == R.MA


# ---------------------------------------------------------------- sentiment word list
def test_lexicon_labels():
    s = lambda t: R.lexicon_sentiment(t)
    assert s("Acme profit surges as record revenue lifts outlook")["label"] == "positive"
    assert s("Acme shares plunge after fraud probe")["label"] == "negative"
    assert s("Acme schedules annual meeting for May")["label"] == "neutral"
    assert s("Acme schedules annual meeting for May")["confidence"] == 0.0


def test_lexicon_negation_and_phrases():
    assert R.lexicon_sentiment("Acme fails to beat expectations")["label"] == "negative"
    assert R.lexicon_sentiment("Acme raises guidance for the year")["label"] == "positive"
    assert R.lexicon_sentiment("Acme cuts guidance, warns on demand")["label"] == "negative"
    assert R.lexicon_sentiment("Acme CEO salary cut to $1")["label"] == "neutral"       # a bare 'cut' is not negative


def test_lexicon_confidence_is_labelled_as_strength_not_probability():
    s = R.lexicon_sentiment("Shares plunge on fraud probe")
    assert s["confidence_kind"] == "lexicon_strength" and 0 < s["confidence"] <= 1


def test_official_sentiment_is_by_filing_type_only():
    assert R.official_sentiment(["4.02"], "8-K")["label"] == "negative"
    n = R.official_sentiment(["2.02"], "8-K")
    assert n["label"] == "neutral" and n["basis"] == "filing_type" and n["confidence"] is None


# ---------------------------------------------------------------- uncertainty
def test_uncertainty_detection():
    assert "reportedly" in R.uncertainty("Acme reportedly in talks to buy Widget")
    assert "in talks" in R.uncertainty("Acme reportedly in talks to buy Widget")
    assert R.uncertainty("May earnings beat forecasts") == []          # the month is not a hedge
    assert "may" in R.uncertainty("Acme may raise prices next year")
    assert R.uncertainty("Is Acme a buy?") == ["question headline"]
    assert R.uncertainty("Acme reports third-quarter earnings") == []


# ---------------------------------------------------------------- names and duplicates
def test_company_mentions():
    assert R.core_name("NVIDIA Corporation") == "NVIDIA"
    assert R.core_name("Bank of America Corporation") == "Bank of"
    assert R.mentions_company("Nvidia stock jumps on demand", "NVIDIA Corporation", "NVDA")
    assert R.mentions_company("Why NVDA fell today", "NVIDIA Corporation", "NVDA")
    assert not R.mentions_company("Stock market today: Dow slides", "NVIDIA Corporation", "NVDA")
    assert not R.mentions_company("Nvidiana festival opens", "NVIDIA Corporation", "NVDA")


def test_duplicates_are_merged_and_outlets_listed():
    a = mk("Acme to acquire Widget Co for $2 billion", origin="yahoo_finance", source="Reuters")
    b = mk("Acme to acquire Widget Co for $2 billion - Bloomberg", origin="google_news", source="Bloomberg")
    c = mk("Acme opens new factory in Texas", origin="google_news", source="AP")
    kept, removed = R.dedupe([a, b, c])
    assert removed == 1 and len(kept) == 2
    merged = next(k for k in kept if "Widget" in k["title"])
    assert merged["also_reported_by"] == ["Bloomberg"]


def test_filings_are_never_merged_with_media():
    f = mk("Form 8-K: Results of Operations", origin="sec_edgar", source="SEC EDGAR", source_type="official", form="8-K", url="https://sec/x")
    m = mk("Form 8-K: Results of Operations", origin="google_news")
    kept, removed = R.dedupe([f, m])
    assert removed == 0 and len(kept) == 2


# ---------------------------------------------------------------- overall score (matches the reference example: 16/1/8 -> 66)
def test_overall_score_formula():
    assert R._overall(16, 1, 8) == (66, "Positive")
    assert R._overall(3, 4, 3) == (50, "Mixed")
    assert R._overall(0, 5, 0) == (50, "Neutral")
    assert R._overall(1, 1, 0)[1] == "Insufficient data"
    assert R._overall(0, 0, 0) == (None, "No news")
    assert R._overall(1, 2, 8)[1] == "Negative"


# ---------------------------------------------------------------- full report
def test_report_counts_window_dates_and_links():
    items = [
        mk("Acme profit surges on record revenue", hours_ago=3),
        mk("Acme shares plunge after fraud probe", hours_ago=30),
        mk("Acme holds annual meeting", hours_ago=60),
        mk("Old Acme story about profit growth", hours_ago=24 * 45),          # outside the 30-day window
        mk("Acme undated story on growth", hours_ago=None),                     # no date: kept, but shown as unavailable
    ]
    r = report(items)
    assert r["dropped"]["outside_window"] == 1 and r["dropped"]["missing_date"] == 1
    assert r["overall"]["total"] == 4
    assert [i["title"] for i in r["items"]][-1] == "Acme undated story on growth"       # undated sorts last
    assert all(i["url"] for i in r["items"])
    assert next(i for i in r["items"] if "undated" in i["title"])["published_at_iso"] is None


def test_future_dates_are_not_trusted():
    r = report([mk("Acme profit surges", hours_ago=-24 * 5)])
    assert r["items"][0]["published_at_iso"] is None and r["dropped"]["missing_date"] == 1


def test_market_wide_items_are_listed_but_not_scored():
    items = [mk("Acme profit surges", hours_ago=2), mk("Stock market today: stocks plunge on inflation fears", hours_ago=2, direct=False)]
    r = report(items)
    assert len(r["items"]) == 2 and r["overall"]["total"] == 1 and r["overall"]["positive"] == 1 and r["overall"]["negative"] == 0
    assert "market-wide" in r["summary_text"]


def test_high_conflict_when_reports_split_like_the_reference_example():
    pos_words = ["hospital", "tokyo", "solar", "battery", "cloud", "mexico", "rocket", "retail", "pharma", "robot", "cinema", "bridge",
                 "harbor", "satellite", "farm", "airline"]
    neg_words = ["pipeline", "vaccine", "mining", "steel", "software", "tires", "cement", "oil"]
    items = ([mk(f"Acme {w} unit profit surges on record sales", hours_ago=10 + i, source=f"Outlet{i}") for i, w in enumerate(pos_words)]
             + [mk(f"Acme {w} business faces fraud probe and lawsuit", hours_ago=10 + i, source=f"Wire{i}") for i, w in enumerate(neg_words)]
             + [mk("Acme holds a meeting today", hours_ago=12)])
    r = report(items, window_days=30)
    c = r["conflicts"]
    assert (c["positive"], c["negative"]) == (16, 8) and c["level"] == "High"
    assert "Conflicting sentiment detected (16 positive vs 8 negative reports)" in c["message"]
    assert r["overall"]["label"] == "Positive" and r["overall"]["score"] == 66 and r["overall"]["total"] == 25


def test_low_conflict_message_does_not_claim_the_news_is_true():
    r = report([mk("Acme profit surges", hours_ago=100), mk("Acme record revenue", hours_ago=110, source="AP"),
                mk("Acme growth beats forecasts", hours_ago=120, source="WSJ")])
    assert r["conflicts"]["level"] == "Low"
    assert "does not guarantee" in r["conflicts"]["message"]
    fresh = report([mk("Acme profit surges", hours_ago=2)])          # one fresh single-source report: noted, not called a conflict
    assert fresh["conflicts"]["message"].startswith("No conflicting sentiment was found, but there are 1 single-source")


def test_uncertain_and_emerging_status():
    r = report([mk("Acme reportedly in talks to acquire Widget", hours_ago=30),
                mk("Acme to acquire Widget in $2 billion deal", hours_ago=2, source="Reuters"),
                mk("Acme holds meeting", hours_ago=2)])
    st = {i["title"]: i["status"] for i in r["items"]}
    assert st["Acme reportedly in talks to acquire Widget"] == "uncertain"
    assert st["Acme to acquire Widget in $2 billion deal"] == "emerging"        # one source, under 24 hours, a corporate event
    assert st["Acme holds meeting"] == "reported"
    assert r["conflicts"]["uncertain_count"] == 1


def test_media_event_is_matched_to_an_official_filing_only_when_sec_was_checked():
    filing = mk("Form 8-K: Completion of Acquisition or Disposition of Assets", hours_ago=20, origin="sec_edgar", source="SEC EDGAR",
                source_type="official", form="8-K", codes=["2.01"], url="https://www.sec.gov/x")
    news = mk("Acme completes acquisition of Widget Co", hours_ago=22, source="Reuters")
    other = mk("Acme names new CFO", hours_ago=22, source="AP")
    r = report([filing, news, other], official_available=True)
    d = {i["title"]: i["official_match"] for i in r["items"]}
    assert d["Acme completes acquisition of Widget Co"] is True
    assert d["Acme names new CFO"] is False                                   # no management filing in the retrieved set
    assert r["conflicts"]["unmatched_count"] == 1
    r2 = report([news, other], official_available=False)                      # SEC not reachable/applicable: nothing is claimed
    assert all(i["official_match"] is None for i in r2["items"]) and r2["conflicts"]["unmatched_count"] == 0


def test_opposite_reports_on_one_event_are_flagged():
    r = report([mk("Acme earnings beat estimates as profit surges", hours_ago=5, source="A"),
                mk("Acme earnings miss estimates, shares plunge", hours_ago=6, source="B")])
    ev = r["conflicts"]["event_conflicts"]
    assert len(ev) == 1 and ev[0]["category"] == R.EARNINGS and r["conflicts"]["level"] == "Medium"


def test_key_events_prefer_official_and_have_why_it_matters():
    f = mk("Form 8-K: Results of Operations and Financial Condition", hours_ago=40, origin="sec_edgar", source="SEC EDGAR",
           source_type="official", form="8-K", codes=["2.02"], url="https://www.sec.gov/y")
    n = mk("Acme to acquire Widget Co", hours_ago=2)
    r = report([n, f], official_available=True)
    assert r["key_events"][0]["source_type"] == "official" and r["stats"]["official"] == 1
    assert r["key_events"][0]["why_it_matters"].startswith("Earnings and forward guidance")
    assert "official announcement" in r["summary_text"]


def test_empty_report_is_honest():
    r = report([])
    assert r["items"] == [] and r["overall"]["label"] == "No news" and r["overall"]["score"] is None
    assert "No recent news" in r["summary_text"]


# ---------------------------------------------------------------- sentiment engine selection
def test_default_engine_is_lexicon(monkeypatch):
    monkeypatch.delenv("SENTIMENT_ENGINE", raising=False)
    eng, note = get_engine()
    assert eng.name == "lexicon" and note is None


def test_finbert_request_falls_back_and_says_so(monkeypatch):
    monkeypatch.setattr(news_sentiment, "_load_finbert", lambda: (None, "ImportError: no module named transformers"))
    eng, note = get_engine("finbert")
    assert eng.name == "lexicon" and "FinBERT could not be loaded" in note
    eng, note = get_engine("auto")
    assert eng.name == "lexicon" and note is None          # auto falls back silently
