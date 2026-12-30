"""Multi-agent stock research workflow endpoints."""

import logging
import threading
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session, joinedload

from app.agents.supervisor import execute_research_workflow
from app.database import get_db, SessionLocal
from app.models.research import ResearchTask

# Module-level session factory used by background threads.
# Tests override this via monkeypatch to inject a test session factory,
# so background persist calls write to the same DB the test inspects.
_bg_session_factory = SessionLocal
from app.models.user import User
from app.schemas.agent import SourceReference
from app.schemas.research import (
    AgentExecutionSummary,
    ResearchCreateRequest,
    ResearchHistoryItem,
    ResearchHistoryResponse,
    ResearchReportSummary,
    ResearchTaskResponse,
    ResearchTaskStatusResponse,
)
from app.services.report_service import persist_research_execution
from app.services.stock_service import normalize_ticker
from app.utils.security import get_current_user, redact_sensitive_text

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/research", tags=["Research"])


def _serialize_task(task: ResearchTask) -> ResearchTaskResponse:
    return ResearchTaskResponse(
        task_id=task.task_id,
        user_id=task.user_id,
        ticker=task.ticker,
        market=task.market,
        requested_period=task.requested_period,
        status=task.status,
        error_message=task.error_message,
        created_at=task.created_at,
        completed_at=task.completed_at,
        agent_results=[AgentExecutionSummary.model_validate(a) for a in task.agent_results],
        source_documents=[
            SourceReference(
                source_type=s.source_type,
                title=s.title,
                source_url=s.source_url,
                published_at=s.published_at.isoformat() if s.published_at else None,
                retrieved_at=s.retrieved_at.isoformat(),
                content_hash=s.content_hash,
            )
            for s in task.source_documents
        ],
        report=ResearchReportSummary.model_validate(task.report) if task.report else None,
    )


@router.post("", response_model=ResearchTaskResponse, status_code=status.HTTP_201_CREATED)
async def create_research_task(
    payload: ResearchCreateRequest,
    async_mode: bool = Query(default=False, alias="async"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Execute the LangGraph multi-agent research workflow and persist results.

    When ``async=true`` is passed the task is submitted immediately with
    HTTP 202 and the workflow runs in a background thread.  Clients should
    poll ``GET /api/research/{task_id}/status`` until status is no longer
    ``"running"``, then fetch the full result via
    ``GET /api/research/{task_id}``.

    When ``async=false`` (the default) the endpoint blocks until the workflow
    completes and returns HTTP 201 with the full result.  This preserves
    backward compatibility for fast LLM providers and existing test suites.
    """
    try:
        normalized = normalize_ticker(payload.ticker, payload.market)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    task = ResearchTask(
        user_id=current_user.user_id,
        ticker=normalized,
        market=payload.market,
        requested_period=payload.period,
        status="running",
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    if async_mode:
        # Fire-and-forget: run workflow in a background thread and return 202 immediately.
        task_id = task.task_id

        def _background_run(tid: str, ticker: str, market: str, period: str) -> None:
            bg_db: Session = _bg_session_factory()
            try:
                final_state = execute_research_workflow(ticker, market, period)
            except Exception as exc:
                logger.exception(
                    "Background LangGraph workflow failed for %s: %s",
                    ticker,
                    redact_sensitive_text(str(exc)),
                )
                final_state = {
                    "workflow_status": "failed",
                    "fatal_error": f"Workflow execution failed: {redact_sensitive_text(str(exc))}",
                    "agent_outputs": {},
                    "agent_errors": {},
                    "sources": [],
                    "report": None,
                }
            try:
                bg_task = bg_db.query(ResearchTask).filter(ResearchTask.task_id == tid).first()
                if bg_task is not None:
                    persist_research_execution(bg_db, bg_task, final_state)
            except Exception:
                logger.exception("Failed to persist background research result for task %s", tid)
            finally:
                bg_db.close()

        thread = threading.Thread(
            target=_background_run,
            args=(task_id, normalized, payload.market, payload.period),
            daemon=True,
            name=f"research-{task_id}",
        )
        thread.start()

        # Return immediately with status="running" and HTTP 202.
        from fastapi.responses import JSONResponse

        loaded_task = (
            db.query(ResearchTask)
            .options(
                joinedload(ResearchTask.agent_results),
                joinedload(ResearchTask.source_documents),
                joinedload(ResearchTask.report),
            )
            .filter(ResearchTask.task_id == task_id)
            .first()
        )
        return JSONResponse(
            content=_serialize_task(loaded_task).model_dump(mode="json"),
            status_code=status.HTTP_202_ACCEPTED,
        )

    # Synchronous path (default): block until workflow completes, return 201.
    try:
        final_state = await run_in_threadpool(
            execute_research_workflow,
            normalized,
            payload.market,
            payload.period,
        )
    except Exception as exc:
        logger.exception("LangGraph research workflow failed unexpectedly for %s: %s", normalized, redact_sensitive_text(str(exc)))
        final_state = {
            "workflow_status": "failed",
            "fatal_error": f"Workflow execution failed: {redact_sensitive_text(str(exc))}",
            "agent_outputs": {},
            "agent_errors": {},
            "sources": [],
            "report": None,
        }

    persist_research_execution(db, task, final_state)

    loaded_task = (
        db.query(ResearchTask)
        .options(
            joinedload(ResearchTask.agent_results),
            joinedload(ResearchTask.source_documents),
            joinedload(ResearchTask.report),
        )
        .filter(ResearchTask.task_id == task.task_id)
        .first()
    )
    return _serialize_task(loaded_task)


@router.get("/history", response_model=ResearchHistoryResponse)
def get_research_history(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List research tasks executed by the authenticated user."""
    base_query = db.query(ResearchTask).filter(ResearchTask.user_id == current_user.user_id)
    total = base_query.count()
    tasks = (
        base_query.options(
            joinedload(ResearchTask.report),
            joinedload(ResearchTask.agent_results),
        )
        .order_by(ResearchTask.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    items: list[ResearchHistoryItem] = []
    for t in tasks:
        risk_val = None
        sentiment_val = None
        for res in t.agent_results:
            if res.agent_name == "Risk Analysis" and isinstance(res.output_json, dict):
                risk_val = res.output_json.get("overall_risk")
            if res.agent_name == "News Analysis" and isinstance(res.output_json, dict):
                sentiment_val = res.output_json.get("overall_sentiment")

        items.append(
            ResearchHistoryItem(
                task_id=t.task_id,
                ticker=t.ticker,
                market=t.market,
                requested_period=t.requested_period,
                status=t.status,
                created_at=t.created_at,
                completed_at=t.completed_at,
                report_id=t.report.report_id if t.report else None,
                summary=t.report.summary if t.report else t.error_message,
                overall_risk=risk_val,
                overall_sentiment=sentiment_val,
            )
        )

    return ResearchHistoryResponse(items=items, total=total)


@router.get("/{task_id}/status", response_model=ResearchTaskStatusResponse)
def get_research_task_status(
    task_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Lightweight polling endpoint: returns task status without loading heavy relations.

    Clients submitted via ``async=true`` should poll this endpoint every few
    seconds until ``status`` is no longer ``"running"``, then fetch the full
    result with ``GET /api/research/{task_id}``.
    """
    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.report))
        .filter(
            ResearchTask.task_id == task_id,
            ResearchTask.user_id == current_user.user_id,
        )
        .first()
    )
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )
    return ResearchTaskStatusResponse(
        task_id=task.task_id,
        status=task.status,
        completed_at=task.completed_at,
        error_message=task.error_message,
        has_report=task.report is not None,
    )


@router.get("/{task_id}", response_model=ResearchTaskResponse)
def get_research_task(
    task_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve full status, agent outputs, sources, and report for a research task."""
    task = (
        db.query(ResearchTask)
        .options(
            joinedload(ResearchTask.agent_results),
            joinedload(ResearchTask.source_documents),
            joinedload(ResearchTask.report),
        )
        .filter(
            ResearchTask.task_id == task_id,
            ResearchTask.user_id == current_user.user_id,
        )
        .first()
    )
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )
    return _serialize_task(task)


@router.get("/{task_id}/report", response_model=ResearchReportSummary)
def get_task_report(
    task_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve the consolidated research report associated with a task ID."""
    task = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.report))
        .filter(
            ResearchTask.task_id == task_id,
            ResearchTask.user_id == current_user.user_id,
        )
        .first()
    )
    if task is None or task.report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research report not found for the requested task.",
        )
    return ResearchReportSummary.model_validate(task.report)
