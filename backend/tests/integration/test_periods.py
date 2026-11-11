import pytest

from app.api.research import get_llm, get_news_provider
from app.api.stocks import get_provider
from app.evaluation.synthetic import SyntheticMarket, SyntheticNews
from app.main import app
from app.services.llm import TemplateLLM


@pytest.fixture()
def api(file_client):
    app.dependency_overrides[get_provider] = lambda: SyntheticMarket()
    app.dependency_overrides[get_news_provider] = lambda: SyntheticNews()
    app.dependency_overrides[get_llm] = lambda: TemplateLLM()
    yield file_client


def auth_header(c, email):
    t = c.post("/auth/register", json={"email": email, "password": "password123", "full_name": "Test User"}).json()["access_token"]
    return {"Authorization": f"Bearer {t}"}


def test_research_period_1mo(api):
    h = auth_header(api, "user_1mo@example.com")
    r = api.post("/research", json={"ticker": "TCS", "period": "1mo"}, headers=h)
    assert r.status_code == 202
    tid = r.json()["task_id"]

    d = api.get(f"/research/{tid}", headers=h).json()
    assert d["status"] == "completed"
    assert d["period"] == "1mo"

    tech = api.get(f"/research/{tid}/agents/technical", headers=h).json()
    assert tech["status"] == "success"
    limitations = tech["limitations"]
    # Indicators requiring > 25 rows must report "unavailable: insufficient history"
    insufficient = [l for l in limitations if "unavailable: insufficient history" in l]
    assert len(insufficient) >= 2, f"Expected insufficient history limitations, got: {limitations}"
    assert any("50-day SMA" in l for l in insufficient)
    assert any("200-day SMA" in l for l in insufficient)

    indicators = tech["data"]["indicators"]
    assert indicators["sma50"] is None
    assert indicators["sma200"] is None


def test_research_period_3mo(api):
    h = auth_header(api, "user_3mo@example.com")
    r = api.post("/research", json={"ticker": "INFY", "period": "3mo"}, headers=h)
    assert r.status_code == 202
    tid = r.json()["task_id"]

    d = api.get(f"/research/{tid}", headers=h).json()
    assert d["status"] == "completed"
    assert d["period"] == "3mo"

    tech = api.get(f"/research/{tid}/agents/technical", headers=h).json()
    assert tech["status"] == "success"
    indicators = tech["data"]["indicators"]
    # 3mo (~67 sessions) can compute sma50, ema20, rsi14, macd, but not sma200
    assert indicators["sma50"] is not None
    assert indicators["sma200"] is None


def test_research_period_6mo(api):
    h = auth_header(api, "user_6mo@example.com")
    r = api.post("/research", json={"ticker": "RELIANCE", "period": "6mo"}, headers=h)
    assert r.status_code == 202
    tid = r.json()["task_id"]

    d = api.get(f"/research/{tid}", headers=h).json()
    assert d["status"] == "completed"
    assert d["period"] == "6mo"

    tech = api.get(f"/research/{tid}/agents/technical", headers=h).json()
    assert tech["status"] == "success"
    indicators = tech["data"]["indicators"]
    assert indicators["sma50"] is not None
    assert indicators["ema20"] is not None


def test_research_period_1y(api):
    h = auth_header(api, "user_1y@example.com")
    r = api.post("/research", json={"ticker": "TCS", "period": "1y"}, headers=h)
    assert r.status_code == 202
    tid = r.json()["task_id"]

    d = api.get(f"/research/{tid}", headers=h).json()
    assert d["status"] == "completed"
    assert d["period"] == "1y"

    tech = api.get(f"/research/{tid}/agents/technical", headers=h).json()
    assert tech["status"] == "success"
    indicators = tech["data"]["indicators"]
    # 1y (~257 sessions) can compute both sma50 and sma200
    assert indicators["sma50"] is not None
    assert indicators["sma200"] is not None


def test_research_period_5y(api):
    h = auth_header(api, "user_5y@example.com")
    r = api.post("/research", json={"ticker": "INFY", "period": "5y"}, headers=h)
    assert r.status_code == 202
    tid = r.json()["task_id"]

    d = api.get(f"/research/{tid}", headers=h).json()
    assert d["status"] == "completed"
    assert d["period"] == "5y"

    tech = api.get(f"/research/{tid}/agents/technical", headers=h).json()
    assert tech["status"] == "success"
    indicators = tech["data"]["indicators"]
    assert indicators["sma50"] is not None
    assert indicators["sma200"] is not None
