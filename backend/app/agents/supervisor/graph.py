"""The Supervisor's workflow as a LangGraph graph (Module 7).

    plan ──> fundamental ─┐
         ├─> technical   ─┼─> review ──(failed, attempts left)──> the failed agents again
         └─> news        ─┘      │
                                 └──> risk ──> review_risk ──(failed, attempts left)──> risk again
                                                   │
                                                   └──> report ──> finish

* The three data agents run in parallel; the Risk Agent needs their results.
* `review` checks every output and decides where to go next (conditional edges).
* Retries are bounded by `max_attempts`, so the loop always ends.
* An agent that keeps failing is recorded as failed and the run continues
  without it. Nothing is made up to fill the gap.
* `report` (Module 8) combines whatever is available; it is skipped only when
  no analysis succeeded.
"""

import logging
import operator
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.fundamental import FundamentalAnalysisAgent
from app.agents.news import NewsSentimentAgent
from app.agents.report import build_report
from app.agents.risk import RiskAnalysisAgent
from app.agents.supervisor.checks import check_output, worth_retrying
from app.agents.technical import TechnicalAnalysisAgent
from app.models.enums import AgentStatus
from app.schemas.report import ResearchReportDocument
from app.schemas.research import AgentCheck, AgentKey, AgentRun, PlanStep, ResolvedRequest, SupervisorTrace, TraceEvent
from app.services.filings import FilingsSource
from app.services.llm import LanguageModel
from app.services.market_data import MarketDataError, MarketDataService, ProviderUnavailableError

logger = logging.getLogger(__name__)

DATA_AGENTS: tuple[AgentKey, ...] = ("fundamental", "technical", "news")
PURPOSE: dict[AgentKey, str] = {
    "fundamental": "Growth, profitability, financial health and valuation from the annual statements",
    "technical": "Price trend, indicators and technical conditions over the period",
    "news": "Recent news and official filings, their tone and key events",
    "risk": "Market risk, plus the risks and disagreements found in the other analyses",
}


def _merge(old: dict, new: dict) -> dict:
    return {**old, **new}


class ResearchState(TypedDict, total=False):
    """Shared state. Parallel agents write at the same time, so dicts merge and lists append."""

    request: ResolvedRequest
    plan: list[PlanStep]
    results: Annotated[dict[AgentKey, Any], _merge]
    runs: Annotated[dict[AgentKey, AgentRun], _merge]
    checks: Annotated[dict[AgentKey, AgentCheck], _merge]
    retry: list[AgentKey]
    conflicts: list[str]
    report: ResearchReportDocument | None
    events: Annotated[list[TraceEvent], operator.add]


def _event(node: str, message: str, level: str = "info") -> TraceEvent:
    return TraceEvent(at=datetime.now(UTC), node=node, message=message, level=level)


class Supervisor:
    def __init__(self, market_data: MarketDataService, filings: FilingsSource | None = None,
                 max_attempts: int = 3, retry_seconds: float = 1.0, language_model: LanguageModel | None = None):
        self.market_data = market_data
        self.filings = filings
        self.language_model = language_model
        self.max_attempts = max_attempts
        self.retry_seconds = retry_seconds
        self.graph = self._build()

    # ---------- graph ----------

    def _build(self):
        graph = StateGraph(ResearchState)
        graph.add_node("plan", self._plan)
        for agent in DATA_AGENTS:
            graph.add_node(agent, self._agent_node(agent))
            graph.add_edge(agent, "review")
        graph.add_node("review", self._review)
        graph.add_node("risk", self._agent_node("risk"))
        graph.add_node("review_risk", self._review_risk)
        graph.add_node("report", self._report)
        graph.add_node("finish", self._finish)

        graph.add_edge(START, "plan")
        graph.add_conditional_edges("plan", self._after_plan, [*DATA_AGENTS, "risk"])
        graph.add_conditional_edges("review", self._after_review, [*DATA_AGENTS, "risk", "report", "finish"])
        graph.add_edge("risk", "review_risk")
        graph.add_conditional_edges("review_risk", self._after_risk, ["risk", "report", "finish"])
        graph.add_edge("report", "finish")
        graph.add_edge("finish", END)
        return graph.compile()

    def stream(self, request: ResolvedRequest) -> Iterator[ResearchState]:
        """Run the workflow, yielding the full state after every step so progress can be saved.

        The last state yielded is the final one.
        """
        start = {"request": request, "plan": [], "results": {}, "runs": {}, "checks": {}, "events": [],
                 "retry": [], "conflicts": [], "report": None}
        yield from self.graph.stream(start, stream_mode="values")

    # ---------- nodes ----------

    def _plan(self, state: ResearchState) -> dict:
        request = state["request"]
        wanted = [a for a in DATA_AGENTS if a in request.agents]
        plan = [PlanStep(agent=a, purpose=PURPOSE[a]) for a in wanted]
        if "risk" in request.agents:
            plan.append(PlanStep(agent="risk", purpose=PURPOSE["risk"], depends_on=wanted))
        order = f"{', '.join(wanted)} in parallel" if wanted else ""
        if "risk" in request.agents:
            order += ", then risk" if order else "risk"
        events = [_event("plan", note) for note in request.notes]
        events.append(_event("plan", f"Plan for {request.ticker} ({request.market}, {request.period}): {order}."))
        return {"plan": plan, "events": events}

    def _call(self, agent: AgentKey, state: ResearchState):
        request, results = state["request"], state.get("results", {})
        if agent == "fundamental":
            return FundamentalAnalysisAgent(self.market_data).run(request.ticker, request.market)
        if agent == "technical":
            return TechnicalAnalysisAgent(self.market_data).run(request.ticker, request.market, request.period)
        if agent == "news":
            return NewsSentimentAgent(self.market_data, self.filings).run(request.ticker, request.market)
        return RiskAnalysisAgent(self.market_data, self.filings).run(
            request.ticker, request.market, request.period, fundamental=results.get("fundamental"),
            technical=results.get("technical"), news=results.get("news"), run_missing=False,
        )

    def _agent_node(self, agent: AgentKey) -> Callable[[ResearchState], dict]:
        def node(state: ResearchState) -> dict:
            previous = state.get("runs", {}).get(agent)
            attempt = previous.attempts + 1 if previous else 1
            if attempt > 1 and self.retry_seconds:
                time.sleep(self.retry_seconds * (attempt - 1))
            started = time.perf_counter()
            result, error = None, None
            try:
                result = self._call(agent, state)
            except ProviderUnavailableError as exc:
                error = f"Data source unavailable: {exc}"
            except Exception as exc:  # one broken agent must never stop the whole run
                logger.exception("Agent %s failed", agent)
                error = f"Unexpected {type(exc).__name__} in the agent"
            seconds = time.perf_counter() - started + (previous.seconds if previous else 0)
            run = AgentRun(agent=agent, status=AgentStatus.FAILED if result is None else result.status,
                           attempts=attempt, seconds=round(seconds, 2),
                           summary=None if result is None else result.summary, error=error)
            message = error or f"Finished with status {run.status} in {run.seconds:.1f} s"
            return {"results": {agent: result}, "runs": {agent: run},
                    "events": [_event(agent, f"Attempt {attempt}: {message}", "warning" if error else "info")]}

        return node

    def _check(self, agents: list[AgentKey], state: ResearchState, node: str) -> dict:
        """Validate outputs; list the agents to try again; drop results that stay invalid."""
        checks, runs, results, events, retry = {}, {}, {}, [], []
        for agent in agents:
            result, run = state["results"].get(agent), state["runs"][agent]
            check = check_output(agent, result, state["request"])
            checks[agent] = check
            if check.passed and not worth_retrying(result):
                continue
            reason = run.error or "; ".join(check.problems) or "a data source was down"
            if run.attempts < self.max_attempts:
                retry.append(agent)
                events.append(_event(node, f"{agent}: {reason}. Trying again ({run.attempts + 1} of {self.max_attempts}).", "warning"))
            elif not check.passed:
                results[agent] = None
                runs[agent] = run.model_copy(update={"status": AgentStatus.FAILED, "error": reason})
                events.append(_event(node, f"{agent}: {reason}. Marked as failed after {run.attempts} attempt(s); the run continues without it.", "error"))
            else:
                events.append(_event(node, f"{agent}: {reason}. Marked as unavailable after {run.attempts} attempt(s).", "warning"))
        if not retry and not events:
            events.append(_event(node, f"Checked {', '.join(agents)}: outputs are complete and follow their schemas."))
        return {"checks": checks, "runs": runs, "results": results, "retry": retry, "events": events}

    def _review(self, state: ResearchState) -> dict:
        return self._check([a for a in DATA_AGENTS if a in state["request"].agents], state, "review")

    def _review_risk(self, state: ResearchState) -> dict:
        changes = self._check(["risk"], state, "review_risk")
        risk = state["results"].get("risk")
        conflicts = [] if risk is None else [c.description for c in risk.conflicts]
        if conflicts and not changes["retry"]:
            changes["events"].append(_event("review_risk", f"{len(conflicts)} conflicting finding(s) between the analyses.", "warning"))
        return {**changes, "conflicts": conflicts}

    def _report(self, state: ResearchState) -> dict:
        request = state["request"]
        try:
            profile = self.market_data.get_profile(request.ticker, request.market)
        except MarketDataError:
            profile = None  # the overview section says less, the report is still useful
        try:
            report = build_report(request, state["results"], state["runs"], profile, self.language_model)
        except Exception:  # the analyses are saved anyway; only the report is missing
            logger.exception("Report for %s failed", request.ticker)
            return {"report": None, "events": [_event("report", "The report could not be written; the analyses are saved.", "error")]}
        q = report.quality
        return {"report": report, "events": [_event(
            "report", f"Report written: {q.sections_complete} of {q.sections_required} sections, "
                      f"{len(report.sources)} sources, citation coverage {q.citation_coverage:.0%}.")]}

    def _finish(self, state: ResearchState) -> dict:
        runs = state["runs"].values()
        good = sum(r.status == AgentStatus.SUCCESS for r in runs)
        return {"events": [_event("finish", f"{good} of {len(runs)} analyses are available.",
                                  "info" if good == len(runs) else "warning")]}

    # ---------- routing ----------

    def _after_plan(self, state: ResearchState) -> list[str]:
        return [a for a in DATA_AGENTS if a in state["request"].agents] or ["risk"]

    def _after_review(self, state: ResearchState) -> list[str]:
        return state["retry"] or (["risk"] if "risk" in state["request"].agents else [self._report_or_finish(state)])

    def _after_risk(self, state: ResearchState) -> str:
        return "risk" if state["retry"] else self._report_or_finish(state)

    @staticmethod
    def _report_or_finish(state: ResearchState) -> str:
        """A report needs at least one successful analysis."""
        return "report" if any(r.status == AgentStatus.SUCCESS for r in state["runs"].values()) else "finish"


def build_trace(state: ResearchState, total_seconds: float) -> SupervisorTrace:
    return SupervisorTrace(
        request=state["request"], plan=state["plan"], runs=list(state["runs"].values()),
        checks=list(state["checks"].values()), conflicts=state.get("conflicts", []), events=state["events"],
        total_seconds=round(total_seconds, 2),
    )
