import pytest

from app import supervisor_core as sc

OK_FUND = {"annual": [{"period_end": "2023-12-31", "net_margin": 10.0, "revenue_growth": 5.0, "net_income": 1.0}], "key_ratios": [{"key": "x"}], "sector": "Technology"}
OK_TECH = {"verdict": {"label": "Upward trend"}, "conditions": [{"id": "a"}], "warnings": []}
OK_NEWS = {"items": [], "overall": {"label": "Neutral", "limited_data": True}, "sources": [{"name": "Google News", "status": "ok"}], "conflicts": {"level": "Low"}}


class Script:
    """Fake agents: for each agent a list of outcomes (dict = success, Exception = failure), consumed one per attempt."""

    def __init__(self, **outcomes):
        self.outcomes, self.calls, self.slept, self.updates = {k: list(v) for k, v in outcomes.items()}, [], [], []

    def deps(self, retries=2, delay=0.0):
        def run_agent(name, req):
            self.calls.append(name)
            o = self.outcomes[name].pop(0)
            if isinstance(o, Exception):
                raise o
            return o

        def run_risk(view, req):
            self.risk_view = view
            return {"conflicts": [], "reliability": {"level": "High"}, "overall": {"level": "Low"}}
        return sc.Deps(run_agent=run_agent, run_risk=run_risk, on_update=lambda st: self.updates.append(st["status"]),
                       max_retries=retries, retry_delay=delay, sleep=self.slept.append)


REQ = {"symbol": "aapl", "market": "NASDAQ", "period": "1y", "news_days": 30}


def run(script, retries=2, delay=0.0):
    return sc.run_supervisor(REQ, script.deps(retries, delay), use_langgraph=False)


def test_all_agents_succeed_first_time():
    s = Script(fundamental=[OK_FUND], technical=[OK_TECH], news=[OK_NEWS])
    f = run(s)
    assert f["status"] == "completed" and s.calls == ["fundamental", "technical", "news"]
    assert [f["agents"][n]["attempts"] for n in sc.AGENTS] == [1, 1, 1]
    assert f["report_trigger"]["complete"] and f["report_trigger"]["missing_agents"] == []
    assert f["request"]["symbol"] == "AAPL" and "rule-based" in f["interpretation"]
    assert f["plan"][-1]["agent"] == "report" and f["agents"]["risk"]["status"] == "completed"


def test_transient_failure_is_retried_then_succeeds():
    s = Script(fundamental=[sc.AgentError("502 bad gateway", True), OK_FUND], technical=[OK_TECH], news=[OK_NEWS])
    f = run(s, delay=2.0)
    a = f["agents"]["fundamental"]
    assert a["status"] == "completed" and a["attempts"] == 2 and s.calls.count("fundamental") == 2
    assert s.slept == [2.0]                                        # waited once before the retry
    assert any("Retrying (2 retries left)" in e["message"] for e in f["events"])


def test_news_failure_marks_unavailable_and_invents_nothing():
    err = sc.AgentError("No news source could be reached", True)
    s = Script(fundamental=[OK_FUND], technical=[OK_TECH], news=[err, err, err])
    f = run(s, retries=2)
    n = f["agents"]["news"]
    assert n["status"] == "unavailable" and n["output"] is None and n["attempts"] == 3
    assert "No news source could be reached" in n["reason"]
    assert s.risk_view["news"]["status"] == "unavailable" and s.risk_view["news"]["output"] is None
    t = f["report_trigger"]
    assert f["status"] == "completed" and t["ready"] and not t["complete"] and t["missing_agents"] == ["news"]


def test_non_transient_error_is_not_retried():
    s = Script(fundamental=[sc.AgentError("Ticker not found", False)], technical=[OK_TECH], news=[OK_NEWS])
    f = run(s, retries=5)
    assert s.calls.count("fundamental") == 1 and f["agents"]["fundamental"]["status"] == "unavailable"


def test_retry_limit_zero_means_single_attempt():
    s = Script(fundamental=[sc.AgentError("timeout", True)], technical=[OK_TECH], news=[OK_NEWS])
    f = run(s, retries=0)
    assert s.calls.count("fundamental") == 1 and f["agents"]["fundamental"]["status"] == "unavailable"


def test_incomplete_output_is_retried_and_validated():
    s = Script(fundamental=[{"annual": [], "key_ratios": []}, OK_FUND], technical=[{"verdict": {"label": "Insufficient data"}, "conditions": []}] * 3, news=[OK_NEWS])
    f = run(s, retries=2)
    assert f["agents"]["fundamental"]["status"] == "completed" and f["agents"]["fundamental"]["attempts"] == 2
    t = f["agents"]["technical"]
    assert t["status"] == "unavailable" and "incomplete" in t["reason"] and t["output"] is None


def test_unexpected_exception_does_not_stop_other_agents():
    s = Script(fundamental=[RuntimeError("boom")], technical=[OK_TECH], news=[OK_NEWS])
    f = run(s)
    assert f["agents"]["fundamental"]["status"] == "unavailable" and "RuntimeError" in f["agents"]["fundamental"]["reason"]
    assert f["agents"]["technical"]["status"] == "completed" and f["agents"]["news"]["status"] == "completed"


def test_everything_fails_gives_failed_task_and_no_report():
    e = sc.AgentError("down", False)
    s = Script(fundamental=[e], technical=[e], news=[e])
    f = run(s)
    assert f["status"] == "failed" and not f["report_trigger"]["ready"] and f["error"]


def test_risk_failure_is_reported_not_hidden():
    s = Script(fundamental=[OK_FUND], technical=[OK_TECH], news=[OK_NEWS])
    d = s.deps()
    d.run_risk = lambda v, r: (_ for _ in ()).throw(ValueError("bad data"))
    f = sc.run_supervisor(REQ, d, use_langgraph=False)
    assert f["agents"]["risk"]["status"] == "unavailable" and not f["report_trigger"]["ready"]


@pytest.mark.parametrize("req", [{"symbol": "bad symbol!", "market": "NSE"}, {"symbol": "AAPL", "market": "LSE"}, {"symbol": "AAPL", "market": "NSE", "period": "9y"}])
def test_invalid_requests_fail_early_without_running_agents(req):
    s = Script(fundamental=[], technical=[], news=[])
    f = sc.run_supervisor(req, s.deps(), use_langgraph=False)
    assert f["status"] == "failed" and s.calls == [] and f["error"]


def test_progress_callback_sees_running_then_final_state():
    s = Script(fundamental=[OK_FUND], technical=[OK_TECH], news=[OK_NEWS])
    run(s)
    assert s.updates[0] == "running" and s.updates[-1] == "completed" and len(s.updates) > 8


def test_durations_and_events_recorded():
    s = Script(fundamental=[OK_FUND], technical=[OK_TECH], news=[OK_NEWS])
    f = run(s)
    assert all(f["agents"][n]["duration_s"] is not None for n in sc.AGENTS)
    assert f["events"][0]["message"].startswith("Request understood")
    assert f["orchestrator"].startswith("built-in runner")


def test_validators_unit():
    assert sc.validate_news({"items": [], "overall": {"label": "No news"}, "sources": [{"name": "x"}]}) == []
    assert sc.validate_news({"items": []})
    assert sc.validate_fundamental("nope") and sc.validate_technical(None)


def test_langgraph_matches_builtin_when_installed():
    pytest.importorskip("langgraph")
    mk = lambda: Script(fundamental=[sc.AgentError("x", True), OK_FUND], technical=[OK_TECH], news=[sc.AgentError("y", True)] * 3)
    a = sc.run_supervisor(REQ, mk().deps(), use_langgraph=True)
    b = sc.run_supervisor(REQ, mk().deps(), use_langgraph=False)
    assert a["orchestrator"] == "LangGraph"
    for n in sc.AGENTS + ("risk",):
        assert (a["agents"][n]["status"], a["agents"][n]["attempts"]) == (b["agents"][n]["status"], b["agents"][n]["attempts"])
    assert a["report_trigger"]["missing_agents"] == b["report_trigger"]["missing_agents"] == ["news"]


def test_transient_status_mapping():
    assert all(sc.is_transient_status(c) for c in (429, 502, 503, 504))
    assert not any(sc.is_transient_status(c) for c in (400, 401, 404, 422))


def test_json_safe_handles_numpy_nan_and_datetimes():
    import datetime as dt
    import numpy as np
    out = sc.json_safe({"a": np.float64(1.5), "b": np.int64(3), "c": float("nan"), "d": dt.datetime(2026, 1, 2), "e": [np.float32(2.0)], 1: "k"})
    assert out == {"a": 1.5, "b": 3, "c": None, "d": "2026-01-02T00:00:00", "e": [2.0], "1": "k"}


def test_extract_sources_only_from_real_retrieved_items():
    agents = {"news": {"output": {"retrieved_at": "2026-11-19T01:00:00Z", "items": [
        {"title": "Apple files 8-K", "url": "https://sec.gov/x", "source_type": "official", "published_at_iso": "2026-11-18T10:00:00Z"},
        {"title": "No link item", "url": None, "source_type": "media"},
        {"title": "Media story", "url": "https://news.example/a", "source_type": "media", "published_at_iso": None}]}},
        "technical": {"output": {"source": "Yahoo Finance", "symbol": "AAPL", "source_url": "https://finance.yahoo.com/quote/AAPL", "retrieved_at": "t", "content_hash": "h"}},
        "fundamental": {"output": None}}
    docs = sc.extract_sources(agents)
    assert [d["source_type"] for d in docs] == ["market_data", "official_filing", "news"]
    assert all(d["content_hash"] for d in docs) and sc.extract_sources({}) == []
    assert sc.parse_iso("2026-11-18T10:00:00Z").isoformat() == "2026-11-18T10:00:00" and sc.parse_iso("junk") is None and sc.parse_iso(None) is None


def test_public_state_drops_outputs_but_keeps_summaries():
    s = Script(fundamental=[OK_FUND], technical=[OK_TECH], news=[OK_NEWS])
    f = run(s)
    p = sc.public_state(f)
    assert "risk" not in p and all("output" not in a for a in p["agents"].values())
    assert p["agents"]["technical"]["summary"]["verdict"] == "Upward trend" and p["agents"]["risk"]["summary"]["risk_level"] == "Low"
