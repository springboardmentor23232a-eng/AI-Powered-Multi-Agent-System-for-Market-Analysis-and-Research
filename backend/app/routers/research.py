import logging
import threading
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import SessionLocal, get_db
from app.dependencies import get_current_user
from app.models import ResearchAgentExecution, ResearchReport, ResearchTask, User, UserPreference, utcnow
from app.schemas import AgentConfigUpdate, AgentExecutionOut, AgentType, ResearchCreate, ResearchOut
from app.routers.risk import collect_user_agent_outputs
from app.services.fundamental_analysis import get_fundamental_agent
from app.services.news_sentiment import news_sentiment_service
from app.services.risk_analysis import get_risk_service
from app.services.supervisor_graph import SupervisorGraphService, SupervisorState
from app.services.technical_analysis import get_technical_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/research", tags=["Research history"])

_supervisor_lock = threading.Lock()
_ACTIVE_SUPERVISOR_TASKS: set[str] = set()


def compute_overall_research_status(
    executions: list[ResearchAgentExecution],
    current_status: str = "not_started",
    final_report_failed: bool = False,
) -> str:
    """Compute aggregate research session status strictly from requested agent executions."""
    if not executions:
        return "not_started"

    statuses = {ex.status for ex in executions}
    all_reports_avail = all(bool(ex.report_available) for ex in executions)

    # 1. One or more selected agents currently actively running -> In Progress
    if statuses & {"running", "in_progress", "processing"}:
        return "in_progress"

    # 2. Every selected agent completed AND every selected agent has a report available AND final report succeeded -> Completed
    if statuses == {"completed"} and all_reports_avail:
        return "partially_completed" if final_report_failed else "completed"

    # 3. All selected agents failed or unavailable without a successful report -> Failed
    if statuses <= {"failed", "unavailable"} and not any(bool(ex.report_available) for ex in executions):
        return "failed"

    # 4. At least one selected agent completed with an available report while another is pending/failed/unavailable -> Partially Completed
    if any(ex.status == "completed" and bool(ex.report_available) for ex in executions):
        return "partially_completed"

    # 5. Any other mixed/partial completed-without-report or failed/unavailable+pending state
    if ("completed" in statuses) or (bool(statuses & {"failed", "unavailable"}) and "pending" in statuses):
        return "partially_completed"

    # 6. No selected agent has started or completed -> Not Started
    if statuses == {"pending"}:
        return "not_started"

    return current_status


def refresh_task_aggregate_status(db: Session, task: ResearchTask) -> None:
    """Recompute and persist task.status & task.completed_at from persisted ResearchAgentExecution rows."""
    execs = (
        db.query(ResearchAgentExecution)
        .filter(ResearchAgentExecution.task_id == task.id)
        .all()
    )
    final_failed = bool(task.supervisor_status == "failed" and (task.supervisor_metadata or {}).get("final_report_error"))
    new_status = compute_overall_research_status(execs, task.status, final_report_failed=final_failed)
    statuses = {ex.status for ex in execs}
    has_active = bool({"running", "in_progress", "processing", "pending"} & statuses)
    task.status = new_status
    if new_status in ("completed", "partially_completed", "failed") and not has_active:
        task.completed_at = task.completed_at or utcnow()
    else:
        task.completed_at = None
    db.commit()
    db.refresh(task)


def _serialize_research_task(task: ResearchTask) -> ResearchOut:
    order_map = {"fundamental": 0, "technical": 1, "news": 2, "risk": 3}
    execs = sorted(task.agent_executions or [], key=lambda e: order_map.get(e.agent_type, 99))
    by_type = {e.agent_type: e for e in execs}

    fund = by_type.get("fundamental")
    tech = by_type.get("technical")
    news = by_type.get("news")
    risk = by_type.get("risk")

    # Fallback for unmigrated legacy records
    if not execs and task.report is not None:
        fund_status = task.status
        fund_avail = bool(task.report.report_content is not None and task.status != "failed")
        fund_err = task.report.report_content.get("error") if isinstance(task.report.report_content, dict) and task.status == "failed" else None
        tech_status = "not_requested"
        tech_avail = False
        tech_err = None
        news_status = "not_requested"
        news_avail = False
        news_err = None
        risk_status = "not_requested"
        risk_avail = False
        risk_err = None
        requested = ["fundamental"]
    else:
        fund_status = fund.status if fund else "not_requested"
        fund_avail = bool(fund and fund.report_available)
        fund_err = fund.error_message if fund else None
        tech_status = tech.status if tech else "not_requested"
        tech_avail = bool(tech and tech.report_available)
        tech_err = tech.error_message if tech else None
        news_status = news.status if news else "not_requested"
        news_avail = bool(news and news.report_available)
        news_err = news.error_message if news else None
        risk_status = risk.status if risk else "not_requested"
        risk_avail = bool(risk and risk.report_available)
        risk_err = risk.error_message if risk else None
        requested = [e.agent_type for e in execs]

    sup_meta = task.supervisor_metadata or {}
    final_failed = bool(task.supervisor_status == "failed" and sup_meta.get("final_report_error"))
    computed_status = compute_overall_research_status(execs, task.status, final_report_failed=final_failed) if execs else task.status
    retry_map = dict(sup_meta.get("retry_counts") or {})
    if not retry_map and execs:
        retry_map = {e.agent_type: int(getattr(e, "retry_count", 0) or 0) for e in execs}

    return ResearchOut(
        id=task.id,
        company_name=task.company_name,
        ticker=task.ticker,
        market=task.market,
        analysis_period=task.analysis_period,
        forecast_horizon=task.forecast_horizon,
        news_lookback_days=task.news_lookback_days or 30,
        reporting_basis=task.reporting_basis or "annual",
        status=computed_status,
        created_at=task.created_at,
        completed_at=task.completed_at,
        report_available=bool(fund_avail or tech_avail or news_avail or risk_avail or task.report is not None),
        requested_agents=requested,
        fundamental_status=fund_status,
        technical_status=tech_status,
        news_status=news_status,
        risk_status=risk_status,
        fundamental_report_available=fund_avail,
        technical_report_available=tech_avail,
        news_report_available=news_avail,
        risk_report_available=risk_avail,
        fundamental_error=fund_err,
        technical_error=tech_err,
        news_error=news_err,
        risk_error=risk_err,
        supervisor_status=task.supervisor_status,
        final_report_available=bool(task.supervisor_report is not None and not final_failed),
        execution_plan=list(sup_meta.get("execution_plan") or []),
        retry_counts=retry_map,
        executions=[
            AgentExecutionOut(
                id=e.id,
                agent_type=e.agent_type,
                status=e.status,
                retry_count=int(getattr(e, "retry_count", 0) or 0),
                started_at=e.started_at,
                completed_at=e.completed_at,
                summary=e.summary or "",
                error_message=e.error_message,
                report_available=e.report_available,
            )
            for e in execs
        ],
    )


def _build_agent_summary(agent_type: str, report_data: dict[str, Any], company_name: str, ticker: str) -> tuple[str, str]:
    """Build concise persisted execution summary and limitations text from an agent report."""
    if agent_type == "fundamental":
        assessment = report_data.get("overall_fundamental_assessment", {})
        summary_text = assessment.get("synopsis") or f"Fundamental analysis completed for {company_name} ({ticker})."
        ml_sec = report_data.get("ml_financial_health_classification", {})
        limits_text = ml_sec.get("disclaimer") or "Automated fundamental research report."
        return summary_text, limits_text
    if agent_type == "technical":
        sig = report_data.get("technical_signals", {})
        plain = sig.get("plain_language", {})
        summary_text = plain.get("summary") or sig.get("explanation") or f"Technical analysis completed for {ticker}."
        return summary_text, ""
    if agent_type == "news":
        overview = report_data.get("sentiment_overview", {})
        summary_text = (
            overview.get("executive_summary")
            or f"News & sentiment analysis completed for {company_name} ({ticker})."
        )
        return summary_text, ""
    if agent_type == "risk":
        overall_r = report_data.get("overall_risk_assessment", {})
        score_val = overall_r.get("normalized_risk_score")
        score_str = f" ({score_val:.1f}/100)" if isinstance(score_val, (int, float)) else ""
        summary_text = (
            f"Overall Risk: {overall_r.get('category', 'Insufficient Data')}{score_str}. "
            f"{(report_data.get('missing_or_outdated_info') or {}).get('summary_note', '')}"
        ).strip()
        return summary_text, ""
    return f"{agent_type.title()} analysis completed.", ""


def run_supervised_research(
    task_id: str,
    max_retries: int = 1,
    force_rerun: bool = False,
    simulate_final_report_error: bool = False,
    target_agents: list[str] | None = None,
) -> SupervisorState | None:
    """Coordinate requested research agents through the LangGraph Supervisor and persist state safely."""
    with _supervisor_lock:
        if task_id in _ACTIVE_SUPERVISOR_TASKS:
            return None
        _ACTIVE_SUPERVISOR_TASKS.add(task_id)

    try:
        init_db = SessionLocal()
        try:
            task = (
                init_db.query(ResearchTask)
                .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
                .filter(ResearchTask.id == task_id)
                .first()
            )
            if not task:
                return None

            agent_order = {"fundamental": 0, "technical": 1, "news": 2, "risk": 3}
            execs = sorted(task.agent_executions or [], key=lambda e: agent_order.get(e.agent_type, 99))
            selected_agents = [e.agent_type for e in execs]

            pre_statuses: dict[str, str] = {}
            pre_results: dict[str, Any] = {}
            pre_retries: dict[str, int] = {}
            pre_timestamps: dict[str, dict[str, str | None]] = {}

            for e in execs:
                pre_statuses[e.agent_type] = e.status
                pre_retries[e.agent_type] = int(getattr(e, "retry_count", 0) or 0)
                pre_timestamps[e.agent_type] = {
                    "started_at": e.started_at.isoformat() if e.started_at else None,
                    "completed_at": e.completed_at.isoformat() if e.completed_at else None,
                }
                if e.status == "completed" and isinstance(e.report_content, dict):
                    pre_results[e.agent_type] = e.report_content

            task_snapshot = {
                "task_id": task.id,
                "user_id": task.user_id,
                "company_name": task.company_name,
                "ticker": task.ticker,
                "market": task.market,
                "analysis_period": task.analysis_period,
                "forecast_horizon": task.forecast_horizon,
                "news_lookback_days": task.news_lookback_days or 30,
                "reporting_basis": task.reporting_basis or "annual",
            }
        finally:
            init_db.close()

        def _run_fundamental(st: SupervisorState) -> dict[str, Any]:
            req = st.get("research_request") or {}
            return get_fundamental_agent().run_analysis(
                company_name=st.get("company_name") or st["stock_symbol"],
                ticker=st["stock_symbol"],
                market=st["exchange"],
                analysis_period=req.get("analysis_period") or "1 Year",
                reporting_basis=req.get("reporting_basis") or "annual",
            )

        def _run_technical(st: SupervisorState) -> dict[str, Any]:
            req = st.get("research_request") or {}
            return get_technical_service().analyze_stock(
                ticker=st["stock_symbol"],
                market=st["exchange"],
                period=req.get("analysis_period") or "1 Year",
                forecast_horizon=req.get("forecast_horizon"),
            )

        def _run_news(st: SupervisorState) -> dict[str, Any]:
            req = st.get("research_request") or {}
            return news_sentiment_service.analyze_stock(
                ticker=st["stock_symbol"],
                market=st["exchange"],
                days_back=req.get("news_lookback_days") or 30,
            )

        def _run_risk(st: SupervisorState) -> dict[str, Any]:
            req = st.get("research_request") or {}
            ag_res = st.get("agent_results") or {}
            ag_st = st.get("agent_statuses") or {}
            ag_ts = st.get("agent_timestamps") or {}
            ag_err = st.get("agent_errors") or {}

            def _meta(ag: str) -> dict[str, Any]:
                return {
                    "status": ag_st.get(ag, "not_requested"),
                    "completed_at": (ag_ts.get(ag) or {}).get("completed_at"),
                    "error_message": ag_err.get(ag),
                    "task_id": st.get("research_session_id"),
                }

            return get_risk_service().analyze_stock(
                ticker=st["stock_symbol"],
                market=st["exchange"],
                period=req.get("analysis_period") or "1 Year",
                fundamental_report=ag_res.get("fundamental") if ag_st.get("fundamental") == "completed" else None,
                fundamental_meta=_meta("fundamental"),
                technical_report=ag_res.get("technical") if ag_st.get("technical") == "completed" else None,
                technical_meta=_meta("technical"),
                news_report=ag_res.get("news") if ag_st.get("news") == "completed" else None,
                news_meta=_meta("news"),
                research_task_id=st.get("research_session_id"),
            )

        def _status_callback(agent_type: str, new_status: str, payload: dict[str, Any]) -> None:
            s_db = SessionLocal()
            try:
                t_rec = s_db.query(ResearchTask).filter(ResearchTask.id == task_id).first()
                ex_rec = (
                    s_db.query(ResearchAgentExecution)
                    .filter(ResearchAgentExecution.task_id == task_id, ResearchAgentExecution.agent_type == agent_type)
                    .first()
                )
                if not t_rec or not ex_rec:
                    return

                ex_rec.status = new_status
                if "retry_count" in payload:
                    ex_rec.retry_count = int(payload["retry_count"])

                if new_status == "running":
                    ex_rec.started_at = ex_rec.started_at or utcnow()
                    ex_rec.completed_at = None
                    ex_rec.error_message = None
                elif new_status == "pending":
                    ex_rec.error_message = None
                    ex_rec.completed_at = None
                elif new_status == "completed":
                    rep = payload["report_content"]
                    sum_txt, lim_txt = _build_agent_summary(agent_type, rep, t_rec.company_name, t_rec.ticker)
                    ex_rec.completed_at = utcnow()
                    ex_rec.summary = sum_txt
                    ex_rec.report_content = rep
                    ex_rec.error_message = None
                    if agent_type == "fundamental":
                        legacy_rep = s_db.query(ResearchReport).filter(ResearchReport.task_id == t_rec.id).first()
                        if legacy_rep is None:
                            s_db.add(ResearchReport(
                                task_id=t_rec.id,
                                summary=sum_txt,
                                report_content=rep,
                                limitations=lim_txt,
                            ))
                        else:
                            legacy_rep.summary = sum_txt
                            legacy_rep.report_content = rep
                            legacy_rep.limitations = lim_txt
                elif new_status in {"failed", "unavailable"}:
                    err_msg = str(payload.get("error_message") or f"{agent_type.title()} analysis {new_status}.")
                    ex_rec.completed_at = utcnow()
                    ex_rec.error_message = err_msg
                    ex_rec.summary = f"{agent_type.title()} analysis {new_status}."
                    if agent_type == "fundamental" and new_status == "failed":
                        legacy_rep = s_db.query(ResearchReport).filter(ResearchReport.task_id == t_rec.id).first()
                        if legacy_rep is None:
                            s_db.add(ResearchReport(
                                task_id=t_rec.id,
                                summary=f"Analysis failed: {err_msg}",
                                report_content={
                                    "error": err_msg,
                                    "ticker": t_rec.ticker,
                                    "company_name": t_rec.company_name,
                                    "market": t_rec.market,
                                    "status": "failed",
                                },
                                limitations="Financial statements unavailable from dataset and market provider.",
                            ))

                s_db.commit()
                refresh_task_aggregate_status(s_db, t_rec)
            finally:
                s_db.close()

        def _trace_callback(final_state: SupervisorState) -> None:
            s_db = SessionLocal()
            try:
                t_rec = s_db.query(ResearchTask).filter(ResearchTask.id == task_id).first()
                if not t_rec:
                    return
                t_rec.supervisor_status = final_state.get("final_report_status")
                t_rec.supervisor_report = final_state.get("final_report")
                t_rec.supervisor_metadata = {
                    "execution_plan": final_state.get("execution_plan") or [],
                    "retry_counts": final_state.get("retry_counts") or {},
                    "missing_information": final_state.get("missing_information") or [],
                    "conflict_findings": final_state.get("conflict_findings") or {},
                    "validation_results": final_state.get("validation_results") or {},
                    "execution_log": final_state.get("execution_log") or [],
                    "final_report_error": final_state.get("final_report_error"),
                    "request_error": final_state.get("request_error"),
                }
                s_db.commit()
                refresh_task_aggregate_status(s_db, t_rec)
            finally:
                s_db.close()

        supervisor = SupervisorGraphService(
            agent_runners={
                "fundamental": _run_fundamental,
                "technical": _run_technical,
                "news": _run_news,
                "risk": _run_risk,
            },
            status_callback=_status_callback,
            trace_callback=_trace_callback,
        )

        initial_state: SupervisorState = {
            "research_session_id": task_snapshot["task_id"],
            "user_id": task_snapshot["user_id"],
            "stock_symbol": task_snapshot["ticker"],
            "company_name": task_snapshot["company_name"],
            "exchange": task_snapshot["market"],
            "selected_agents": selected_agents,
            "agent_statuses": pre_statuses,
            "agent_results": pre_results,
            "retry_counts": pre_retries,
            "agent_timestamps": pre_timestamps,
            "max_retries": max_retries,
            "simulate_final_report_error": simulate_final_report_error,
            "research_request": {
                "analysis_period": task_snapshot["analysis_period"],
                "forecast_horizon": task_snapshot["forecast_horizon"],
                "news_lookback_days": task_snapshot["news_lookback_days"],
                "reporting_basis": task_snapshot["reporting_basis"],
                "force_rerun": force_rerun,
                "target_agents": target_agents,
            },
        }
        return supervisor.run(initial_state)
    finally:
        with _supervisor_lock:
            _ACTIVE_SUPERVISOR_TASKS.discard(task_id)


def execute_single_agent(db: Session, task_id: str, agent_type: str, next_agent_type: str | None = None) -> None:
    """Execute one agent independently, persist its report/error, and recompute overall session status."""
    task = db.query(ResearchTask).filter(ResearchTask.id == task_id).first()
    exec_rec = (
        db.query(ResearchAgentExecution)
        .filter(ResearchAgentExecution.task_id == task_id, ResearchAgentExecution.agent_type == agent_type)
        .first()
    )
    if not task or not exec_rec:
        return

    exec_rec.status = "running"
    exec_rec.started_at = exec_rec.started_at or utcnow()
    exec_rec.completed_at = None
    exec_rec.error_message = None
    db.commit()

    refresh_task_aggregate_status(db, task)

    try:
        if agent_type == "fundamental":
            agent = get_fundamental_agent()
            report_data = agent.run_analysis(
                company_name=task.company_name,
                ticker=task.ticker,
                market=task.market,
                analysis_period=task.analysis_period,
                reporting_basis=task.reporting_basis or "annual",
            )
            assessment = report_data.get("overall_fundamental_assessment", {})
            summary_text = assessment.get("synopsis") or f"Fundamental analysis completed for {task.company_name} ({task.ticker})."
            ml_sec = report_data.get("ml_financial_health_classification", {})
            limits_text = ml_sec.get("disclaimer") or "Automated fundamental research report."

            # Keep legacy ResearchReport synced for Fundamental analysis without clobbering Technical
            legacy_rep = db.query(ResearchReport).filter(ResearchReport.task_id == task.id).first()
            if legacy_rep is None:
                db.add(
                    ResearchReport(
                        task_id=task.id,
                        summary=summary_text,
                        report_content=report_data,
                        limitations=limits_text,
                    )
                )
            else:
                legacy_rep.summary = summary_text
                legacy_rep.report_content = report_data
                legacy_rep.limitations = limits_text
        elif agent_type == "technical":
            tech_service = get_technical_service()
            report_data = tech_service.analyze_stock(
                ticker=task.ticker,
                market=task.market,
                period=task.analysis_period,
                forecast_horizon=task.forecast_horizon,
            )
            sig = report_data.get("technical_signals", {})
            plain = sig.get("plain_language", {})
            summary_text = plain.get("summary") or sig.get("explanation") or f"Technical analysis completed for {task.ticker}."
        elif agent_type == "news":
            report_data = news_sentiment_service.analyze_stock(
                ticker=task.ticker,
                market=task.market,
                days_back=task.news_lookback_days or 30,
            )
            overview = report_data.get("sentiment_overview", {})
            summary_text = (
                overview.get("executive_summary")
                or f"News & sentiment analysis completed for {task.company_name} ({task.ticker})."
            )
        elif agent_type == "risk":
            reports, meta_map, _ = collect_user_agent_outputs(
                db=db,
                user_id=task.user_id,
                ticker=task.ticker,
                market=task.market,
                task_id=task.id,
            )
            risk_service = get_risk_service()
            report_data = risk_service.analyze_stock(
                ticker=task.ticker,
                market=task.market,
                period=task.analysis_period,
                fundamental_report=reports["fundamental"],
                fundamental_meta=meta_map["fundamental"],
                technical_report=reports["technical"],
                technical_meta=meta_map["technical"],
                news_report=reports["news"],
                news_meta=meta_map["news"],
                research_task_id=task.id,
            )
            overall_r = report_data.get("overall_risk_assessment", {})
            score_val = overall_r.get("normalized_risk_score")
            score_str = f" ({score_val:.1f}/100)" if isinstance(score_val, (int, float)) else ""
            summary_text = (
                f"Overall Risk: {overall_r.get('category', 'Insufficient Data')}{score_str}. "
                f"{(report_data.get('missing_or_outdated_info') or {}).get('summary_note', '')}"
            ).strip()
        else:
            raise ValueError(f"Unsupported agent type: {agent_type}")

        exec_rec.status = "completed"
        exec_rec.completed_at = utcnow()
        exec_rec.summary = summary_text
        exec_rec.report_content = report_data
        exec_rec.error_message = None
        db.commit()

    except (ValueError, LookupError) as known_err:
        logger.warning("Research agent %s failed cleanly for %s: %s", agent_type, task.ticker, known_err)
        exec_rec.status = "failed"
        exec_rec.completed_at = utcnow()
        exec_rec.error_message = str(known_err)
        exec_rec.summary = f"{agent_type.title()} analysis failed."
        if agent_type == "fundamental":
            legacy_rep = db.query(ResearchReport).filter(ResearchReport.task_id == task.id).first()
            if legacy_rep is None:
                db.add(
                    ResearchReport(
                        task_id=task.id,
                        summary=f"Analysis failed: {known_err}",
                        report_content={
                            "error": str(known_err),
                            "ticker": task.ticker,
                            "company_name": task.company_name,
                            "market": task.market,
                            "status": "failed",
                        },
                        limitations="Financial statements unavailable from dataset and market provider.",
                    )
                )
        db.commit()

    except Exception as exc:
        logger.error("Unexpected failure in %s agent for %s: %s", agent_type, task.ticker, exc, exc_info=True)
        exec_rec.status = "failed"
        exec_rec.completed_at = utcnow()
        exec_rec.error_message = f"{agent_type.title()} analysis encountered an error ({type(exc).__name__})."
        exec_rec.summary = f"{agent_type.title()} analysis failed."
        db.commit()

    if next_agent_type:
        next_rec = (
            db.query(ResearchAgentExecution)
            .filter(
                ResearchAgentExecution.task_id == task_id,
                ResearchAgentExecution.agent_type == next_agent_type,
                ResearchAgentExecution.status == "pending",
            )
            .first()
        )
        if next_rec:
            next_rec.status = "running"
            next_rec.started_at = next_rec.started_at or utcnow()
            db.commit()

    refresh_task_aggregate_status(db, task)


def _background_execute_agents(task_id: str, agent_types: list[str] | None = None) -> None:
    """Background entry point delegating task execution to the LangGraph Supervisor."""
    run_supervised_research(task_id, target_agents=agent_types)


@router.post("", response_model=ResearchOut, status_code=201)
@router.post("/start", response_model=ResearchOut, status_code=201)
def create_research(
    payload: ResearchCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    preference = db.query(UserPreference).filter_by(user_id=user.id).first()
    market = payload.market or (preference.default_market if preference else "NASDAQ")
    analysis_period = payload.analysis_period or (preference.default_analysis_period if preference else "1 Year")

    # Default omitted agents to ["fundamental"] to preserve existing Module 3 API callers cleanly
    raw_agents = payload.agents if payload.agents is not None else ["fundamental"]
    agent_order = {"fundamental": 0, "technical": 1, "news": 2, "risk": 3}
    requested_agents: list[str] = []
    for a in raw_agents:
        if a not in requested_agents:
            requested_agents.append(a)
    requested_agents.sort(key=lambda a: agent_order.get(a, 99))
    if not requested_agents:
        raise HTTPException(422, "Select at least one research agent to run.")

    clean_ticker = payload.ticker.strip().upper()
    clean_company = payload.company_name.strip()

    task = ResearchTask(
        user_id=user.id,
        company_name=clean_company,
        ticker=clean_ticker,
        market=market,
        analysis_period=analysis_period,
        forecast_horizon=payload.forecast_horizon,
        news_lookback_days=payload.news_lookback_days,
        reporting_basis=payload.reporting_basis,
        status="not_started",
    )
    db.add(task)
    db.flush()

    for agent_type in requested_agents:
        db.add(
            ResearchAgentExecution(
                task_id=task.id,
                user_id=user.id,
                agent_type=agent_type,
                status="pending",
            )
        )
    db.commit()
    db.refresh(task)

    if payload.defer_execution:
        pass
    elif payload.async_execution:
        first_exec = (
            db.query(ResearchAgentExecution)
            .filter(
                ResearchAgentExecution.task_id == task.id,
                ResearchAgentExecution.agent_type == requested_agents[0],
            )
            .first()
        )
        if first_exec:
            first_exec.status = "running"
            first_exec.started_at = utcnow()
        task.status = "in_progress"
        task.supervisor_status = "running"
        db.commit()
        background_tasks.add_task(_background_execute_agents, task.id, requested_agents)
    else:
        run_supervised_research(task.id)
        db.expire_all()

    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task.id)
        .first()
    )
    return _serialize_research_task(task)


@router.get("/history", response_model=list[ResearchOut])
def history(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tasks = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.user_id == user.id)
        .order_by(ResearchTask.created_at.desc())
        .all()
    )
    return [_serialize_research_task(t) for t in tasks]


@router.get("/{task_id}", response_model=ResearchOut)
def get_task(task_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task_id, ResearchTask.user_id == user.id)
        .first()
    )
    if not task:
        raise HTTPException(404, "Research task not found.")
    return _serialize_research_task(task)


@router.get("/{task_id}/report")
def get_report(
    task_id: str,
    agent_type: AgentType | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task_id, ResearchTask.user_id == user.id)
        .first()
    )
    if not task:
        raise HTTPException(404, "Research task not found.")

    by_type = {e.agent_type: e for e in (task.agent_executions or [])}

    if agent_type is not None:
        return _resolve_agent_report(task, by_type, agent_type)

    # Backward-compatible default: return Fundamental if available, else Technical, else News
    if "fundamental" in by_type and by_type["fundamental"].report_content is not None:
        return by_type["fundamental"].report_content
    if task.report is not None:
        return task.report.report_content
    if "technical" in by_type and by_type["technical"].report_content is not None:
        return by_type["technical"].report_content
    if "news" in by_type and by_type["news"].report_content is not None:
        return by_type["news"].report_content
    if "risk" in by_type and by_type["risk"].report_content is not None:
        return by_type["risk"].report_content
    raise HTTPException(404, "A report is not available yet for this task.")


@router.get("/{task_id}/report/{agent_type}")
def get_agent_report(
    task_id: str,
    agent_type: AgentType,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task_id, ResearchTask.user_id == user.id)
        .first()
    )
    if not task:
        raise HTTPException(404, "Research task not found.")

    by_type = {e.agent_type: e for e in (task.agent_executions or [])}
    return _resolve_agent_report(task, by_type, agent_type)


def _resolve_agent_report(task: ResearchTask, by_type: dict[str, ResearchAgentExecution], agent_type: str):
    exec_rec = by_type.get(agent_type)
    if exec_rec is not None:
        if exec_rec.status != "completed" or exec_rec.report_content is None:
            raise HTTPException(
                404,
                exec_rec.error_message or f"{agent_type.title()} report is not available ({exec_rec.status}).",
            )
        return exec_rec.report_content

    # Legacy fallback strictly for older Fundamental-only rows
    if agent_type == "fundamental" and task.report is not None and task.status != "failed":
        return task.report.report_content

    raise HTTPException(404, f"{agent_type.title()} analysis was not run for this research session.")


@router.post("/{task_id}/agents/{agent_type}", response_model=ResearchOut)
def start_unrequested_agent(
    task_id: str,
    agent_type: AgentType,
    background_tasks: BackgroundTasks,
    async_execution: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Run an agent that was previously not_requested inside an existing research session."""
    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task_id, ResearchTask.user_id == user.id)
        .first()
    )
    if not task:
        raise HTTPException(404, "Research session not found.")

    existing = next((e for e in (task.agent_executions or []) if e.agent_type == agent_type), None)
    if existing is not None:
        if existing.status in ("running", "in_progress"):
            raise HTTPException(409, f"{agent_type.title()} analysis is already running.")
        if existing.status == "completed":
            raise HTTPException(409, f"{agent_type.title()} analysis has already completed.")
        existing.status = "pending"
        existing.error_message = None
        existing.completed_at = None
    else:
        # Preserve legacy fundamental report execution row if task came from pre-multi-agent schema
        if not task.agent_executions and task.report is not None and agent_type != "fundamental":
            db.add(
                ResearchAgentExecution(
                    task_id=task.id,
                    user_id=user.id,
                    agent_type="fundamental",
                    status="failed" if task.status == "failed" else "completed",
                    summary=task.report.summary or "",
                    report_content=task.report.report_content if task.status != "failed" else None,
                    completed_at=task.completed_at,
                )
            )
        db.add(
            ResearchAgentExecution(
                task_id=task.id,
                user_id=user.id,
                agent_type=agent_type,
                status="pending",
            )
        )

    db.commit()
    refresh_task_aggregate_status(db, task)

    if async_execution:
        queued_rec = (
            db.query(ResearchAgentExecution)
            .filter(ResearchAgentExecution.task_id == task.id, ResearchAgentExecution.agent_type == agent_type)
            .first()
        )
        if queued_rec:
            queued_rec.status = "running"
            queued_rec.started_at = queued_rec.started_at or utcnow()
        task.status = "in_progress"
        task.supervisor_status = "running"
        db.commit()
        background_tasks.add_task(_background_execute_agents, task.id, [agent_type])
    else:
        run_supervised_research(task.id, target_agents=[agent_type])
        db.expire_all()

    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task.id)
        .first()
    )
    return _serialize_research_task(task)


@router.patch("/{task_id}/config/{agent_type}", response_model=ResearchOut)
def update_agent_config_and_rerun(
    task_id: str,
    agent_type: AgentType,
    payload: AgentConfigUpdate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Update agent-specific configuration from a report page and recalculate ONLY that agent cleanly."""
    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task_id, ResearchTask.user_id == user.id)
        .first()
    )
    if not task:
        raise HTTPException(404, "Research session not found.")

    exec_rec = next((e for e in (task.agent_executions or []) if e.agent_type == agent_type), None)
    if exec_rec is None:
        raise HTTPException(404, f"{agent_type.title()} agent is not part of this research session.")
    if exec_rec.status in ("running", "in_progress"):
        raise HTTPException(409, f"{agent_type.title()} analysis is currently running.")

    if agent_type == "fundamental" and payload.reporting_basis is not None:
        task.reporting_basis = payload.reporting_basis
    elif agent_type == "technical":
        if payload.analysis_period is not None:
            task.analysis_period = payload.analysis_period
        if "forecast_horizon" in payload.model_fields_set:
            task.forecast_horizon = payload.forecast_horizon
    elif agent_type == "news" and payload.news_lookback_days is not None:
        task.news_lookback_days = payload.news_lookback_days
    elif agent_type == "risk" and payload.analysis_period is not None:
        task.analysis_period = payload.analysis_period

    exec_rec.status = "pending"
    exec_rec.error_message = None
    exec_rec.completed_at = None
    db.commit()
    refresh_task_aggregate_status(db, task)

    if payload.async_execution:
        exec_rec.status = "running"
        task.status = "in_progress"
        task.supervisor_status = "running"
        db.commit()
        background_tasks.add_task(_background_execute_agents, task.id, [agent_type])
    else:
        run_supervised_research(task.id, target_agents=[agent_type])
        db.expire_all()

    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task.id)
        .first()
    )
    return _serialize_research_task(task)


@router.post("/{task_id}/run", response_model=ResearchOut)
def run_pending_research(
    task_id: str,
    background_tasks: BackgroundTasks,
    async_execution: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Execute requested pending agents on a Not Started research task."""
    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task_id, ResearchTask.user_id == user.id)
        .first()
    )
    if not task:
        raise HTTPException(404, "Research session not found.")

    agent_order = {"fundamental": 0, "technical": 1, "news": 2, "risk": 3}
    pending_agents = sorted(
        [e.agent_type for e in (task.agent_executions or []) if e.status == "pending"],
        key=lambda a: agent_order.get(a, 99),
    )
    if not pending_agents:
        raise HTTPException(409, "No pending agents remain to start in this research session.")

    if async_execution:
        for rec in (task.agent_executions or []):
            if rec.status == "pending" and rec.agent_type != "risk":
                rec.status = "running"
                rec.started_at = rec.started_at or utcnow()
        task.status = "in_progress"
        task.supervisor_status = "running"
        db.commit()
        background_tasks.add_task(_background_execute_agents, task.id, pending_agents)
    else:
        run_supervised_research(task.id)
        db.expire_all()

    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task.id)
        .first()
    )
    return _serialize_research_task(task)


@router.post("/{task_id}/retry/{agent_type}", response_model=ResearchOut)
def retry_failed_agent(
    task_id: str,
    agent_type: AgentType,
    background_tasks: BackgroundTasks,
    async_execution: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Retry a failed (or pending) agent independently without rerunning or overwriting the other agent's report."""
    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions))
        .filter(ResearchTask.id == task_id, ResearchTask.user_id == user.id)
        .first()
    )
    if not task:
        raise HTTPException(404, "Research session not found.")

    exec_rec = next((e for e in (task.agent_executions or []) if e.agent_type == agent_type), None)
    if exec_rec is None:
        raise HTTPException(404, f"{agent_type.title()} agent was not requested in this research session.")
    if exec_rec.status in ("running", "in_progress"):
        raise HTTPException(409, f"{agent_type.title()} analysis is already running.")
    if exec_rec.status == "completed":
        raise HTTPException(400, f"{agent_type.title()} analysis has already completed successfully.")

    exec_rec.status = "pending"
    exec_rec.error_message = None
    exec_rec.completed_at = None
    db.commit()
    refresh_task_aggregate_status(db, task)

    if async_execution:
        exec_rec.status = "running"
        exec_rec.started_at = exec_rec.started_at or utcnow()
        task.status = "in_progress"
        task.supervisor_status = "running"
        db.commit()
        background_tasks.add_task(_background_execute_agents, task.id, [agent_type])
    else:
        run_supervised_research(task.id, target_agents=[agent_type])
        db.expire_all()

    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task.id)
        .first()
    )
    return _serialize_research_task(task)


@router.get("/{task_id}/supervisor")
def get_supervisor_status(task_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Return LangGraph Supervisor orchestration plan, per-agent statuses, retry counts, and execution trace."""
    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task_id, ResearchTask.user_id == user.id)
        .first()
    )
    if not task:
        raise HTTPException(404, "Research session not found.")

    serialized = _serialize_research_task(task)
    sup_meta = task.supervisor_metadata or {}
    return {
        "research_session_id": task.id,
        "ticker": task.ticker,
        "company_name": task.company_name,
        "market": task.market,
        "overall_status": serialized.status,
        "supervisor_status": task.supervisor_status or serialized.status,
        "execution_plan": serialized.execution_plan,
        "requested_agents": serialized.requested_agents,
        "agent_statuses": {
            "fundamental": serialized.fundamental_status,
            "technical": serialized.technical_status,
            "news": serialized.news_status,
            "risk": serialized.risk_status,
        },
        "retry_counts": serialized.retry_counts,
        "validation_results": sup_meta.get("validation_results") or {},
        "missing_information": sup_meta.get("missing_information") or [],
        "conflict_findings": sup_meta.get("conflict_findings") or {},
        "execution_trace": sup_meta.get("execution_log") or [],
        "final_report_available": serialized.final_report_available,
        "final_report_error": sup_meta.get("final_report_error") or sup_meta.get("request_error"),
    }


@router.get("/{task_id}/final-report")
def get_final_report(task_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Return the consolidated 9-section LangGraph Final Research Report for this session."""
    task = (
        db.query(ResearchTask)
        .filter(ResearchTask.id == task_id, ResearchTask.user_id == user.id)
        .first()
    )
    if not task:
        raise HTTPException(404, "Research session not found.")

    sup_meta = task.supervisor_metadata or {}
    if task.supervisor_report is None:
        detail = sup_meta.get("final_report_error") or "Consolidated final research report is not available yet for this session."
        raise HTTPException(404, detail)
    return task.supervisor_report


@router.post("/{task_id}/supervisor/run", response_model=ResearchOut)
def trigger_supervisor_workflow(
    task_id: str,
    background_tasks: BackgroundTasks,
    async_execution: bool = Query(default=False),
    force_rerun: bool = Query(default=False),
    max_retries: int = Query(default=1, ge=0, le=3),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Run or resume the LangGraph Supervisor workflow for an existing research session."""
    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task_id, ResearchTask.user_id == user.id)
        .first()
    )
    if not task:
        raise HTTPException(404, "Research session not found.")

    with _supervisor_lock:
        if task_id in _ACTIVE_SUPERVISOR_TASKS:
            raise HTTPException(409, "Supervisor workflow is already running for this research session.")

    if async_execution:
        for rec in (task.agent_executions or []):
            if (force_rerun or rec.status == "pending") and rec.agent_type != "risk":
                rec.status = "running"
                rec.started_at = rec.started_at or utcnow()
        task.status = "in_progress"
        task.supervisor_status = "running"
        db.commit()
        background_tasks.add_task(run_supervised_research, task.id, max_retries, force_rerun)
    else:
        run_supervised_research(task.id, max_retries=max_retries, force_rerun=force_rerun)
        db.expire_all()

    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task.id)
        .first()
    )
    return _serialize_research_task(task)
