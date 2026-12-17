import io
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.utils.fundamental_agent import analyze_fundamentals
from app.utils.news_agent import analyze_news_sentiment
from app.utils.risk_agent import analyze_risk
from app.utils.technical_agent import analyze_technicals


PERIOD_MAP = {
    "1 Month": "1mo",
    "3 Months": "3mo",
    "6 Months": "6mo",
    "1 Year": "1y",
    "5 Years": "5y",
}


class ResearchState(TypedDict, total=False):
    ticker: str
    market: str
    requested_period: str
    yf_period: str
    company_name: Optional[str]
    max_retries: int
    plan: List[Dict[str, str]]
    attempts: Dict[str, int]
    agent_statuses: Dict[str, str]
    durations_sec: Dict[str, float]
    total_duration_sec: float
    errors: Dict[str, Optional[str]]
    progress_log: List[Dict[str, Any]]
    fundamental_result: Optional[Dict[str, Any]]
    technical_result: Optional[Dict[str, Any]]
    news_result: Optional[Dict[str, Any]]
    risk_result: Optional[Dict[str, Any]]
    validation_report: Dict[str, Any]
    conflicts_summary: Dict[str, Any]
    report_ready: bool
    final_status: str
    started_at: str
    completed_at: str


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _normalize_ticker(raw_ticker: str, market: str) -> str:
    t = (raw_ticker or "").strip().upper()
    m = (market or "NSE").strip().upper()
    if m == "NSE" and not t.endswith(".NS") and not t.endswith(".BO"):
        return f"{t}.NS"
    if m == "BSE" and not t.endswith(".BO") and not t.endswith(".NS"):
        return f"{t}.BO"
    if m in ("NASDAQ", "NYSE"):
        return t.replace(".NS", "").replace(".BO", "")
    return t


def _run_agent_with_state(
    state: ResearchState,
    agent_key: str,
    label: str,
    fn: Callable[[], Dict[str, Any]],
) -> Dict[str, Any]:
    """Executes one specialized agent node, tracking attempts and never fabricating data on failure."""
    attempts = dict(state.get("attempts") or {})
    statuses = dict(state.get("agent_statuses") or {})
    durations = dict(state.get("durations_sec") or {})
    errors = dict(state.get("errors") or {})
    log = list(state.get("progress_log") or [])
    max_retries = int(state.get("max_retries", 2))

    current_attempt = attempts.get(agent_key, 0) + 1
    attempts[agent_key] = current_attempt
    t0 = time.perf_counter()

    try:
        res = fn()
        elapsed = round(time.perf_counter() - t0, 2)
        durations[agent_key] = round(durations.get(agent_key, 0.0) + elapsed, 2)
        if not isinstance(res, dict) or not res:
            raise ValueError(f"{label} returned empty output")
        statuses[agent_key] = "Completed"
        errors[agent_key] = None
        log.append({
            "step": label,
            "agent_key": agent_key,
            "attempt": current_attempt,
            "status": "Completed",
            "duration_sec": elapsed,
            "timestamp": _utc_now_iso(),
            "detail": f"Succeeded on attempt {current_attempt} in {elapsed}s.",
        })
        return {
            "attempts": attempts,
            "agent_statuses": statuses,
            "durations_sec": durations,
            "errors": errors,
            "progress_log": log,
            f"{agent_key}_result": res,
        }
    except Exception as exc:
        elapsed = round(time.perf_counter() - t0, 2)
        durations[agent_key] = round(durations.get(agent_key, 0.0) + elapsed, 2)
        err_msg = str(exc)
        errors[agent_key] = err_msg
        if current_attempt <= max_retries:
            statuses[agent_key] = "Retrying"
            log.append({
                "step": label,
                "agent_key": agent_key,
                "attempt": current_attempt,
                "status": "Retrying",
                "duration_sec": elapsed,
                "timestamp": _utc_now_iso(),
                "detail": f"Attempt {current_attempt} failed in {elapsed}s ({err_msg}); retrying.",
            })
        else:
            statuses[agent_key] = "Unavailable"
            log.append({
                "step": label,
                "agent_key": agent_key,
                "attempt": current_attempt,
                "status": "Unavailable",
                "duration_sec": elapsed,
                "timestamp": _utc_now_iso(),
                "detail": f"Marked Unavailable after {current_attempt} attempts ({durations[agent_key]}s total; {err_msg}). No data fabricated.",
            })
        return {
            "attempts": attempts,
            "agent_statuses": statuses,
            "durations_sec": durations,
            "errors": errors,
            "progress_log": log,
            f"{agent_key}_result": None,
        }


def validate_structured_results(
    f_res: Optional[Dict[str, Any]],
    t_res: Optional[Dict[str, Any]],
    n_res: Optional[Dict[str, Any]],
    r_res: Optional[Dict[str, Any]],
    statuses: Dict[str, str],
) -> Dict[str, Any]:
    """Validates each specialized agent's structured output before Excel/PDF generation."""
    checks: List[Dict[str, Any]] = []

    def _check(agent_name: str, key: str, data: Optional[Dict[str, Any]], required_keys: List[str]):
        st = statuses.get(key, "Unavailable")
        if data is None or st == "Unavailable":
            checks.append({
                "agent": agent_name,
                "status": "Unavailable",
                "passed": False,
                "missing_keys": required_keys,
                "note": "Agent output unavailable; omitted honestly without fabrication.",
            })
            return
        missing = [k for k in required_keys if k not in data or data.get(k) is None]
        checks.append({
            "agent": agent_name,
            "status": "Valid" if not missing else "Partial",
            "passed": len(missing) == 0,
            "missing_keys": missing,
            "note": "All required schema fields verified." if not missing else f"Missing fields: {', '.join(missing)}",
        })

    _check("Fundamental Analysis Agent", "fundamental", f_res, ["revenue_earnings", "profitability", "valuation_ratios"])
    _check("Technical Analysis Agent", "technical", t_res, ["moving_averages", "oscillators", "ml_forecast"])
    _check("News and Sentiment Analysis Agent", "news", n_res, ["overall_sentiment", "sentiment_breakdown", "articles"])
    _check("Risk Analysis Agent", "risk", r_res, ["volatility_analysis", "drawdown_and_profit", "alternative_scenarios"])

    unavailable = [c["agent"] for c in checks if c["status"] == "Unavailable"]
    passed_count = sum(1 for c in checks if c["passed"])
    return {
        "validated_at": _utc_now_iso(),
        "total_agents": len(checks),
        "passed_count": passed_count,
        "unavailable_agents": unavailable,
        "all_valid": passed_count == len(checks),
        "checks": checks,
    }


def build_validated_excel_bytes(
    ticker: str,
    company_name: str,
    market: str,
    requested_period: str,
    f_res: Optional[Dict[str, Any]],
    t_res: Optional[Dict[str, Any]],
    n_res: Optional[Dict[str, Any]],
    r_res: Optional[Dict[str, Any]],
    orchestration: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Builds a styled, multi-sheet validated Excel (.xlsx) workbook for all agent outputs."""
    wb = Workbook()
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)

    def _style_header(ws):
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="left", vertical="center")
        ws.column_dimensions["A"].width = 34
        ws.column_dimensions["B"].width = 42
        ws.column_dimensions["C"].width = 28
        ws.column_dimensions["D"].width = 20

    # 1. Summary Sheet
    ws_sum = wb.active
    ws_sum.title = "Summary"
    ws_sum.append(["Field", "Value", "Source / Status", "Duration (sec)"])
    _style_header(ws_sum)
    durations = (orchestration or {}).get("durations_sec", {})
    total_dur = (orchestration or {}).get("total_duration_sec") or round(sum(durations.values()), 2)
    ws_sum.append(["Ticker", ticker, market, "-"])
    ws_sum.append(["Company Name", company_name or ticker, "yfinance / Supervisor", "-"])
    ws_sum.append(["Analysis Period", requested_period, "User Preference", "-"])
    ws_sum.append(["Generated At (UTC)", _utc_now_iso(), "LangGraph Supervisor", f"{total_dur:.2f}s (Total)"])

    statuses = (orchestration or {}).get("agent_statuses", {})
    attempts = (orchestration or {}).get("attempts", {})
    res_map = {"fundamental": f_res, "technical": t_res, "news": n_res, "risk": r_res}
    for key, label in [
        ("fundamental", "Fundamental Analysis Agent"),
        ("technical", "Technical Analysis Agent"),
        ("news", "News and Sentiment Analysis Agent"),
        ("risk", "Risk Analysis Agent"),
    ]:
        dur_str = f"{durations.get(key, 0.0):.2f}s" if key in durations else "-"
        ws_sum.append([
            label,
            statuses.get(key, "Completed" if res_map[key] else "Unavailable"),
            f"Attempts: {attempts.get(key, 1)}",
            dur_str,
        ])

    # 2. Fundamental Sheet
    ws_f = wb.create_sheet("Fundamental")
    ws_f.append(["Metric", "Value", "Category"])
    _style_header(ws_f)
    if f_res:
        ov = f_res.get("company_overview", {})
        pm = f_res.get("profitability") or f_res.get("profitability_margins") or {}
        fr = f_res.get("valuation_ratios") or f_res.get("financial_ratios") or {}
        ds = f_res.get("debt_stability", {})
        ws_f.append(["Current Price", f"{ov.get('currency_symbol', '')}{ov.get('current_price')}", "Overview"])
        ws_f.append(["Health Verdict", f_res.get("verdict") or ov.get("health_verdict"), "Overview"])
        ws_f.append(["YoY Revenue Growth (%)", f_res.get("revenue_earnings", {}).get("yoy_growth_rate") or f_res.get("revenue_earnings", {}).get("yoy_revenue_growth_pct"), "Revenue"])
        ws_f.append(["Operating Margin (%)", pm.get("operating_margin") or pm.get("operating_margin_pct"), "Profitability"])
        ws_f.append(["Net Profit Margin (%)", pm.get("net_profit_margin") or pm.get("net_margin_pct"), "Profitability"])
        ws_f.append(["ROE (%)", pm.get("roe") or pm.get("roe_pct"), "Profitability"])
        ws_f.append(["Debt-to-Equity", ds.get("debt_to_equity"), "Stability"])
        ws_f.append(["Current Ratio", ds.get("current_ratio"), "Stability"])
        ws_f.append(["P/E Ratio", fr.get("pe_ratio"), "Valuation"])
        ws_f.append(["P/B Ratio", fr.get("pb_ratio"), "Valuation"])
    else:
        ws_f.append(["Status", "Unavailable (No fabricated data)", "Fundamental Agent"])

    # 3. Technical Sheet
    ws_t = wb.create_sheet("Technical")
    ws_t.append(["Indicator", "Value", "Signal"])
    _style_header(ws_t)
    if t_res:
        ma = t_res.get("moving_averages", {})
        osc = t_res.get("oscillators", {})
        fc = t_res.get("ml_forecast", {})
        ws_t.append(["SMA 20 / 50 / 200", f"{ma.get('sma_20')} / {ma.get('sma_50')} / {ma.get('sma_200')}", "SMA"])
        ws_t.append(["EMA 12 / 26 / 50", f"{ma.get('ema_12')} / {ma.get('ema_26')} / {ma.get('ema_50')}", "EMA"])
        ws_t.append(["RSI-14", osc.get("rsi_14"), osc.get("rsi_zone")])
        ws_t.append(["MACD Line / Signal", f"{osc.get('macd_line')} / {osc.get('macd_signal')}", osc.get("macd_crossover")])
        ws_t.append(["ML Forecast Horizon", fc.get("horizon_label"), f"{fc.get('predicted_change_pct')}% ({fc.get('trend_verdict')})"])
    else:
        ws_t.append(["Status", "Unavailable (No fabricated data)", "Technical Agent"])

    # 4. News Sentiment Sheet
    ws_n = wb.create_sheet("News_Sentiment")
    ws_n.append(["Metric / Headline", "Value / Sentiment", "Publisher / Date"])
    _style_header(ws_n)
    if n_res:
        sb = n_res.get("sentiment_breakdown", {})
        ws_n.append(["Overall Sentiment", f"{n_res.get('overall_sentiment')} ({n_res.get('sentiment_score')}/100)", "NLP SVC (88.33%)"])
        ws_n.append(["Breakdown (Pos/Neu/Neg)", f"{sb.get('positive', 0)} / {sb.get('neutral', 0)} / {sb.get('negative', 0)}", f"Total: {n_res.get('total_articles', 0)}"])
        ws_n.append(["Conflict Level", n_res.get("conflict_audit", {}).get("conflict_level"), n_res.get("conflict_audit", {}).get("summary")])
        for art in (n_res.get("articles") or [])[:10]:
            ws_n.append([art.get("title"), f"{art.get('sentiment')} ({art.get('confidence')}%)", f"{art.get('publisher')} | {art.get('published_at')}"])
    else:
        ws_n.append(["Status", "Unavailable (No fabricated data)", "News Agent"])

    # 5. Risk Audit Sheet
    ws_r = wb.create_sheet("Risk_Audit")
    ws_r.append(["Risk Metric", "Value", "Details"])
    _style_header(ws_r)
    if r_res:
        va = r_res.get("volatility_analysis", {})
        dp = r_res.get("drawdown_and_profit", {})
        sc = r_res.get("alternative_scenarios", {}).get("summary", {})
        ws_r.append(["Overall Risk Level", r_res.get("overall_risk_level"), f"Beta: {va.get('beta')}"])
        ws_r.append(["20D / 60D / 1Y Volatility (%)", f"{va.get('volatility_20d_pct')}% / {va.get('volatility_60d_pct')}% / {va.get('volatility_1y_pct')}%", "Annualized"])
        ws_r.append(["Max Drawdown (1Y)", f"{dp.get('max_drawdown_pct')}%", f"{dp.get('drawdown_peak_date')} -> {dp.get('drawdown_trough_date')}"])
        ws_r.append(["Max Profit Run-Up (1Y)", f"+{dp.get('max_profit_pct')}%", f"{dp.get('profit_low_date')} -> {dp.get('profit_high_date')}"])
        ws_r.append(["Scenarios (High / Mixed / Low)", f"{sc.get('high', {}).get('change_pct')}% / {sc.get('mixed', {}).get('change_pct')}% / {sc.get('low', {}).get('change_pct')}%", r_res.get("alternative_scenarios", {}).get("horizon_label")])
        ws_r.append(["Cross-Agent Conflicts", r_res.get("cross_agent_conflicts", {}).get("severity"), f"Count: {r_res.get('cross_agent_conflicts', {}).get('conflict_count')}"])
        ws_r.append(["Outdated (>30d) / Missing", f"{r_res.get('data_freshness_audit', {}).get('outdated_count')} / {r_res.get('data_freshness_audit', {}).get('missing_count')}", "30-day threshold"])
    else:
        ws_r.append(["Status", "Unavailable (No fabricated data)", "Risk Agent"])

    # 6. Validation Log Sheet
    ws_v = wb.create_sheet("Validation_Log")
    ws_v.append(["Agent", "Validation Status", "Duration (sec)", "Notes"])
    _style_header(ws_v)
    val_rep = (orchestration or {}).get("validation_report") or validate_structured_results(f_res, t_res, n_res, r_res, statuses)
    key_by_name = {
        "Fundamental Analysis Agent": "fundamental",
        "Technical Analysis Agent": "technical",
        "News and Sentiment Analysis Agent": "news",
        "Risk Analysis Agent": "risk",
    }
    for chk in val_rep.get("checks", []):
        k = key_by_name.get(chk.get("agent"), "")
        dur_str = f"{durations.get(k, 0.0):.2f}s" if k in durations else "-"
        ws_v.append([chk.get("agent"), chk.get("status"), dur_str, chk.get("note")])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


def build_supervisor_graph(agent_overrides: Optional[Dict[str, Callable[..., Dict[str, Any]]]] = None):
    """Builds and compiles the LangGraph Supervisor StateGraph for multi-agent orchestration."""
    overrides = agent_overrides or {}

    def parse_request_node(state: ResearchState) -> Dict[str, Any]:
        market = (state.get("market") or "NSE").upper()
        norm_ticker = _normalize_ticker(state.get("ticker", ""), market)
        req_period = state.get("requested_period") or "6 Months"
        yf_period = PERIOD_MAP.get(req_period, "6mo")
        return {
            "ticker": norm_ticker,
            "market": market,
            "requested_period": req_period,
            "yf_period": yf_period,
            "max_retries": int(state.get("max_retries", 2)),
            "attempts": {"fundamental": 0, "technical": 0, "news": 0, "risk": 0},
            "agent_statuses": {"fundamental": "Pending", "technical": "Pending", "news": "Pending", "risk": "Pending"},
            "durations_sec": {},
            "total_duration_sec": 0.0,
            "errors": {},
            "progress_log": [{
                "step": "Parse Request",
                "agent_key": "supervisor",
                "attempt": 1,
                "status": "Completed",
                "timestamp": _utc_now_iso(),
                "detail": f"Normalized request for {norm_ticker} ({market}, {req_period}).",
            }],
            "started_at": _utc_now_iso(),
            "report_ready": False,
        }

    def planner_node(state: ResearchState) -> Dict[str, Any]:
        plan = [
            {"step": 1, "key": "fundamental", "name": "Fundamental Analysis Agent"},
            {"step": 2, "key": "technical", "name": "Technical Analysis Agent"},
            {"step": 3, "key": "news", "name": "News and Sentiment Analysis Agent"},
            {"step": 4, "key": "risk", "name": "Risk Analysis Agent & Conflict Check"},
            {"step": 5, "key": "validate_excel", "name": "Excel Schema Validation"},
            {"step": 6, "key": "finalize_report", "name": "Final PDF & Synthesis Report"},
        ]
        log = list(state.get("progress_log") or [])
        log.append({
            "step": "Plan Research Steps",
            "agent_key": "supervisor",
            "attempt": 1,
            "status": "Completed",
            "timestamp": _utc_now_iso(),
            "detail": f"Planned {len(plan)} orchestrated steps with max_retries={state.get('max_retries', 2)}.",
        })
        return {"plan": plan, "progress_log": log}

    def fundamental_node(state: ResearchState) -> Dict[str, Any]:
        fn = overrides.get("fundamental") or (lambda: analyze_fundamentals(state["ticker"]))
        return _run_agent_with_state(state, "fundamental", "Fundamental Analysis Agent", fn)

    def technical_node(state: ResearchState) -> Dict[str, Any]:
        fn = overrides.get("technical") or (lambda: analyze_technicals(state["ticker"], period=state.get("yf_period", "1y")))
        return _run_agent_with_state(state, "technical", "Technical Analysis Agent", fn)

    def news_node(state: ResearchState) -> Dict[str, Any]:
        fn = overrides.get("news") or (lambda: analyze_news_sentiment(state["ticker"]))
        return _run_agent_with_state(state, "news", "News and Sentiment Analysis Agent", fn)

    def risk_node(state: ResearchState) -> Dict[str, Any]:
        fn = overrides.get("risk") or (
            lambda: analyze_risk(
                state["ticker"],
                f_res=state.get("fundamental_result") or {},
                t_res=state.get("technical_result") or {},
                n_res=state.get("news_result") or {},
            )
        )
        return _run_agent_with_state(state, "risk", "Risk Analysis Agent", fn)

    def validate_excel_node(state: ResearchState) -> Dict[str, Any]:
        validation = validate_structured_results(
            state.get("fundamental_result"),
            state.get("technical_result"),
            state.get("news_result"),
            state.get("risk_result"),
            state.get("agent_statuses") or {},
        )
        log = list(state.get("progress_log") or [])
        log.append({
            "step": "Validate Structured Results (Excel)",
            "agent_key": "supervisor",
            "attempt": 1,
            "status": "Completed" if validation["all_valid"] else "Completed with Warnings",
            "timestamp": _utc_now_iso(),
            "detail": f"Validated {validation['passed_count']}/{validation['total_agents']} agent schemas for Excel (.xlsx) & PDF.",
        })
        return {"validation_report": validation, "progress_log": log}

    def finalize_report_node(state: ResearchState) -> Dict[str, Any]:
        statuses = state.get("agent_statuses") or {}
        has_unavailable = any(v == "Unavailable" for v in statuses.values())
        final_status = "Completed with Partial Data" if has_unavailable else "Completed"
        r_res = state.get("risk_result") or {}
        conflicts = r_res.get("cross_agent_conflicts") or {"severity": "Low", "conflict_count": 0, "conflicts": []}
        log = list(state.get("progress_log") or [])
        log.append({
            "step": "Trigger Final Report (PDF Ready)",
            "agent_key": "supervisor",
            "attempt": 1,
            "status": final_status,
            "timestamp": _utc_now_iso(),
            "detail": "All required steps finished; final synthesis report and PDF export ready.",
        })
        durations = state.get("durations_sec") or {}
        total_dur = round(sum(durations.values()), 2)
        return {
            "conflicts_summary": conflicts,
            "report_ready": True,
            "final_status": final_status,
            "total_duration_sec": total_dur,
            "completed_at": _utc_now_iso(),
            "progress_log": log,
        }

    def _route_after(agent_key: str, next_node: str):
        def _router(state: ResearchState) -> str:
            st = (state.get("agent_statuses") or {}).get(agent_key)
            return agent_key if st == "Retrying" else next_node
        return _router

    graph = StateGraph(ResearchState)
    graph.add_node("parse_request", parse_request_node)
    graph.add_node("planner", planner_node)
    graph.add_node("fundamental", fundamental_node)
    graph.add_node("technical", technical_node)
    graph.add_node("news", news_node)
    graph.add_node("risk", risk_node)
    graph.add_node("validate_excel", validate_excel_node)
    graph.add_node("finalize_report", finalize_report_node)

    graph.add_edge(START, "parse_request")
    graph.add_edge("parse_request", "planner")
    graph.add_edge("planner", "fundamental")
    graph.add_conditional_edges("fundamental", _route_after("fundamental", "technical"), {"fundamental": "fundamental", "technical": "technical"})
    graph.add_conditional_edges("technical", _route_after("technical", "news"), {"technical": "technical", "news": "news"})
    graph.add_conditional_edges("news", _route_after("news", "risk"), {"news": "news", "risk": "risk"})
    graph.add_conditional_edges("risk", _route_after("risk", "validate_excel"), {"risk": "risk", "validate_excel": "validate_excel"})
    graph.add_edge("validate_excel", "finalize_report")
    graph.add_edge("finalize_report", END)

    return graph.compile()


def run_supervised_research(
    ticker: str,
    market: str = "NSE",
    requested_period: str = "6 Months",
    company_name: Optional[str] = None,
    max_retries: int = 2,
    agent_overrides: Optional[Dict[str, Callable[..., Dict[str, Any]]]] = None,
) -> ResearchState:
    """Runs the compiled LangGraph Supervisor workflow end-to-end."""
    app_graph = build_supervisor_graph(agent_overrides=agent_overrides)
    return app_graph.invoke({
        "ticker": ticker,
        "market": market,
        "requested_period": requested_period,
        "company_name": company_name,
        "max_retries": max_retries,
    })
