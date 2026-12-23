"""
backend/app/agents/supervisor.py

Module 7: Supervisor Agent + multi-agent orchestration (LangGraph).

Flow
----
START -> understand -> plan -> run_agents -> validate
            validate --(some agent needs retry)--> run_agents
            validate --(stage done, more stages)--> advance -> run_agents
            validate --(all stages done)-----------> detect_conflicts -> finalize -> END

Stage 1 (parallel): fundamental, technical, news
Stage 2:            risk   (needs the reports of stage 1)

Rules
-----
* A failed agent (exception, timeout, error payload, invalid output) is retried
  up to MAX_RETRIES times.
* After that the agent is marked "unavailable". Its result stays None.
  NOTHING is invented to fill the gap; the final report says it is unavailable.
* "Few news stories found" is a VALID news result (low confidence), not a failure.
  Only a retrieval failure is retried.
"""
from __future__ import annotations

import operator
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import datetime, timezone
from typing import Annotated, Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph
from app.services.tickers import normalize_ticker
from pydantic import ValidationError
from app.agents.output_schemas import OUTPUT_SCHEMAS

# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------
MAX_RETRIES = 2                 # retries AFTER the first attempt
AGENT_TIMEOUT_SECONDS = 90
RETRY_BACKOFF_SECONDS = 1.0     # waits attempt * backoff before a retry

STAGES: list[list[str]] = [
    ["fundamental", "technical", "news"],
    ["risk"],
]
ALL_AGENTS = [a for stage in STAGES for a in stage]

# Keys every agent output must contain. Edit to match YOUR agents' JSON.
REQUIRED_KEYS: dict[str, list[str]] = {
    "fundamental": ["agent", "ticker", "assessment", "valuation", "data_quality", "limitations"],
    "technical":   ["agent", "ticker", "price", "assessment", "indicators", "limitations"],
    "news":        ["agent", "ticker", "status", "assessment", "items", "sources", "limitations"],
    "risk":        ["agent", "ticker", "assessment", "volatility", "drawdown", "conflicts", "data_gaps", "limitations"],
}

Runner = Callable[[dict, dict], dict]   # runner(request, prior_results) -> dict


# --------------------------------------------------------------------------
# Adapters: connect your EXISTING agents here (adjust names / arguments)
# --------------------------------------------------------------------------
def _run_fundamental(request: dict, prior: dict) -> dict:
    from app.agents import fundamental
    return fundamental.analyze(
        request["ticker"], request["market"], request.get("peers") or None
    )


def _run_technical(request: dict, prior: dict) -> dict:
    from app.agents import technical
    return technical.analyze(request["ticker"], request["market"], request["period"])


def _run_news(request: dict, prior: dict) -> dict:
    from app.agents import news
    return news.analyze(request["ticker"], request["market"], request.get("news_days", 30))


def _run_risk(request: dict, prior: dict) -> dict:
    from app.agents import risk
    md = risk.md                      # risk.py wali hi market-data service
    ticker, market = request["ticker"], request["market"]

    history, last = None, None
    for period in ("5y", "1y"):
        try:
            history = md.get_history(ticker, period)
            break
        except md.DataUnavailable as e:
            last = e
    if history is None:
        raise last                    # price history nahi to risk report nahi bante

    try:
        profile = md.get_profile(ticker)["profile"]
    except md.MarketDataError:
        profile = {}

    reports = {k: prior[k] for k in ("fundamental", "technical", "news") if prior.get(k)}
    errors = dict(prior.get("_errors") or {})
    return risk.build_report(ticker, market, history.df, profile, reports, errors)

DEFAULT_RUNNERS: dict[str, Runner] = {
    "fundamental": _run_fundamental,
    "technical": _run_technical,
    "news": _run_news,
    "risk": _run_risk,
}


# --------------------------------------------------------------------------
# Signal extractors for conflict detection (adjust keys to YOUR output)
# Each returns "positive", "negative", "neutral" or None (no opinion).
# --------------------------------------------------------------------------
def _assessment(r: dict) -> dict:
    a = r.get("assessment")
    return a if isinstance(a, dict) else {}


def _fundamental_signal(r: dict) -> str | None:
    sections = _assessment(r).get("sections") or {}
    ratings = [str(v.get("rating", "")).lower() for v in sections.values() if isinstance(v, dict)]
    pos = sum(1 for x in ratings if x.startswith("pos"))
    neg = sum(1 for x in ratings if x.startswith("neg"))
    if pos >= 2 and neg == 0:
        return "positive"
    if neg >= 2 and pos == 0:
        return "negative"
    return "neutral" if ratings else None


def _technical_signal(r: dict) -> str | None:
    a = _assessment(r)
    text = str(a.get("verdict") or a.get("label") or "").lower()
    if "up" in text or "bull" in text:
        return "positive"
    if "down" in text or "bear" in text:
        return "negative"
    return "neutral" if text else None


def _news_signal(r: dict) -> str | None:
    a = _assessment(r)
    key = str(a.get("key") or a.get("label") or "").lower()
    if not key or "insufficient" in key or "not enough" in key:
        return None            # too little news -> no opinion, no conflict
    if "pos" in key:
        return "positive"
    if "neg" in key:
        return "negative"
    return "neutral"


def _conflict_text(c) -> str:
    if isinstance(c, dict):
        for k in ("message", "title", "detail", "summary", "description"):
            if isinstance(c.get(k), str) and c[k].strip():
                return c[k].strip()
    return str(c)


SIGNAL_EXTRACTORS: dict[str, Callable[[dict], str | None]] = {
    "fundamental": _fundamental_signal,
    "technical": _technical_signal,
    "news": _news_signal,
}


# --------------------------------------------------------------------------
# State
# --------------------------------------------------------------------------
class SupervisorState(TypedDict, total=False):
    request: dict
    plan: list[dict]
    stage: int
    status: str                       # running | rejected | completed | completed_with_gaps | failed
    agent_status: dict[str, str]      # pending | retry | done | unavailable
    attempts: dict[str, int]
    results: dict[str, Any]           # agent -> output dict, or None if unavailable
    errors: dict[str, str]
    conflicts: list[dict]
    events: Annotated[list[dict], operator.add]   # progress log (appended)
    report: dict


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _event(kind: str, message: str, agent: str | None = None) -> dict:
    return {"time": _now(), "kind": kind, "agent": agent, "message": message}


def validate_output(agent: str, output: Any, error: str | None) -> str | None:
    """Return None if the output is valid, otherwise the reason it is not."""
    if error:
        return error
    if not isinstance(output, dict) or not output:
        return "empty or non-structured output"
    if output.get("error") or str(output.get("status", "")).lower() in {"failed", "error"}:
        return str(output.get("error") or "agent reported failure")
    missing = [k for k in REQUIRED_KEYS.get(agent, []) if k not in output]
    if missing:
        return f"missing required fields: {missing}"
    schema = OUTPUT_SCHEMAS.get(agent)
    if schema is not None:
        try:
            schema.model_validate(output)
        except ValidationError as e:
            err = e.errors()[0]
            return f"schema validation failed at {'.'.join(str(x) for x in err['loc'])}: {err['msg']}"
    return None


# --------------------------------------------------------------------------
# Supervisor
# --------------------------------------------------------------------------
class Supervisor:
    def __init__(self, runners: dict[str, Runner] | None = None):
        self.runners = {**DEFAULT_RUNNERS, **(runners or {})}
        self.graph = self._build()

    # ---- nodes ----------------------------------------------------------
    def understand(self, state: SupervisorState) -> dict:
        raw = state.get("request") or {}
        ticker = str(raw.get("ticker", "")).strip().upper()
        if not ticker:
            return {
                "status": "rejected",
                "errors": {"request": "A ticker or company name is required."},
                "events": [_event("rejected", "Request has no ticker.")],
            }
        market = str(raw.get("market") or "NSE").strip().upper()
        request = {
            "ticker": normalize_ticker(ticker, market),
            "market": market,
            "period": raw.get("period") or "1y",
            "peers": raw.get("peers") or [],
            "news_days": raw.get("news_days", 30),
        }
        return {
            "request": request,
            "status": "running",
            "events": [_event("understood", f"Research request for {request['ticker']} on {market} ({request['period']}).")],
        }

    def plan(self, state: SupervisorState) -> dict:
        plan = []
        for i, stage in enumerate(STAGES, start=1):
            for agent in stage:
                depends = [a for s in STAGES[: i - 1] for a in s]
                plan.append({"agent": agent, "stage": i, "depends_on": depends})
        return {
            "plan": plan,
            "stage": 0,
            "agent_status": {a: "pending" for a in ALL_AGENTS},
            "attempts": {a: 0 for a in ALL_AGENTS},
            "results": {a: None for a in ALL_AGENTS},
            "errors": {},
            "conflicts": [],
            "events": [_event("planned", "Plan: " + " -> ".join("+".join(s) for s in STAGES))],
        }

    def run_agents(self, state: SupervisorState) -> dict:
        stage_agents = STAGES[state["stage"]]
        status = dict(state["agent_status"])
        attempts = dict(state["attempts"])
        results = dict(state["results"])
        errors = dict(state["errors"])
        events: list[dict] = []

        todo = [a for a in stage_agents if status[a] in ("pending", "retry")]
        if not todo:
            return {}

        # back off a little before retrying
        retry_round = max(attempts[a] for a in todo)
        if retry_round:
            time.sleep(RETRY_BACKOFF_SECONDS * retry_round)

        prior = {a: results.get(a) for a in ALL_AGENTS}
        prior["_errors"] = {
            a: errors[a][:160]
            for a in ("fundamental", "technical", "news")
            if status.get(a) == "unavailable" and a in errors
        }
               
        pool = ThreadPoolExecutor(max_workers=len(todo))
        futures = {}
        for agent in todo:
            attempts[agent] += 1
            events.append(_event("started", f"Attempt {attempts[agent]} started.", agent))
            futures[agent] = pool.submit(self.runners[agent], state["request"], prior)

        raw: dict[str, tuple[Any, str | None]] = {}
        for agent, fut in futures.items():
            try:
                raw[agent] = (fut.result(timeout=AGENT_TIMEOUT_SECONDS), None)
            except FutureTimeout:
                raw[agent] = (None, f"timed out after {AGENT_TIMEOUT_SECONDS}s")
            except Exception as exc:  # any agent crash must not crash the supervisor
                raw[agent] = (None, f"{type(exc).__name__}: {exc}")
        pool.shutdown(wait=False)

        # store raw outputs; validate node decides done / retry / unavailable
        for agent, (output, err) in raw.items():
            results[agent] = output
            if err:
                errors[agent] = err
            else:
                errors.pop(agent, None)
            status[agent] = "ran"
        return {
            "agent_status": status, "attempts": attempts,
            "results": results, "errors": errors, "events": events,
        }

    def validate(self, state: SupervisorState) -> dict:
        status = dict(state["agent_status"])
        results = dict(state["results"])
        errors = dict(state["errors"])
        events: list[dict] = []

        for agent in STAGES[state["stage"]]:
            if status[agent] != "ran":
                continue
            reason = validate_output(agent, results[agent], errors.get(agent))
            if reason is None:
                status[agent] = "done"
                errors.pop(agent, None)
                events.append(_event("validated", "Output is valid.", agent))
            elif state["attempts"][agent] <= MAX_RETRIES:
                status[agent] = "retry"
                errors[agent] = reason
                results[agent] = None
                events.append(_event("retry", f"Failed: {reason}. Will retry.", agent))
            else:
                status[agent] = "unavailable"
                errors[agent] = reason
                results[agent] = None   # never fill the gap with made-up data
                events.append(_event("unavailable", f"Marked unavailable after {state['attempts'][agent]} attempts: {reason}", agent))
        return {"agent_status": status, "results": results, "errors": errors, "events": events}

    def advance(self, state: SupervisorState) -> dict:
        nxt = state["stage"] + 1
        return {"stage": nxt, "events": [_event("stage", f"Stage {nxt + 1} starting: {', '.join(STAGES[nxt])}.")]}

    def detect_conflicts(self, state: SupervisorState) -> dict:
        signals: dict[str, str] = {}
        for agent, extractor in SIGNAL_EXTRACTORS.items():
            result = state["results"].get(agent)
            if not result:
                continue
            try:
                sig = extractor(result)
            except Exception:
                sig = None
            if sig:
                signals[agent] = sig

        conflicts: list[dict] = []
        positive = [a for a, s in signals.items() if s == "positive"]
        negative = [a for a, s in signals.items() if s == "negative"]
        if positive and negative:
            conflicts.append({
                "type": "signal_disagreement",
                "positive": positive,
                "negative": negative,
                "message": f"{', '.join(positive)} point positive while {', '.join(negative)} point negative.",
            })

        # also surface conflicts the risk agent already found
        risk = state["results"].get("risk") or {}
        for c in risk.get("conflicts", []) or []:
            conflicts.append({"type": "from_risk_agent", "message": _conflict_text(c)})

        return {
            "conflicts": conflicts,
            "events": [_event("conflicts", f"{len(conflicts)} conflicting finding(s) found.")],
        }

    def finalize(self, state: SupervisorState) -> dict:
        agent_status = state["agent_status"]
        done = [a for a, s in agent_status.items() if s == "done"]
        missing = [a for a, s in agent_status.items() if s == "unavailable"]

        if not done:
            status = "failed"
        elif missing:
            status = "completed_with_gaps"
        else:
            status = "completed"

        report = {
            "generated_at": _now(),
            "request": state["request"],
            "status": status,
            "agents": {
                a: {
                    "status": agent_status[a],
                    "attempts": state["attempts"][a],
                    "result": state["results"].get(a),
                    "error": state["errors"].get(a),
                }
                for a in ALL_AGENTS
            },
            "unavailable": [
                {"agent": a, "reason": state["errors"].get(a, "unknown")} for a in missing
            ],
            "conflicts": state["conflicts"],
            "notes": [f"{a.capitalize()} analysis is unavailable: {state['errors'].get(a, 'unknown reason')}." for a in missing],
        }
        return {
            "status": status,
            "report": report,
            "events": [_event("report", f"Final report generated ({status}).")],
        }

    # ---- routing --------------------------------------------------------
    @staticmethod
    def _after_understand(state: SupervisorState) -> str:
        return "stop" if state.get("status") == "rejected" else "plan"

    @staticmethod
    def _after_validate(state: SupervisorState) -> str:
        stage_agents = STAGES[state["stage"]]
        if any(state["agent_status"][a] == "retry" for a in stage_agents):
            return "retry"
        if state["stage"] + 1 < len(STAGES):
            return "advance"
        return "conflicts"

    # ---- graph ----------------------------------------------------------
    def _build(self):
        g = StateGraph(SupervisorState)
        g.add_node("understand", self.understand)
        g.add_node("plan", self.plan)
        g.add_node("run_agents", self.run_agents)
        g.add_node("validate", self.validate)
        g.add_node("advance", self.advance)
        g.add_node("detect_conflicts", self.detect_conflicts)
        g.add_node("finalize", self.finalize)

        g.add_edge(START, "understand")
        g.add_conditional_edges("understand", self._after_understand, {"plan": "plan", "stop": END})
        g.add_edge("plan", "run_agents")
        g.add_edge("run_agents", "validate")
        g.add_conditional_edges(
            "validate",
            self._after_validate,
            {"retry": "run_agents", "advance": "advance", "conflicts": "detect_conflicts"},
        )
        g.add_edge("advance", "run_agents")
        g.add_edge("detect_conflicts", "finalize")
        g.add_edge("finalize", END)
        return g.compile()

    # ---- public API -----------------------------------------------------
    def run(self, request: dict) -> SupervisorState:
        return self.graph.invoke({"request": request, "events": []})

    def stream(self, request: dict):
        """Yield state updates node by node (use for live progress in the UI)."""
        yield from self.graph.stream({"request": request, "events": []}, stream_mode="updates")


_default_supervisor: Supervisor | None = None


def run_supervisor(request: dict) -> SupervisorState:
    global _default_supervisor
    if _default_supervisor is None:
        _default_supervisor = Supervisor()
    return _default_supervisor.run(request)
