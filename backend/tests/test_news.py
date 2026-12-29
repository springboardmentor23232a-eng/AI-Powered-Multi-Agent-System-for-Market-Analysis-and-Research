from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.news import sources
from app.news.agent import analyze, dedupe
from app.news.events import detect
from app.news.sentiment import lexicon_score, label_of

NOW = datetime.now(timezone.utc)
# Hand-written sanity cases (NOT a benchmark: accuracy on real data is measured by scripts/train_sentiment.py).
CASES = [
    ("Company beats estimates and raises full-year guidance", "positive"), ("Shares surge after record quarterly profit", "positive"),
    ("Analyst upgrades stock to buy on strong demand", "positive"), ("Firm wins approval for new drug", "positive"),
    ("Board approves dividend hike and share buyback", "positive"), ("Profit jumps 25% as revenue growth accelerates", "positive"),
    ("Company misses estimates and cuts guidance", "negative"), ("Shares plunge as profit warning shocks investors", "negative"),
    ("Regulator fines company over fraud allegations", "negative"), ("Firm files for bankruptcy after mounting losses", "negative"),
    ("Brokerage downgrades stock, cuts price target", "negative"), ("Company announces layoffs amid slowing demand", "negative"),
    ("Company to hold annual general meeting next month", "neutral"), ("Firm appoints new head of marketing", "neutral"),
    ("Company not expected to default, says no bankruptcy risk", "positive"), ("Profit does not decline as feared", "positive"),
    ("Product recall hits shares", "negative"), ("Data breach exposes customer records, lawsuit follows", "negative"),
]


def test_sentiment_sanity():
    ok = sum(label_of(lexicon_score(t)[0]) == y for t, y in CASES)
    assert ok / len(CASES) >= 0.9, ok


def test_negation_flips():
    assert lexicon_score("profit declines")[0] < 0 < lexicon_score("profit does not decline")[0]


def test_events():
    assert "Acquisition / merger" in detect("Acme to acquire Beta for $1 billion")
    assert "Acquisition / merger" not in detect("Analyst upgrades Acme to buy")
    assert "Regulatory / legal" not in detect("Official filing with the U.S. Securities and Exchange Commission. Results of operations")


def test_sample_pipeline():
    arts, st = sources.collect("DEMO", "Demo Corp", "NASDAQ", 30, "file", Path(__file__).resolve().parent / "fixtures")
    r = analyze(arts, "DEMO", "Demo Corp", "NASDAQ", 30, source_status=st)
    assert r["articles_used"] >= 15 and r["official_count"] == 2
    assert any(c["type"] == "Report versus denial" for c in r["conflicts"])
    assert any(c["event"] == "Earnings" for c in r["conflicts"])           # beat vs miss reported the same week
    assert r["uncertain"] and all(a["url"] and a["date"] for a in r["articles"])  # every item has a link and a date
    assert r["key_events"] and all(e["why_it_matters"] for e in r["key_events"])


def test_dedupe_merges_syndicated():
    mk = lambda t, s: sources.Article(t, "u", s, NOW - timedelta(days=1))  # noqa: E731
    out = dedupe([mk("Acme beats estimates as revenue surges", "A"), mk("Acme beats estimates as revenue surges 18%", "B"), mk("Beta cuts guidance", "C")])
    assert len(out) == 2


def test_no_recent_news_raises():
    old = [sources.Article("Acme beats estimates", "u", "A", NOW - timedelta(days=90))]
    try:
        analyze(old, "ACME", "Acme", "NYSE", 30)
    except ValueError:
        return
    raise AssertionError("expected ValueError")
