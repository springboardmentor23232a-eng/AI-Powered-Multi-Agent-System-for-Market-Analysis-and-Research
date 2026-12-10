import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from app.graph.workflow import Deps, build_graph
from app.models import AgentResult as AgentResultRow
from app.models import AgentStatus as DbAgentStatus
from app.models import Claim, ClaimType as DbClaimType, Contradiction, ResearchReport, ResearchTask, TaskStatus
from app.schemas.agents import AgentStatus

log = logging.getLogger("veritas.research")
ALL_AGENTS = ("fundamental", "technical", "news", "risk")
ORDERED_STEPS = ["plan", "fundamental", "technical", "news", "risk", "verify", "report"]


def initial_progress() -> list[dict]:
    return [
        {
            "step": step,
            "status": "pending",
            "started_at": None,
            "finished_at": None,
            "duration_ms": 0,
            "attempts": 0,
        }
        for step in ORDERED_STEPS
    ]


def recover_stale_tasks(db, max_age_seconds: int = 600) -> int:
    """Recover any tasks left running or queued longer than max_age_seconds."""
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=max_age_seconds)
    stale = db.scalars(
        select(ResearchTask).where(
            ResearchTask.status.in_([TaskStatus.running, TaskStatus.queued]),
            ResearchTask.created_at < cutoff,
        )
    ).all()
    count = 0
    now_iso = datetime.now(timezone.utc).isoformat()
    for t in stale:
        t.status = TaskStatus.failed
        t.error_message = "Task timed out or was interrupted (stale task recovery)"
        t.completed_at = datetime.now(timezone.utc)
        if t.progress:
            prog = [dict(s) for s in t.progress]
            for s in prog:
                if s.get("status") in ("pending", "running"):
                    s["status"] = "failed"
                    s["finished_at"] = now_iso
            t.progress = prog
            flag_modified(t, "progress")
        count += 1
    if count:
        db.commit()
    return count


def execute_task(task_id, deps: Deps) -> None:
    """Run the workflow for one task and persist everything. Never raises: failures are recorded on the task."""
    with deps.session_factory() as db:
        task = db.get(ResearchTask, task_id)
        task.status = TaskStatus.running
        state = {
            "ticker": task.ticker,
            "market": task.market,
            "period": task.requested_period,
            "as_of": task.as_of_date.date() if task.as_of_date else None,
            "task_id": task_id,
        }
        progress = initial_progress()
        progress[0]["status"] = "running"
        progress[0]["started_at"] = datetime.now(timezone.utc).isoformat()
        progress[0]["attempts"] = 1
        task.progress = progress
        db.commit()

    t0 = time.perf_counter()
    accumulated: dict = dict(state)
    try:
        graph = build_graph(deps)
        for chunk in graph.stream(state, stream_mode="updates"):
            now_iso = datetime.now(timezone.utc).isoformat()
            for node_name, node_output in chunk.items():
                step_status = "completed"
                attempts = 1
                latency = 0
                if node_name == "plan":
                    accumulated["plan"] = node_output.get("plan", [])
                elif node_name in ("fundamental", "technical", "news", "risk"):
                    results = node_output.get("results", {})
                    accumulated.setdefault("results", {}).update(results)
                    r = results.get(node_name)
                    if r:
                        step_status = r.status.value
                        attempts = r.attempts
                        latency = r.latency_ms
                        with deps.session_factory() as db:
                            existing = db.scalar(
                                select(AgentResultRow).where(
                                    AgentResultRow.task_id == task_id,
                                    AgentResultRow.agent_name == node_name,
                                )
                            )
                            if not existing:
                                db.add(AgentResultRow(
                                    task_id=task_id,
                                    agent_name=node_name,
                                    status=DbAgentStatus(r.status.value),
                                    output_json={"data": r.data, "limitations": r.limitations},
                                    error_message=r.error,
                                    attempts=r.attempts,
                                    latency_ms=r.latency_ms,
                                    input_tokens=r.input_tokens,
                                    output_tokens=r.output_tokens,
                                    tokens_used=r.tokens_used,
                                    cost_usd=r.cost_usd,
                                ))
                                db.commit()
                elif node_name == "verify":
                    accumulated["claims"] = node_output.get("claims", [])
                elif node_name == "report":
                    accumulated["report"] = node_output.get("report")

                # Update progress for this completed node
                with deps.session_factory() as db:
                    task = db.get(ResearchTask, task_id)
                    prog = [dict(s) for s in (task.progress or progress)]
                    for s in prog:
                        if s["step"] == node_name:
                            s["status"] = step_status
                            s["attempts"] = attempts
                            s["duration_ms"] = latency
                            s["finished_at"] = now_iso
                            if not s["started_at"]:
                                s["started_at"] = now_iso
                    task.progress = prog
                    flag_modified(task, "progress")
                    db.commit()
                    progress = prog

    except Exception as exc:  # noqa: BLE001
        log.exception("research workflow crashed", extra={"task_id": str(task_id)})
        with deps.session_factory() as db:
            task = db.get(ResearchTask, task_id)
            task.status, task.error_message = TaskStatus.failed, f"{type(exc).__name__}: {exc}"[:500]
            task.completed_at = datetime.now(timezone.utc)
            if task.progress:
                prog = [dict(s) for s in task.progress]
                for s in prog:
                    if s["status"] in ("pending", "running"):
                        s["status"] = "failed"
                        s["finished_at"] = datetime.now(timezone.utc).isoformat()
                task.progress = prog
                flag_modified(task, "progress")
            db.commit()
        return

    results, report = accumulated.get("results", {}), accumulated.get("report")
    with deps.session_factory() as db:
        task = db.get(ResearchTask, task_id)
        # Ensure any agent results not saved yet are stored
        for name, r in results.items():
            existing = db.scalar(
                select(AgentResultRow).where(
                    AgentResultRow.task_id == task_id,
                    AgentResultRow.agent_name == name,
                )
            )
            if not existing:
                db.add(AgentResultRow(
                    task_id=task_id,
                    agent_name=name,
                    status=DbAgentStatus(r.status.value),
                    output_json={"data": r.data, "limitations": r.limitations},
                    error_message=r.error,
                    attempts=r.attempts,
                    latency_ms=r.latency_ms,
                    input_tokens=r.input_tokens,
                    output_tokens=r.output_tokens,
                    tokens_used=r.tokens_used,
                    cost_usd=r.cost_usd,
                ))
        if report:
            for c in accumulated.get("claims", []):
                db.add(Claim(
                    task_id=task_id,
                    ref=c.claim_id,
                    agent_name=c.agent,
                    claim_type=DbClaimType(c.type.value),
                    text=c.text,
                    evidence=c.evidence.model_dump(mode="json"),
                    verified=c.verified,
                    verification_note=c.verification_note,
                ))
            for c in report.get("contradictions", []):
                db.add(Contradiction(
                    task_id=task_id,
                    agent_a=c.agent_a,
                    agent_b=c.agent_b,
                    description=c.description,
                    severity=c.severity,
                ))
            db.add(ResearchReport(
                task_id=task_id,
                report_content=report["content"],
                summary=report["summary"],
                limitations=report["limitations"],
            ))
            ok = all(name in results and results[name].status == AgentStatus.success for name in ALL_AGENTS)
            task.status = TaskStatus.completed if ok else TaskStatus.partial
        else:
            task.status = TaskStatus.failed
            task.error_message = "No analysis could be completed: " + "; ".join(
                f"{n}: {r.error or r.status.value}" for n, r in results.items()
            )[:400]

        # Final pass over progress steps to ensure all non-pending statuses are settled
        prog = [dict(s) for s in (task.progress or progress)]
        for s in prog:
            if s["status"] == "pending":
                if s["step"] in results:
                    s["status"] = results[s["step"]].status.value
                elif s["step"] == "news" and task.as_of_date:
                    s["status"] = "unavailable"
                elif task.status == TaskStatus.failed:
                    s["status"] = "failed"
        task.progress = prog
        flag_modified(task, "progress")

        task.completed_at = datetime.now(timezone.utc)
        task.latency_ms = int((time.perf_counter() - t0) * 1000)
        agent_tokens = [r.tokens_used for r in results.values() if r.tokens_used is not None]
        task.tokens_used = sum(agent_tokens) if agent_tokens else None
        db.commit()
