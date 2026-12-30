"""Compare page, Detailed view data: beta against the index, the 52-week range and the period high and low.
Every value is computed from the stored daily closes or the index closes; a missing one carries its reason."""

from app.market_data.markets import AnalysisPeriod, Market
from app.technicals.comparison import add_beta, compare_stocks
from tests.fakes import FakeProvider


def test_compare_endpoint_gives_beta_and_the_52_week_range(auth_client):
    r = auth_client.get("/api/market/compare", params={"tickers": "ACME,PEER1", "market": "NASDAQ", "period": "1Y"})
    assert r.status_code == 200
    body = r.json()
    assert body["benchmark"]["status"] == "available" and body["benchmark"]["name"]  # the index used is named
    for s in body["stocks"]:
        assert s["beta"] is not None and s["beta_correlation"] is not None and s["beta_note"] is None
        assert s["beta_aligned_days"] >= 30
        assert s["high_52w"] is not None and s["low_52w"] is not None and s["pct_from_52w_high"] <= 0
        assert s["period_high"] >= s["period_low"] > 0


def test_missing_index_gives_a_reason_for_every_beta_not_a_blank():
    provider = FakeProvider()
    items = compare_stocks(provider, ["ACME", "PEER1"], Market.NASDAQ, AnalysisPeriod("1Y"))

    def broken(*_a, **_k):
        raise RuntimeError("index feed down")

    provider.get_benchmark_history = broken
    info = add_beta(provider, items, Market.NASDAQ, AnalysisPeriod("1Y"))
    assert info["status"] == "unavailable" and "index feed down" in info["reason"]
    assert all(s.beta is None and "index feed down" in s.beta_note for s in items)


def test_short_history_gives_a_reason_for_beta():
    provider = FakeProvider()
    items = compare_stocks(provider, ["ACME"], Market.NASDAQ, AnalysisPeriod("1M"))  # about 20 trading days, under the 30 needed
    add_beta(provider, items, Market.NASDAQ, AnalysisPeriod("1M"))
    s = items[0]
    assert s.beta is None and "match the index" in s.beta_note and "at least 30" in s.beta_note
