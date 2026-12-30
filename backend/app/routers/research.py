"""Research tasks: create, run in background, track, read history."""
import logging
import time
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..agents.schemas import Request
from ..agents.supervisor import graph
from ..config import ON_VERCEL, settings
from ..db import SessionLocal, get_db
from ..models import AgentResultRow, ResearchReport, ResearchTask, SourceDocument, User, now
from ..schemas import TICKER_PATTERN, Market, Period
from ..security import current_user

router = APIRouter(prefix="/api/research", tags=["research"])
log = logging.getLogger("research")


class NewResearch(BaseModel):
    ticker: str = Field(pattern=TICKER_PATTERN)
    market: Market = "NSE"
    period: Period = "2y"
    query: str = Field(default="", max_length=500)
    peers: list[str] = Field(default_factory=list, max_length=4)


def on_startup():
    with SessionLocal() as db:  # tasks interrupted by a restart must not look "running" for ever
        stale = update(ResearchTask).where(ResearchTask.status.in_(["queued", "running"]))
        if ON_VERCEL:  # other instances may be working right now: only fail old tasks
            stale = stale.where(ResearchTask.created_at < now() - timedelta(minutes=10))
        db.execute(stale.values(status="failed"))
        db.commit()


def save_result(db: Session, task_id: int, res):
    db.add(AgentResultRow(task_id=task_id, agent_name=res.agent, status=res.status,
                          output_json=res.model_dump(mode="json"), error_message=res.error))
    for s in res.sources:
        db.add(SourceDocument(task_id=task_id, source_type=s.type, title=s.title, source_url=s.url,
                              published_at=s.published_at, retrieved_at=s.retrieved_at, content_hash=s.content_hash))
    db.commit()


def execute(task_id: int, req: Request):
    start = time.perf_counter()
    with SessionLocal() as db:
        task = db.get(ResearchTask, task_id)
        task.status = "running"
        db.commit()
        try:
            tokens, report, statuses = 0, None, {}
            # every attempt is saved, so retries are visible in agent_results
            for step in graph.stream({"request": req}, stream_mode="updates"):
                for update_ in step.values():
                    for res in (update_ or {}).get("results", {}).values():
                        save_result(db, task_id, res)
                        statuses[res.agent] = res.status
                    tokens = (update_ or {}).get("tokens", tokens)
                    report = (update_ or {}).get("report", report)
            db.add(ResearchReport(task_id=task_id, report_content=report["markdown"], summary=report["summary"],
                                  limitations=report["limitations"]))
            workers = [s for k, s in statuses.items() if k != "risk"]
            ok = [s for s in workers if s in ("completed", "partial")]
            task.status = "failed" if not ok else "completed" if all(s == "completed" for s in workers) else "partial"
            task.llm_tokens, task.cost = tokens, tokens / 1000 * settings.llm_cost_per_1k_tokens
        except Exception:
            log.exception("research task %s failed", task_id)
            db.rollback()
            task = db.get(ResearchTask, task_id)
            task.status = "failed"
        task.duration_seconds, task.completed_at = round(time.perf_counter() - start, 2), now()
        db.commit()


def brief(t: ResearchTask):
    return {k: getattr(t, k) for k in ("task_id", "ticker", "market", "requested_period", "status",
                                       "duration_seconds", "llm_tokens", "cost", "created_at", "completed_at")}


def owned(db: Session, task_id: int, user: User) -> ResearchTask:
    task = db.get(ResearchTask, task_id)
    if not task or task.user_id != user.user_id:
        raise HTTPException(404, "Task not found")
    return task


@router.post("", status_code=202)
def create(body: NewResearch, bg: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    task = ResearchTask(user_id=user.user_id, ticker=body.ticker.upper(), market=body.market,
                        requested_period=body.period, request_text=body.query)
    db.add(task)
    db.commit()
    peers = [p.strip() for p in body.peers if p.strip()]
    req = Request(**body.model_dump(exclude={"peers"}), peers=peers)
    if ON_VERCEL:  # work left after the response can be cut off, so finish it first
        execute(task.task_id, req)
        db.refresh(task)
    else:
        bg.add_task(execute, task.task_id, req)
    return brief(task)


@router.get("")
def history(user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(ResearchTask).where(ResearchTask.user_id == user.user_id).order_by(ResearchTask.task_id.desc()).limit(50)
    return [brief(t) for t in db.scalars(q)]


@router.get("/{task_id}")
def detail(task_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    task = owned(db, task_id, user)
    rows = db.scalars(select(AgentResultRow).where(AgentResultRow.task_id == task_id).order_by(AgentResultRow.result_id))
    agents = {r.agent_name: r.output_json for r in rows}  # latest attempt wins
    rep = db.scalar(select(ResearchReport).where(ResearchReport.task_id == task_id))
    return {**brief(task), "agents": agents,
            "report": rep and {"content": rep.report_content, "summary": rep.summary, "limitations": rep.limitations}}
