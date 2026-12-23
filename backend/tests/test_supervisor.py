"""The Supervisor graph: planning, routing, retries, output checks and request parsing."""

import pytest

from app.agents.supervisor import RequestNotUnderstoodError, Supervisor, resolve_request
from app.agents.supervisor.checks import check_output, worth_retrying
from app.agents.technical import TechnicalAnalysisAgent
from app.models.enums import AgentStatus, AnalysisPeriod, Market
from app.schemas.research import ALL_AGENTS, ResearchRequest, ResolvedRequest
from app.services.market_data import MarketDataService, ProviderUnavailableError
from tests.fake_market import FakeFilings, FakeMarketProvider


class FlakyProvider(FakeMarketProvider):
    """Fails the first `failures[kind]` calls of one kind, then works."""

    def __init__(self, **failures):
        super().__init__()
        self.failures = failures

    def _check(self, kind, symbol):
        super()._check(kind, symbol)
        if self.failures.get(kind, 0) > 0:
            self.failures[kind] -= 1
            raise ProviderUnavailableError(f"{kind} is down (simulated)")


def request_for(ticker="INFY", market=Market.NSE, agents=ALL_AGENTS):
    return ResolvedRequest(ticker=ticker, market=market, period=AnalysisPeriod.ONE_YEAR, agents=list(agents))


def run(provider=None, request=None, max_attempts=3):
    provider = provider or FakeMarketProvider()
    service = MarketDataService(provider, cache_seconds=0)
    supervisor = Supervisor(service, FakeFilings(), max_attempts=max_attempts, retry_seconds=0)
    return list(supervisor.stream(request or request_for()))[-1]


def log(state):
    return " | ".join(event.message for event in state["events"])


# ---------- routing ----------


def test_all_agents_run_once_and_risk_comes_last():
    state = run()
    assert {a: r.status for a, r in state["runs"].items()} == dict.fromkeys(ALL_AGENTS, AgentStatus.SUCCESS)
    assert all(r.attempts == 1 for r in state["runs"].values())
    order = [e.node for e in state["events"] if e.node in ALL_AGENTS]
    assert order[-1] == "risk" and set(order[:3]) == {"fundamental", "technical", "news"}
    assert state["plan"][-1].depends_on == ["fundamental", "technical", "news"]
    assert all(c.passed for c in state["checks"].values())


def test_risk_uses_the_results_already_collected():
    provider = FakeMarketProvider()
    run(provider)
    assert [kind for kind, _ in provider.calls].count("news") == 1  # not fetched again for the risk agent


def test_only_requested_agents_run():
    state = run(request=request_for(agents=["technical"]))
    assert set(state["runs"]) == {"technical"}
    state = run(request=request_for(agents=["technical", "risk"]))
    assert set(state["runs"]) == {"technical", "risk"}
    assert any("missing" in f.title for f in state["results"]["risk"].risk_factors)


def test_risk_only_goes_straight_to_risk():
    state = run(request=request_for(agents=["risk"]))
    assert set(state["runs"]) == {"risk"} and state["runs"]["risk"].status == AgentStatus.SUCCESS


# ---------- failures and bounded retries ----------


def test_failed_agent_is_retried_and_recovers():
    state = run(FlakyProvider(statements=1))
    assert state["runs"]["fundamental"].attempts == 2
    assert state["runs"]["fundamental"].status == AgentStatus.SUCCESS
    assert state["runs"]["technical"].attempts == 1  # only the failed agent runs again
    assert "Trying again (2 of 3)" in log(state)


def test_retries_are_bounded_and_the_run_continues():
    provider = FlakyProvider(statements=99)
    state = run(provider)
    fundamental = state["runs"]["fundamental"]
    assert fundamental.attempts == 3 and fundamental.status == AgentStatus.FAILED
    assert [kind for kind, _ in provider.calls].count("statements") == 3
    assert state["results"]["fundamental"] is None  # nothing is made up
    assert state["runs"]["risk"].status == AgentStatus.SUCCESS
    assert "the run continues without it" in log(state)


def test_news_outage_is_retried_then_marked_unavailable():
    """The PDF's example: retry the news retrieval or mark it unavailable, never invent news."""
    assert run(FlakyProvider(news=1))["runs"]["news"].status == AgentStatus.SUCCESS
    state = run(FlakyProvider(news=99))
    assert state["runs"]["news"].attempts == 3
    assert state["runs"]["news"].status == AgentStatus.UNAVAILABLE
    assert state["results"]["news"].articles == []


def test_missing_company_is_not_retried():
    state = run(request=request_for("NOSUCHCO"))
    assert all(r.attempts == 1 and r.status == AgentStatus.UNAVAILABLE for r in state["runs"].values())


def test_crash_inside_an_agent_does_not_stop_the_run(monkeypatch):
    def broken(self, ticker, market, period):
        raise ZeroDivisionError("bug")

    monkeypatch.setattr(TechnicalAnalysisAgent, "run", broken)
    state = run(max_attempts=2)
    assert state["runs"]["technical"].status == AgentStatus.FAILED
    assert state["runs"]["technical"].error == "Unexpected ZeroDivisionError in the agent"
    assert state["runs"]["fundamental"].status == AgentStatus.SUCCESS


def test_total_outage_ends():
    provider = FakeMarketProvider()
    provider.unavailable = True
    state = run(provider)
    assert state["runs"]["risk"].status == AgentStatus.FAILED
    assert max(r.attempts for r in state["runs"].values()) == 3


# ---------- output checks ----------


def test_check_catches_bad_outputs():
    good = run()["results"]["technical"]
    request = request_for()
    assert check_output("technical", good, request).passed
    assert "not the requested stock" in check_output("technical", good.model_copy(update={"ticker": "TCS"}), request).problems[0]
    assert "no conditions" in check_output("technical", good.model_copy(update={"conditions": []}), request).problems[0]
    assert "no sources" in check_output("technical", good.model_copy(update={"sources": []}), request).problems[0]
    assert "schema" in check_output("technical", good.model_copy(update={"verdict": "to the moon"}), request).problems[0]
    assert not check_output("technical", None, request).passed
    assert worth_retrying(None) and not worth_retrying(good)


def test_invalid_output_is_dropped(monkeypatch):
    original = TechnicalAnalysisAgent.run
    monkeypatch.setattr(TechnicalAnalysisAgent, "run",
                        lambda self, *a: original(self, *a).model_copy(update={"conditions": []}))
    state = run(max_attempts=2)
    assert state["results"]["technical"] is None
    assert state["runs"]["technical"].status == AgentStatus.FAILED


# ---------- understanding the request ----------


@pytest.fixture()
def service():
    return MarketDataService(FakeMarketProvider(), cache_seconds=0)


def understand(service, query, **fields):
    return resolve_request(ResearchRequest(query=query, **fields), service, Market.NSE, AnalysisPeriod.ONE_YEAR)


@pytest.mark.parametrize(
    ("query", "ticker", "market", "period"),
    [
        ("Analyse Infosys over 6 months", "INFY", "NSE", "6M"),
        ("infosys", "INFY", "NSE", "1Y"),
        ("Please give me a full report on Apple for the last 2 years", "AAPL", "NASDAQ", "2Y"),
        ("Reliance on BSE, past month", "RELIANCE", "BSE", "1M"),
        ("How is AAPL doing this last quarter?", "AAPL", "NASDAQ", "3M"),
        ("research HCL Technologies five years", "HCLTECH", "NSE", "5Y"),
    ],
)
def test_sentences(service, query, ticker, market, period):
    resolved = understand(service, query)
    assert (resolved.ticker, resolved.market, resolved.period) == (ticker, market, period)
    assert resolved.agents == list(ALL_AGENTS)
    assert "was matched to" in resolved.notes[0]


def test_topics_limit_agents_only_when_asked(service):
    assert understand(service, "Infosys, only risk and news").agents == ["news", "risk"]
    assert understand(service, "Infosys news").agents == list(ALL_AGENTS)


def test_explicit_fields_win_over_the_sentence(service):
    resolved = understand(service, "Infosys over 6 months", period="5Y", agents=["risk"])
    assert resolved.period == "5Y" and resolved.agents == ["risk"]


@pytest.mark.parametrize("query", ["please analyse the stock", "zzqqxx over 6 months"])
def test_unclear_requests_are_refused(service, query):
    with pytest.raises(RequestNotUnderstoodError):
        understand(service, query)


def test_exact_request_needs_no_search():
    provider = FakeMarketProvider()
    request = ResearchRequest(ticker="tcs", market="NSE")
    resolved = resolve_request(request, MarketDataService(provider, 0), Market.BSE, AnalysisPeriod.SIX_MONTHS)
    assert (resolved.ticker, resolved.market, resolved.period) == ("TCS", "NSE", "6M")
    assert provider.calls == []
