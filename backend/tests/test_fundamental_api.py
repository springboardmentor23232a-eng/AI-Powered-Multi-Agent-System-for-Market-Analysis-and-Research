import pytest
from fastapi.testclient import TestClient

from app.main import app

HDR = {"X-Requested-With": "XMLHttpRequest"}


def make_client(email):
    c = TestClient(app)
    c.headers.update(HDR)
    pw = {"full_name": "Test User", "email": email, "password": "abcd1234", "confirm_password": "abcd1234"}
    assert c.post("/api/auth/register", json=pw).status_code == 201
    assert c.post("/api/auth/login", json={"email": email, "password": "abcd1234"}).status_code == 200
    return c


@pytest.fixture(scope="module")
def client():
    with TestClient(app):
        yield make_client("analyst@example.com")


def test_requires_login():
    c = TestClient(app)
    c.headers.update(HDR)
    assert c.get("/api/fundamental").status_code == 401
    assert c.post("/api/fundamental/analyze", json={"ticker": "TCS.BO", "market": "BSE"}).status_code == 401


def test_request_needs_a_ticker_or_a_collection(client):
    assert client.post("/api/fundamental/analyze", json={}).status_code == 422
    assert client.post("/api/fundamental/analyze", json={"ticker": "TCS.BO"}).status_code == 422


def test_analysis_by_ticker_collects_the_data_and_stores_the_result(client):
    r = client.post("/api/fundamental/analyze", json={"ticker": "TCS.BO", "market": "BSE"})
    assert r.status_code == 201
    a = r.json()
    assert a["ticker"] == "TCS.BO" and a["source"] == "Sample dataset (synthetic)" and a["fiscal_year"] == "2025-03-31"
    assert a["issue_count"] == 0
    res = a["result"]
    assert res["latest"]["pe"] and res["latest"]["roe"] and res["sections"]["Profitability"]
    assert res["peers"]["rows"] == [] and res["peers"]["suggestions"]   # nobody to compare with yet
    ml = res["ml"]                                                      # the models and the rule-based validation ran too
    assert ml["available"] and 0 <= ml["ensemble"] <= 1 and ml["validation"]["status"] in ("validated", "low_confidence", "conflict")
    assert any(s["area"] == "AI model" for s in res["signals"])
    assert client.get(f"/api/market-data/{a['collection_id']}").status_code == 200  # the data it used is kept


def test_analysis_from_an_existing_collection(client):
    col = client.post("/api/market-data/collect", json={"ticker": "KO", "market": "NYSE"}).json()
    a = client.post("/api/fundamental/analyze", json={"collection_id": col["collection_id"]}).json()
    assert a["collection_id"] == col["collection_id"] and a["issue_count"] == 1   # planted balance sheet defect
    assert [i["code"] for i in a["result"]["data_issues"]] == ["inconsistent_balance"]


def test_peers_come_from_the_users_collected_companies(client):
    client.post("/api/market-data/collect", json={"ticker": "INFY.BO", "market": "BSE"})
    client.post("/api/market-data/collect", json={"ticker": "TCS.NS", "market": "NSE"})   # same company, other exchange
    client.post("/api/market-data/collect", json={"ticker": "RELIANCE.BO", "market": "BSE"})  # different sector
    a = client.post("/api/fundamental/analyze", json={"ticker": "TCS.BO", "market": "BSE"}).json()
    peers = [p["ticker"] for p in a["result"]["peers"]["rows"]]
    assert peers == ["INFY.BO"]
    assert {c["metric"] for c in a["result"]["peers"]["comparison"]} >= {"net_margin", "roe", "pe"}


def test_listing_and_detail(client):
    rows = client.get("/api/fundamental").json()
    assert len(rows) >= 3 and rows == sorted(rows, key=lambda r: r["created_at"], reverse=True)
    detail = client.get(f"/api/fundamental/{rows[0]['analysis_id']}").json()
    assert detail["result"]["disclaimer"]


def test_unknown_symbol_and_wrong_market(client):
    assert client.post("/api/fundamental/analyze", json={"ticker": "ZZZZ", "market": "NYSE"}).status_code == 404
    assert client.post("/api/fundamental/analyze", json={"ticker": "TCS.NS", "market": "NASDAQ"}).status_code == 422
    assert client.post("/api/fundamental/analyze", json={"collection_id": 99999}).status_code == 404


def test_csrf_header_is_required(client):
    r = client.post("/api/fundamental/analyze", json={"ticker": "MSFT", "market": "NASDAQ"}, headers={"X-Requested-With": ""})
    assert r.status_code == 403


def test_users_cannot_see_or_use_each_others_analyses(client):
    aid = client.get("/api/fundamental").json()[0]["analysis_id"]
    cid = client.get("/api/market-data").json()[0]["collection_id"]
    other = make_client("other-analyst@example.com")
    assert other.get("/api/fundamental").json() == []
    assert other.get(f"/api/fundamental/{aid}").status_code == 404
    assert other.post("/api/fundamental/analyze", json={"collection_id": cid}).status_code == 404
