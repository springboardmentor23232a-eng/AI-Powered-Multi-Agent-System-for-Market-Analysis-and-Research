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


def test_research_period_1mo_boundary_21_and_22_rows(file_client):
    """Test the exact boundary between 21 rows (insufficient for 21-session return) and 22 rows."""
    from tests.fakes import FakeProvider, FIN, article, FakeNews, make_ohlcv

    h = auth_header(file_client, "boundary_test@example.com")
    app.dependency_overrides[get_news_provider] = lambda: FakeNews([article("TCS announcement", 1)])
    app.dependency_overrides[get_llm] = lambda: TemplateLLM()

    # --- 21 rows ---
    app.dependency_overrides[get_provider] = lambda: FakeProvider(df=make_ohlcv(21), financials=FIN)
    r21 = file_client.post("/research", json={"ticker": "TCS", "period": "1mo"}, headers=h)
    assert r21.status_code == 202
    tid21 = r21.json()["task_id"]

    d21 = file_client.get(f"/research/{tid21}", headers=h).json()
    assert d21["status"] == "completed"

    tech21 = file_client.get(f"/research/{tid21}/agents/technical", headers=h).json()
    # 21 rows cannot compute 21-session return (requires 22 rows)
    assert tech21["data"]["indicators"]["return_1m"] is None
    assert any("1-month total return not computed: unavailable: insufficient history" in l for l in tech21["limitations"])
    assert any("50-day SMA not computed: unavailable: insufficient history" in l for l in tech21["limitations"])

    risk21 = file_client.get(f"/research/{tid21}/agents/risk", headers=h).json()
    assert any("estimated from only 21 trading sessions" in l for l in risk21["limitations"])

    # --- 22 rows ---
    app.dependency_overrides[get_provider] = lambda: FakeProvider(df=make_ohlcv(22), financials=FIN)
    r22 = file_client.post("/research", json={"ticker": "INFY", "period": "1mo"}, headers=h)
    assert r22.status_code == 202
    tid22 = r22.json()["task_id"]

    d22 = file_client.get(f"/research/{tid22}", headers=h).json()
    assert d22["status"] == "completed"

    tech22 = file_client.get(f"/research/{tid22}/agents/technical", headers=h).json()
    # 22 rows CAN compute 21-session return
    assert tech22["data"]["indicators"]["return_1m"] is not None

    risk22 = file_client.get(f"/research/{tid22}/agents/risk", headers=h).json()
    assert any("estimated from only 22 trading sessions" in l for l in risk22["limitations"])


