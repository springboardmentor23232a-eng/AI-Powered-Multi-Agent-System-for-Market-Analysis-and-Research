"""Feature 3: assign each planned step to a specialised agent.

AGENTS maps a step to an AgentSpec: the agent's name, a builder that makes its input from the plan and the previous steps'
outputs, the callable that runs the agent, the schema of what it returns and a one-line summariser. The Supervisor records
which agent got which task and with what input (task_steps.agent / input_summary).
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from app.agents.comparison_agent import AGENT_NAME as COMPARISON_AGENT
from app.agents.comparison_agent import ComparisonAgent, ComparisonAgentOutput
from app.agents.fundamental_agent import AGENT_NAME as FUNDAMENTAL_AGENT
from app.agents.fundamental_agent import FundamentalAgentOutput, FundamentalAnalysisAgent
from app.agents.news_agent import AGENT_NAME as NEWS_AGENT
from app.agents.news_agent import NewsAgentOutput, NewsAnalysisAgent
from app.agents.report_agent import AGENT_NAME as REPORT_AGENT_NAME
from app.agents.report_agent import TIMELINE_LABEL as REPORT_LABEL
from app.agents.risk_agent import AGENT_NAME as RISK_AGENT
from app.agents.risk_agent import RiskAgentOutput, RiskAnalysisAgent
from app.agents.technical_agent import AGENT_NAME as TECHNICAL_AGENT
from app.agents.technical_agent import TechnicalAgentOutput, TechnicalAnalysisAgent
from app.config import get_settings
from app.market_data.base import MarketDataProvider, ProviderError, SourceInfo
from app.market_data.markets import AnalysisPeriod, Market
from app.market_data.validation import summarize_prices, validate_price_history
from app.supervisor import summaries

MARKET_DATA_AGENT = "market_data"
REPORT_AGENT = REPORT_AGENT_NAME  # the "report" step is assigned to the Report Generation Agent (app/agents/report_agent.py)
REPORT_STEP = {"step": "report", "agent": REPORT_AGENT_NAME, "label": REPORT_LABEL}
SIMULATED = "simulated (demo mode)"
SIMULATED_FAILURE = "simulated timeout (demo mode)"  # message of the error the demo switch raises
SIMULATE_MODES = ("fail_once", "fail_always", "incomplete")
SIMULATE_STEPS = ("technical", "fundamental", "news")


from app.supervisor.errors import SimulatedTransientError as SimulatedFailure  # noqa: E402  (kept name: raised by the demo switch)


@dataclass
class Context:
    """What the Supervisor knows while it runs: the request and every output so far (objects, not dumps)."""

    provider: MarketDataProvider
    llm: Any
    ticker: str
    market: Market
    period: AnalysisPeriod
    company_name: str | None
    peers: list[str] | None
    simulate: dict[str, str]
    focus: list[str] = field(default_factory=list)  # the focus areas of the request (empty = full analysis)
    companies: list[dict[str, Any]] = field(default_factory=list)  # a comparison: [{"ticker", "name"}], the subject first
    subject: str | None = None  # the Supervisor sets this while a per-company market data step runs ("market_data:INFY")
    attempt: int = 1  # the Supervisor sets this before each try (demo mode: fail_once fails attempt 1 only)
    outputs: dict[str, Any] = field(default_factory=dict)  # step -> agent output
    failures: dict[str, str] = field(default_factory=dict)  # agent name -> reason, for steps that produced nothing


@dataclass
class AgentSpec:
    step: str
    agent: str
    build_input: Callable[[Context], dict[str, Any]]
    run: Callable[[Context, dict[str, Any]], Any]
    output_model: type[BaseModel] | None  # what a valid result looks like; checked by the validate node
    summarize: Callable[[Any], str]
    sources: Callable[[Any], list[SourceInfo]]
    describe_input: Callable[[dict[str, Any]], str]


def _simulate(ctx: Context, step: str) -> None:
    """Demo mode only: make a step fail like a timeout. fail_once fails the first attempt, fail_always every attempt."""
    mode = ctx.simulate.get(step) if get_settings().demo_faults_enabled else None
    if mode == "fail_always" or (mode == "fail_once" and ctx.attempt == 1):
        raise SimulatedFailure(SIMULATED_FAILURE)


def _incomplete(ctx: Context, step: str, out):
    """Demo mode: 'incomplete' keeps the real result but drops a part of it, so the gap handling can be shown."""
    if not (get_settings().demo_faults_enabled and ctx.simulate.get(step) == "incomplete"):
        return out
    if step == "news":
        return out.model_copy(update={"items": [], "status": "unavailable"})
    if step == "technical":
        return out.model_copy(update={"analysis": out.analysis.model_copy(update={"ml_trend": None})})
    if step == "fundamental":
        return out.model_copy(update={"metrics": out.metrics.model_copy(update={"years": out.metrics.years[-1:]})})
    return out


def _run_market_data(ctx: Context, inp: dict[str, Any]) -> dict[str, Any]:
    history = ctx.provider.get_price_history(inp["ticker"], ctx.market, ctx.period)
    cleaned, report = validate_price_history(history)
    if not cleaned.bars:
        raise ProviderError("No valid price rows after validation")
    profile, profile_error = None, None
    try:  # the company profile feeds the report's company overview; without it the overview says what is missing
        profile = ctx.provider.get_profile(inp["ticker"], ctx.market).model_dump(mode="json")
    except Exception as exc:  # noqa: BLE001 - a missing profile never fails the price step
        profile_error = str(exc) or type(exc).__name__
    return {
        "ticker": cleaned.ticker, "market": ctx.market.value, "period": ctx.period.value, "currency": cleaned.currency,
        "summary": summarize_prices(cleaned), "validation": report.model_dump(),
        "bars": [b.model_dump() for b in cleaned.bars], "source": cleaned.source.model_dump(mode="json"),
        "profile": profile, "profile_error": profile_error,
    }


def _market_sources(out: dict[str, Any]) -> list[SourceInfo]:
    srcs = [SourceInfo.model_validate(out["source"])]
    if out.get("profile"):
        srcs.append(SourceInfo.model_validate(out["profile"]["source"]))
    return srcs


def _run_technical(ctx, inp):
    _simulate(ctx, "technical")
    return _incomplete(ctx, "technical", TechnicalAnalysisAgent(ctx.provider, ctx.llm).run(inp["ticker"], ctx.market, ctx.period))


def _run_fundamental(ctx, inp):
    _simulate(ctx, "fundamental")
    agent = FundamentalAnalysisAgent(ctx.provider, ctx.llm, max_peers=get_settings().max_peers)
    return _incomplete(ctx, "fundamental", agent.run(inp["ticker"], ctx.market, inp["peers"]))


def _run_news(ctx, inp):
    _simulate(ctx, "news")
    return _incomplete(ctx, "news", NewsAnalysisAgent(ctx.provider).run(inp["ticker"], ctx.market, company_name=inp["company_name"]))


def _run_risk(ctx, inp):
    o = ctx.outputs
    return RiskAnalysisAgent(ctx.provider).run(inp["ticker"], ctx.market, technical=o.get("technical"), fundamental=o.get("fundamental"),
                                               news=o.get("news"), failures=dict(ctx.failures))


def _run_comparison(ctx: Context, inp: dict[str, Any]):
    failures = {t: ctx.failures[name] for t, name in ((c["ticker"], agent_name(market_step(c["ticker"], ctx))) for c in ctx.companies) if name in ctx.failures}
    summaries_ = {c["ticker"]: ctx.outputs[market_step(c["ticker"], ctx)]["summary"] for c in ctx.companies if market_step(c["ticker"], ctx) in ctx.outputs}
    return ComparisonAgent(ctx.provider).run(ctx.companies, ctx.market, ctx.period, ctx.focus, failures, summaries_)  # ComparisonAgentError = permanent


def market_step(ticker: str, ctx: Context) -> str:
    """The plan step that fetches `ticker`'s prices: 'market_data' for the first company, 'market_data:T' for the others."""
    return "market_data" if not ctx.companies or ticker == ctx.companies[0]["ticker"] else f"market_data:{ticker}"


def _basic(ctx: Context) -> dict[str, Any]:
    return {"ticker": ctx.subject or ctx.ticker, "market": ctx.market.value, "period": ctx.period.value}


def _describe_basic(inp: dict[str, Any]) -> str:
    return f"{inp['ticker']} on {inp['market']}, period {inp['period']}"


AGENTS: dict[str, AgentSpec] = {
    "market_data": AgentSpec(
        "market_data", MARKET_DATA_AGENT, _basic, _run_market_data, None, summaries.market_data,
        _market_sources, _describe_basic),
    "technical": AgentSpec(
        "technical", TECHNICAL_AGENT, _basic, _run_technical, TechnicalAgentOutput, summaries.technical,
        lambda out: out.sources, _describe_basic),
    "fundamental": AgentSpec(
        "fundamental", FUNDAMENTAL_AGENT, lambda c: {**_basic(c), "peers": c.peers}, _run_fundamental, FundamentalAgentOutput,
        summaries.fundamental, lambda out: out.sources,
        lambda i: _describe_basic(i) + (f", peers {', '.join(i['peers'])}" if i.get("peers") else ", default peers")),
    "news": AgentSpec(
        "news", NEWS_AGENT, lambda c: {**_basic(c), "company_name": c.company_name}, _run_news, NewsAgentOutput, summaries.news,
        lambda out: out.sources, lambda i: f"{i['ticker']} on {i['market']}" + (f" ({i['company_name']})" if i.get("company_name") else "")),
    "comparison": AgentSpec(
        "comparison", COMPARISON_AGENT,
        lambda c: {**_basic(c), "companies": [x["ticker"] for x in c.companies], "focus": list(c.focus)},
        _run_comparison, ComparisonAgentOutput, summaries.comparison, lambda out: out.sources,
        lambda i: _describe_basic(i) + "; companies " + ", ".join(i["companies"]) + (f"; focus {', '.join(i['focus'])}" if i["focus"] else "")),
    "risk": AgentSpec(
        "risk", RISK_AGENT,
        lambda c: {**_basic(c), "inputs_available": sorted(k for k in ("technical", "fundamental", "news") if k in c.outputs),
                   "inputs_missing": sorted(k for k in ("technical", "fundamental", "news") if k not in c.outputs)},
        _run_risk, RiskAgentOutput, summaries.risk, lambda out: out.sources,
        lambda i: _describe_basic(i) + "; uses " + (", ".join(i["inputs_available"]) or "no other agent")
        + (f"; missing: {', '.join(i['inputs_missing'])}" if i["inputs_missing"] else "")),
}


def dump(out: Any) -> dict[str, Any]:
    return out.model_dump(mode="json") if isinstance(out, BaseModel) else out


def spec_for(step: str) -> AgentSpec:
    """'market_data:INFY' (a company in a comparison) is handled by the market data agent like 'market_data'."""
    return AGENTS["market_data" if step.startswith("market_data:") else step]


def agent_name(step: str) -> str:
    """Name under which a step's result (or failure) is stored: the agent's name, with the company for per-company market data."""
    return step if step.startswith("market_data:") else spec_for(step).agent


def base_step(step: str) -> str:
    """The step kind: 'market_data:INFY' -> 'market_data' (validation rules and summaries are per kind)."""
    return "market_data" if step.startswith("market_data:") else step
