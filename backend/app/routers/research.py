import logging
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import SessionLocal, get_db
from app.dependencies import get_current_user
from app.models import ResearchAgentExecution, ResearchReport, ResearchTask, User, UserPreference, utcnow
from app.schemas import AgentConfigUpdate, AgentExecutionOut, AgentType, ResearchCreate, ResearchOut
from app.services.fundamental_analysis import get_fundamental_agent
from app.services.news_sentiment import news_sentiment_service
from app.services.technical_analysis import get_technical_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/research", tags=["Research history"])


def compute_overall_research_status(executions: list[ResearchAgentExecution], current_status: str = "not_started") -> str:
    """Compute aggregate research session status strictly from requested agent executions."""
    if not executions:
        return "not_started"

    statuses = {ex.status for ex in executions}
    all_reports_avail = all(bool(ex.report_available) for ex in executions)

    # 1. One or more selected agents currently actively running -> In Progress
    if statuses & {"running", "in_progress", "processing"}:
        return "in_progress"

    # 2. Every selected agent completed AND every selected agent has a report available -> Completed
    if statuses == {"completed"} and all_reports_avail:
        return "completed"

    # 3. All selected agents failed without a successful report -> Failed
    if statuses == {"failed"} and not any(bool(ex.report_available) for ex in executions):
        return "failed"

    # 4. At least one selected agent completed with an available report while another is pending/failed/no-report -> Partially Completed
    if any(ex.status == "completed" and bool(ex.report_available) for ex in executions):
        return "partially_completed"

    # 5. Any other mixed/partial completed-without-report or failed+pending state
    if ("completed" in statuses) or ("failed" in statuses and "pending" in statuses):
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
    new_status = compute_overall_research_status(execs, task.status)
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
    order_map = {"fundamental": 0, "technical": 1, "news": 2}
    execs = sorted(task.agent_executions or [], key=lambda e: order_map.get(e.agent_type, 99))
    by_type = {e.agent_type: e for e in execs}

    fund = by_type.get("fundamental")
    tech = by_type.get("technical")
    news = by_type.get("news")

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
        requested = [e.agent_type for e in execs]

    return ResearchOut(
        id=task.id,
        company_name=task.company_name,
        ticker=task.ticker,
        market=task.market,
        analysis_period=task.analysis_period,
        forecast_horizon=task.forecast_horizon,
        news_lookback_days=task.news_lookback_days or 30,
        reporting_basis=task.reporting_basis or "annual",
        status=compute_overall_research_status(execs, task.status) if execs else task.status,
        created_at=task.created_at,
        completed_at=task.completed_at,
        report_available=bool(fund_avail or tech_avail or news_avail or task.report is not None),
        requested_agents=requested,
        fundamental_status=fund_status,
        technical_status=tech_status,
        news_status=news_status,
        fundamental_report_available=fund_avail,
        technical_report_available=tech_avail,
        news_report_available=news_avail,
        fundamental_error=fund_err,
        technical_error=tech_err,
        news_error=news_err,
        executions=[
            AgentExecutionOut(
                id=e.id,
                agent_type=e.agent_type,
                status=e.status,
                started_at=e.started_at,
                completed_at=e.completed_at,
                summary=e.summary or "",
                error_message=e.error_message,
                report_available=e.report_available,
            )
            for e in execs
        ],
    )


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


def _background_execute_agents(task_id: str, agent_types: list[str]) -> None:
    db = SessionLocal()
    try:
        for idx, agent_type in enumerate(agent_types):
            next_ag = agent_types[idx + 1] if idx + 1 < len(agent_types) else None
            execute_single_agent(db, task_id, agent_type, next_agent_type=next_ag)
    finally:
        db.close()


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
    requested_agents: list[str] = []
    for a in raw_agents:
        if a not in requested_agents:
            requested_agents.append(a)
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
            .filter(ResearchAgentExecution.task_id == task.id, ResearchAgentExecution.agent_type == requested_agents[0])
            .first()
        )
        if first_exec:
            first_exec.status = "running"
            first_exec.started_at = utcnow()
        task.status = "in_progress"
        db.commit()
        background_tasks.add_task(_background_execute_agents, task.id, requested_agents)
    else:
        for agent_type in requested_agents:
            execute_single_agent(db, task.id, agent_type)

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
        db.commit()
        background_tasks.add_task(_background_execute_agents, task.id, [agent_type])
    else:
        execute_single_agent(db, task.id, agent_type)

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

    exec_rec.status = "pending"
    exec_rec.error_message = None
    exec_rec.completed_at = None
    db.commit()
    refresh_task_aggregate_status(db, task)

    if payload.async_execution:
        exec_rec.status = "running"
        task.status = "in_progress"
        db.commit()
        background_tasks.add_task(_background_execute_agents, task.id, [agent_type])
    else:
        execute_single_agent(db, task.id, agent_type)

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

    pending_agents = [e.agent_type for e in (task.agent_executions or []) if e.status == "pending"]
    if not pending_agents:
        raise HTTPException(409, "No pending agents remain to start in this research session.")

    if async_execution:
        first_rec = (
            db.query(ResearchAgentExecution)
            .filter(ResearchAgentExecution.task_id == task.id, ResearchAgentExecution.agent_type == pending_agents[0])
            .first()
        )
        if first_rec:
            first_rec.status = "running"
            first_rec.started_at = first_rec.started_at or utcnow()
        task.status = "in_progress"
        db.commit()
        background_tasks.add_task(_background_execute_agents, task.id, pending_agents)
    else:
        for agent_type in pending_agents:
            execute_single_agent(db, task.id, agent_type)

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
        db.commit()
        background_tasks.add_task(_background_execute_agents, task.id, [agent_type])
    else:
        execute_single_agent(db, task.id, agent_type)

    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(ResearchTask.id == task.id)
        .first()
    )
    return _serialize_research_task(task)
