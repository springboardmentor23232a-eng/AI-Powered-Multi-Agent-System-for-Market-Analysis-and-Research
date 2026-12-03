"""Research tasks and user-specific research history."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import get_current_user, get_provider
from app.market_data.base import MarketDataProvider
from app.market_data.markets import AnalysisPeriod, InvalidTickerError, Market, normalize_ticker
from app.models import ResearchTask, TaskStatus, User
from app.routers.preferences import get_or_create_preferences
from app.schemas import ResearchCreate, ResearchTaskDetail, ResearchTaskOut
from app.workflow.pdf_report import build_pdf
from app.workflow.research_runner import run_research_task

router = APIRouter(prefix="/api/research", tags=["research"])


def _to_out(task: ResearchTask, model=ResearchTaskOut):
    out = model.model_validate(task)
    out.has_report = task.report is not None
    return out


def _get_owned_task(db: Session, user: User, task_id: int, detail: bool = False) -> ResearchTask:
    stmt = select(ResearchTask).where(ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id)
    stmt = stmt.options(selectinload(ResearchTask.report))
    if detail:
        stmt = stmt.options(selectinload(ResearchTask.agent_results), selectinload(ResearchTask.source_documents))
    task = db.scalar(stmt)
    if task is None:  # 404 for other users' tasks too, so ids can't be probed
        raise HTTPException(status_code=404, detail="Research task not found")
    return task


@router.post("", response_model=ResearchTaskOut, status_code=status.HTTP_202_ACCEPTED)
def start_research(
    body: ResearchCreate,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    provider: MarketDataProvider = Depends(get_provider),
) -> ResearchTaskOut:
    prefs = get_or_create_preferences(db, user)
    market = body.market or Market(prefs.market)
    period = body.period or AnalysisPeriod(prefs.analysis_period)
    try:
        ticker = normalize_ticker(body.ticker, market)
        peers = [normalize_ticker(p, market) for p in body.peers] if body.peers else None
    except InvalidTickerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    task = ResearchTask(
        user_id=user.user_id,
        ticker=ticker,
        market=market.value,
        requested_period=period.value,
        peers=peers,
        status=TaskStatus.PENDING,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    background.add_task(run_research_task, task.task_id, provider)
    return _to_out(task)


@router.get("", response_model=list[ResearchTaskOut])
def research_history(
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ResearchTaskOut]:
    tasks = db.scalars(
        select(ResearchTask)
        .where(ResearchTask.user_id == user.user_id)
        .options(selectinload(ResearchTask.report))
        .order_by(ResearchTask.created_at.desc(), ResearchTask.task_id.desc())
        .limit(limit)
    )
    return [_to_out(t) for t in tasks]


@router.get("/{task_id}", response_model=ResearchTaskDetail)
def research_detail(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _to_out(_get_owned_task(db, user, task_id, detail=True), ResearchTaskDetail)


@router.get("/{task_id}/report.md", response_class=PlainTextResponse)
def download_report(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = _get_owned_task(db, user, task_id)
    if task.report is None:
        raise HTTPException(status_code=404, detail="Report not ready")
    filename = f"{task.ticker}_{task.market}_{task.requested_period}_report_{task.task_id}.md"
    return PlainTextResponse(
        task.report.report_content,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{task_id}/report.pdf")
def download_report_pdf(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = _get_owned_task(db, user, task_id)
    if task.report is None:
        raise HTTPException(status_code=404, detail="Report not ready")
    filename = f"{task.ticker}_{task.market}_{task.requested_period}_report_{task.task_id}.pdf"
    return Response(
        build_pdf(task.report.report_content, task.report.summary),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_research(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    task = _get_owned_task(db, user, task_id)
    if task.status in (TaskStatus.PENDING, TaskStatus.PROCESSING):
        raise HTTPException(status_code=409, detail="Task is still running")
    db.delete(task)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
