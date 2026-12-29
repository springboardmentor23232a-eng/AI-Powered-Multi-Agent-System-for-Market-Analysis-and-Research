import logging
import os
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..fundamental import service as fundamental_service
from ..marketdata import get_provider
from ..marketdata.collector import collect
from ..models import AgentResult, ResearchReport, ResearchTask, SourceDocument
from ..news import service as news_service
from ..risk import service as risk_service
from ..technical import service as technical_service
from . import persist
from .graph import Ctx, execute
from .understand import understand

log = logging.getLogger(__name__)


def default_agents() -> dict:
    """The specialist agents the Supervisor can assign tasks to."""
    def market(ctx, st):
        u = st["understanding"]
        return collect(ctx.db, ctx.provider, ctx.user_id, u["ticker"], None, u["market"], "5Y")

    def fundamental(ctx, st):
        return fundamental_service.run(ctx.db, ctx.provider, ctx.user_id, collection_id=ctx.shared["col"].collection_id)

    def technical(ctx, st):
        c = ctx.shared["col"]
        return technical_service.run(ctx.db, ctx.provider, ctx.user_id, ticker=c.ticker, market=c.market, company_name=c.company_name, period=st["understanding"]["period"])

    def news(ctx, st):
        u, c = st["understanding"], ctx.shared.get("col")
        return news_service.run(ctx.db, ctx.provider, ctx.user_id, ticker=c.ticker if c else u["ticker"], market=u["market"], company_name=c.company_name if c else None)

    def risk(ctx, st):
        return risk_service.assemble(ctx.db, ctx.provider, ctx.user_id, ctx.shared["col"], st["results"], st["links"],
                                     {k: v for k, v in st["errors"].items() if k in ("Fundamental", "Technical", "News")})

    return {"Market data": market, "Fundamental": fundamental, "Technical": technical, "News": news, "Risk": risk}


def create_task(db: Session, user_id: int, *, request: str, ticker=None, market=None, default_market="NASDAQ") -> ResearchTask:
    """Understands the request (raises ValueError if no ticker can be found) and stores a Pending task. The research itself runs in run_task."""
    u = understand(request, ticker, market, default_market)
    task = ResearchTask(user_id=user_id, company_name=u["ticker"], ticker=u["ticker"], market=u["market"], analysis_period=u["period"], status="Pending",
                        request=u["request"][:1000], completed_tasks=0, total_tasks=0,
                        result={"understanding": u, "plan": [], "tasks": {}, "log": [], "engine": "starting"})
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def run_task(task_id: int, user_id: int, *, session_factory=SessionLocal, provider=None, agents=None, ctx_kwargs=None) -> None:
    """Runs the supervised research for a stored task, in the background, with its own database session.
    The task row shows live progress (status, tasks done, trace) and ends as Completed, Partial or Failed."""
    db = session_factory()
    try:
        task = db.get(ResearchTask, task_id)
        task.status = "Processing"
        db.commit()
        ctx = Ctx(db=db, provider=provider or get_provider(), user_id=user_id, agents=agents or default_agents(), default_market=task.market,
                  max_retries=int(os.getenv("SUPERVISOR_MAX_RETRIES", "2")), backoff=float(os.getenv("SUPERVISOR_BACKOFF_SECONDS", "1.5")), **(ctx_kwargs or {}))

        def progress(snap):
            t = db.get(ResearchTask, task_id)
            t.result = {**(t.result or {}), **{k: snap[k] for k in ("understanding", "plan", "tasks", "conflicts") if k in snap}, "log": snap["log"], "engine": "running"}
            t.total_tasks = len(snap.get("tasks") or {})
            t.completed_tasks = sum(1 for x in (snap.get("tasks") or {}).values() if x["status"] in ("done", "done_with_warnings"))
            db.commit()
        ctx.progress = progress
        state = execute(ctx, task.request, task.ticker, task.market)
        finish(db, task_id, state, ctx.shared.get("col"), ctx.max_retries)
    except Exception as e:  # noqa: BLE001  the task must never stay stuck as Processing
        log.exception("Research task %s failed", task_id)
        db.rollback()
        task = db.get(ResearchTask, task_id)
        if task:
            task.status, task.error_message, task.completed_at = "Failed", f"{type(e).__name__}: {str(e)[:900]}", datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()


def finish(db: Session, task_id: int, state: dict, col, max_retries: int) -> None:
    now = datetime.now(timezone.utc)
    task = db.get(ResearchTask, task_id)
    f = persist.final_fields(state, col)
    for k in ("company_name", "ticker"):
        if f.pop(k, None):
            setattr(task, k, getattr(col, k))
    for k, v in f.items():
        setattr(task, k, v)
    task.completed_at = now
    task.result = persist.result_json(state, max_retries)
    for r in db.scalars(select(AgentResult).where(AgentResult.task_id == task_id)):
        db.delete(r)
    for row in persist.agent_result_rows(state, col):
        db.add(AgentResult(task_id=task_id, created_at=now, **row))
    for row in persist.source_document_rows(state, now):
        db.add(SourceDocument(task_id=task_id, **row))
    rep = state.get("report")
    if rep:
        db.add(ResearchReport(task_id=task_id, report_content=rep, summary=rep["summary"], limitations="\n".join(rep["limitations"]), created_at=now))
    db.commit()
