"""Supervisor Agent (Milestone 3) - a LangGraph state machine that runs the whole research workflow.

    plan -> fetch_data -> dispatch -> run_agent -> validate -+-> dispatch ... (next agent)
                 |                                          +-> retry -> run_agent   (bounded)
                 +-> END (no usable price data)    dispatch (queue empty) -> consolidate -> report -> END
                                                                                    +-> END (nothing usable)

What each node does
  plan         understands the request and fixes the agent order (Risk last: it reads the other three).
  fetch_data   downloads + validates prices ONCE for every agent (retried when the provider fails) and best-effort the profile.
  dispatch     the router's hand-out: takes the next agent from the queue, or moves on when the queue is empty.
  run_agent    runs one specialist agent (agents never raise; a crash becomes a Failed output).
  validate     checks the output's structure and numbers (agents/output_checks.py). A bad output is marked Failed.
  retry        Failed outputs, and Unavailable outputs caused by a data-provider error, are re-run with exponential
               back-off - at most `agent_max_retries` times. After that the analysis stays Failed/Unavailable and the report
               says so. NOTHING is invented to fill a gap (e.g. no news is made up).
  consolidate  collects conflicting findings (Risk agent + the supervisor's own cross-checks) and decides whether enough
               analyses completed (technical OR fundamental) to write a report.
  report       the Report Generation Agent (agents/report.py) combines everything into one structured report.

The plan and routing are deterministic rules (no LLM is needed to decide the order); an LLM is only used, optionally, for
the executive summary - see agents/report.py.
"""
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from .agents import build_context, run_agent
from .agents.output_checks import check_output
from .agents.report import build_report
from .agents.risk import _profit_declining
from .agents.schemas import AGENT_ORDER, AgentOutput, Conflict
from .catalog import Stock
from .config import settings
from .market_data import MarketDataError, fetch_profile

log = logging.getLogger(__name__)
CORE = ("technical", "fundamental")           # at least one of these must complete for a report to be written


class State(TypedDict, total=False):
    plan: list[str]
    queue: list[str]
    current: str | None
    attempts: dict[str, int]
    results: dict[str, AgentOutput]
    issues: dict[str, list[str]]
    trace: list[dict]
    conflicts: list[Conflict]
    outcome: str                  # running | ready | failed
    error: str | None
    report: dict | None


@dataclass
class Run:
    """Things that must not live in the graph state (database session, price context, clock)."""
    stock: Stock
    period: str
    db: object | None = None
    user_id: int | None = None
    task_id: int | None = None
    max_retries: int = field(default_factory=lambda: settings.agent_max_retries)
    backoff: float = field(default_factory=lambda: settings.agent_retry_backoff_seconds)
    sleep: Callable[[float], None] = time.sleep
    ctx: object | None = None
    profile: object | None = None
    durations: dict = field(default_factory=dict)      # seconds spent in each agent, retries included
    usage: dict = field(default_factory=dict)          # LLM tokens / calls (empty when no LLM is used)


@dataclass
class SupervisorResult:
    outcome: str
    error: str | None
    results: dict[str, AgentOutput]
    conflicts: list[Conflict]
    trace: list[dict]
    plan: list[str]
    report: dict | None
    ctx: object | None
    durations: dict = field(default_factory=dict)
    usage: dict = field(default_factory=dict)


def _event(state: State, node: str, message: str, agent: str | None = None, status: str | None = None, attempt: int | None = None) -> list[dict]:
    ev = {"step": len(state.get("trace", [])) + 1, "node": node, "agent": agent, "attempt": attempt, "status": status,
          "message": message, "at": datetime.now(timezone.utc).isoformat()}
    return [*state.get("trace", []), ev]


def is_retryable(out: AgentOutput) -> bool:
    """Failed (crash / invalid output) or Unavailable because a data provider errored. 'Not enough data' is not retried."""
    return out.status == "Failed" or (out.status == "Unavailable" and bool(out.error))


# -------------------------------------------------------------------------------------------- conflict checks
def find_conflicts(results: dict[str, AgentOutput]) -> list[Conflict]:
    """Risk-agent conflicts + independent supervisor cross-checks, de-duplicated. Reported, never resolved or hidden."""
    out: list[Conflict] = []
    risk = results.get("risk")
    if risk is not None and risk.status == "Completed":
        out += [Conflict(between=c.between, description=c.description, raised_by="risk") for c in risk.conflicts]
    else:  # the Risk agent could not run: do the single most important check ourselves
        t, f = results.get("technical"), results.get("fundamental")
        if t and f and t.status == f.status == "Completed" and t.bias == "upward" and _profit_declining(f):
            out.append(Conflict(between=["technical", "fundamental"], raised_by="supervisor",
                                description="Price indicators show an upward trend while profitability is declining (Risk analysis was unavailable, so this check was done by the supervisor)."))
    done = {k: v for k, v in results.items() if v.status == "Completed"}
    synth = sorted(k for k, v in done.items() if any(s.synthetic for s in v.sources))
    real = sorted(k for k, v in done.items() if v.sources and not any(s.synthetic for s in v.sources))
    if synth and real:
        out.append(Conflict(between=sorted(done), raised_by="supervisor",
                            description=f"Mixed data quality: {', '.join(synth)} use SYNTHETIC demo data while {', '.join(real)} use real data, so the analyses are not directly comparable."))
    f = results.get("fundamental")
    if f and f.status == "Completed" and f.latest_period and f.latest_period[:4].isdigit():
        gap = datetime.now(timezone.utc).year - int(f.latest_period[:4])
        if gap >= 2:
            out.append(Conflict(between=["fundamental", "technical"], raised_by="supervisor",
                                description=f"The latest financial period is {f.latest_period[:4]} but prices are current: the fundamentals may not reflect recent results."))
    seen, unique = set(), []
    for c in out:
        if c.description not in seen:
            seen.add(c.description)
            unique.append(c)
    return unique


# ------------------------------------------------------------------------------------------------- graph
def build_graph(run: Run):
    def plan(state: State) -> State:
        order = list(AGENT_ORDER)
        msg = (f"Request understood: research {run.stock.name} ({run.stock.ticker}, {run.stock.market}) over {run.period}. "
               f"Plan: {' -> '.join(order)} (Risk runs last because it reads the other three; each step is validated; "
               f"failed steps are retried up to {run.max_retries} time(s)).")
        return {"plan": order, "queue": order[:], "current": None, "attempts": {}, "results": {}, "issues": {},
                "conflicts": [], "outcome": "running", "error": None, "report": None, "trace": _event(state, "plan", msg)}

    def fetch_data(state: State) -> State:
        trace, last = state["trace"], None
        for attempt in range(1, run.max_retries + 2):
            try:
                run.ctx = build_context(run.stock, run.period, db=run.db, user_id=run.user_id, task_id=run.task_id)
                trace = _event({"trace": trace}, "fetch_data", f"Price history fetched and validated ({len(run.ctx.window)} rows in the window).", attempt=attempt, status="Completed")
                break
            except Exception as exc:  # provider down, bad symbol, data failed validation
                last = str(exc)
                trace = _event({"trace": trace}, "fetch_data", f"Price data failed: {last}", attempt=attempt, status="Failed")
                if attempt <= run.max_retries and isinstance(exc, MarketDataError):
                    run.sleep(run.backoff * 2 ** (attempt - 1))
                else:
                    break
        if run.ctx is None:
            return {"trace": trace, "outcome": "failed", "error": last or "No price data could be retrieved."}
        try:  # company overview is best effort: a missing profile only limits the overview section
            f = fetch_profile(run.stock)
            run.profile = f
            run.ctx.record("profile", f, None, None)
            trace = _event({"trace": trace}, "fetch_data", "Company profile fetched.", status="Completed")
        except Exception as exc:
            trace = _event({"trace": trace}, "fetch_data", f"Company profile unavailable: {exc}", status="Unavailable")
        return {"trace": trace}

    def dispatch(state: State) -> State:
        queue = state["queue"]
        return {"current": queue[0] if queue else None, "queue": queue[1:]}

    def run_agent_node(state: State) -> State:
        name = state["current"]
        attempts = {**state["attempts"], name: state["attempts"].get(name, 0) + 1}
        t0 = time.perf_counter()
        out = run_agent(name, run.ctx, state["results"])
        run.durations[name] = round(run.durations.get(name, 0.0) + time.perf_counter() - t0, 4)
        out = out.model_copy(update={"attempts": attempts[name]})
        results = {**state["results"], name: out}
        return {"attempts": attempts, "results": results,
                "trace": _event(state, "run_agent", f"{name} agent finished: {out.status}" + (f" ({out.error})" if out.error else ""),
                                agent=name, status=out.status, attempt=attempts[name])}

    def validate(state: State) -> State:
        name = state["current"]
        out = state["results"][name]
        problems = check_output(name, out, run.stock.ticker, run.stock.market)
        issues = {**state["issues"], name: problems}
        if not problems:
            return {"issues": issues, "trace": _event(state, "validate", f"{name} output is valid.", agent=name, status=out.status)}
        bad = out.model_copy(update={"status": "Failed", "error": "Output failed validation: " + "; ".join(problems),
                                     "limitations": [*out.limitations, "The output failed the supervisor's validation and is not used."]})
        return {"issues": issues, "results": {**state["results"], name: bad},
                "trace": _event(state, "validate", f"{name} output REJECTED: {'; '.join(problems)}", agent=name, status="Failed", attempt=out.attempts)}

    def after_validate(state: State) -> str:
        name = state["current"]
        out = state["results"][name]
        return "retry" if is_retryable(out) and state["attempts"][name] <= run.max_retries else "dispatch"

    def retry(state: State) -> State:
        name, n = state["current"], state["attempts"][state["current"]]
        wait = run.backoff * 2 ** (n - 1)
        run.sleep(wait)
        return {"trace": _event(state, "retry", f"Retrying {name} (attempt {n + 1} of {run.max_retries + 1}) after {wait:g}s.", agent=name, attempt=n + 1)}

    def consolidate(state: State) -> State:
        results = state["results"]
        trace = state["trace"]
        for name, out in results.items():
            if out.status != "Completed":
                trace = _event({"trace": trace}, "consolidate", f"{name}: {out.status} after {out.attempts} attempt(s) - marked unavailable in the report; nothing was invented.", agent=name, status=out.status)
        conflicts = find_conflicts(results)
        trace = _event({"trace": trace}, "consolidate", f"{len(conflicts)} conflicting finding(s) identified.")
        if not any(results[k].status == "Completed" for k in CORE if k in results):
            return {"conflicts": conflicts, "outcome": "failed", "trace": trace,
                    "error": "Neither the technical nor the fundamental analysis could be completed, so no report was written."}
        return {"conflicts": conflicts, "outcome": "ready", "trace": trace}

    def after_consolidate(state: State) -> str:
        return "report" if state["outcome"] == "ready" else "end"

    def report(state: State) -> State:
        doc = build_report(run, state)
        return {"report": doc, "trace": _event(state, "report", f"Report generated ({doc['generator']}).", status="Completed")}

    g = StateGraph(State)
    for name, fn in (("plan", plan), ("fetch_data", fetch_data), ("dispatch", dispatch), ("run_agent", run_agent_node),
                     ("validate", validate), ("retry", retry), ("consolidate", consolidate), ("report", report)):
        g.add_node(name, fn)
    g.add_edge(START, "plan")
    g.add_edge("plan", "fetch_data")
    g.add_conditional_edges("fetch_data", lambda s: "end" if s.get("outcome") == "failed" else "dispatch", {"end": END, "dispatch": "dispatch"})
    g.add_conditional_edges("dispatch", lambda s: "consolidate" if s["current"] is None else "run_agent",
                            {"consolidate": "consolidate", "run_agent": "run_agent"})
    g.add_edge("run_agent", "validate")
    g.add_conditional_edges("validate", after_validate, {"retry": "retry", "dispatch": "dispatch"})
    g.add_edge("retry", "run_agent")
    g.add_conditional_edges("consolidate", after_consolidate, {"report": "report", "end": END})
    g.add_edge("report", END)
    return g.compile()


def run_supervisor(stock: Stock, period: str, db=None, user_id: int | None = None, task_id: int | None = None,
                   sleep: Callable[[float], None] | None = None, max_retries: int | None = None) -> SupervisorResult:
    run = Run(stock, period, db, user_id, task_id)
    if sleep is not None:
        run.sleep = sleep
    if max_retries is not None:
        run.max_retries = max_retries
    final = build_graph(run).invoke({"trace": []}, {"recursion_limit": 80})
    return SupervisorResult(final.get("outcome", "failed"), final.get("error"), final.get("results", {}), final.get("conflicts", []),
                            final.get("trace", []), final.get("plan", []), final.get("report"), run.ctx, dict(run.durations), dict(run.usage))
