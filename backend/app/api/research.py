import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.api.stocks import get_provider
from app.core.config import settings
from app.core.database import SessionLocal, get_db
from app.data.markets import get_market_universe, supported_market_codes
from app.graph.workflow import Deps
from app.models import (AgentResult, Claim, Contradiction, ResearchReport, ResearchTask, TaskStatus, User)
from app.schemas.research import ResearchRequest, ResearchTaskOut
from app.services import market_data
from app.services.llm import LLMConfigurationError, build_llm
from app.services.news import build_news_provider
from app.services.research import execute_task
from app.services.research_diff import compare_research_runs

router = APIRouter(prefix="/research", tags=["research"])


def get_session_factory():
    return SessionLocal


def get_news_provider():
    if settings.news_provider.lower() == "synthetic":
        from app.evaluation.synthetic import SyntheticNews
        return SyntheticNews()
    return build_news_provider()


def get_llm():
    try:
        return build_llm()
    except LLMConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc


def _enforce_quotas(db: Session, user: User) -> None:
    """Protect LLM and data-provider cost: limit concurrent and daily research per user."""
    active = db.scalar(select(func.count()).select_from(ResearchTask).where(
        ResearchTask.user_id == user.user_id, ResearchTask.status.in_([TaskStatus.queued, TaskStatus.running]))) or 0
    if active >= settings.max_active_tasks_per_user:
        raise HTTPException(429, f"You already have {active} research tasks running. Wait for one to finish.")
    since = datetime.now(timezone.utc) - timedelta(days=1)
    today = db.scalar(select(func.count()).select_from(ResearchTask).where(
        ResearchTask.user_id == user.user_id, ResearchTask.created_at >= since)) or 0
    if today >= settings.max_tasks_per_day:
        raise HTTPException(429, f"Daily limit of {settings.max_tasks_per_day} research tasks reached.")


def _own_task(db: Session, user: User, task_id: uuid.UUID) -> ResearchTask:
    task = db.get(ResearchTask, task_id)
    if task is None or task.user_id != user.user_id:
        raise HTTPException(404, "Research task not found")
    return task


@router.post("", status_code=202, response_model=ResearchTaskOut)
def create_research(body: ResearchRequest, background: BackgroundTasks, db: Session = Depends(get_db),
                    user: User = Depends(current_user), market=Depends(get_provider),
                    news=Depends(get_news_provider), llm=Depends(get_llm), factory=Depends(get_session_factory)):
    ticker = market_data.normalize_ticker(body.ticker)
    market_code = (body.market or (user.preferences or {}).get("market") or "NSE").upper()
    supported = supported_market_codes()
    if market_code not in supported:
        raise HTTPException(422, f"Market '{market_code}' is not supported. Supported markets: {', '.join(supported)}.")
    univ = get_market_universe(market_code)
    if ticker not in univ:
        if not (hasattr(market, "verify_symbol") and market.verify_symbol(market_data.provider_symbol(ticker, market_code))):
            raise HTTPException(
                404,
                f"'{body.ticker}' was not found on {market_code}.",
            )
    if body.as_of_date_in_future():
        raise HTTPException(422, "as_of must be a past date")
    _enforce_quotas(db, user)
    period = body.period or (user.preferences or {}).get("analysis_period") or "2y"
    task = ResearchTask(user_id=user.user_id, ticker=ticker, market=market_code, requested_period=period,
                        as_of_date=datetime.combine(body.as_of, datetime.min.time(), tzinfo=timezone.utc)
                        if body.as_of else None)
    db.add(task)
    db.commit()
    background.add_task(execute_task, task.task_id, Deps(session_factory=factory, market=market, news=news, llm=llm))
    return ResearchTaskOut(
        task_id=task.task_id,
        ticker=task.ticker,
        company_name=univ.get(task.ticker),
        market=task.market,
        requested_period=task.requested_period,
        status=task.status.value if hasattr(task.status, "value") else str(task.status),
        created_at=task.created_at,
        completed_at=task.completed_at,
    )


def calculate_progress_percent(task: ResearchTask) -> float:
    if task.status in (TaskStatus.completed, TaskStatus.partial):
        return 100.0
    if task.status == TaskStatus.failed and not task.progress:
        return 0.0
    if not task.progress:
        return 0.0 if task.status == TaskStatus.queued else 10.0
    total = len(task.progress)
    if total == 0:
        return 0.0
    done = sum(1 for s in task.progress if s.get("status") in ("completed", "success", "failed", "unavailable"))
    pct = round(100.0 * done / total, 1)
    if task.status in (TaskStatus.completed, TaskStatus.partial):
        return 100.0
    return min(pct, 99.0) if task.status == TaskStatus.running else pct


@router.get("", response_model=list[ResearchTaskOut])
def history(limit: int = Query(50, le=200), db: Session = Depends(get_db), user: User = Depends(current_user)):
    tasks = db.scalars(select(ResearchTask).where(ResearchTask.user_id == user.user_id)
                      .order_by(ResearchTask.created_at.desc()).limit(limit)).all()
    out = []
    for t in tasks:
        ev_pct = None
        if t.status in (TaskStatus.completed, TaskStatus.partial):
            total = db.scalar(select(func.count()).select_from(Claim).where(Claim.task_id == t.task_id)) or 0
            ok = db.scalar(select(func.count()).select_from(Claim).where(Claim.task_id == t.task_id, Claim.verified.is_(True))) or 0
            ev_pct = round(100.0 * ok / total, 1) if total else 0.0
        out.append(
            ResearchTaskOut(
                task_id=t.task_id,
                ticker=t.ticker,
                company_name=get_market_universe(t.market).get(t.ticker),
                market=t.market,
                requested_period=t.requested_period,
                status=t.status.value if hasattr(t.status, "value") else str(t.status),
                created_at=t.created_at,
                completed_at=t.completed_at,
                evidence_percent=ev_pct,
                progress_percent=calculate_progress_percent(t),
            )
        )
    return out


@router.get("/{task_id}")
def detail(task_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    task = _own_task(db, user, task_id)
    agents = db.scalars(select(AgentResult).where(AgentResult.task_id == task_id)).all()
    total = db.scalar(select(func.count()).select_from(Claim).where(Claim.task_id == task_id)) or 0
    ok = db.scalar(select(func.count()).select_from(Claim).where(Claim.task_id == task_id, Claim.verified.is_(True))) or 0
    return {
        "task_id": task.task_id, "ticker": task.ticker, "market": task.market, "period": task.requested_period,
        "as_of": task.as_of_date.date() if task.as_of_date else None, "status": task.status.value,
        "created_at": task.created_at, "completed_at": task.completed_at, "latency_ms": task.latency_ms,
        "tokens_used": task.tokens_used, "error": task.error_message,
        "agents": [{"agent": a.agent_name, "status": a.status.value, "attempts": a.attempts,
                    "latency_ms": a.latency_ms, "error": a.error_message} for a in agents],
        "evidence": {"total": total, "verified": ok, "percent": round(100 * ok / total, 1) if total else 0.0},
        "progress": task.progress or [],
        "progress_percent": calculate_progress_percent(task),
    }


@router.get("/{task_id}/report")
def report(task_id: uuid.UUID, format: str = Query("json", pattern="^(json|md)$"), db: Session = Depends(get_db),
           user: User = Depends(current_user)):
    task = _own_task(db, user, task_id)
    if task.status in (TaskStatus.queued, TaskStatus.running):
        raise HTTPException(409, "Research is still running")
    rep = db.scalar(select(ResearchReport).where(ResearchReport.task_id == task_id))
    if rep is None:
        raise HTTPException(404, "No report was produced for this task")
    if format == "md":
        name = f"{task.ticker}_research_report_{rep.created_at:%Y%m%d}.md"
        return PlainTextResponse(rep.report_content, media_type="text/markdown",
                                 headers={"Content-Disposition": f'attachment; filename="{name}"'})
    return {"report_id": rep.report_id, "summary": rep.summary, "limitations": rep.limitations,
            "content": rep.report_content, "created_at": rep.created_at}


@router.get("/{task_id}/claims")
def claims(task_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _own_task(db, user, task_id)
    rows = db.scalars(select(Claim).where(Claim.task_id == task_id).order_by(Claim.agent_name, Claim.ref)).all()
    return [{"claim_id": c.ref, "agent": c.agent_name, "type": c.claim_type.value, "text": c.text,
             "evidence": c.evidence, "verified": c.verified, "note": c.verification_note} for c in rows]


@router.get("/{task_id}/contradictions")
def contradictions(task_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _own_task(db, user, task_id)
    rows = db.scalars(select(Contradiction).where(Contradiction.task_id == task_id)).all()
    return [{"agent_a": c.agent_a, "agent_b": c.agent_b, "severity": c.severity, "description": c.description}
            for c in rows]


@router.get("/{task_id}/agents/{name}")
def agent_output(task_id: uuid.UUID, name: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _own_task(db, user, task_id)
    row = db.scalar(select(AgentResult).where(AgentResult.task_id == task_id, AgentResult.agent_name == name))
    if row is None:
        raise HTTPException(404, "Agent result not found")
    return {"agent": name, "status": row.status.value, "attempts": row.attempts, "error": row.error_message,
            **(row.output_json or {})}


@router.get("/{task_id}/versions", response_model=list[ResearchTaskOut])
def task_versions(task_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    task = _own_task(db, user, task_id)
    rows = db.scalars(
        select(ResearchTask)
        .where(
            ResearchTask.user_id == user.user_id,
            ResearchTask.ticker == task.ticker,
            ResearchTask.market == task.market,
            ResearchTask.status.in_([TaskStatus.completed, TaskStatus.partial]),
        )
        .order_by(ResearchTask.created_at.desc())
    ).all()
    univ = get_market_universe(task.market)
    return [
        ResearchTaskOut(
            task_id=t.task_id,
            ticker=t.ticker,
            company_name=univ.get(t.ticker),
            market=t.market,
            requested_period=t.requested_period,
            status=t.status.value if hasattr(t.status, "value") else str(t.status),
            created_at=t.created_at,
            completed_at=t.completed_at,
            progress_percent=calculate_progress_percent(t),
        )
        for t in rows
    ]


@router.get("/{task_id}/compare")
def compare_task(
    task_id: uuid.UUID,
    with_task_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    current = _own_task(db, user, task_id)
    if with_task_id is not None:
        baseline = _own_task(db, user, with_task_id)
    else:
        baseline = db.scalar(
            select(ResearchTask)
            .where(
                ResearchTask.user_id == user.user_id,
                ResearchTask.ticker == current.ticker,
                ResearchTask.market == current.market,
                ResearchTask.task_id != current.task_id,
                ResearchTask.status.in_([TaskStatus.completed, TaskStatus.partial]),
                ResearchTask.created_at <= current.created_at,
            )
            .order_by(ResearchTask.created_at.desc())
            .limit(1)
        )
    if baseline is None:
        return {
            "has_prior": False,
            "ticker": current.ticker,
            "market": current.market,
            "current_task_id": str(current.task_id),
            "counts": {},
            "incomparability_notes": [],
            "findings": [],
        }
    try:
        return compare_research_runs(db, baseline, current)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
