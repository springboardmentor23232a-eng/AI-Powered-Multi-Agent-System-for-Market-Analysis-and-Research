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


def test_watchlist_multiple_sheets(client):
    """Verify multiple trading platform watchlists (create, rename, switch, isolate items, delete)."""
    reg = client.post("/auth/register", json={"email": "sheets_test@example.com", "password": "password123", "full_name": "Watchlist User"}).json()
    h = {"Authorization": f"Bearer {reg['access_token']}"}

    # Initial state has default "Watchlist 1"
    sheets_info = client.get("/watchlist/sheets", headers=h).json()
    assert sheets_info["sheets"] == ["Watchlist 1"]
    assert sheets_info["active"] == "Watchlist 1"

    # Add TCS to Watchlist 1
    client.post("/watchlist", json={"ticker": "TCS"}, headers=h)
    s1_items = client.get("/watchlist?sheet=Watchlist 1", headers=h).json()
    assert len(s1_items) == 1
    assert s1_items[0]["ticker"] == "TCS"

    # Create Watchlist 2
    c2 = client.post("/watchlist/sheets", json={"name": "Watchlist 2"}, headers=h)
    assert c2.status_code == 201
    assert c2.json()["sheets"] == ["Watchlist 1", "Watchlist 2"]
    assert c2.json()["active"] == "Watchlist 2"

    # Add INFY to Watchlist 2
    client.post("/watchlist", json={"ticker": "INFY"}, headers=h)
    s2_items = client.get("/watchlist?sheet=Watchlist 2", headers=h).json()
    assert len(s2_items) == 1
    assert s2_items[0]["ticker"] == "INFY"

    # Watchlist 1 still only has TCS
    s1_items_again = client.get("/watchlist?sheet=Watchlist 1", headers=h).json()
    assert len(s1_items_again) == 1
    assert s1_items_again[0]["ticker"] == "TCS"

    # Rename Watchlist 2 -> Tech
    ren = client.put("/watchlist/sheets/rename", json={"old_name": "Watchlist 2", "new_name": "Tech"}, headers=h)
    assert ren.status_code == 200
    assert "Tech" in ren.json()["sheets"]
    assert "Watchlist 2" not in ren.json()["sheets"]

    # Delete Tech watchlist
    d_sheet = client.delete("/watchlist/sheets/Tech", headers=h)
    assert d_sheet.status_code == 200
    assert d_sheet.json()["sheets"] == ["Watchlist 1"]

    # Cannot delete last watchlist
    assert client.delete("/watchlist/sheets/Watchlist 1", headers=h).status_code == 400


def test_bse_market_endpoints_and_disabled_us_market(client):
    app.dependency_overrides[get_provider] = lambda: FakeProvider()
    try:
        h = auth(client)
        r_search = client.get("/stocks/search?q=tcs&market=BSE", headers=h).json()["results"]
        assert r_search[0]["ticker"] == "TCS"
        assert r_search[0]["market"] == "BSE"
        assert r_search[0]["exchange"] == "BSE"

        r_prices = client.get("/stocks/TCS/prices?period=1y&market=BSE", headers=h)
        assert r_prices.status_code == 200
        assert r_prices.json()["symbol"] == "TCS.BO"

        # Enabled NASDAQ market returns 200
        r_us = client.get("/stocks/AAPL/prices?market=NASDAQ", headers=h)
        assert r_us.status_code == 200
        assert r_us.json()["symbol"] == "AAPL"

        # Unsupported market returns 422
        assert client.get("/stocks/AAPL/prices?market=LSE", headers=h).status_code == 422
    finally:
        app.dependency_overrides.pop(get_provider, None)
