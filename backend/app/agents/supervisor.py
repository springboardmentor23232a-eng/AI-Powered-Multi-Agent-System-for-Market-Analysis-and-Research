"""LangGraph workflow:  plan -> workers (parallel) -> validate -(retry)-> workers
                                                           +-> risk -> report"""
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from ..config import settings
from ..services import llm
from . import fundamental, news, report, risk, technical
from .schemas import AgentResult, Request

WORKERS = {"fundamental": fundamental.run, "technical": technical.run, "news": news.run}


def merge(a: dict, b: dict) -> dict:
    return {**a, **b}


class State(TypedDict, total=False):
    request: Request
    plan: list[str]
    results: Annotated[dict, merge]
    attempts: Annotated[dict, merge]
    tokens: int
    report: dict


def plan(state: State):
    req = state["request"]
    chosen = list(WORKERS)
    tokens = 0
    if req.query.strip():
        out, tokens = llm.call_tool(
            "Choose which research agents are needed. Choose all of them for a general request.",
            req.query, "plan_research",
            {"type": "object", "properties": {"agents": {"type": "array", "items": {"enum": list(WORKERS)}}},
             "required": ["agents"]})
        wanted = (out or {}).get("agents")
        if isinstance(wanted, list):
            chosen = [a for a in WORKERS if a in wanted] or chosen
    return {"plan": chosen, "tokens": tokens, "results": {}, "attempts": {}}


def worker(task: dict):
    name, req, attempt = task["name"], task["request"], task["attempt"]
    try:
        result = AgentResult.model_validate(WORKERS[name](req).model_dump())  # structured output check
    except Exception as e:
        result = AgentResult(agent=name, status="failed", error=f"{type(e).__name__}: {str(e)[:200]}",
                             limitations=[f"{name} data could not be retrieved"])
    return {"results": {name: result}, "attempts": {name: attempt}}


def send(state: State, names):
    return [Send("worker", {"name": n, "request": state["request"], "attempt": state["attempts"].get(n, 0) + 1})
            for n in names]


def dispatch(state: State):
    return send(state, state["plan"])


def after_validate(state: State):
    retry = [n for n, r in state["results"].items()
             if r.status == "failed" and state["attempts"][n] <= settings.max_agent_retries]
    return send(state, retry) if retry else "risk"


def risk_node(state: State):
    return {"results": {"risk": risk.run(state["request"], state["results"])}}


def report_node(state: State):
    order = ["fundamental", "technical", "news", "risk"]
    results = {k: state["results"][k] for k in order if k in state["results"]}
    out = report.build(state["request"], results)
    return {"report": out, "tokens": state["tokens"] + out["tokens"]}


g = StateGraph(State)
g.add_node("plan", plan)
g.add_node("worker", worker)
g.add_node("validate", lambda s: {})
g.add_node("risk", risk_node)
g.add_node("report", report_node)
g.add_edge(START, "plan")
g.add_conditional_edges("plan", dispatch, ["worker"])
g.add_edge("worker", "validate")
g.add_conditional_edges("validate", after_validate, ["worker", "risk"])
g.add_edge("risk", "report")
g.add_edge("report", END)
graph = g.compile()
