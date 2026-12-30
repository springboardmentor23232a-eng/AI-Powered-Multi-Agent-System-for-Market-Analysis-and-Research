"""Runs one research task end to end and records every step in the database.

Since Module 7 the Supervisor Agent (app.supervisor, a LangGraph graph) manages the process: it understands the request,
plans the steps (market data, technical, fundamental, news, risk, report), assigns each to its specialised agent and tracks
progress in the task_steps table. This function keeps its name and signature, so the router and older callers are unchanged.

Two ways in: `run_research_task` (RUN_MODE=background: scheduled after the response) and `execute_task`
(RUN_MODE=request: POST /api/research/{id}/execute runs the task inside that request). Both take the task with one
atomic claim (store.claim_task), so a task never runs twice at the same time.
"""

import logging
from datetime import datetime, timezone
from typing import Literal

from app import database
from app.agents.llm import StructuredLLM, get_llm
from app.market_data.base import MarketDataProvider
from app.market_data.provider import get_market_data_provider
from app.market_data.usage import RequestMeter, metering
from app.models import ResearchTask, TaskStatus
from app.supervisor import store
from app.supervisor.graph import Supervisor

log = logging.getLogger(__name__)
_USE_DEFAULT = object()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _store_usage(db, task_id: int, meter: RequestMeter, add: bool = False) -> None:
    """Save the measured external requests on the task (a manual retry adds to the first run's numbers)."""
    try:
        db.rollback()  # drop anything half-written by a crash; the Supervisor commits as it goes
        task = db.get(ResearchTask, task_id)
        if task is None:
            return
        usage = meter.as_dict()
        old = task.resource_usage or {}
        if add and old:
            kinds = dict(old.get("by_kind") or {})
            for k, v in usage["by_kind"].items():
                kinds[k] = kinds.get(k, 0) + v
            usage = {"external_requests": (old.get("external_requests") or 0) + usage["external_requests"],
                     "cache_hits": (old.get("cache_hits") or 0) + usage["cache_hits"],
                     "by_kind": dict(sorted(kinds.items())), "provider": usage["provider"] or old.get("provider"),
                     "runs": (old.get("runs") or 1) + 1}
        else:
            usage["runs"] = 1
        task.resource_usage = usage
        db.commit()
    except Exception:  # measuring must never break a research task
        log.exception("Could not store resource usage for task %s", task_id)
        db.rollback()


def run_research_task(
    task_id: int,
    provider: MarketDataProvider | None = None,
    llm: StructuredLLM | None | object = _USE_DEFAULT,
    claimed: bool = False,
) -> None:
    """Run a Pending task end to end. Without `claimed` the task is claimed here first; if someone else already has it
    (an /execute call, a second worker) nothing happens."""
    provider = provider or get_market_data_provider()
    llm = get_llm() if llm is _USE_DEFAULT else llm
    db = database.new_session()
    try:
        if not claimed and store.claim_task(db, task_id, allow_stale=False) is None:
            log.info("task=%s not started: it is not pending (already running or finished)", task_id)
            return
        with metering(getattr(provider, "name", None)) as meter:
            try:
                Supervisor(db, provider, llm).run(task_id, claimed=True)
            finally:
                _store_usage(db, task_id, meter)
    except Exception as exc:  # a Supervisor bug must not leave the task stuck in Processing
        log.exception("Research task %s failed", task_id)
        db.rollback()
        task = db.get(ResearchTask, task_id)
        if task is not None:
            task.status = TaskStatus.FAILED
            task.error_message = f"Unexpected error: {exc}"
            task.completed_at = _now()
            db.commit()
    finally:
        db.close()


def rerun_research_step(task_id: int, step: str, provider: MarketDataProvider | None = None, llm: StructuredLLM | None | object = _USE_DEFAULT) -> None:
    """Manual retry of one failed / unavailable step; the report is rebuilt afterwards."""
    provider = provider or get_market_data_provider()
    llm = get_llm() if llm is _USE_DEFAULT else llm
    db = database.new_session()
    try:
        with metering(getattr(provider, "name", None)) as meter:
            try:
                Supervisor(db, provider, llm).rerun(task_id, step)
            finally:
                _store_usage(db, task_id, meter, add=True)
    except Exception as exc:
        log.exception("Retry of %s for task %s failed", step, task_id)
        db.rollback()
        task = db.get(ResearchTask, task_id)
        if task is not None:
            task.status = TaskStatus.FAILED
            task.error_message = f"Unexpected error during retry: {exc}"
            task.completed_at = _now()
            db.commit()
    finally:
        db.close()


def execute_task(task_id: int, provider: MarketDataProvider | None = None,
                 llm: StructuredLLM | None | object = _USE_DEFAULT) -> Literal["ran", "busy"]:
    """RUN_MODE=request: claim the task and run it inside the calling request (POST /api/research/{id}/execute).

    "busy": not claimed - another call is running it (fresh heartbeat), or it already finished; the caller reads the
    task to tell which. A Pending task is run from the start; a Pending task with a waiting manual retry runs that step;
    a Processing task whose run died (no heartbeat for STALE_RUN_SECONDS) is claimed again: a full run starts over from a
    clean state (store.reset_for_rerun), a step retry is simply tried again.
    """
    db = database.new_session()
    try:
        kind = store.claim_task(db, task_id, allow_stale=True)
        if kind is None:
            return "busy"
        task = db.get(ResearchTask, task_id)
        step = task.pending_rerun_step if task is not None else None
        if kind == "reclaimed" and not step:
            log.warning("task=%s run had stopped (no heartbeat); starting it again", task_id)
            store.reset_for_rerun(db, task_id)
    finally:
        db.close()
    if step:
        try:
            rerun_research_step(task_id, step, provider, llm)
        finally:
            _clear_pending_rerun(task_id)
    else:
        run_research_task(task_id, provider, llm, claimed=True)
    return "ran"


def _clear_pending_rerun(task_id: int) -> None:
    db = database.new_session()
    try:
        task = db.get(ResearchTask, task_id)
        if task is not None and task.pending_rerun_step:
            task.pending_rerun_step = None
            db.commit()
    finally:
        db.close()
