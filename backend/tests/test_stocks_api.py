"""HTTP tests for /stocks/* and the watchlist existence check."""

import pytest

from tests.conftest import API


def test_stock_endpoints_require_login(client):
    for path in ("/stocks/search?q=tcs", "/stocks/NSE/TCS/history", "/stocks/NSE/TCS/profile",
                 "/stocks/NSE/TCS/financials"):
        assert client.get(f"{API}{path}").status_code == 401


def test_search(client, auth_headers):
    response = client.get(f"{API}/stocks/search", params={"q": "reliance"}, headers=auth_headers)
    assert response.status_code == 200
    assert {(r["ticker"], r["market"]) for r in response.json()} == {("RELIANCE", "NSE"), ("RELIANCE", "BSE")}


def test_search_with_market_filter(client, auth_headers):
    response = client.get(f"{API}/stocks/search", params={"q": "reliance", "market": "BSE"}, headers=auth_headers)
    assert [r["market"] for r in response.json()] == ["BSE"]


def test_search_rejects_empty_query_and_bad_market(client, auth_headers):
    assert client.get(f"{API}/stocks/search", params={"q": ""}, headers=auth_headers).status_code == 422
    assert client.get(f"{API}/stocks/search", params={"q": "x", "market": "LSE"}, headers=auth_headers).status_code == 422


def test_history(client, auth_headers):
    response = client.get(f"{API}/stocks/NSE/reliance/history", params={"period": "6M"}, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["ticker"] == "RELIANCE"
    assert body["period"] == "6M"
    assert body["currency"] == "INR"
    assert len(body["bars"]) == 126
    assert set(body["bars"][0]) == {"date", "open", "high", "low", "close", "adj_close", "volume"}
    assert body["quality"]["usable"] is True
    assert body["source"]["url"].endswith("RELIANCE.NS")
    assert body["source"]["retrieved_at"]


def test_history_defaults_to_one_year(client, auth_headers):
    body = client.get(f"{API}/stocks/NASDAQ/AAPL/history", headers=auth_headers).json()
    assert body["period"] == "1Y" and len(body["bars"]) == 252


def test_history_rejects_bad_period_and_ticker(client, auth_headers):
    assert client.get(f"{API}/stocks/NSE/TCS/history", params={"period": "7Y"}, headers=auth_headers).status_code == 422
    assert client.get(f"{API}/stocks/NSE/<b>/history", headers=auth_headers).status_code == 422


def test_unknown_stock_is_404(client, auth_headers):
    response = client.get(f"{API}/stocks/NSE/NOSUCHCO/history", headers=auth_headers)
    assert response.status_code == 404
    assert "NOSUCHCO" in response.json()["detail"]


def test_provider_outage_is_503(client, auth_headers, fake_market):
    fake_market.unavailable = True
    response = client.get(f"{API}/stocks/NSE/TCS/history", headers=auth_headers)
    assert response.status_code == 503
    assert "not responding" in response.json()["detail"]


def test_profile(client, auth_headers):
    body = client.get(f"{API}/stocks/NASDAQ/AAPL/profile", headers=auth_headers).json()
    assert body["name"] == "Apple Inc."
    assert body["source"]["retrieved_at"]


def test_financials(client, auth_headers):
    body = client.get(f"{API}/stocks/NSE/INFY/financials", headers=auth_headers).json()
    assert len(body["income_statement"]["periods"]) == 4
    keys = {item["key"] for item in body["income_statement"]["items"]}
    assert {"total_revenue", "net_income", "diluted_eps"} <= keys
    assert body["missing_items"] == []


# ---------- watchlist now checks that the stock exists ----------


def test_watchlist_rejects_unknown_stock(client, auth_headers):
    response = client.post(f"{API}/watchlist", headers=auth_headers, json={"ticker": "NOSUCHCO", "market": "NSE"})
    assert response.status_code == 422
    assert response.json()["detail"] == "NOSUCHCO was not found on NSE"


@pytest.mark.parametrize(("ticker", "market"), [("RELIANCE", "BSE"), ("JPM", "NYSE")])
def test_watchlist_accepts_real_stock(client, auth_headers, ticker, market):
    response = client.post(f"{API}/watchlist", headers=auth_headers, json={"ticker": ticker, "market": market})
    assert response.status_code == 201


def test_watchlist_still_saves_when_provider_is_down(client, auth_headers, fake_market):
    fake_market.unavailable = True
    response = client.post(f"{API}/watchlist", headers=auth_headers, json={"ticker": "TCS", "market": "NSE"})
    assert response.status_code == 201
