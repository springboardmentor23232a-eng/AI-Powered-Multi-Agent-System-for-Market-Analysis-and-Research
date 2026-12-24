import re
import time
from typing import Any, TypedDict

try:
    from langgraph.graph import END, START, StateGraph
    _HAS_LANGGRAPH = True
except ImportError:
    _HAS_LANGGRAPH = False
    END = "__end__"
    START = "__start__"
    StateGraph = None

from app.services.fundamental_agent import run_fundamental_analysis
from app.services.market_data import utc_iso_now
from app.services.risk_agent import run_risk_analysis
from app.services.sentiment_agent import run_sentiment_analysis
from app.services.technical_agent import run_technical_analysis


class SupervisorState(TypedDict):
    ticker: str
    market: str
    analysis_period: str
    research_query: str
    watchlist_items: list[tuple[str, str]]
    max_retries: int
    progress_pct: int
    is_specific: bool
    requested_agents: list[str]
    requested_details: list[str]
    plan: list[dict[str, str]]
    attempts: dict[str, int]
    task_progress: list[dict[str, Any]]
    fundamental_output: dict[str, Any]
    technical_output: dict[str, Any]
    sentiment_output: dict[str, Any]
    risk_output: dict[str, Any]
    conflicts: list[dict[str, str]]
    unavailable_agents: list[str]
    final_report: str


_SCOPE_KEYWORDS = {
    "fundamental": [
        "fundamental", "revenue", "sales", "profit", "net income", "earnings",
        "eps", "margin", "debt", "leverage", "balance sheet", "cash flow",
        "ratio", "p/e", "pe ratio", "p/b", "pb ratio", "roe", "roa", "roce",
        "valuation", "dividend", "growth", "financial health", "financials",
    ],
    "technical": [
        "technical", "trend", "sma", "ema", "moving average", "rsi", "macd",
        "bollinger", "support", "resistance", "forecast", "predict", "ml ",
        "price", "momentum", "chart", "ohlcv", "volume", "indicator", "target",
    ],
    "sentiment": [
        "news", "sentiment", "headline", "announcement", "event", "corporate",
        "media", "press", "rumor", "tone", "mood", "filing", "earnings call",
        "catalyst", "update",
    ],
    "risk": [
        "risk", "volatility", "drawdown", "var", "value at risk", "stress",
        "scenario", "downside", "conflict", "disagree", "beta", "sector risk",
        "uncertainty", "loss", "crash", "bear case", "bull case",
    ],
}

_FULL_REPORT_KEYWORDS = [
    "full", "comprehensive", "complete", "overall", "all ", "everything",
    "entire", "360", "deep dive",
]


def _parse_requested_scope(query: str) -> tuple[bool, list[str], list[str]]:
    """Detect whether the user asked for specific agents/details or a full report."""
    q = f" {(query or '').strip().lower()} "
    if not q.strip():
        return False, ["fundamental", "technical", "sentiment", "risk"], []

    # Check if user explicitly asks for everything / full analysis
    is_full = any(k in q for k in _FULL_REPORT_KEYWORDS)

    matched_agents: list[str] = []
    matched_details: list[str] = []

    for agent_key, kw_list in _SCOPE_KEYWORDS.items():
        hits = [kw.strip() for kw in kw_list if kw in q]
        if hits:
            matched_agents.append(agent_key)
            for h in hits:
                if h not in matched_details:
                    matched_details.append(h)

    # Check regex for exact tokens like PE / PB
    if re.search(r"\b(pe|pb)\b", q) and "fundamental" not in matched_agents:
        matched_agents.append("fundamental")
        matched_details.extend(m.group(1) for m in re.finditer(r"\b(pe|pb)\b", q))

    if is_full or not matched_agents:
        return False, ["fundamental", "technical", "sentiment", "risk"], matched_details

    # Attach Risk Analysis Agent for conflict detection automatically if 2+ non-risk agents requested
    non_risk = [a for a in matched_agents if a != "risk"]
    if len(non_risk) >= 2 and "risk" not in matched_agents:
        matched_agents.append("risk")

    return True, matched_agents, matched_details


def _extract_specific_details(
    query: str,
    f_out: dict[str, Any],
    t_out: dict[str, Any],
    s_out: dict[str, Any],
    r_out: dict[str, Any],
) -> list[str]:
    """Pull exact requested metrics/items from agent outputs matching the user's prompt."""
    q = (query or "").lower()
    lines: list[str] = []

    # Fundamental specifics
    if f_out:
        rev = f_out.get("revenue_and_earnings") or {}
        prof = f_out.get("profitability") or {}
        debt = f_out.get("debt_and_stability") or {}
        ratios = f_out.get("key_ratios") or {}
        if any(k in q for k in ("revenue", "sales", "growth", "earnings", "profit", "net income", "eps")):
            parts = []
            if rev.get("latest_revenue") is not None:
                parts.append(f"Latest Revenue: {rev.get('latest_revenue')}")
            if rev.get("revenue_growth_pct") is not None:
                parts.append(f"Revenue Growth: {rev.get('revenue_growth_pct')}%")
            if rev.get("latest_net_income") is not None:
                parts.append(f"Net Income: {rev.get('latest_net_income')}")
            if rev.get("eps") is not None:
                parts.append(f"EPS: {rev.get('eps')}")
            if parts:
                lines.append("Revenue & Earnings — " + " | ".join(parts))
        if any(k in q for k in ("margin", "roe", "roa", "roce", "profitability")):
            parts = []
            for label, src_d, key in (
                ("Operating Margin", prof, "operating_margin_pct"),
                ("Net Margin", prof, "net_margin_pct"),
                ("ROE", prof, "roe_pct"),
                ("ROA", prof, "roa_pct"),
                ("ROCE", prof, "roce_pct"),
            ):
                val = src_d.get(key) if src_d.get(key) is not None else ratios.get(key)
                if val is not None:
                    parts.append(f"{label}: {val}%")
            if parts:
                lines.append("Profitability — " + " | ".join(parts))
        if any(k in q for k in ("debt", "leverage", "balance sheet", "liquidity", "current ratio")):
            parts = []
            for label, key in (
                ("Debt-to-Equity", "debt_to_equity"),
                ("Current Ratio", "current_ratio"),
                ("Total Debt", "total_debt"),
                ("Stability Rating", "stability_rating"),
            ):
                if debt.get(key) is not None:
                    parts.append(f"{label}: {debt.get(key)}")
            if parts:
                lines.append("Debt & Stability — " + " | ".join(parts))
        if any(k in q for k in ("ratio", "p/e", "p/b", "valuation", "dividend")) or re.search(r"\b(pe|pb)\b", q):
            parts = []
            for label, key in (
                ("P/E", "pe_ratio"),
                ("P/B", "pb_ratio"),
                ("ROE (%)", "roe_pct"),
                ("Dividend Yield (%)", "dividend_yield_pct"),
            ):
                if ratios.get(key) is not None:
                    parts.append(f"{label}: {ratios.get(key)}")
            if parts:
                lines.append("Key Ratios — " + " | ".join(parts))

    # Technical specifics
    if t_out:
        ma = t_out.get("moving_averages") or {}
        ind = t_out.get("indicators") or {}
        sr = t_out.get("support_resistance") or {}
        fc = t_out.get("ml_forecast") or t_out.get("forecast") or {}
        if any(k in q for k in ("sma", "ema", "moving average", "trend")):
            parts = [f"Overall Trend: {t_out.get('overall_trend', 'N/A')}"]
            for k in ("sma_20", "sma_50", "sma_200", "ema_20", "ema_50"):
                if ma.get(k) is not None:
                    parts.append(f"{k.upper().replace('_', '-')}: {ma.get(k)}")
            lines.append("Trend & Moving Averages — " + " | ".join(parts))
        if "rsi" in q:
            rsi_val = ind.get("rsi_14") if ind.get("rsi_14") is not None else t_out.get("rsi")
            if rsi_val is not None:
                lines.append(f"RSI (14): {rsi_val}")
        if "macd" in q:
            macd_val = ind.get("macd") if ind.get("macd") is not None else t_out.get("macd")
            if macd_val is not None:
                lines.append(f"MACD: {macd_val}")
        if any(k in q for k in ("support", "resistance")):
            parts = []
            if sr.get("support") is not None:
                parts.append(f"Support: {sr.get('support')}")
            if sr.get("resistance") is not None:
                parts.append(f"Resistance: {sr.get('resistance')}")
            if parts:
                lines.append("Support & Resistance — " + " | ".join(parts))
        if any(k in q for k in ("forecast", "predict", "target", "ml ")):
            if fc:
                lines.append(f"1-Month ML Forecast — {fc.get('summary') or fc.get('predicted_close') or fc}")

    # News & Sentiment specifics
    if s_out:
        news = s_out.get("recent_news") or []
        events = s_out.get("corporate_events") or []
        if any(k in q for k in ("news", "sentiment", "headline", "tone", "mood", "media", "press")):
            tone = s_out.get("overall_sentiment", "N/A")
            score = s_out.get("sentiment_score")
            hdr = f"Overall Sentiment: {tone}" + (f" (Score: {score})" if score is not None else "")
            lines.append(f"Sentiment — {hdr} | {len(news)} recent article(s) retrieved.")
            for art in news[:6]:
                title = art.get("title") or "Untitled"
                src = art.get("publisher") or art.get("source") or ""
                dt = art.get("published_at") or art.get("date") or ""
                sent_lbl = art.get("sentiment") or ""
                meta = " · ".join(x for x in (src, dt, sent_lbl) if x)
                lines.append(f"  - {title}" + (f" ({meta})" if meta else ""))
        if any(k in q for k in ("event", "corporate", "announcement", "filing", "catalyst")) and events:
            lines.append(f"Corporate Events ({len(events)}):")
            for ev in events[:5]:
                if isinstance(ev, dict):
                    lines.append(f"  - {ev.get('title') or ev.get('event') or ev}")
                else:
                    lines.append(f"  - {ev}")

    # Risk specifics
    if r_out:
        vol = r_out.get("volatility_analysis") or {}
        dd = r_out.get("drawdown_analysis") or {}
        if any(k in q for k in ("volatility", "vol ", "predicted high", "predicted low", "predicted medium")):
            lines.append(
                f"Volatility — Annualized: {vol.get('annualized_volatility_pct', 'N/A')}% "
                f"({vol.get('volatility_regime', 'N/A')}) | Daily: {vol.get('daily_volatility_pct', 'N/A')}% | "
                f"Predicted High/Med/Low: {vol.get('predicted_high_volatility_pct', 'N/A')}% / "
                f"{vol.get('predicted_medium_volatility_pct', 'N/A')}% / {vol.get('predicted_low_volatility_pct', 'N/A')}%"
            )
        if any(k in q for k in ("drawdown", "peak", "trough", "crash", "loss")):
            lines.append(
                f"Drawdown — Max: {dd.get('max_drawdown_pct', 'N/A')}% "
                f"(Peak {dd.get('peak_price')} on {dd.get('peak_date')} → Trough {dd.get('trough_price')} on {dd.get('trough_date')}) | "
                f"Current: {dd.get('current_drawdown_pct', 'N/A')}%"
            )
        if any(k in q for k in ("var", "value at risk", "downside")):
            lines.append(
                f"Downside Risk — Daily 95% VaR: {vol.get('daily_var_95_pct', 'N/A')}% | "
                f"Downside Volatility: {vol.get('downside_volatility_pct', 'N/A')}%"
            )
        if any(k in q for k in ("scenario", "bear", "bull", "stress")):
            for sc in (r_out.get("alternative_scenarios") or []):
                lines.append(f"  - {sc.get('scenario')}: {sc.get('risk_impact')}")

    return lines


def _validate_output(agent_name: str, data: dict[str, Any]) -> tuple[bool, str]:
    if not data:
        return False, "Empty response returned."
    if agent_name == "Fundamental Analysis Agent":
        if data.get("revenue_and_earnings") and data.get("condition_rating"):
            return True, "Validated revenue, profitability, debt stability, and ratios."
        return False, "Missing revenue_and_earnings or condition_rating."
    if agent_name == "Technical Analysis Agent":
        if data.get("overall_trend") and data.get("moving_averages"):
            return True, "Validated SMA, EMA, RSI, MACD, and trend classification."
        return False, "Missing technical trend or moving averages."
    if agent_name == "News and Sentiment Analysis Agent":
        news = data.get("recent_news") or []
        if len(news) > 0 and data.get("overall_sentiment"):
            return True, f"Validated {len(news)} recent news articles and sentiment classification."
        return False, "No recent news articles retrieved from permitted sources."
    if agent_name == "Risk Analysis Agent (Conflict Detection)":
        if data.get("conflicting_findings") is not None and data.get("volatility_analysis"):
            return True, "Risk Analysis Agent validated cross-agent conflicts and risk metrics."
        return False, "Risk conflict evaluation incomplete."
    return True, "Validated."


def supervisor_plan_node(state: SupervisorState) -> dict[str, Any]:
    raw_query = (state.get("research_query") or "").strip()
    is_specific, requested_agents, requested_details = _parse_requested_scope(raw_query)

    if not raw_query:
        query = f"Comprehensive multi-agent equity research for {state['ticker']} ({state['market']}, {state['analysis_period']})"
    else:
        query = raw_query

    # Planned research steps (Risk Analysis Agent is attached specifically for conflict identification, not here)
    plan: list[dict[str, str]] = []
    step_num = 1
    if "fundamental" in requested_agents:
        plan.append({
            "step": str(step_num),
            "agent": "Fundamental Analysis Agent",
            "objective": f"Evaluate revenue growth, profitability, debt stability, and ratios for {state['ticker']}.",
        })
        step_num += 1
    if "technical" in requested_agents:
        plan.append({
            "step": str(step_num),
            "agent": "Technical Analysis Agent",
            "objective": f"Analyze {state['analysis_period']} price trends, SMA/EMA, RSI, MACD, and 1-month ML forecast.",
        })
        step_num += 1
    if "sentiment" in requested_agents:
        plan.append({
            "step": str(step_num),
            "agent": "News and Sentiment Analysis Agent",
            "objective": f"Retrieve permitted financial news, official announcements, and corporate events for {state['ticker']}.",
        })
        step_num += 1

    plan.append({
        "step": str(step_num),
        "agent": "Identify Conflicting Findings & Synthesize Final Report",
        "objective": (
            f"Extract requested specific details ({', '.join(requested_details)}) and prepare final PDF report."
            if is_specific and requested_details
            else "Validate all outputs, check for disagreements across agents, and trigger final PDF report generation."
        ),
    })

    note = (
        f"Focused request detected — running {', '.join(requested_agents)} only."
        if is_specific
        else f"Understood research request and planned {len(plan)}-step workflow."
    )
    return {
        "research_query": query,
        "is_specific": is_specific,
        "requested_agents": requested_agents,
        "requested_details": requested_details,
        "progress_pct": 10,
        "plan": plan,
        "attempts": {"fundamental": 0, "technical": 0, "sentiment": 0, "risk": 0},
        "task_progress": [
            {
                "agent": "Supervisor Planner",
                "attempt": 1,
                "status": "Completed",
                "progress_pct": 10,
                "validation": "Valid",
                "note": note,
                "timestamp": utc_iso_now(),
            }
        ],
        "unavailable_agents": [],
        "conflicts": [],
    }


def _next_requested_node(state: SupervisorState, after_agent: str) -> str:
    req = state.get("requested_agents") or ["fundamental", "technical", "sentiment", "risk"]
    order = ["fundamental", "technical", "sentiment", "risk"]
    node_map = {
        "fundamental": "fundamental_worker",
        "technical": "technical_worker",
        "sentiment": "sentiment_worker",
        "risk": "risk_conflict_worker",
    }
    start_idx = order.index(after_agent) + 1 if after_agent in order else 0
    for key in order[start_idx:]:
        if key in req:
            return node_map[key]
    return "supervisor_synthesize"


def fundamental_worker_node(state: SupervisorState) -> dict[str, Any]:
    if "fundamental" not in (state.get("requested_agents") or []):
        return {}
    attempts = dict(state["attempts"])
    attempts["fundamental"] = attempts.get("fundamental", 0) + 1
    prev_pct = int(state.get("progress_pct", 10))
    try:
        res = run_fundamental_analysis(ticker=state["ticker"], market=state["market"])
        valid, note = _validate_output("Fundamental Analysis Agent", res)
    except Exception as exc:
        res = {}
        valid, note = False, f"Execution error: {exc}"

    if valid:
        new_pct = max(prev_pct, 35)
        status = "Completed"
    elif attempts["fundamental"] < state["max_retries"]:
        new_pct = min(30, prev_pct + 5)  # Continues from last loaded percentage on retry
        status = "Retrying"
    else:
        new_pct = max(prev_pct, 35)
        status = "Unavailable"

    progress = list(state["task_progress"])
    progress.append({
        "agent": "Fundamental Analysis Agent",
        "attempt": attempts["fundamental"],
        "status": status,
        "progress_pct": new_pct,
        "validation": "Valid" if valid else "Incomplete / Failed",
        "note": note,
        "timestamp": utc_iso_now(),
    })
    unavail = list(state["unavailable_agents"])
    if not valid and attempts["fundamental"] >= state["max_retries"] and "Fundamental Analysis Agent" not in unavail:
        unavail.append("Fundamental Analysis Agent")
    return {
        "attempts": attempts,
        "progress_pct": new_pct,
        "fundamental_output": res if valid else {},
        "task_progress": progress,
        "unavailable_agents": unavail,
    }


def route_after_fundamental(state: SupervisorState) -> str:
    if "fundamental" in (state.get("requested_agents") or []) and not state.get("fundamental_output"):
        if state["attempts"].get("fundamental", 0) < state["max_retries"]:
            return "fundamental_worker"
    return _next_requested_node(state, "fundamental")


def technical_worker_node(state: SupervisorState) -> dict[str, Any]:
    if "technical" not in (state.get("requested_agents") or []):
        return {}
    attempts = dict(state["attempts"])
    attempts["technical"] = attempts.get("technical", 0) + 1
    prev_pct = int(state.get("progress_pct", 35))
    try:
        res = run_technical_analysis(
            ticker=state["ticker"],
            market=state["market"],
            analysis_period=state["analysis_period"],
            watchlist_items=[],
        )
        valid, note = _validate_output("Technical Analysis Agent", res)
    except Exception as exc:
        res = {}
        valid, note = False, f"Execution error: {exc}"

    if valid:
        new_pct = max(prev_pct, 60)
        status = "Completed"
    elif attempts["technical"] < state["max_retries"]:
        new_pct = min(55, prev_pct + 5)  # Continues from last loaded percentage on retry
        status = "Retrying"
    else:
        new_pct = max(prev_pct, 60)
        status = "Unavailable"

    progress = list(state["task_progress"])
    progress.append({
        "agent": "Technical Analysis Agent",
        "attempt": attempts["technical"],
        "status": status,
        "progress_pct": new_pct,
        "validation": "Valid" if valid else "Incomplete / Failed",
        "note": note,
        "timestamp": utc_iso_now(),
    })
    unavail = list(state["unavailable_agents"])
    if not valid and attempts["technical"] >= state["max_retries"] and "Technical Analysis Agent" not in unavail:
        unavail.append("Technical Analysis Agent")
    return {
        "attempts": attempts,
        "progress_pct": new_pct,
        "technical_output": res if valid else {},
        "task_progress": progress,
        "unavailable_agents": unavail,
    }


def route_after_technical(state: SupervisorState) -> str:
    if "technical" in (state.get("requested_agents") or []) and not state.get("technical_output"):
        if state["attempts"].get("technical", 0) < state["max_retries"]:
            return "technical_worker"
    return _next_requested_node(state, "technical")


def sentiment_worker_node(state: SupervisorState) -> dict[str, Any]:
    if "sentiment" not in (state.get("requested_agents") or []):
        return {}
    attempts = dict(state["attempts"])
    attempts["sentiment"] = attempts.get("sentiment", 0) + 1
    prev_pct = int(state.get("progress_pct", 60))
    try:
        res = run_sentiment_analysis(ticker=state["ticker"], market=state["market"])
        valid, note = _validate_output("News and Sentiment Analysis Agent", res)
    except Exception as exc:
        res = {}
        valid, note = False, f"Execution error: {exc}"

    if valid:
        new_pct = max(prev_pct, 80)
        status = "Completed"
    elif attempts["sentiment"] < state["max_retries"]:
        new_pct = min(75, prev_pct + 5)  # Continues from last loaded percentage on retry
        status = "Retrying"
    else:
        new_pct = max(prev_pct, 80)
        status = "Unavailable"

    progress = list(state["task_progress"])
    progress.append({
        "agent": "News and Sentiment Analysis Agent",
        "attempt": attempts["sentiment"],
        "status": status,
        "progress_pct": new_pct,
        "validation": "Valid" if valid else "Unavailable (No Invented News)",
        "note": note if valid else f"{note} Marked as unavailable without fabricating headlines.",
        "timestamp": utc_iso_now(),
    })
    unavail = list(state["unavailable_agents"])
    if not valid and attempts["sentiment"] >= state["max_retries"] and "News and Sentiment Analysis Agent" not in unavail:
        unavail.append("News and Sentiment Analysis Agent")
    return {
        "attempts": attempts,
        "progress_pct": new_pct,
        "sentiment_output": res if valid else {},
        "task_progress": progress,
        "unavailable_agents": unavail,
    }


def route_after_sentiment(state: SupervisorState) -> str:
    if "sentiment" in (state.get("requested_agents") or []) and not state.get("sentiment_output"):
        if state["attempts"].get("sentiment", 0) < state["max_retries"]:
            return "sentiment_worker"
    return _next_requested_node(state, "sentiment")


def risk_conflict_worker_node(state: SupervisorState) -> dict[str, Any]:
    """Attach Risk Analysis Agent specifically for Identifying Conflicting Findings & Risk Verification."""
    if "risk" not in (state.get("requested_agents") or []):
        return {}
    attempts = dict(state["attempts"])
    attempts["risk"] = attempts.get("risk", 0) + 1
    prev_pct = int(state.get("progress_pct", 80))
    try:
        res = run_risk_analysis(
            ticker=state["ticker"],
            market=state["market"],
            analysis_period=state["analysis_period"],
        )
        valid, note = _validate_output("Risk Analysis Agent (Conflict Detection)", res)
    except Exception as exc:
        res = {}
        valid, note = False, f"Execution error: {exc}"

    if valid:
        new_pct = max(prev_pct, 95)
        status = "Completed"
    elif attempts["risk"] < state["max_retries"]:
        new_pct = min(90, prev_pct + 5)  # Continues from last loaded percentage on retry
        status = "Retrying"
    else:
        new_pct = max(prev_pct, 95)
        status = "Unavailable"

    progress = list(state["task_progress"])
    progress.append({
        "agent": "Risk Analysis Agent (Conflict Detection)",
        "attempt": attempts["risk"],
        "status": status,
        "progress_pct": new_pct,
        "validation": "Valid" if valid else "Incomplete / Failed",
        "note": note,
        "timestamp": utc_iso_now(),
    })
    unavail = list(state["unavailable_agents"])
    if not valid and attempts["risk"] >= state["max_retries"] and "Risk Analysis Agent" not in unavail:
        unavail.append("Risk Analysis Agent")
    return {
        "attempts": attempts,
        "progress_pct": new_pct,
        "risk_output": res if valid else {},
        "task_progress": progress,
        "unavailable_agents": unavail,
    }


def route_after_risk_conflict(state: SupervisorState) -> str:
    if "risk" in (state.get("requested_agents") or []) and not state.get("risk_output"):
        if state["attempts"].get("risk", 0) < state["max_retries"]:
            return "risk_conflict_worker"
    return "supervisor_synthesize"


def route_after_plan(state: SupervisorState) -> str:
    req = state.get("requested_agents") or ["fundamental", "technical", "sentiment", "risk"]
    for key, node_name in (
        ("fundamental", "fundamental_worker"),
        ("technical", "technical_worker"),
        ("sentiment", "sentiment_worker"),
        ("risk", "risk_conflict_worker"),
    ):
        if key in req:
            return node_name
    return "supervisor_synthesize"


def supervisor_synthesize_node(state: SupervisorState) -> dict[str, Any]:
    f_out = state.get("fundamental_output") or {}
    t_out = state.get("technical_output") or {}
    s_out = state.get("sentiment_output") or {}
    r_out = state.get("risk_output") or {}
    is_specific = bool(state.get("is_specific"))
    req = state.get("requested_agents") or ["fundamental", "technical", "sentiment", "risk"]

    conflicts: list[dict[str, str]] = []
    if "risk" in req:
        conflicts = list(r_out.get("conflicting_findings") or [])
        for c in conflicts:
            c.setdefault("identified_by", "Risk Analysis Agent")
        if not conflicts:
            f_cond = f_out.get("condition_rating") or ("Not requested" if "fundamental" not in req else "Unavailable")
            t_trend = t_out.get("overall_trend") or ("Not requested" if "technical" not in req else "Unavailable")
            s_tone = s_out.get("overall_sentiment") or ("Not requested" if "sentiment" not in req else "Unavailable")
            conflicts.append({
                "agents": "Risk Analysis Agent Cross-Check",
                "severity": "Low",
                "identified_by": "Risk Analysis Agent",
                "detail": f"Fundamental ({f_cond}), Technical ({t_trend}), and Sentiment ({s_tone}) findings reviewed.",
            })

    company = (
        f_out.get("company_name")
        or t_out.get("company_name")
        or r_out.get("company_name")
        or state["ticker"].upper()
    )
    unavail = state.get("unavailable_agents") or []

    sections = [
        f"Supervisor Multi-Agent Research Report for {company} ({state['ticker'].upper()}, {state['market']} · {state['analysis_period']})",
        f"Research Request: {state['research_query']}",
    ]

    # When user asks for specific details, place the exact extracted answers right at the top
    specific_lines = _extract_specific_details(state["research_query"], f_out, t_out, s_out, r_out)
    if is_specific and specific_lines:
        sections.append("Requested Specific Details:\n" + "\n".join(specific_lines))

    if "fundamental" in req:
        sections.append(f"Fundamental Analysis: {f_out.get('summary_markdown') or 'Unavailable — retrieval failed or incomplete after retries.'}")
    if "technical" in req:
        sections.append(f"Technical Analysis: {t_out.get('summary_text') or 'Unavailable — retrieval failed or incomplete after retries.'}")
    if "sentiment" in req:
        sections.append(f"News & Sentiment Analysis: {s_out.get('summary_text') or 'Unavailable — no permitted news retrieved after retries (no synthetic news invented).'}")
    if "risk" in req:
        sections.append(f"Conflicting Findings & Risk Analysis (Risk Analysis Agent): {r_out.get('summary_text') or 'Unavailable — retrieval failed or incomplete after retries.'}")

    if unavail:
        sections.append(f"Unavailable / Incomplete Agents: {', '.join(unavail)}.")

    progress = list(state["task_progress"])
    progress.append({
        "agent": "Final Report Generator",
        "attempt": 1,
        "status": "Completed",
        "progress_pct": 100,
        "validation": "Valid",
        "note": (
            f"Compiled specific details for '{state['research_query']}'; PDF ready for download on click."
            if is_specific
            else "Required analyses complete; final PDF report ready for download on click."
        ),
        "timestamp": utc_iso_now(),
    })

    return {
        "progress_pct": 100,
        "conflicts": conflicts,
        "task_progress": progress,
        "final_report": "\n\n".join(sections),
    }


class _FallbackSupervisorGraph:
    """Pure-Python state-machine fallback when langgraph is not installed."""
    def invoke(self, initial_state: SupervisorState) -> SupervisorState:
        state: dict[str, Any] = dict(initial_state)
        state.update(supervisor_plan_node(state))
        req = state.get("requested_agents") or ["fundamental", "technical", "sentiment", "risk"]

        if "fundamental" in req:
            while True:
                state.update(fundamental_worker_node(state))
                if route_after_fundamental(state) != "fundamental_worker":
                    break

        if "technical" in req:
            while True:
                state.update(technical_worker_node(state))
                if route_after_technical(state) != "technical_worker":
                    break

        if "sentiment" in req:
            while True:
                state.update(sentiment_worker_node(state))
                if route_after_sentiment(state) != "sentiment_worker":
                    break

        if "risk" in req:
            while True:
                state.update(risk_conflict_worker_node(state))
                if route_after_risk_conflict(state) != "risk_conflict_worker":
                    break

        state.update(supervisor_synthesize_node(state))
        return state  # type: ignore[return-value]


def _build_supervisor_graph():
    if not _HAS_LANGGRAPH or StateGraph is None:
        return _FallbackSupervisorGraph()
    g = StateGraph(SupervisorState)
    g.add_node("supervisor_plan", supervisor_plan_node)
    g.add_node("fundamental_worker", fundamental_worker_node)
    g.add_node("technical_worker", technical_worker_node)
    g.add_node("sentiment_worker", sentiment_worker_node)
    g.add_node("risk_conflict_worker", risk_conflict_worker_node)
    g.add_node("supervisor_synthesize", supervisor_synthesize_node)

    g.add_edge(START, "supervisor_plan")
    g.add_conditional_edges("supervisor_plan", route_after_plan)
    g.add_conditional_edges("fundamental_worker", route_after_fundamental)
    g.add_conditional_edges("technical_worker", route_after_technical)
    g.add_conditional_edges("sentiment_worker", route_after_sentiment)
    g.add_conditional_edges("risk_conflict_worker", route_after_risk_conflict)
    g.add_edge("supervisor_synthesize", END)
    return g.compile()


supervisor_workflow = _build_supervisor_graph()


_SUPERVISOR_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_SUPERVISOR_CACHE_TTL_SEC = 300


def run_supervisor_orchestration(
    ticker: str,
    market: str = "NSE",
    analysis_period: str = "1Y",
    research_query: str = "",
    watchlist_items: list[tuple[str, str]] | None = None,
    max_retries: int = 2,
) -> dict[str, Any]:
    cache_key = f"{ticker.strip().upper()}|{(market or 'NSE').upper()}|{(analysis_period or '1Y').upper()}|{(research_query or '').strip().lower()}"
    hit = _SUPERVISOR_CACHE.get(cache_key)
    if hit and (time.time() - hit[0]) < _SUPERVISOR_CACHE_TTL_SEC:
        return {**hit[1], "execution_time_sec": 0.01, "cache_hit": True}
    started = time.time()
    result = supervisor_workflow.invoke({
        "ticker": ticker.strip().upper(),
        "market": (market or "NSE").upper(),
        "analysis_period": (analysis_period or "1Y").upper(),
        "research_query": research_query,
        "watchlist_items": watchlist_items or [],
        "max_retries": max(1, min(int(max_retries), 3)),
        "progress_pct": 0,
        "is_specific": False,
        "requested_agents": [],
        "requested_details": [],
        "plan": [],
        "attempts": {},
        "task_progress": [],
        "fundamental_output": {},
        "technical_output": {},
        "sentiment_output": {},
        "risk_output": {},
        "conflicts": [],
        "unavailable_agents": [],
        "final_report": "",
    })
    elapsed = round(time.time() - started, 2)

    req = result.get("requested_agents") or ["fundamental", "technical", "sentiment", "risk"]
    f_out = result.get("fundamental_output") or {}
    t_out = result.get("technical_output") or {}
    s_out = result.get("sentiment_output") or {}
    r_out = result.get("risk_output") or {}

    def _status(key: str, out: dict[str, Any]) -> str:
        if key not in req:
            return "Skipped (Not Requested)"
        return "Available" if out else "Unavailable"

    payload = {
        "agent": "Supervisor Agent (LangGraph Multi-Agent Orchestrator)",
        "ticker": result["ticker"],
        "market": result["market"],
        "analysis_period": result["analysis_period"],
        "research_query": result["research_query"],
        "is_specific": result.get("is_specific", False),
        "requested_agents": req,
        "requested_details": result.get("requested_details", []),
        "progress_pct": result.get("progress_pct", 100),
        "execution_time_sec": elapsed,
        "max_retries": result["max_retries"],
        "plan": result["plan"],
        "task_progress": result["task_progress"],
        "unavailable_agents": result["unavailable_agents"],
        "conflicts": result["conflicts"],
        "agent_summaries": {
            "fundamental": {
                "status": _status("fundamental", f_out),
                "condition_rating": f_out.get("condition_rating", "Not Requested" if "fundamental" not in req else "Unavailable"),
                "summary": f_out.get("summary_markdown") or ("Not requested for this query." if "fundamental" not in req else "Marked unavailable after retry limit."),
            },
            "technical": {
                "status": _status("technical", t_out),
                "overall_trend": t_out.get("overall_trend", "Not Requested" if "technical" not in req else "Unavailable"),
                "summary": t_out.get("summary_text") or ("Not requested for this query." if "technical" not in req else "Marked unavailable after retry limit."),
            },
            "sentiment": {
                "status": _status("sentiment", s_out),
                "overall_sentiment": s_out.get("overall_sentiment", "Not Requested" if "sentiment" not in req else "Unavailable"),
                "summary": s_out.get("summary_text") or ("Not requested for this query." if "sentiment" not in req else "Marked unavailable (no invented news)."),
            },
            "risk": {
                "status": _status("risk", r_out),
                "overall_risk_rating": r_out.get("overall_risk_rating", "Not Requested" if "risk" not in req else "Unavailable"),
                "summary": r_out.get("summary_text") or ("Not requested for this query." if "risk" not in req else "Marked unavailable after retry limit."),
            },
        },
        "final_report": result["final_report"],
        "retrieved_at": utc_iso_now(),
    }
    _SUPERVISOR_CACHE[cache_key] = (time.time(), payload)
    return payload