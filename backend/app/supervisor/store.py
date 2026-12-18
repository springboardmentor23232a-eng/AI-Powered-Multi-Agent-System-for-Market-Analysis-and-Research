"""Feature 4: persistence of the request, the plan and every step's status (new tables only)."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ResearchRequest, ResearchTask, TaskStep
from app.supervisor.types import ParsedRequest, ResearchPlan


def create_request_and_steps(db: Session, task: ResearchTask, parsed: ParsedRequest, plan: ResearchPlan) -> None:
    """Called when a task is created, so the UI can show the plan before the first agent starts. Does not commit."""
    db.add(ResearchRequest(task_id=task.task_id, request_text=parsed.request_text, parsed=parsed.model_dump(mode="json"),
                           plan=plan.model_dump(mode="json")))
    for ps in plan.steps:
        db.add(TaskStep(task_id=task.task_id, step=ps.step, agent=ps.agent, required=ps.required,
                        status="pending" if ps.needed else "not_needed", attempts=0))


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
    }
