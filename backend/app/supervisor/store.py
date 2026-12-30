"""Feature 4: persistence of the request, the plan and every step's status (new tables only)."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.config import STALE_RUN_SECONDS, get_settings
from app.models import AgentResult, ResearchReport, ResearchRequest, ResearchTask, SourceDocument, TaskStatus, TaskStep
from app.supervisor.types import ParsedRequest, ResearchPlan


def create_request_and_steps(db: Session, task: ResearchTask, parsed: ParsedRequest, plan: ResearchPlan) -> None:
    """Called when a task is created, so the UI can show the plan before the first agent starts. Does not commit."""
    db.add(ResearchRequest(task_id=task.task_id, request_text=parsed.request_text, parsed=parsed.model_dump(mode="json"),
                           plan=plan.model_dump(mode="json")))
    for ps in plan.steps:
        db.add(TaskStep(task_id=task.task_id, step=ps.step, agent=ps.agent, required=ps.required,
                        status="pending" if ps.needed else "not_needed", attempts=0))


def last_beat(task: ResearchTask) -> datetime | None:
    """When a run last showed it is alive: the heartbeat, else the start, else the creation time."""
    return task.heartbeat_at or task.started_at or task.created_at


def is_stalled(task: ResearchTask, now: datetime | None = None) -> bool:
    """Processing, but nothing has moved for STALE_RUN_SECONDS: the run that had it died (on Vercel: stopped at 300 s)."""
    beat = last_beat(task)
    if task.status != TaskStatus.PROCESSING or beat is None:
        return False
    return beat < (now or datetime.now(timezone.utc)) - timedelta(seconds=STALE_RUN_SECONDS)


def claim_task(db: Session, task_id: int, allow_stale: bool = True) -> Literal["new", "reclaimed"] | None:
    """Atomically take a task for running: Pending -> Processing, or (allow_stale) a Processing task whose run died.
    One UPDATE with the condition in its WHERE clause, so of two simultaneous calls only one changes the row
    (rowcount 1); the other gets None. Commits."""
    now = datetime.now(timezone.utc)
    claim = {"status": TaskStatus.PROCESSING, "run_token": uuid.uuid4().hex, "heartbeat_at": now}
    res = db.execute(update(ResearchTask).where(ResearchTask.task_id == task_id, ResearchTask.status == TaskStatus.PENDING)
                     .values(**claim).execution_options(synchronize_session=False))
    if res.rowcount == 1:
        db.commit()
        return "new"
    if allow_stale:
        cutoff = now - timedelta(seconds=STALE_RUN_SECONDS)
        beat = func.coalesce(ResearchTask.heartbeat_at, ResearchTask.started_at, ResearchTask.created_at)
        res = db.execute(update(ResearchTask).where(ResearchTask.task_id == task_id, ResearchTask.status == TaskStatus.PROCESSING,
                                                    beat < cutoff)
                         .values(**claim).execution_options(synchronize_session=False))
        if res.rowcount == 1:
            db.commit()
            return "reclaimed"
    db.rollback()
    return None


def reset_for_rerun(db: Session, task_id: int) -> None:
    """A full run died half-way: forget what it wrote (results, sources, report, step progress) so the next run starts
    clean and nothing half-finished is shown as a result. The request and the plan stay. Commits."""
    for model in (AgentResult, SourceDocument, ResearchReport):
        db.execute(delete(model).where(model.task_id == task_id))
    for row in db.scalars(select(TaskStep).where(TaskStep.task_id == task_id)):
        if row.status != "not_needed":
            row.status = "pending"
        row.attempts = 0
        row.started_at = row.finished_at = row.duration_ms = row.error_message = None
        row.attempt_log = row.validation = row.input_summary = row.output_summary = None
    req = db.scalar(select(ResearchRequest).where(ResearchRequest.task_id == task_id))
    if req is not None:
        req.report_status = req.report_note = req.report_triggered_at = req.supervisor_conflicts = None
    task = db.get(ResearchTask, task_id)
    if task is not None:
        task.error_message = task.completed_at = task.resource_usage = None
    db.commit()


def load_steps(db: Session, task_id: int) -> dict[str, TaskStep]:
    rows = db.scalars(select(TaskStep).where(TaskStep.task_id == task_id).order_by(TaskStep.step_id)).all()
    return {r.step: r for r in rows}


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def steps_view(task: ResearchTask) -> dict:
    """The plan merged with the live status of each step (what GET /api/research/{id}/steps returns)."""
    req = task.request
    plan = ResearchPlan.model_validate(req.plan) if req else None
    rows = {r.step: r for r in task.steps}
    steps = []
    for ps in (plan.steps if plan else []):
        r = rows.get(ps.step)
        steps.append({
            "step": ps.step, "agent": ps.agent, "label": ps.label, "depends_on": ps.depends_on, "required": ps.required,
            "availability": ps.availability, "reason": ps.reason, "role": ps.role, "needed": ps.needed, "subject": ps.subject,
            "status": r.status if r else "pending", "attempts": r.attempts if r else 0,
            "started_at": _iso(r.started_at if r else None), "finished_at": _iso(r.finished_at if r else None),
            "duration_ms": r.duration_ms if r else None, "attempt_log": (r.attempt_log or []) if r else [], "validation": r.validation if r else None, "error_message": r.error_message if r else None,
            "input_summary": r.input_summary if r else None, "output_summary": r.output_summary if r else None,
        })
    parsed = ParsedRequest.model_validate(req.parsed) if req else None
    return {
        "task_id": task.task_id, "status": task.status, "error_message": task.error_message,
        "request": ({"text": req.request_text, "source": parsed.source, "understood": parsed.understood, "assumptions": parsed.assumptions,
                     "not_understood": parsed.not_understood, "focus": parsed.focus, "full_analysis": parsed.full_analysis,
                     "simulate": parsed.simulate} if req and parsed else None),
        "plan_note": plan.note if plan else "",
        "scope": plan.scope if plan else None, "mode": plan.mode if plan else None, "focus": plan.focus if plan else [],
        "companies": [c.model_dump() for c in plan.companies] if plan else [], "report_status": req.report_status if req else None, "report_note": req.report_note if req else None,
        "report_triggered_at": _iso(req.report_triggered_at) if req else None, "supervisor_conflicts": (req.supervisor_conflicts or []) if req else [], "data_source": plan.data_source if plan else "", "steps": steps,
        "max_retries": max(0, get_settings().max_step_retries),  # automatic retries per step after a temporary error (the agent map shows "retry n/max")
    }
