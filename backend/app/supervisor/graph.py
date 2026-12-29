"""Supervisor Agent: a LangGraph workflow that understands a research request, plans steps, assigns them to the specialist agents,
tracks progress, validates outputs, retries failures within limits, marks anything it cannot get as unavailable (it never fills gaps),
identifies conflicting findings and finally triggers report generation.

  understand_request -> plan_steps -> select_task -+-> run_agent -> validate_output -+-> (retry) run_agent
                                         ^         |                                 |
                                         +---------+------------(next task)---------+
                                         select_task -> (no tasks left) -> check_conflicts -> write_report -> END

The same node functions drive the LangGraph graph and a built-in sequential runner (used only if the langgraph package is missing),
so behaviour is identical either way and the engine used is recorded in the result."""
import copy
import operator
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Annotated, Any, Callable, TypedDict

from ..reporting import builder as report_mod
from .understand import understand
from .validators import VALIDATORS

CORE = ("Fundamental", "Technical", "News", "Risk")
ORDER = ["Market data", "Fundamental", "Technical", "News", "Risk"]
NEEDS_PRICES = {"Fundamental", "Technical", "Risk"}
PURPOSE = {"Market data": "Collect 5 years of prices, the company profile and annual statements that the other agents share.",
           "Fundamental": "Assess financial performance, stability and valuation from the statements.",
           "Technical": "Read price history: trend, momentum, volatility and indicator conditions.",
           "News": "Retrieve recent news and official filings, classify sentiment, find key events.",
           "Risk": "Measure volatility, drawdown, financial and sector risk, scenarios, and judge the reliability of the combined findings."}
FATAL = {"SymbolNotFound", "NoUsableData", "ValueError", "LookupError"}
TERMINAL = {"done", "done_with_warnings", "unavailable", "skipped"}


class State(TypedDict, total=False):
    understanding: dict
    plan: list
    tasks: dict
    results: dict
    links: dict
    errors: dict
    current: str | None
    conflicts: dict
    report: dict | None
    status: str
    engine: str
    log: Annotated[list, operator.add]


@dataclass
class Ctx:
    db: Any
    provider: Any
    user_id: int
    agents: dict                       # name -> callable(ctx, state) -> object with .result and .analysis_id (Market data: the collection)
    max_retries: int = 2
    backoff: float = 1.0
    sleep: Callable = time.sleep
    default_market: str = "NASDAQ"
    shared: dict = field(default_factory=dict)
    progress: Callable | None = None   # called after every node with a light snapshot, so the task status can be shown live


def lg(node, message, level="info"):
    return {"t": datetime.now(timezone.utc).isoformat(timespec="seconds"), "node": node, "level": level, "message": message}


def retryable(exc: Exception) -> bool:
    """Network or provider trouble can pass; a wrong symbol or too little history will not."""
    return type(exc).__name__ not in FATAL


def merge(state: dict, upd: dict):
    for k, v in upd.items():
        state[k] = state.get("log", []) + v if k == "log" else v


def make_nodes(ctx: Ctx):
    def understand_request(state):
        u = understand(state["understanding"]["request"], state["understanding"].get("ticker"), state["understanding"].get("market"), ctx.default_market)
        return {"understanding": u, "log": [lg("understand_request", u["interpretation"])] + [lg("understand_request", n, "warning") for n in u["notes"]]}

    def plan_steps(state):
        u = state["understanding"]
        need = set(u["requested"])
        if "Risk" in need:
            need |= {"Fundamental", "Technical", "News"}
        if need & NEEDS_PRICES:
            need.add("Market data")
        plan, tasks = [], {}
        for name in [n for n in ORDER if n in need]:
            why = "requested" if name in u["requested"] else "needed for price and statement data" if name == "Market data" else "required by the Risk analysis, which judges the combined findings"
            deps = [d for d in (["Market data"] if name in NEEDS_PRICES else []) + (["Fundamental", "Technical", "News"] if name == "Risk" else []) if d in need]
            plan.append({"step": len(plan) + 1, "name": name, "purpose": PURPOSE[name], "reason": why, "depends_on": deps})
            tasks[name] = {"status": "pending", "attempts": 0, "max_attempts": 1 + ctx.max_retries, "errors": [], "warnings": [], "seconds": 0.0, "analysis_id": None, "reason": why}
        plan += [{"step": len(plan) + 1, "name": "Conflict check", "purpose": "Compare the findings of the agents and report disagreements.", "reason": "always done when two or more analyses exist", "depends_on": []},
                 {"step": len(plan) + 2, "name": "Final report", "purpose": "Write the report once every planned analysis is finished or marked unavailable.", "reason": "final step", "depends_on": []}]
        return {"plan": plan, "tasks": tasks, "results": {}, "links": {}, "errors": {}, "current": None,
                "log": [lg("plan_steps", f"Plan: {' -> '.join(p['name'] for p in plan)}")]}

    def select_task(state):
        tasks, log = state["tasks"], []
        for name in ORDER:
            t = tasks.get(name)
            if not t or t["status"] != "pending":
                continue
            if name in NEEDS_PRICES and "Market data" in tasks and tasks["Market data"]["status"] == "unavailable":
                t["status"], t["errors"] = "skipped", ["market data was unavailable"]
                state["errors"][name] = "market data was unavailable, so this analysis could not run"
                log.append(lg("select_task", f"{name} skipped: market data is unavailable.", "warning"))
                continue
            log.append(lg("select_task", f"Assigning {name} to the {name.lower()} agent."))
            return {"current": name, "tasks": tasks, "errors": state["errors"], "log": log}
        return {"current": None, "tasks": tasks, "errors": state["errors"], "log": log + [lg("select_task", "All planned tasks are finished.")]}

    def run_agent(state):
        name = state["current"]
        t = state["tasks"][name]
        t["attempts"] += 1
        t["status"] = "running"
        start, log = time.time(), []
        t.pop("error_info", None)
        try:
            out = ctx.agents[name](ctx, state)
            ctx.shared.setdefault("out", {})[name] = out
            if name == "Market data":
                ctx.shared["col"] = out
            log.append(lg("run_agent", f"{name} attempt {t['attempts']}/{t['max_attempts']} returned output."))
        except Exception as e:  # noqa: BLE001
            if hasattr(ctx.db, "rollback"):
                try:
                    ctx.db.rollback()
                except Exception:  # noqa: BLE001
                    pass
            t["error_info"] = {"type": type(e).__name__, "message": str(e)[:300] or type(e).__name__, "retryable": retryable(e)}
            log.append(lg("run_agent", f"{name} attempt {t['attempts']}/{t['max_attempts']} failed: {t['error_info']['message']}", "warning"))
        t["seconds"] = round(t["seconds"] + time.time() - start, 2)
        return {"tasks": state["tasks"], "log": log}

    def validate_output(state):
        name = state["current"]
        t, log = state["tasks"][name], []
        info = t.get("error_info")
        row = ctx.shared.get("out", {}).pop(name, None) if not info else None
        errs, warns, can_retry = [], [], True
        if info:
            errs, can_retry = [info["message"]], info["retryable"]
        elif name == "Market data":
            if getattr(row, "collection_id", None) is None:
                errs = ["no data collection was returned"]
        else:
            result = getattr(row, "result", None)
            errs, warns = VALIDATORS[name](result) if isinstance(result, dict) else (["the agent returned no structured result"], [])
            errs = [f"incomplete output: {x}" for x in errs]
        if not errs:
            t["status"] = "done_with_warnings" if warns else "done"
            t["warnings"] = warns
            if name != "Market data":
                t["analysis_id"] = row.analysis_id
                state["results"][name], state["links"][name] = row.result, row.analysis_id
            else:
                t["analysis_id"] = row.collection_id
            log.append(lg("validate_output", f"{name} validated" + (f" with {len(warns)} warning(s): {'; '.join(warns)}" if warns else "") + "."))
            return {"tasks": state["tasks"], "results": state["results"], "links": state["links"], "current": None, "log": log}
        t["errors"] = errs
        if can_retry and t["attempts"] < t["max_attempts"]:
            t["status"] = "retrying"
            wait = ctx.backoff * 2 ** (t["attempts"] - 1)
            log.append(lg("validate_output", f"{name} will be retried ({t['attempts']}/{t['max_attempts']} attempts used, waiting {wait:g}s): {errs[0]}", "warning"))
            ctx.sleep(wait)
            return {"tasks": state["tasks"], "current": name, "log": log}
        t["status"] = "unavailable"
        why = errs[0] if can_retry is False or t["attempts"] >= t["max_attempts"] else errs[0]
        state["errors"][name] = f"{why} (after {t['attempts']} attempt{'s' if t['attempts'] != 1 else ''})"
        log.append(lg("validate_output", f"{name} marked UNAVAILABLE: {why}. Nothing was substituted for it.", "error"))
        return {"tasks": state["tasks"], "errors": state["errors"], "current": None, "log": log}

    def check_conflicts(state):
        from ..risk import agent as ra  # noqa: PLC0415
        res = state["results"]
        found = [a for a in ("Fundamental", "Technical", "News") if a in res]
        if "Risk" in res:
            out = {"items": res["Risk"].get("conflicts", []), "stances": res["Risk"].get("stances", {}), "checked": found, "source": "Risk agent"}
        elif len(found) >= 2:
            fin = {}
            col = ctx.shared.get("col")
            if col is not None and getattr(col, "financials", None):
                from ..fundamental.metrics import build_series  # noqa: PLC0415
                years, series = build_series(col.financials)
                fin = ra.financial_block(series, years, getattr(col, "profile", None), res.get("News"))
            items, st = ra.conflicts(res.get("Fundamental"), res.get("Technical"), res.get("News"), fin, 0)
            out = {"items": items, "stances": st, "checked": found, "source": "Supervisor cross-check"}
        else:
            out = {"items": [], "stances": {}, "checked": found, "source": "none", "note": "At least two analyses are needed to compare findings."}
        n = len(out["items"])
        return {"conflicts": out, "log": [lg("check_conflicts", f"{n} conflicting finding(s) identified across {', '.join(found) or 'no'} analyses." if found else "No analyses available to compare.", "warning" if n else "info")]}

    def write_report(state):
        tasks = state["tasks"]
        core = [n for n in CORE if n in tasks]
        done = [n for n in core if tasks[n]["status"] in ("done", "done_with_warnings")]
        if not done:
            return {"status": "failed", "report": None, "log": [lg("write_report", "No analysis could be completed, so no report was written.", "error")]}
        complete = all(tasks[n]["status"] in ("done", "done_with_warnings") for n in tasks)
        status = "completed" if complete else "partial"
        rep = report_mod.build(state, ctx.shared.get("col"), status)
        return {"status": status, "report": rep, "log": [lg("write_report", f"Report written ({status}): {len(done)} of {len(core)} analyses available.")]}

    return {"understand_request": understand_request, "plan_steps": plan_steps, "select_task": select_task, "run_agent": run_agent,
            "validate_output": validate_output, "check_conflicts": check_conflicts, "write_report": write_report}


def route_select(state):
    return "run_agent" if state.get("current") else "check_conflicts"


def route_validate(state):
    return "run_agent" if state.get("current") else "select_task"


def build_langgraph(nodes):
    """Compiles the LangGraph workflow, or returns None if langgraph is not installed."""
    try:
        from langgraph.graph import END, START, StateGraph  # noqa: PLC0415
    except ImportError:
        return None
    g = StateGraph(State)
    for name, fn in nodes.items():
        g.add_node(name, fn)
    g.add_edge(START, "understand_request")
    g.add_edge("understand_request", "plan_steps")
    g.add_edge("plan_steps", "select_task")
    g.add_conditional_edges("select_task", route_select, {"run_agent": "run_agent", "check_conflicts": "check_conflicts"})
    g.add_edge("run_agent", "validate_output")
    g.add_conditional_edges("validate_output", route_validate, {"run_agent": "run_agent", "select_task": "select_task"})
    g.add_edge("check_conflicts", "write_report")
    g.add_edge("write_report", END)
    return g.compile()


def run_builtin(nodes, state):
    """Sequential runner with the same nodes and routing as the graph."""
    for n in ("understand_request", "plan_steps"):
        merge(state, nodes[n](state))
    while True:
        merge(state, nodes["select_task"](state))
        if route_select(state) != "run_agent":
            break
        while True:
            merge(state, nodes["run_agent"](state))
            merge(state, nodes["validate_output"](state))
            if route_validate(state) != "run_agent":
                break
    for n in ("check_conflicts", "write_report"):
        merge(state, nodes[n](state))
    return state


def tracked(ctx: Ctx, nodes: dict) -> dict:
    """Wraps every node so progress is reported after it runs (a failing callback never stops the research)."""
    if not ctx.progress:
        return nodes

    def wrap(fn):
        def w(state):
            out = fn(state)
            snap = {k: state.get(k) for k in ("understanding", "plan", "tasks", "conflicts") if state.get(k) is not None}
            snap.update({k: v for k, v in out.items() if k in ("understanding", "plan", "tasks", "conflicts") and v is not None})
            snap["log"] = list(state.get("log", [])) + list(out.get("log", []))
            try:
                ctx.progress(copy.deepcopy(snap))
            except Exception:  # noqa: BLE001
                pass
            return out
        return w
    return {k: wrap(f) for k, f in nodes.items()}


def execute(ctx: Ctx, request: str, ticker=None, market=None, force_builtin=False) -> dict:
    nodes = tracked(ctx, make_nodes(ctx))
    init: State = {"understanding": {"request": request, "ticker": ticker, "market": market}, "log": [], "status": "running"}
    graph = None if force_builtin else build_langgraph(nodes)
    if graph is not None:
        try:
            out = graph.invoke(init, config={"recursion_limit": 120})
            out["engine"] = "LangGraph"
            return out
        except Exception as e:  # noqa: BLE001  node errors are handled inside the nodes, so this means a wiring problem
            init = {"understanding": init["understanding"], "log": [lg("engine", f"LangGraph run failed ({type(e).__name__}: {str(e)[:120]}); using the built-in runner.", "warning")], "status": "running"}
            ctx.shared.pop("out", None)
    out = run_builtin(nodes, init)
    out["engine"] = "Built-in runner (install langgraph to use LangGraph)" if graph is None and not force_builtin else "Built-in runner (LangGraph run failed)"
    return out
