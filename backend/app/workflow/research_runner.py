"""Runs one research task end to end and records every step in the database.

Since Module 7 the Supervisor Agent (app.supervisor, a LangGraph graph) manages the process: it understands the request,
plans the steps (market data, technical, fundamental, news, risk, report), assigns each to its specialised agent and tracks
progress in the task_steps table. This function keeps its name and signature, so the router and older callers are unchanged.
"""

import logging
from datetime import datetime, timezone

from app import database
from app.agents.llm import StructuredLLM, get_llm
from app.market_data.base import MarketDataProvider
from app.market_data.provider import get_market_data_provider
from app.models import ResearchTask, TaskStatus
from app.supervisor.graph import Supervisor

log = logging.getLogger(__name__)
_USE_DEFAULT = object()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def run_research_task(
    task_id: int,
    provider: MarketDataProvider | None = None,
    llm: StructuredLLM | None | object = _USE_DEFAULT,
) -> None:
    provider = provider or get_market_data_provider()
    llm = get_llm() if llm is _USE_DEFAULT else llm
    db = database.new_session()
    try:
        Supervisor(db, provider, llm).run(task_id)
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
        Supervisor(db, provider, llm).rerun(task_id, step)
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
