from app.api.stocks import get_provider
from app.main import app
from tests.fakes import FakeProvider


def auth(client):
    t = client.post("/auth/register", json={"email": "a@b.com", "password": "password123"}).json()["access_token"]
    return {"Authorization": f"Bearer {t}"}


def test_search_requires_auth_and_finds_by_name_or_ticker(client):
    assert client.get("/stocks/search?q=tcs").status_code == 401
    h = auth(client)
    r = client.get("/stocks/search?q=tata", headers=h).json()["results"]
    assert r[0]["ticker"] == "TCS"
    assert client.get("/stocks/search?q=hdfc", headers=h).json()["results"][0]["ticker"] == "HDFCBANK"


def test_prices_endpoint(client):
    app.dependency_overrides[get_provider] = lambda: FakeProvider()
    try:
        h = auth(client)
        r = client.get("/stocks/TCS/prices?period=1y", headers=h)
        assert r.status_code == 200
        body = r.json()
        assert body["symbol"] == "TCS.NS" and body["rows"] and body["source"]["content_hash"]
        assert client.get("/stocks/NOPE/prices", headers=h).status_code == 404
    finally:
        app.dependency_overrides.pop(get_provider, None)


def test_provider_outage_returns_502(client):
    app.dependency_overrides[get_provider] = lambda: FakeProvider(fail=True)
    try:
        assert client.get("/stocks/INFY/prices", headers=auth(client)).status_code == 502
    finally:
        app.dependency_overrides.pop(get_provider, None)


def test_overview_endpoint_and_indices_and_watchlist(client):
    h = auth(client)
    # 404 for ticker not in universe
    assert client.get("/stocks/INVALID/overview", headers=h).status_code == 404
    # 404 when no cached snapshot exists
    assert client.get("/stocks/TCS/overview", headers=h).status_code == 404

    # Seed cached snapshots for TCS via get_prices and get_financials
    app.dependency_overrides[get_provider] = lambda: FakeProvider()
    try:
        r_prices = client.get("/stocks/TCS/prices?period=1y", headers=h)
        assert r_prices.status_code == 200
        r_fin = client.get("/stocks/TCS/financials", headers=h)
        assert r_fin.status_code == 200
    finally:
        app.dependency_overrides.pop(get_provider, None)

    # Now overview must return cached data without provider
    r_ov = client.get("/stocks/TCS/overview", headers=h)
    assert r_ov.status_code == 200
    ov = r_ov.json()
    assert ov["ticker"] == "TCS"
    assert ov["name"] == "Tata Consultancy Services"
    assert ov["last_close"] is not None
    assert ov["prev_close"] is not None
    assert ov["as_of"] is not None

    # Watchlist enriched endpoint
    client.post("/watchlist", json={"ticker": "TCS"}, headers=h)
    client.post("/watchlist", json={"ticker": "INFY"}, headers=h)
    wl = client.get("/watchlist", headers=h).json()
    assert len(wl) == 2
    tcs_item = next(w for w in wl if w["ticker"] == "TCS")
    infy_item = next(w for w in wl if w["ticker"] == "INFY")
    assert tcs_item["last_close"] is not None
    assert tcs_item["as_of"] is not None
    assert infy_item["last_close"] is None  # INFY is not cached yet, returns null

    # Indices endpoint returns list
    ind = client.get("/stocks/indices", headers=h)
    assert ind.status_code == 200
    assert isinstance(ind.json(), list)
