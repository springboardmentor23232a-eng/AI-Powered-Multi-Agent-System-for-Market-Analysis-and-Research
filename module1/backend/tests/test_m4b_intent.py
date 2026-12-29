import pytest

from app import intent


@pytest.mark.parametrize("text,ticker,market,period", [
    ("analyse Reliance risk over 1 year", "RELIANCE", "NSE", "1Y"),
    ("AAPL 6 months", "AAPL", "NASDAQ", "6M"),
    ("microsoft on nasdaq for 3 months", "MSFT", "NASDAQ", "3M"),
    ("state bank of india long term", "SBIN", "NSE", "5Y"),
    ("Visa V last month", "V", "NYSE", "1M"),
])
def test_understands(text, ticker, market, period):
    r = intent.understand(text)
    assert r["understood"] and (r["ticker"], r["market"], r["period"]) == (ticker, market, period)


@pytest.mark.parametrize("text", ["", "xyz company", "TCS vs INFY"])
def test_refuses_to_guess(text):
    r = intent.understand(text)
    assert not r["understood"] and r["ticker"] is None and r["message"]


def test_assumptions_reported():
    r = intent.understand("apple stock news")
    assert r["period"] == "1Y" and any("assumed" in a for a in r["assumptions"]) and r["focus"] == ["news"]


def test_endpoint(user_client):
    r = user_client.post("/api/research/parse", json={"text": "TCS 1 year"})
    assert r.status_code == 200 and r.json()["ticker"] == "TCS"
    assert user_client.post("/api/research/parse", json={"text": "x" * 400}).status_code == 422
