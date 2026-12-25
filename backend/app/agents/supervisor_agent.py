"""Supervisor Agent & Multi-Agent Orchestration powered by LangGraph.

Implements a stateful, conditional LangGraph StateGraph workflow:
  START
    -> understand_query
    -> research_planning
    -> task_assignment
    -> execute_agents
    -> collect_results
    -> validate_results
    -> check_completeness
        |--(retry needed)--> handle_failures_retry -> execute_agents
        |--(complete/proceed)--> conflict_detection -> final_report_generation -> END

Maintains centralized shared state for user query, research plan, selected agents,
per-agent task assignments, execution statuses (Pending, Running, Retrying,
Completed, Failed, Unavailable, Skipped), retry counts, validation results,
conflicting findings, execution logs, and final report status.
"""

from datetime import datetime, timezone
import re
from typing import Any, Callable, Dict, List, Literal, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.fundamental_agent import run_fundamental_agent
from app.agents.news_sentiment_agent import run_news_sentiment_agent
from app.agents.report_generator import generate_structured_report
from app.agents.risk_agent import run_risk_agent
from app.agents.technical_agent import HISTORICAL_DISCLAIMER, run_technical_agent

ALL_AGENTS: List[str] = ["fundamental", "technical", "news_sentiment", "risk"]

AGENT_STATE_KEYS: Dict[str, str] = {
    "fundamental": "fundamental_result",
    "technical": "technical_result",
    "news_sentiment": "news_result",
    "risk": "risk_result",
}

AGENT_LABELS: Dict[str, str] = {
    "fundamental": "Fundamental Analysis Agent",
    "technical": "Technical Analysis Agent",
    "news_sentiment": "News & Sentiment Agent",
    "risk": "Risk Analysis Agent",
}

DEFAULT_RUNNERS: Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]] = {
    "fundamental": run_fundamental_agent,
    "technical": run_technical_agent,
    "news_sentiment": run_news_sentiment_agent,
    "risk": run_risk_agent,
}


class ResearchGraphState(TypedDict):
    """Centralized shared state across all nodes in the LangGraph orchestration workflow."""

    ticker: str
    period: str
    peers: List[str]
    user_query: str
    explicit_selected_agents: List[str]
    research_intent: str
    research_plan: List[str]
    plan: List[str]
    selected_agents: List[str]
    optional_agents: List[str]
    agent_tasks: Dict[str, Dict[str, Any]]
    agent_statuses: Dict[str, str]
    agent_outputs: Dict[str, Optional[Dict[str, Any]]]
    fundamental_result: Optional[Dict[str, Any]]
    technical_result: Optional[Dict[str, Any]]
    news_result: Optional[Dict[str, Any]]
    risk_result: Optional[Dict[str, Any]]
    supervisor_result: Optional[Dict[str, Any]]
    error_messages: List[str]
    errors: List[str]
    retry_counts: Dict[str, int]
    max_retries: int
    agents_to_retry: List[str]
    validation_results: Dict[str, Dict[str, Any]]
    conflicting_findings: List[Dict[str, Any]]
    execution_logs: List[Dict[str, Any]]
    final_report_status: str
    agent_runners: Optional[Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]]]
    progress_callback: Optional[Callable[[Dict[str, Any]], None]]


def _emit_progress(state: ResearchGraphState, payload: Dict[str, Any]) -> None:
    cb = state.get("progress_callback")
    if cb:
        try:
            cb(payload)
        except Exception:
            pass


def _log_event(
    logs: List[Dict[str, Any]],
    stage: str,
    message: str,
    agent: Optional[str] = None,
    status: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Append a structured timestamped log entry without mutating prior list references."""
    entry: Dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "stage": stage,
        "message": message,
    }
    if agent:
        entry["agent"] = agent
    if status:
        entry["status"] = status
    return [*logs, entry]


def _select_agents_from_query(
    user_query: str,
    explicit_agents: List[str],
) -> Dict[str, Any]:
    """Infer required specialized agents and intent from the user's research request."""
    valid_explicit = [a for a in explicit_agents if a in ALL_AGENTS]
    if valid_explicit:
        ordered = [a for a in ALL_AGENTS if a in valid_explicit]
        intent = "full" if len(ordered) == len(ALL_AGENTS) else "targeted"
        return {"selected_agents": ordered, "intent": intent}

    q = (user_query or "").strip().lower()
    if not q or any(
        kw in q for kw in ("full", "complete", "comprehensive", "all agents", "overall", "deep dive")
    ):
        return {"selected_agents": list(ALL_AGENTS), "intent": "full"}

    matched: List[str] = []
    keyword_map = {
        "fundamental": ("fundamental", "financial", "valuation", "pe", "p/e", "roe", "balance sheet", "debt", "revenue", "margin", "profit", "peer", "earnings"),
        "technical": ("technical", "chart", "rsi", "macd", "sma", "ema", "moving average", "trend", "momentum", "volatility", "price action"),
        "news_sentiment": ("news", "sentiment", "headline", "announcement", "filing", "sec", "event", "merger", "acquisition", "regulatory"),
        "risk": ("risk", "drawdown", "var", "scenario", "conflict", "downside", "uncertainty", "stress"),
    }

    for agent_key, keywords in keyword_map.items():
        if any(re.search(rf"\b{re.escape(kw)}\b", q) for kw in keywords):
            matched.append(agent_key)

    if not matched:
        return {"selected_agents": list(ALL_AGENTS), "intent": "full"}

    ordered = [a for a in ALL_AGENTS if a in matched]
    intent = "full" if len(ordered) == len(ALL_AGENTS) else "targeted"
    return {"selected_agents": ordered, "intent": intent}


def _understand_query_node(state: ResearchGraphState) -> Dict[str, Any]:
    """Node 1: Understand the user's research request and dynamically select agents."""
    ticker = state["ticker"].strip().upper()
    period = state.get("period", "1y")
    user_query = (state.get("user_query") or "").strip() or (
        f"Comprehensive multi-agent equity research for {ticker} ({period})."
    )
    selection = _select_agents_from_query(user_query, state.get("explicit_selected_agents") or [])
    selected = selection["selected_agents"]
    intent = selection["intent"]

    # News & Sentiment is treated as optional when paired with other agents so workflow continues if feeds fail
    optional = ["news_sentiment"] if ("news_sentiment" in selected and len(selected) > 1) else []

    logs = _log_event(
        state.get("execution_logs", []),
        "understand_query",
        f"Parsed query intent='{intent}' for {ticker}; selected agents: {', '.join(selected)}.",
    )

    return {
        "ticker": ticker,
        "period": period,
        "user_query": user_query,
        "research_intent": intent,
        "selected_agents": selected,
        "optional_agents": optional,
        "execution_logs": logs,
        "final_report_status": "Running",
    }


def _research_planning_node(state: ResearchGraphState) -> Dict[str, Any]:
    """Node 2: Create a structured research execution plan tailored to selected agents."""
    ticker = state["ticker"]
    period = state["period"]
    selected = state["selected_agents"]

    plan_descriptions = {
        "fundamental": f"Evaluate {ticker} financial health, valuation ratios, multi-year growth, and sector peers.",
        "technical": f"Analyze {ticker} ({period}) price trend, SMA/EMA, RSI, MACD, and volatility.",
        "news_sentiment": f"Retrieve {ticker} recent financial news, official filings, corporate events, and sentiment.",
        "risk": f"Assess {ticker} historical drawdowns, financial/sector risks, cross-agent conflicts, and scenarios.",
    }

    plan = [f"{idx}. {plan_descriptions[ag]}" for idx, ag in enumerate(selected, start=1)]
    plan.append(f"{len(selected) + 1}. Validate completeness, detect conflicts, and synthesize research report.")

    logs = _log_event(
        state.get("execution_logs", []),
        "research_planning",
        f"Generated {len(plan)}-step research execution plan.",
    )

    return {
        "research_plan": plan,
        "plan": plan,
        "execution_logs": logs,
    }


def _task_assignment_node(state: ResearchGraphState) -> Dict[str, Any]:
    """Node 3: Assign agent tasks and initialize statuses and retry counters."""
    ticker = state["ticker"]
    period = state["period"]
    peers = state.get("peers", [])
    selected = set(state["selected_agents"])

    agent_tasks: Dict[str, Dict[str, Any]] = {}
    agent_statuses: Dict[str, str] = {}
    agent_outputs: Dict[str, Optional[Dict[str, Any]]] = {}
    retry_counts: Dict[str, int] = {}

    payload_templates = {
        "fundamental": {"ticker": ticker, "peers": peers},
        "technical": {"ticker": ticker, "period": period, "interval": "1d"},
        "news_sentiment": {"ticker": ticker, "max_articles": 10},
        "risk": {"ticker": ticker, "period": period},
    }

    for ag in ALL_AGENTS:
        retry_counts[ag] = 0
        agent_outputs[ag] = None
        if ag in selected:
            agent_tasks[ag] = payload_templates[ag]
            agent_statuses[ag] = "Pending"
        else:
            agent_statuses[ag] = "Skipped"

    logs = _log_event(
        state.get("execution_logs", []),
        "task_assignment",
        f"Assigned tasks to {len(selected)} agent(s); marked {len(ALL_AGENTS) - len(selected)} agent(s) Skipped.",
    )
    _emit_progress(
        state,
        {
            "stage": "task_assignment",
            "active_agent": None,
            "agent_statuses": dict(agent_statuses),
            "message": f"Assigned tasks to {len(selected)} agent(s).",
        },
    )

    return {
        "agent_tasks": agent_tasks,
        "agent_statuses": agent_statuses,
        "agent_outputs": agent_outputs,
        "retry_counts": retry_counts,
        "agents_to_retry": [],
        "validation_results": {},
        "error_messages": [],
        "errors": [],
        "execution_logs": logs,
    }


def _execute_agents_node(state: ResearchGraphState) -> Dict[str, Any]:
    """Node 4: Execute selected specialized agents that are Pending or Retrying."""
    runners = state.get("agent_runners") or DEFAULT_RUNNERS
    selected = state["selected_agents"]
    statuses = dict(state["agent_statuses"])
    outputs = dict(state["agent_outputs"])
    tasks = dict(state["agent_tasks"])
    logs = list(state.get("execution_logs", []))
    errors = list(state.get("error_messages", []))

    state_updates: Dict[str, Any] = {}

    for ag in selected:
        if statuses.get(ag) not in ("Pending", "Retrying"):
            continue

        attempt = state.get("retry_counts", {}).get(ag, 0) + 1
        statuses[ag] = "Running"
        logs = _log_event(
            logs,
            "execute_agents",
            f"Executing {AGENT_LABELS[ag]} (attempt {attempt}).",
            agent=ag,
            status="Running",
        )
        _emit_progress(
            state,
            {
                "stage": "execute_agents",
                "active_agent": ag,
                "agent_statuses": dict(statuses),
                "message": f"Running {AGENT_LABELS[ag]} (attempt {attempt})...",
            },
        )

        payload = dict(tasks.get(ag, {}))
        if ag == "risk":
            # Pass outputs from upstream agents already collected in shared state
            if outputs.get("fundamental"):
                payload["fundamental_result"] = outputs["fundamental"]
            if outputs.get("technical"):
                payload["technical_result"] = outputs["technical"]
            if outputs.get("news_sentiment"):
                payload["news_result"] = outputs["news_sentiment"]

        try:
            runner = runners[ag]
            res = runner(payload)
            outputs[ag] = res
            state_updates[AGENT_STATE_KEYS[ag]] = res
            statuses[ag] = "Completed"
            logs = _log_event(
                logs,
                "execute_agents",
                f"{AGENT_LABELS[ag]} completed successfully.",
                agent=ag,
                status="Completed",
            )
            _emit_progress(
                state,
                {
                    "stage": "execute_agents",
                    "active_agent": ag,
                    "agent_statuses": dict(statuses),
                    "message": f"{AGENT_LABELS[ag]} completed.",
                },
            )
        except Exception as exc:
            err_msg = f"{AGENT_LABELS[ag]} failed on attempt {attempt}: {exc}"
            errors.append(err_msg)
            statuses[ag] = "Failed"
            logs = _log_event(
                logs,
                "execute_agents",
                err_msg,
                agent=ag,
                status="Failed",
            )
            _emit_progress(
                state,
                {
                    "stage": "execute_agents",
                    "active_agent": ag,
                    "agent_statuses": dict(statuses),
                    "error": err_msg,
                    "message": err_msg,
                },
            )

    state_updates.update(
        {
            "agent_statuses": statuses,
            "agent_outputs": outputs,
            "error_messages": errors,
            "errors": errors,
            "execution_logs": logs,
        }
    )
    return state_updates


def _collect_results_node(state: ResearchGraphState) -> Dict[str, Any]:
    """Node 5: Collect outputs from executed agents into shared supervisor context."""
    outputs = state.get("agent_outputs", {})
    statuses = state.get("agent_statuses", {})
    collected = [ag for ag in state["selected_agents"] if outputs.get(ag) is not None and statuses.get(ag) == "Completed"]

    logs = _log_event(
        state.get("execution_logs", []),
        "collect_results",
        f"Collected outputs from {len(collected)}/{len(state['selected_agents'])} selected agent(s).",
    )
    return {"execution_logs": logs}


def _validate_single_agent_output(agent_name: str, envelope: Optional[Dict[str, Any]], status: str) -> Dict[str, Any]:
    """Validate completeness and structure of a single agent's execution envelope."""
    if status == "Skipped":
        return {"is_valid": True, "status": "Skipped", "issues": []}
    if status in ("Failed", "Unavailable") or envelope is None:
        return {"is_valid": False, "status": status, "issues": ["No valid output payload returned."]}

    out = envelope.get("output")
    if not isinstance(out, dict) or not out:
        return {"is_valid": False, "status": status, "issues": ["Output dictionary is empty or malformed."]}

    issues: List[str] = []
    if agent_name == "fundamental":
        if not out.get("assessment") or not out.get("valuation_ratios"):
            issues.append("Missing valuation ratios or assessment summary.")
    elif agent_name == "technical":
        if not out.get("indicators") or not out.get("trend"):
            issues.append("Missing technical indicators or trend classification.")
    elif agent_name == "news_sentiment":
        if "overall_sentiment" not in out or "articles" not in out:
            issues.append("Missing sentiment summary or articles list.")
    elif agent_name == "risk":
        if not out.get("risk_level") or "scenarios" not in out:
            issues.append("Missing risk classification or scenario analysis.")

    return {
        "is_valid": len(issues) == 0,
        "status": status,
        "issues": issues,
    }


def _validate_results_node(state: ResearchGraphState) -> Dict[str, Any]:
    """Node 6: Validate all selected agent outputs and detect incomplete/invalid results."""
    validation_results: Dict[str, Dict[str, Any]] = {}
    statuses = state.get("agent_statuses", {})
    outputs = state.get("agent_outputs", {})

    for ag in ALL_AGENTS:
        validation_results[ag] = _validate_single_agent_output(ag, outputs.get(ag), statuses.get(ag, "Skipped"))

    invalid_agents = [
        ag for ag in state["selected_agents"] if not validation_results[ag]["is_valid"]
    ]
    logs = _log_event(
        state.get("execution_logs", []),
        "validate_results",
        f"Validation complete: {len(state['selected_agents']) - len(invalid_agents)} valid, {len(invalid_agents)} invalid/incomplete.",
    )
    return {"validation_results": validation_results, "execution_logs": logs}


def _build_unavailable_envelope(agent_name: str, ticker: str, period: str, reason: str) -> Dict[str, Any]:
    """Create a transparent Unavailable marker envelope without fabricating market data."""
    now = datetime.now(timezone.utc)
    return {
        "agent_name": AGENT_STATE_KEYS[agent_name].replace("_result", "_agent")
        if agent_name != "news_sentiment"
        else "news_sentiment_agent",
        "input": {"ticker": ticker, "period": period},
        "processing_steps": [f"Marked Unavailable after retry checks: {reason}"],
        "output": {
            "ticker": ticker,
            "unavailable": True,
            "reason": reason,
        },
        "sources": [],
        "timestamp": now,
    }


def _check_completeness_node(state: ResearchGraphState) -> Dict[str, Any]:
    """Node 7: Check completeness, decide retry targets, or mark exhausted failures Unavailable."""
    selected = state["selected_agents"]
    statuses = dict(state["agent_statuses"])
    outputs = dict(state["agent_outputs"])
    retry_counts = dict(state["retry_counts"])
    max_retries = int(state.get("max_retries", 1))
    validation = state.get("validation_results", {})
    optional = set(state.get("optional_agents", []))
    logs = list(state.get("execution_logs", []))
    errors = list(state.get("error_messages", []))
    state_updates: Dict[str, Any] = {}

    agents_to_retry: List[str] = []

    for ag in selected:
        if statuses.get(ag) == "Completed" and validation.get(ag, {}).get("is_valid"):
            continue

        if retry_counts.get(ag, 0) < max_retries:
            agents_to_retry.append(ag)
        else:
            reason = (
                "; ".join(validation.get(ag, {}).get("issues", []))
                or f"{AGENT_LABELS[ag]} failed after {retry_counts.get(ag, 0)} retry attempt(s)."
            )
            statuses[ag] = "Unavailable"
            envelope = _build_unavailable_envelope(ag, state["ticker"], state["period"], reason)
            outputs[ag] = envelope
            state_updates[AGENT_STATE_KEYS[ag]] = envelope
            scope = "Optional" if ag in optional else "Required"
            msg = f"{scope} agent {AGENT_LABELS[ag]} marked Unavailable: {reason}"
            if msg not in errors:
                errors.append(msg)
            logs = _log_event(logs, "check_completeness", msg, agent=ag, status="Unavailable")

    if not agents_to_retry:
        logs = _log_event(
            logs,
            "check_completeness",
            "Completeness check finished; proceeding to conflict detection.",
        )
        _emit_progress(
            state,
            {
                "stage": "check_completeness",
                "active_agent": None,
                "agent_statuses": dict(statuses),
                "message": "Completeness check finished; detecting cross-agent conflicts.",
            },
        )

    state_updates.update(
        {
            "agent_statuses": statuses,
            "agent_outputs": outputs,
            "agents_to_retry": agents_to_retry,
            "error_messages": errors,
            "errors": errors,
            "execution_logs": logs,
        }
    )
    return state_updates


def _route_after_completeness(state: ResearchGraphState) -> Literal["retry", "proceed"]:
    """Conditional edge: retry failed/incomplete agents if retries remain, otherwise proceed."""
    return "retry" if state.get("agents_to_retry") else "proceed"


def _handle_failures_retry_node(state: ResearchGraphState) -> Dict[str, Any]:
    """Node 8: Increment retry counters and mark failed/incomplete agents as Retrying."""
    statuses = dict(state["agent_statuses"])
    retry_counts = dict(state["retry_counts"])
    logs = list(state.get("execution_logs", []))

    for ag in state.get("agents_to_retry", []):
        retry_counts[ag] = retry_counts.get(ag, 0) + 1
        statuses[ag] = "Retrying"
        logs = _log_event(
            logs,
            "handle_failures_retry",
            f"Scheduling retry {retry_counts[ag]}/{state.get('max_retries', 1)} for {AGENT_LABELS[ag]}.",
            agent=ag,
            status="Retrying",
        )
    _emit_progress(
        state,
        {
            "stage": "handle_failures_retry",
            "active_agent": None,
            "agent_statuses": dict(statuses),
            "message": "Retrying failed/incomplete agent(s).",
        },
    )

    return {
        "agent_statuses": statuses,
        "retry_counts": retry_counts,
        "agents_to_retry": [],
        "execution_logs": logs,
    }


def _conflict_detection_node(state: ResearchGraphState) -> Dict[str, Any]:
    """Node 9: Identify conflicting findings across all completed agents."""
    outputs = state.get("agent_outputs", {})
    statuses = state.get("agent_statuses", {})

    fund_out = (outputs.get("fundamental") or {}).get("output", {}) if statuses.get("fundamental") == "Completed" else {}
    tech_out = (outputs.get("technical") or {}).get("output", {}) if statuses.get("technical") == "Completed" else {}
    news_out = (outputs.get("news_sentiment") or {}).get("output", {}) if statuses.get("news_sentiment") == "Completed" else {}
    risk_out = (outputs.get("risk") or {}).get("output", {}) if statuses.get("risk") == "Completed" else {}

    conflicts: List[Dict[str, Any]] = []
    seen_keys = set()

    def _add_conflict(agents: str, conflict: str, detail: str):
        key = (agents, conflict)
        if key not in seen_keys:
            seen_keys.add(key)
            conflicts.append({"agents": agents, "conflict": conflict, "detail": detail})

    for item in risk_out.get("conflicting_evidence") or []:
        _add_conflict(
            item.get("agents", "Cross-Agent"),
            item.get("conflict", "Signal disagreement"),
            item.get("detail", ""),
        )

    fund_rating = (fund_out.get("assessment") or {}).get("health_rating")
    tech_trend = tech_out.get("trend")
    news_sent = news_out.get("overall_sentiment")

    if fund_rating == "Strong" and tech_trend == "Bearish":
        _add_conflict(
            "Technical vs Fundamental",
            "Bearish price trend despite Strong fundamentals",
            "Financial ratios appear strong while recent price action trends below moving averages.",
        )
    elif fund_rating == "Weak" and tech_trend == "Bullish":
        _add_conflict(
            "Technical vs Fundamental",
            "Bullish price trend despite Weak fundamentals",
            "Upward price momentum contrasts with weak fundamental metrics.",
        )

    if fund_rating == "Strong" and news_sent == "Negative":
        _add_conflict(
            "Fundamental vs News Sentiment",
            "Strong financial health vs Negative headlines",
            "Core financials are solid while recent news sentiment leans negative.",
        )
    elif fund_rating == "Weak" and news_sent == "Positive":
        _add_conflict(
            "Fundamental vs News Sentiment",
            "Weak financial health vs Positive headlines",
            "Positive news sentiment contrasts with weak financial ratios.",
        )

    if tech_trend == "Bullish" and news_sent == "Negative":
        _add_conflict(
            "Technical vs News Sentiment",
            "Bullish technicals vs Negative news flow",
            "Charts indicate upward momentum despite negative news coverage.",
        )
    elif tech_trend == "Bearish" and news_sent == "Positive":
        _add_conflict(
            "Technical vs News Sentiment",
            "Bearish technicals vs Positive news flow",
            "Positive headlines contrast with weak technical price action.",
        )

    for nc in (news_out.get("conflicting_reports") or [])[:2]:
        _add_conflict(
            "News Source Disagreement",
            f"Divergent coverage on {nc.get('topic', 'News')}",
            nc.get("detail", ""),
        )

    logs = _log_event(
        state.get("execution_logs", []),
        "conflict_detection",
        f"Conflict detection identified {len(conflicts)} cross-agent or source disagreement(s).",
    )
    return {"conflicting_findings": conflicts, "execution_logs": logs}


def _final_report_generation_node(state: ResearchGraphState) -> Dict[str, Any]:
    """Node 10: Synthesize final Markdown research report & orchestration summary."""
    ticker = state["ticker"]
    period = state["period"]
    now = datetime.now(timezone.utc)
    outputs = state.get("agent_outputs", {})
    statuses = state.get("agent_statuses", {})
    conflicts = state.get("conflicting_findings", [])

    fund = (outputs.get("fundamental") or {}).get("output", {}) if statuses.get("fundamental") == "Completed" else {}
    tech = (outputs.get("technical") or {}).get("output", {}) if statuses.get("technical") == "Completed" else {}
    news = (outputs.get("news_sentiment") or {}).get("output", {}) if statuses.get("news_sentiment") == "Completed" else {}
    risk = (outputs.get("risk") or {}).get("output", {}) if statuses.get("risk") == "Completed" else {}

    company_name = fund.get("company_name") or news.get("company_name") or ticker
    fund_rating = (fund.get("assessment") or {}).get("health_rating") if fund else "Unavailable" if statuses.get("fundamental") == "Unavailable" else "Skipped"
    tech_trend = tech.get("trend") if tech else "Unavailable" if statuses.get("technical") == "Unavailable" else "Skipped"
    news_sent = news.get("overall_sentiment") if news else "Unavailable" if statuses.get("news_sentiment") == "Unavailable" else "Skipped"
    risk_level = risk.get("risk_level") if risk else "Unavailable" if statuses.get("risk") == "Unavailable" else "Skipped"
    risk_score = risk.get("risk_score") if risk else "N/A"
    reliability = risk.get("data_reliability") or {}
    unavailable_agents = [AGENT_LABELS[ag] for ag, st in statuses.items() if st == "Unavailable"]

    failed_or_unavailable = [
        AGENT_LABELS[ag] for ag, st in statuses.items() if st in ("Unavailable", "Failed")
    ]
    final_status = "Completed with Warnings" if failed_or_unavailable else "Completed"

    summary_parts = [f"{company_name} ({ticker})"]
    if statuses.get("fundamental") == "Completed":
        summary_parts.append(f"Fundamental Health: {fund_rating}")
    if statuses.get("technical") == "Completed":
        summary_parts.append(f"Technical Trend ({period}): {tech_trend}")
    if statuses.get("news_sentiment") == "Completed":
        summary_parts.append(f"News Sentiment: {news_sent}")
    if statuses.get("risk") == "Completed":
        summary_parts.append(f"Risk Profile: {risk_level} ({risk_score}/100)")
    if unavailable_agents:
        summary_parts.append(f"Unavailable Modules: {', '.join(unavailable_agents)}")
    executive_summary = " | ".join(summary_parts) + "."

    seen_urls = set()
    all_sources: List[Dict[str, str]] = []
    for ag in state["selected_agents"]:
        agent_res = outputs.get(ag) or {}
        for src in agent_res.get("sources", []):
            url = src.get("url")
            if url and url not in seen_urls:
                seen_urls.add(url)
                all_sources.append({"label": src.get("label", url), "url": url})

    structured = generate_structured_report(
        ticker=ticker,
        period=period,
        user_query=state.get("user_query") or "",
        research_intent=state.get("research_intent", "full"),
        research_plan=state.get("research_plan", []),
        selected_agents=state.get("selected_agents", []),
        agent_statuses=statuses,
        retry_counts=state.get("retry_counts", {}),
        validation_results=state.get("validation_results", {}),
        agent_outputs=outputs,
        conflicting_findings=conflicts,
        error_messages=state.get("error_messages", []),
    )
    report_markdown = structured["report"]["markdown"]
    executive_summary = structured["executive_summary"]

    logs = _log_event(
        state.get("execution_logs", []),
        "final_report_generation",
        f"Generated structured 10-section research report with status='{final_status}'.",
        status=final_status,
    )

    supervisor_envelope = {
        "agent_name": "supervisor_agent",
        "input": {
            "ticker": ticker,
            "period": period,
            "peers": state.get("peers", []),
            "user_query": state.get("user_query"),
            "selected_agents": state.get("selected_agents", []),
            "max_retries": state.get("max_retries", 1),
        },
        "processing_steps": state.get("research_plan", []),
        "output": {
            "ticker": ticker,
            "company_name": company_name,
            "user_query": state.get("user_query"),
            "research_intent": state.get("research_intent", "full"),
            "research_plan": state.get("research_plan", []),
            "selected_agents": state.get("selected_agents", []),
            "agent_statuses": statuses,
            "retry_counts": state.get("retry_counts", {}),
            "validation_results": state.get("validation_results", {}),
            "conflicting_findings": conflicts,
            "execution_logs": logs,
            "final_report_status": final_status,
            "executive_summary": executive_summary,
            "stances": {
                "fundamental": fund_rating,
                "technical": tech_trend,
                "news_sentiment": news_sent,
                "risk": f"{risk_level} ({risk_score}/100)" if statuses.get("risk") == "Completed" else risk_level,
            },
            "confidence_level": reliability.get(
                "confidence_level",
                "Medium" if not unavailable_agents else "Low",
            ),
            "structured_report": structured,
            "report_markdown": report_markdown,
            "errors": state.get("error_messages", []),
        },
        "sources": all_sources,
        "timestamp": now,
    }

    return {
        "supervisor_result": supervisor_envelope,
        "final_report_status": final_status,
        "execution_logs": logs,
    }


def _build_research_graph():
    """Compile the conditional LangGraph multi-agent orchestration StateGraph."""
    graph = StateGraph(ResearchGraphState)

    graph.add_node("understand_query", _understand_query_node)
    graph.add_node("research_planning", _research_planning_node)
    graph.add_node("task_assignment", _task_assignment_node)
    graph.add_node("execute_agents", _execute_agents_node)
    graph.add_node("collect_results", _collect_results_node)
    graph.add_node("validate_results", _validate_results_node)
    graph.add_node("check_completeness", _check_completeness_node)
    graph.add_node("handle_failures_retry", _handle_failures_retry_node)
    graph.add_node("conflict_detection", _conflict_detection_node)
    graph.add_node("final_report_generation", _final_report_generation_node)

    graph.add_edge(START, "understand_query")
    graph.add_edge("understand_query", "research_planning")
    graph.add_edge("research_planning", "task_assignment")
    graph.add_edge("task_assignment", "execute_agents")
    graph.add_edge("execute_agents", "collect_results")
    graph.add_edge("collect_results", "validate_results")
    graph.add_edge("validate_results", "check_completeness")

    graph.add_conditional_edges(
        "check_completeness",
        _route_after_completeness,
        {
            "retry": "handle_failures_retry",
            "proceed": "conflict_detection",
        },
    )
    graph.add_edge("handle_failures_retry", "execute_agents")
    graph.add_edge("conflict_detection", "final_report_generation")
    graph.add_edge("final_report_generation", END)

    return graph.compile()


RESEARCH_WORKFLOW = _build_research_graph()


def run_supervisor_workflow(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """Run the compiled LangGraph orchestration workflow and return full shared state."""
    initial_state: ResearchGraphState = {
        "ticker": input_data["ticker"].strip().upper(),
        "period": input_data.get("period", "1y"),
        "peers": input_data.get("peers", []),
        "user_query": input_data.get("research_query") or input_data.get("user_query") or "",
        "explicit_selected_agents": input_data.get("selected_agents") or [],
        "research_intent": "full",
        "research_plan": [],
        "plan": [],
        "selected_agents": [],
        "optional_agents": [],
        "agent_tasks": {},
        "agent_statuses": {},
        "agent_outputs": {},
        "fundamental_result": None,
        "technical_result": None,
        "news_result": None,
        "risk_result": None,
        "supervisor_result": None,
        "error_messages": [],
        "errors": [],
        "retry_counts": {},
        "max_retries": int(input_data.get("max_retries", 1)),
        "agents_to_retry": [],
        "validation_results": {},
        "conflicting_findings": [],
        "execution_logs": [],
        "final_report_status": "Pending",
        "agent_runners": input_data.get("agent_runners"),
        "progress_callback": input_data.get("progress_callback"),
    }
    return RESEARCH_WORKFLOW.invoke(initial_state)
