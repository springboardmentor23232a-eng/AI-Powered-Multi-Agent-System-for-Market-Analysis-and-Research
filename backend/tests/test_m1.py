import pandas as pd

from app.services.market_data import validate_ohlcv


def test_auth(client, auth):
    creds = {"email": "a@example.com", "password": "password123"}
    assert client.post("/api/auth/login", json=creds).status_code == 200
    assert client.post("/api/auth/register", json=creds).status_code == 409
    assert client.post("/api/auth/login", json={**creds, "password": "wrongpass1"}).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer x"}).status_code == 401


def test_search_prices_watchlist(client, auth):
    assert client.get("/api/stocks/search?q=demo", headers=auth).json()[0]["symbol"] == "DEMO.NS"
    body = client.get("/api/stocks/DEMO/prices?period=6mo", headers=auth).json()
    assert len(body["rows"]) == 126 and body["retrieved_at"]
    client.post("/api/watchlist", json={"ticker": "demo"}, headers=auth)
    assert client.get("/api/watchlist", headers=auth).json() == ["DEMO"]
    assert client.delete("/api/watchlist/DEMO", headers=auth).status_code == 204


def test_validation_removes_bad_rows():
    good = {"Open": 1, "High": 2, "Low": 0.5, "Close": 1.5, "Volume": 10}
    df = pd.DataFrame([good, good, {**good, "Close": None}, {**good, "High": 0.1}],
                      index=pd.to_datetime(["2025-01-01", "2025-01-01", "2025-01-02", "2025-01-03"]))
    clean, issues = validate_ohlcv(df)
    assert len(clean) == 1 and len(issues) == 3
