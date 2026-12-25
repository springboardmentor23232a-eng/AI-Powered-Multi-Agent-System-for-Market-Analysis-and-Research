"""Dashboard endpoints: market indices strip and the user's research stats."""

from app.deps import get_provider
from app.main import app
from app.market_data.base import ProviderError
from tests.fakes import FakeProvider
from tests.test_supervisor import start


def test_indices_need_login(client):
    assert client.get("/api/market/indices").status_code == 401


def test_indices_return_last_value_day_change_and_a_month_of_closes(auth_client):
    data = auth_client.get("/api/market/indices").json()["indices"]
    assert [i["name"] for i in data] == ["NIFTY 50", "SENSEX", "S&P 500", "NASDAQ Composite"]
    for i in data:
        assert i["status"] == "available" and len(i["series"]) >= 15
        closes = [p["close"] for p in i["series"]]
        assert i["last"] == closes[-1] and i["prev_close"] == closes[-2]
        assert abs(i["day_change"] - (closes[-1] / closes[-2] - 1)) < 1e-12


def test_a_failing_index_is_marked_unavailable_and_the_others_still_load(auth_client):
    class SensexDown(FakeProvider):
        def get_index_history(self, symbol, name, period):
            if symbol == "^BSESN":
                raise ProviderError("simulated outage")
            return super().get_index_history(symbol, name, period)

    app.dependency_overrides[get_provider] = lambda: SensexDown()
    by = {i["symbol"]: i for i in auth_client.get("/api/market/indices").json()["indices"]}
    assert by["^BSESN"]["status"] == "unavailable" and "simulated outage" in by["^BSESN"]["reason"] and "last" not in by["^BSESN"]
    assert by["^NSEI"]["status"] == "available"


def test_a_source_without_index_data_says_so(auth_client):
    class NoIndex(FakeProvider):
        get_index_history = None

    app.dependency_overrides[get_provider] = lambda: NoIndex()
    data = auth_client.get("/api/market/indices").json()["indices"]
    assert all(i["status"] == "unavailable" and "no index data" in i["reason"] for i in data)


def test_stats_count_tasks_and_success_rate_without_not_needed_steps(auth_client):
    empty = auth_client.get("/api/research/stats").json()
    assert empty["tasks_run"] == 0 and empty["agent_success_rate"] is None and empty["recent"] == []
    start(auth_client, {"request_text": "ACME technical"})  # market data + technical run; three steps not needed
    start(auth_client, {"request_text": "ACME vs PEER1"})
    s = auth_client.get("/api/research/stats").json()
    assert s["tasks_run"] == 2
    assert s["steps_ran"] == 2 + 3  # (market data, technical) + (2 x market data, comparison): not-needed steps are not counted
    assert s["steps_succeeded"] == s["steps_ran"] and s["agent_success_rate"] == 1.0
    first = s["recent"][0]
    assert first["mode"] == "comparison" and first["scope"] == "Comparison: ACME vs PEER1" and first["companies"] == ["ACME", "PEER1"]
    assert first["report_status"] == "Complete" and first["has_report"]
    second = s["recent"][1]
    assert second["scope"] == "Focus: technical" and {x["step"]: x["status"] for x in second["steps"]}["news"] == "not_needed"


def test_stats_include_risk_level_and_sentiment_when_they_ran(auth_client):
    start(auth_client, {"request_text": "Analyse ACME"})
    r = auth_client.get("/api/research/stats").json()["recent"][0]
    assert r["risk_level"] in ("Low", "Moderate", "Elevated", "High") and r["sentiment"] in ("positive", "negative", "neutral", "mixed")


def test_stats_are_per_user(client, auth_client):
    start(auth_client, {"request_text": "ACME technical"})
    from tests.conftest import csrf, login, register

    auth_client.post("/api/auth/logout", headers=csrf(auth_client))
    register(client, email="bob@example.com", name="Bob Jones")
    login(client, email="bob@example.com")
    s = client.get("/api/research/stats").json()
    assert s["tasks_run"] == 0 and s["recent"] == []


def test_risk_lookup_also_returns_the_fundamental_ratios_it_used(auth_client):
    r = auth_client.get("/api/market/ACME/risk", params={"market": "NASDAQ"}).json()
    fm = r["fundamental_metrics"]
    assert fm and fm["ticker"] == "ACME" and fm["years"] and "roe" in fm["years"][-1] and "revenue_cagr" in fm["growth"]
    # the stock page's fundamental dashboard also shows the peer comparison and the agent's overall assessment
    assert "fundamental_peers" in r and r["fundamental_assessment"]["overall"] in ("strong", "moderate", "mixed", "weak", "insufficient_data")


def test_compare_rows_carry_the_max_drawdown_for_the_mini_bars(auth_client):
    r = auth_client.get("/api/market/compare", params={"tickers": "ACME,PEER1", "market": "NASDAQ", "period": "6M"}).json()
    ok = [s for s in r["stocks"] if s["status"] == "ok"]
    assert ok and all(s["max_drawdown"] is not None and s["max_drawdown"] <= 0 for s in ok)
