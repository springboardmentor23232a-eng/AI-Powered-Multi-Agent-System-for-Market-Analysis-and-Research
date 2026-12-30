"""Module 7: Supervisor Agent core. Pure Python: no web framework, no database, no network.

The supervisor is a small state machine:  understand -> plan -> [fundamental -> technical -> news, each with validate/retry]
-> risk -> finalize.  Every step is a plain function that takes the state and returns only the keys it changed, so the same
functions run under LangGraph (build_graph) or under the built-in runner (run_builtin) if LangGraph cannot be imported.
The result says which of the two actually ran.

Rules it enforces:
  * an agent that fails or returns an incomplete result is retried only up to `max_retries` times, and only when a retry
    could help (network or server errors, incomplete output), never for bad requests or unknown tickers;
  * an agent that still fails is marked "unavailable" with the reason. Nothing is invented or filled in;
  * conflicts between agents come from the Risk agent's rules, and the report trigger records exactly what is missing.
"""
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

AGENTS = ("fundamental", "technical", "news")
AGENT_LABEL = {"fundamental": "Fundamental Analysis", "technical": "Technical Analysis", "news": "News & Sentiment", "risk": "Risk Analysis"}
AGENT_MODULE = {"fundamental": "Module 3", "technical": "Module 4", "news": "Module 5", "risk": "Module 6"}
AGENT_PURPOSE = {
    "fundamental": "Read the financial statements: profitability, growth, debt, cash flow and valuation.",
    "technical": "Read the price history: trend, momentum, volatility and indicator conditions.",
    "news": "Collect recent news and official filings, then classify events and sentiment with source links.",
    "risk": "Measure price risk, then check the other agents' findings for conflicts, gaps and reliability.",
}
SYMBOL_RE = re.compile(r"^[A-Za-z0-9.&\-^]{1,20}$")
MARKETS = ("NSE", "BSE", "NASDAQ", "NYSE")
PERIODS = ("1mo", "3mo", "6mo", "1y", "5y")


class AgentError(Exception):
    """Raised by an agent adapter. `transient` means a retry could succeed (network or server trouble)."""

    def __init__(self, message: str, transient: bool = False):
        super().__init__(message)
        self.message, self.transient = message, transient


@dataclass
class Deps:
    run_agent: Callable[[str, Dict[str, Any]], Dict[str, Any]]          # (name, request) -> output dict, or raises AgentError
    run_risk: Callable[[Dict[str, Dict[str, Any]], Dict[str, Any]], Dict[str, Any]]   # (agents, request) -> risk report
    on_update: Callable[[Dict[str, Any]], None] = lambda state: None
    max_retries: int = 2
    retry_delay: float = 2.0
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)
    validators: Dict[str, Callable[[Any], List[str]]] = field(default_factory=dict)
    plan_llm: Optional[Callable[[Dict[str, Any], Dict[str, str]], Dict[str, Any]]] = None     # (request, agent purposes) -> AI reading of the request; None = rule-based planning


# ------------------------------------------------------------------ validation of structured results
def _is_dict(x):
    return isinstance(x, dict)


def validate_fundamental(out: Any) -> List[str]:
    if not _is_dict(out):
        return ["The result is not a structured report."]
    p = []
    if not (out.get("annual") or out.get("quarterly")):
        p.append("It contains no financial statement periods.")
    if not isinstance(out.get("key_ratios"), list) or not out.get("key_ratios"):
        p.append("It contains no key ratios.")
    return p


def validate_technical(out: Any) -> List[str]:
    if not _is_dict(out):
        return ["The result is not a structured report."]
    p = []
    v = out.get("verdict")
    if not (_is_dict(v) and v.get("label")):
        p.append("It has no overall verdict.")
    elif v.get("label") == "Insufficient data":
        p.append("There was not enough price history for a verdict.")
    if not out.get("conditions"):
        p.append("It contains no indicator conditions.")
    return p


def validate_news(out: Any) -> List[str]:
    if not _is_dict(out):
        return ["The result is not a structured report."]
    p = []
    if not isinstance(out.get("items"), list):
        p.append("It has no list of news items.")
    if not (_is_dict(out.get("overall")) and out["overall"].get("label")):
        p.append("It has no overall sentiment summary.")
    if not isinstance(out.get("sources"), list) or not out.get("sources"):
        p.append("It does not say which sources were used.")
    return p                 # zero items is a valid, honest result: it is reported as a gap by the Risk agent


DEFAULT_VALIDATORS = {"fundamental": validate_fundamental, "technical": validate_technical, "news": validate_news}


# ------------------------------------------------------------------ state helpers
def _ts(deps: Deps) -> str:
    return deps.now().strftime("%Y-%m-%dT%H:%M:%SZ")


def new_state(symbol: str, market: str, period: str = "1y", news_days: int = 30, question: Optional[str] = None) -> Dict[str, Any]:
    return {"request": {"symbol": symbol, "market": market, "period": period, "news_days": news_days, "question": question}, "ai_plan": None,
            "interpretation": None, "plan": [], "agents": {n: {"status": "pending", "attempts": 0, "output": None, "reason": None,
                                                              "problems": [], "duration_s": None, "started_at": None, "finished_at": None}
                                                          for n in AGENTS + ("risk",)},
            "events": [], "conflicts": [], "risk": None, "report_trigger": None, "status": "running", "error": None,
            "orchestrator": None, "started_at": None, "finished_at": None}


def _event(state, deps, agent: Optional[str], level: str, message: str) -> List[Dict[str, Any]]:
    return state["events"] + [{"at": _ts(deps), "agent": agent, "level": level, "message": message}]


def _set_agent(state, name, **changes):
    agents = dict(state["agents"])
    agents[name] = {**agents[name], **changes}
    return agents


def _noop(state):
    """A step with nothing to change still returns one key, because LangGraph rejects an empty update."""
    return {"status": state["status"]}


def _commit(state, deps, update):
    """Let the caller persist progress after every step (the page polls this)."""
    deps.on_update({**state, **update})
    return update


# ------------------------------------------------------------------ nodes
def understand(state, deps: Deps):
    r = dict(state["request"])
    sym = (r.get("symbol") or "").strip()
    if not SYMBOL_RE.match(sym):
        err = f"'{sym}' is not a valid ticker symbol."
        return _commit(state, deps, {"status": "failed", "error": err, "events": _event(state, deps, None, "error", err), "finished_at": _ts(deps)})
    if r.get("market") not in MARKETS or r.get("period") not in PERIODS:
        err = "The market or analysis period is not supported."
        return _commit(state, deps, {"status": "failed", "error": err, "events": _event(state, deps, None, "error", err), "finished_at": _ts(deps)})
    r["symbol"] = sym.upper()
    text = (f"Research request: analyse {r['symbol']} on {r['market']} with all four agents (fundamental, technical, news, risk), "
            f"a {r['period']} price view and a {r['news_days']}-day news window."
            + (f" Question: {r['question']}" if r.get("question") else "") + " Planning is rule-based, not an AI model.")
    return _commit(state, deps, {"request": r, "interpretation": text, "started_at": _ts(deps),
                                 "events": _event(state, deps, None, "info", "Request understood and validated.")})


def make_plan(state, deps: Deps):
    if state["status"] == "failed":
        return _noop(state)
    plan = [{"step": i + 1, "agent": n, "module": AGENT_MODULE[n], "label": AGENT_LABEL[n], "purpose": AGENT_PURPOSE[n],
             "depends_on": [] if n in AGENTS else list(AGENTS)} for i, n in enumerate(AGENTS + ("risk",))]
    plan.append({"step": len(plan) + 1, "agent": "report", "module": "Module 8", "label": "Report generation",
                 "purpose": "Generate the final report from the finished analyses (Report Generation agent).", "depends_on": ["risk"]})
    ai_plan: Dict[str, Any] = {"used": False, "reason": "No language model is configured, so planning is rule-based."}
    interp = state["interpretation"]
    events = _event(state, deps, None, "info", f"Plan created: {len(plan) - 1} analysis steps then report generation.")
    if deps.plan_llm:
        req = {k: v for k, v in state["request"].items() if v is not None}
        try:
            res = deps.plan_llm(req, {n: AGENT_PURPOSE[n] for n in AGENTS + ("risk",)})
            for step in plan:
                if res.get("focus", {}).get(step["agent"]):
                    step["focus"] = res["focus"][step["agent"]]
            ai_plan = {"used": True, "model": res.get("model"), "interpretation": res.get("interpretation"), "usage": res.get("usage"),
                       "note": "The model only wrote the reading of the request and the focus notes. The agents and their order are fixed by the supervisor's rules."}
            interp = (interp or "").replace("Planning is rule-based, not an AI model.", f"AI-assisted planning ({res.get('model')}): the focus notes were written by the model; the agents and their order are fixed by rules.")
            events = events + [{"at": _ts(deps), "agent": None, "level": "info", "message": "AI planning added focus notes to the plan."}]
        except Exception as exc:                                                # planning must never stop the research
            ai_plan = {"used": False, "reason": f"AI planning was not used ({getattr(exc, 'args', [''])[0] or type(exc).__name__}). Planning stayed rule-based."}
            events = events + [{"at": _ts(deps), "agent": None, "level": "warning", "message": ai_plan["reason"]}]
    return _commit(state, deps, {"plan": plan, "ai_plan": ai_plan, "interpretation": interp, "events": events})


def run_attempt(state, deps: Deps, name: str):
    """One attempt for one agent: run it, validate the structured result, record success or the reason for failure."""
    if state["status"] == "failed":
        return _noop(state)
    a = state["agents"][name]
    attempt = a["attempts"] + 1
    t0 = deps.clock()
    start_iso = a["started_at"] or _ts(deps)
    state = {**state, "agents": _set_agent(state, name, status="running", attempts=attempt, started_at=start_iso),
             "events": _event(state, deps, name, "info", f"{AGENT_LABEL[name]}: attempt {attempt} started.")}
    deps.on_update(state)
    problems: List[str] = []
    out, transient, reason = None, False, None
    try:
        out = deps.run_agent(name, state["request"])
    except AgentError as exc:
        reason, transient = exc.message, exc.transient
    except Exception as exc:                                     # an unexpected bug must not stop the other agents
        reason, transient = f"Unexpected error ({type(exc).__name__}): {exc}", False
    if reason is None:
        validate = deps.validators.get(name) or DEFAULT_VALIDATORS[name]
        problems = validate(out)
        if problems:
            reason, transient = "The result was incomplete: " + " ".join(problems), True      # a retry may return more
    dur = round(deps.clock() - t0 + (a["duration_s"] or 0), 3)
    if reason is None:
        ev = _event(state, deps, name, "success", f"{AGENT_LABEL[name]}: completed and validated (attempt {attempt}).")
        agents = _set_agent(state, name, status="completed", output=out, reason=None, problems=[], duration_s=dur, finished_at=_ts(deps), transient=False)
    else:
        left = deps.max_retries - (attempt - 1)
        will_retry = transient and left > 0
        msg = f"{AGENT_LABEL[name]}: attempt {attempt} failed: {reason}" + (f" Retrying ({left} retr{'y' if left == 1 else 'ies'} left)." if will_retry else "")
        ev = _event(state, deps, name, "warning", msg)
        agents = _set_agent(state, name, status="retrying" if will_retry else "failed", output=None, reason=reason, problems=problems,
                            duration_s=dur, transient=transient)
    return _commit(state, deps, {"agents": agents, "events": ev})


def route_after_attempt(state, name: str) -> str:
    """'retry' when the agent failed in a way a retry could fix and attempts remain; otherwise 'done'."""
    a = state["agents"][name]
    return "retry" if a["status"] == "retrying" else "done"


def settle(state, deps: Deps, name: str):
    """Called when no more attempts will be made: a failed agent becomes 'unavailable'. Never any invented output."""
    if state["status"] == "failed":
        return _noop(state)
    a = state["agents"][name]
    if a["status"] == "completed":
        return _noop(state)
    why = a["reason"] or "The agent did not return a result."
    ev = _event(state, deps, name, "error", f"{AGENT_LABEL[name]} is marked unavailable after {a['attempts']} attempt(s): {why}")
    return _commit(state, deps, {"agents": _set_agent(state, name, status="unavailable", output=None, finished_at=_ts(deps)), "events": ev})


def pause_before_retry(state, deps: Deps, name: str):
    a = state["agents"][name]
    delay = deps.retry_delay * a["attempts"]
    if delay > 0:
        deps.sleep(delay)
    return _noop(state)


def run_risk(state, deps: Deps):
    if state["status"] == "failed":
        return _noop(state)
    t0 = deps.clock()
    start = _ts(deps)
    state = {**state, "agents": _set_agent(state, "risk", status="running", attempts=1, started_at=start),
             "events": _event(state, deps, "risk", "info", "Risk Analysis started, combining the other agents' results.")}
    deps.on_update(state)
    view = {n: {"status": "completed" if state["agents"][n]["status"] == "completed" else "unavailable",
                "output": state["agents"][n]["output"], "reason": state["agents"][n]["reason"]} for n in AGENTS}
    try:
        report = deps.run_risk(view, state["request"])
    except Exception as exc:
        reason = f"{type(exc).__name__}: {exc}"
        return _commit(state, deps, {"agents": _set_agent(state, "risk", status="unavailable", reason=reason, duration_s=round(deps.clock() - t0, 3), finished_at=_ts(deps)),
                                     "events": _event(state, deps, "risk", "error", f"Risk Analysis is unavailable: {reason}")})
    n_conf = len(report.get("conflicts", []))
    ev = _event(state, deps, "risk", "success", f"Risk Analysis completed: {n_conf} conflict(s), reliability {report['reliability']['level']}.")
    return _commit(state, deps, {"agents": _set_agent(state, "risk", status="completed", output=report, reason=None, duration_s=round(deps.clock() - t0, 3), finished_at=_ts(deps)),
                                 "risk": report, "conflicts": report.get("conflicts", []), "events": ev})


def finalize(state, deps: Deps):
    if state["status"] == "failed":
        return _noop(state)
    done = [n for n in AGENTS if state["agents"][n]["status"] == "completed"]
    missing = [n for n in AGENTS if n not in done]
    risk_ok = state["agents"]["risk"]["status"] == "completed"
    ready = bool(done) and risk_ok
    complete = ready and not missing
    trigger = {"ready": ready, "complete": complete, "completed_agents": done, "missing_agents": missing,
               "message": ("All analyses are complete: report generation can run." if complete else
                           f"Report generation can run, with these gaps marked unavailable: {', '.join(AGENT_LABEL[m] for m in missing)}." if ready else
                           "No analysis finished successfully, so no report can be generated.")}
    status = "completed" if ready else "failed"
    err = None if ready else "No agent returned a usable result."
    ev = _event(state, deps, None, "success" if complete else "warning" if ready else "error", trigger["message"])
    return _commit(state, deps, {"report_trigger": trigger, "status": status, "error": err, "finished_at": _ts(deps), "events": ev})


# ------------------------------------------------------------------ runners
def _apply(state, update):
    return {**state, **update}


def run_builtin(state: Dict[str, Any], deps: Deps) -> Dict[str, Any]:
    """Runs the same node functions without LangGraph (used only if LangGraph is not installed)."""
    state = {**state, "orchestrator": "built-in runner (LangGraph not installed)"}
    for fn in (understand, make_plan):
        state = _apply(state, fn(state, deps))
    for name in AGENTS:
        while True:
            state = _apply(state, run_attempt(state, deps, name))
            if state["status"] == "failed" or route_after_attempt(state, name) == "done":
                break
            state = _apply(state, pause_before_retry(state, deps, name))
        state = _apply(state, settle(state, deps, name))
    state = _apply(state, run_risk(state, deps))
    state = _apply(state, finalize(state, deps))
    return state


def build_graph(deps: Deps):
    """The LangGraph wiring: one node per function above, plus a conditional edge after each agent attempt."""
    from langgraph.graph import END, START, StateGraph                      # imported lazily so the module loads without it
    from typing import TypedDict

    class SupervisorState(TypedDict, total=False):
        request: dict
        interpretation: Optional[str]
        ai_plan: Optional[dict]
        plan: list
        agents: dict
        events: list
        conflicts: list
        risk: Optional[dict]
        report_trigger: Optional[dict]
        status: str
        error: Optional[str]
        orchestrator: Optional[str]
        started_at: Optional[str]
        finished_at: Optional[str]

    g = StateGraph(SupervisorState)
    g.add_node("understand", lambda s: understand(s, deps))
    g.add_node("plan", lambda s: make_plan(s, deps))
    g.add_node("risk", lambda s: run_risk(s, deps))
    g.add_node("finalize", lambda s: finalize(s, deps))
    for n in AGENTS:
        g.add_node(n, (lambda name: lambda s: run_attempt(s, deps, name))(n))
        g.add_node(f"{n}_wait", (lambda name: lambda s: pause_before_retry(s, deps, name))(n))
        g.add_node(f"{n}_settle", (lambda name: lambda s: settle(s, deps, name))(n))
    g.add_edge(START, "understand")
    g.add_edge("understand", "plan")
    g.add_edge("plan", AGENTS[0])
    for i, n in enumerate(AGENTS):
        nxt = AGENTS[i + 1] if i + 1 < len(AGENTS) else "risk"
        g.add_conditional_edges(n, (lambda name: lambda s: "wait" if s["status"] != "failed" and route_after_attempt(s, name) == "retry" else "settle")(n),
                                {"wait": f"{n}_wait", "settle": f"{n}_settle"})
        g.add_edge(f"{n}_wait", n)
        g.add_edge(f"{n}_settle", nxt)
    g.add_edge("risk", "finalize")
    g.add_edge("finalize", END)
    return g.compile()


def run_supervisor(request: Dict[str, Any], deps: Deps, use_langgraph: bool = True) -> Dict[str, Any]:
    """Runs one research request end to end and returns the final state. Never raises for an agent failure."""
    state = new_state(request["symbol"], request["market"], request.get("period", "1y"), int(request.get("news_days", 30)), request.get("question"))
    graph, note = None, None
    if use_langgraph:
        try:
            graph = build_graph(deps)
        except ImportError:
            note = "built-in runner (LangGraph not installed)"
        except Exception as exc:                                              # a wiring problem must not lose the research
            note = f"built-in runner (LangGraph could not be used: {type(exc).__name__}: {exc})"
    else:
        note = "built-in runner (LangGraph disabled)"
    if graph is None:
        final = run_builtin(state, deps)
        final["orchestrator"] = note
        deps.on_update(final)
        return final
    state["orchestrator"] = "LangGraph"
    final = graph.invoke(state, config={"recursion_limit": 60})
    final = {**state, **final}
    deps.on_update(final)
    return final


# ------------------------------------------------------------------ helpers used by the API layer (pure, unit-tested)
TRANSIENT_HTTP = {408, 429, 500, 502, 503, 504}


def is_transient_status(code: int) -> bool:
    """A retry can help for server or network trouble, never for a bad request, unknown ticker or invalid data (400/404/422)."""
    return code in TRANSIENT_HTTP


def json_safe(obj: Any) -> Any:
    """Convert numpy/pandas/datetime values so the result can be stored in a JSON column."""
    import json
    import math

    def default(o):
        if isinstance(o, datetime):
            return o.isoformat()
        if hasattr(o, "item"):
            try:
                return o.item()
            except Exception:
                pass
        if hasattr(o, "isoformat"):
            return o.isoformat()
        return str(o)

    def clean(x):
        if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
            return None
        if isinstance(x, dict):
            return {str(k): clean(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [clean(v) for v in x]
        return x
    return clean(json.loads(json.dumps(obj, default=default)))


def agent_summary(name: str, out: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """A few headline facts per agent for the progress page. The full output stays available separately."""
    if not out:
        return None
    if name == "fundamental":
        per = out.get("annual") or out.get("quarterly") or []
        return {"company": out.get("name"), "sector": out.get("sector"), "completeness_pct": out.get("completeness_pct"),
                "latest_period": per[-1].get("period_end") if per else None, "periods": len(per),
                "insights": len(out.get("insights") or []), "from_cache": bool(out.get("from_cache"))}
    if name == "technical":
        v = out.get("verdict") or {}
        return {"verdict": v.get("label"), "score": v.get("score"), "as_of": out.get("as_of"), "latest_close": out.get("latest_close"),
                "bullish": v.get("bullish"), "bearish": v.get("bearish"), "neutral": v.get("neutral"), "from_cache": bool(out.get("from_cache"))}
    if name == "news":
        o, st = out.get("overall") or {}, out.get("stats") or {}
        return {"sentiment": o.get("label"), "score": o.get("score"), "items": st.get("total"), "official": st.get("official"),
                "conflict_level": st.get("conflict_level"), "sources_ok": sum(1 for s in out.get("sources", []) if s.get("status") == "ok"),
                "sources_failed": sum(1 for s in out.get("sources", []) if s.get("status") == "failed")}
    if name == "risk":
        return {"risk_level": (out.get("overall") or {}).get("level"), "reliability": (out.get("reliability") or {}).get("level"),
                "reliability_score": (out.get("reliability") or {}).get("score"), "conflicts": len(out.get("conflicts") or []),
                "data_gaps": len(out.get("data_gaps") or [])}
    return None


def extract_sources(agents: Dict[str, Dict[str, Any]], limit: int = 120) -> List[Dict[str, Any]]:
    """Source documents for citations (the manual's `source_documents`), taken only from what the agents really retrieved."""
    import hashlib
    docs: List[Dict[str, Any]] = []
    t = (agents.get("technical") or {}).get("output")
    if t and t.get("source"):
        docs.append({"source_type": "market_data", "title": f"Daily prices ({t.get('source')}) for {t.get('symbol', '')}".strip(),
                     "source_url": t.get("source_url"), "published_at": None, "retrieved_at": t.get("retrieved_at"), "content_hash": t.get("content_hash")})
    f = (agents.get("fundamental") or {}).get("output")
    if f and f.get("source"):
        docs.append({"source_type": "financial_statements", "title": f"Financial statements ({f.get('source')}) for {f.get('symbol', '')}".strip(),
                     "source_url": f.get("source_url"), "published_at": None, "retrieved_at": f.get("retrieved_at"), "content_hash": f.get("content_hash")})
    n = (agents.get("news") or {}).get("output")
    for it in ((n or {}).get("items") or [])[:limit]:
        if not it.get("url"):
            continue
        docs.append({"source_type": "official_filing" if it.get("source_type") == "official" else "news",
                     "title": (it.get("title") or "")[:500], "source_url": it["url"], "published_at": it.get("published_at_iso"),
                     "retrieved_at": (n or {}).get("retrieved_at"),
                     "content_hash": hashlib.sha256(f"{it['url']}|{it.get('title', '')}".encode()).hexdigest()})
    return docs


def parse_iso(text: Optional[str]) -> Optional[datetime]:
    """ISO text (with or without Z) to a naive UTC datetime, which is what the database columns hold."""
    if not text:
        return None
    try:
        d = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.astimezone(timezone.utc).replace(tzinfo=None) if d.tzinfo else d


def public_state(state: Dict[str, Any]) -> Dict[str, Any]:
    """The state without the large agent outputs: what is stored on the supervisor row and sent to the progress page."""
    agents = {n: {k: v for k, v in a.items() if k != "output"} | {"summary": agent_summary(n, a.get("output"))} for n, a in state["agents"].items()}
    return {**{k: v for k, v in state.items() if k not in ("agents", "risk")}, "agents": agents}
