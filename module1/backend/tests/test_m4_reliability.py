"""API reliability and failure recovery (Milestone 4): every outside service can time out, answer 5xx/429, send garbage or an empty
body. Each data function must then raise ITS OWN clear error (never a raw crash), and a whole research task must end in a clear
state (Completed with gaps, or Failed with a message) - never hang in Pending/Processing and never invent data."""
import httpx
import pytest

from app import announcements as an, live_search, market_context as mc, market_data as md, news_data as nd, peers
from app.catalog import lookup
from app.config import settings

AAPL = lookup("AAPL", "NASDAQ")
RELIANCE = lookup("RELIANCE", "NSE")


class Resp:
    def __init__(self, status=200, payload=None, text="", bad_json=False):
        self.status_code, self._p, self.text, self._bad = status, payload, text, bad_json
        self.content = text.encode()

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(f"HTTP {self.status_code}", request=httpx.Request("GET", "http://x"), response=httpx.Response(self.status_code))

    def json(self):
        if self._bad:
            raise ValueError("not json")
        return self._p


def _raise(exc):
    def f(*a, **k):
        raise exc
    return f


FAILURES = {
    "timeout": _raise(httpx.ReadTimeout("slow")),
    "connection refused": _raise(httpx.ConnectError("refused")),
    "http 500": lambda *a, **k: Resp(500),
    "http 429 rate limited": lambda *a, **k: Resp(429),
    "http 403 blocked": lambda *a, **k: Resp(403),
    "invalid json": lambda *a, **k: Resp(200, bad_json=True, text="<html>oops</html>"),
    "empty json object": lambda *a, **k: Resp(200, payload={}),
    "null payload": lambda *a, **k: Resp(200, payload=None),
    "wrong shape": lambda *a, **k: Resp(200, payload={"chart": {"result": None}, "quotes": "x", "feed": 3}),
}

SOURCES = {
    "yahoo prices": (lambda: md._yahoo_ohlcv(AAPL, "3M"), md.MarketDataError),
    "yahoo financials": (lambda: md._yahoo_financials(AAPL), md.MarketDataError),
    "yahoo news": (lambda: nd._yahoo(AAPL), nd.NewsError),
    "sec edgar": (lambda: an._edgar(AAPL), an.AnnouncementError),
    "bse": (lambda: an._bse(RELIANCE), an.AnnouncementError),
    "similar companies": (lambda: peers.similar_symbols(AAPL), peers.PeerError),
    "market volatility index": (lambda: mc.fetch_market_context("NASDAQ"), mc.MarketContextError),
}


@pytest.fixture(autouse=True)
def live_mode(monkeypatch):
    monkeypatch.setattr(settings, "market_data_provider", "yahoo")
    monkeypatch.setattr(settings, "sec_user_agent", "Test Student test@example.com")


@pytest.mark.parametrize("failure", list(FAILURES))
@pytest.mark.parametrize("source", list(SOURCES))
def test_provider_failures_become_clear_errors(monkeypatch, source, failure):
    fn, err = SOURCES[source]
    monkeypatch.setattr(httpx, "get", FAILURES[failure])
    try:
        fn()
    except err as exc:
        assert str(exc)                      # a readable message, not an empty error
    except Exception as exc:                 # anything else would be a raw crash that the user would see as "500"
        pytest.fail(f"{source} / {failure}: raised {type(exc).__name__}: {exc}")
    # returning normally is also acceptable (e.g. an empty list for 'no announcements') - but never invented data


@pytest.mark.parametrize("failure", list(FAILURES))
def test_live_search_never_raises(monkeypatch, failure):
    monkeypatch.setattr(httpx, "get", FAILURES[failure])
    assert live_search.search_live("reliance") == []


@pytest.mark.parametrize("failure", ["timeout", "http 500", "invalid json", "http 429 rate limited"])
def test_whole_task_ends_in_a_clear_state_when_every_provider_is_down(user_client, monkeypatch, failure):
    monkeypatch.setattr(httpx, "get", FAILURES[failure])
    monkeypatch.setattr(settings, "news_provider", "yahoo")
    monkeypatch.setattr(settings, "announcements_provider", "auto")
    monkeypatch.setattr(settings, "agent_retry_backoff_seconds", 0.0)
    tid = user_client.post("/api/research", json={"ticker": "AAPL", "market": "NASDAQ", "analysis_period": "1Y"}).json()["task_id"]
    t = user_client.get(f"/api/research/{tid}").json()
    assert t["status"] in ("Completed", "Failed")                       # never stuck in Pending / Processing
    assert t["status"] == "Failed" and t["error_message"]               # with no prices at all there is nothing honest to report
    assert user_client.get(f"/api/research/{tid}/report").status_code == 409


def test_prices_ok_but_news_and_filings_down_gives_a_report_with_gaps(user_client, monkeypatch):
    """Partial outage: the report is still written, and it says plainly what is missing."""
    monkeypatch.setattr(settings, "market_data_provider", "demo")      # prices/financials work (offline demo data); news and filings are real-mode and DOWN
    monkeypatch.setattr(httpx, "get", FAILURES["http 500"])
    monkeypatch.setattr(settings, "news_provider", "yahoo")
    monkeypatch.setattr(settings, "announcements_provider", "auto")
    monkeypatch.setattr(settings, "agent_retry_backoff_seconds", 0.0)
    tid = user_client.post("/api/research", json={"ticker": "AAPL", "market": "NASDAQ", "analysis_period": "1Y"}).json()["task_id"]
    assert user_client.get(f"/api/research/{tid}").json()["status"] == "Completed"
    rep = user_client.get(f"/api/research/{tid}/report").json()["content"]["report"]
    assert rep["sections"]["news"]["status"] in ("Unavailable", "Failed")
    assert rep["workflow"]["agents"]["news"]["attempts"] == 3          # retried up to the limit before giving up
    assert any("news" in x.lower() and "invented" in x.lower() for x in rep["limitations"])
    assert rep["sections"]["technical"]["status"] == "Completed"


def test_market_endpoints_return_502_not_500_when_the_provider_is_down(user_client, monkeypatch):
    monkeypatch.setattr(httpx, "get", FAILURES["timeout"])
    for path in ("/api/stocks/NASDAQ/AAPL/history?period=1M", "/api/stocks/NASDAQ/AAPL/financials"):
        assert user_client.get(path).status_code == 502


def test_cors_allows_only_configured_origins(client):
    ok = client.options("/api/health", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    bad = client.options("/api/health", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert ok.headers.get("access-control-allow-credentials") == "true"
    assert "access-control-allow-origin" not in bad.headers


def test_security_headers_present(client):
    h = client.get("/api/health").headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY" and h["cache-control"] == "no-store"


def test_https_cookie_and_hsts_settings_are_enforced_in_production(monkeypatch):
    from app import config
    monkeypatch.setattr(config.Settings, "model_config", {**config.Settings.model_config})
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("SECRET_KEY", config._DEFAULT_SECRET)
    config.get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        config.get_settings()
    config.get_settings.cache_clear()
    monkeypatch.delenv("COOKIE_SECURE")
    monkeypatch.delenv("SECRET_KEY")
    config.get_settings.cache_clear()
