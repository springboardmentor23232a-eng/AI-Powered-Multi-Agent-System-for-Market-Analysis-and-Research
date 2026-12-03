"""Viewed-stock and comparison history."""

from tests.conftest import csrf, login, register


def test_search_history_upserts_and_orders(auth_client):
    h = csrf(auth_client)
    auth_client.post("/api/history/searches", json={"ticker": "infy", "market": "NSE", "company_name": "Infosys"}, headers=h)
    auth_client.post("/api/history/searches", json={"ticker": "TCS", "market": "NSE"}, headers=h)
    r = auth_client.post("/api/history/searches", json={"ticker": "INFY.NS", "market": "NSE"}, headers=h)
    assert r.status_code == 200 and r.json()["view_count"] == 2 and r.json()["company_name"] == "Infosys"

    items = auth_client.get("/api/history/searches").json()
    assert [i["ticker"] for i in items] == ["INFY", "TCS"]  # most recent first, one row per stock
    assert auth_client.post("/api/history/searches", json={"ticker": "bad ticker", "market": "NSE"}, headers=h).status_code == 422

    assert auth_client.delete("/api/history/searches", headers=h).status_code == 204
    assert auth_client.get("/api/history/searches").json() == []


def test_comparison_history_upserts_same_set(auth_client):
    h = csrf(auth_client)
    body = {"tickers": ["INFY", "TCS", "WIPRO"], "market": "NSE", "period": "6M",
            "results": [{"ticker": "INFY", "label": "dropping", "period_return": 0.26},
                        {"ticker": "WIPRO", "label": "rising", "period_return": 0.47}]}
    first = auth_client.post("/api/history/comparisons", json=body, headers=h).json()
    # Same stocks in a different order -> same saved comparison, order updated
    body2 = {**body, "tickers": ["wipro", "infy", "tcs"]}
    again = auth_client.post("/api/history/comparisons", json=body2, headers=h).json()
    assert again["comparison_id"] == first["comparison_id"] and again["view_count"] == 2
    assert again["tickers"] == ["WIPRO", "INFY", "TCS"]
    # Different period -> a new entry, listed first
    other = auth_client.post("/api/history/comparisons", json={**body, "period": "1Y"}, headers=h).json()
    items = auth_client.get("/api/history/comparisons").json()
    assert [i["comparison_id"] for i in items] == [other["comparison_id"], first["comparison_id"]]
    assert items[1]["results"][1]["label"] == "rising"

    bad = {**body, "results": [{"ticker": "INFY", "label": "skyrocketing"}]}
    assert auth_client.post("/api/history/comparisons", json=bad, headers=h).status_code == 422
    assert auth_client.post("/api/history/comparisons", json={**body, "tickers": []}, headers=h).status_code == 422

    assert auth_client.delete(f"/api/history/comparisons/{other['comparison_id']}", headers=h).status_code == 204
    assert len(auth_client.get("/api/history/comparisons").json()) == 1


def test_history_is_private_and_needs_csrf(client):
    register(client, email="a@example.com")
    login(client, email="a@example.com")
    assert client.post("/api/history/searches", json={"ticker": "INFY", "market": "NSE"}).status_code == 403  # no CSRF
    cmp = client.post("/api/history/comparisons", json={"tickers": ["INFY", "TCS"], "market": "NSE", "period": "1Y"},
                      headers=csrf(client)).json()
    client.post("/api/history/searches", json={"ticker": "INFY", "market": "NSE"}, headers=csrf(client))

    client.post("/api/auth/logout")
    register(client, email="b@example.com")
    login(client, email="b@example.com")
    assert client.get("/api/history/searches").json() == []
    assert client.get("/api/history/comparisons").json() == []
    assert client.delete(f"/api/history/comparisons/{cmp['comparison_id']}", headers=csrf(client)).status_code == 404


def test_timestamps_are_returned_in_utc(auth_client):
    h = csrf(auth_client)
    row = auth_client.post("/api/history/searches", json={"ticker": "INFY", "market": "NSE"}, headers=h).json()
    listed = auth_client.get("/api/history/searches").json()[0]
    me = auth_client.get("/api/auth/me").json()
    for ts in (row["last_viewed_at"], listed["last_viewed_at"], me["created_at"]):
        assert ts.endswith("Z") or ts.endswith("+00:00"), ts  # browsers then convert to local time correctly
