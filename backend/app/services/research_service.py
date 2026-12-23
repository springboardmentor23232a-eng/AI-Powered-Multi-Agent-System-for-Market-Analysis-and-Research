"""Research tasks: starting them, running the Supervisor and reading results (Module 7).

A task is saved as "pending" and answered at once; the Supervisor then runs in
the background. Its state is written to the database after every step, so the
browser can show progress and nothing is lost if one agent fails:

    research_tasks    the request and its status
    agent_results     one row per agent, plus a "supervisor" row with plan, checks and log
    source_documents  every source, news story and filing the agents used
    research_reports  the finished report as Markdown (its structured form is the
                      "report" row in agent_results, used for the web page and the PDF)
"""

import hashlib
import json
import logging
import time
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.agents.report import render_markdown
from app.agents.supervisor import ResearchState, Supervisor, build_trace, resolve_request
from app.models import AgentResult, ResearchReport, ResearchTask, SourceDocument, User
from app.models.enums import AgentStatus, TaskStatus
from app.schemas.report import ResearchReportDocument
from app.schemas.research import ALL_AGENTS, ResearchRequest, ResearchTaskDetail, ResolvedRequest, SupervisorTrace
from app.services.market_data import MarketDataService, ProviderUnavailableError, SymbolNotFoundError

logger = logging.getLogger(__name__)

SUPERVISOR = "supervisor"
REPORT = "report"
MAX_ACTIVE_TASKS = 3  # per user, so one person cannot flood the data provider
# A run takes seconds. A task still "running" after this long was cut off by a server restart.
INTERRUPTED_AFTER = timedelta(minutes=15)
ACTIVE = (TaskStatus.PENDING, TaskStatus.RUNNING)


class TooManyActiveTasksError(Exception):
    pass


# ---------- starting a task ----------


def start_research(
    db: Session, user: User, request: ResearchRequest, market_data: MarketDataService
) -> tuple[ResearchTask, ResolvedRequest]:
    """Understand the request, check the stock exists and save a pending task."""
    _close_interrupted_tasks(db, user)
    active = db.scalar(
        select(func.count()).select_from(ResearchTask)
        .where(ResearchTask.user_id == user.user_id, ResearchTask.status.in_(ACTIVE))
    )
    if active >= MAX_ACTIVE_TASKS:
        raise TooManyActiveTasksError(f"You already have {active} research tasks running. Please wait for one to finish.")

    resolved = resolve_request(request, market_data, user.preferences.default_market, user.preferences.analysis_period)
    try:
        if not market_data.symbol_exists(resolved.ticker, resolved.market):
            raise SymbolNotFoundError(f"{resolved.ticker} was not found on {resolved.market}")
    except ProviderUnavailableError:
        resolved.notes.append("The stock could not be verified because the data provider did not answer.")

    task = ResearchTask(user_id=user.user_id, ticker=resolved.ticker, market=resolved.market,
                        requested_period=resolved.period, status=TaskStatus.PENDING)
    db.add(task)
    db.commit()
    db.refresh(task)
    return task, resolved


def _close_interrupted_tasks(db: Session, user: User) -> None:
    limit = datetime.now(UTC) - INTERRUPTED_AFTER
    stuck = db.scalars(select(ResearchTask).where(
        ResearchTask.user_id == user.user_id, ResearchTask.status.in_(ACTIVE), ResearchTask.created_at < limit))
    for task in stuck:
        task.status = TaskStatus.FAILED
        task.completed_at = datetime.now(UTC)
    db.commit()


# ---------- running it in the background ----------


def run_research(session_factory: sessionmaker, supervisor: Supervisor, task_id: int, request: ResolvedRequest) -> None:
    """Background job: run the workflow and save its state after every step."""
    started = time.perf_counter()
    with session_factory() as db:
        task = db.get(ResearchTask, task_id)
        if task is None:  # deleted before it started
            return
        task.status = TaskStatus.RUNNING
        db.commit()
        try:
            state: ResearchState = {}
            for state in supervisor.stream(request):
                _save_progress(db, task_id, state, time.perf_counter() - started)
            _save_sources(db, task_id, state)
            if state["report"] is not None:
                _save_report(db, task_id, state["report"])
            task.status = _final_status(state)
        except Exception:
            logger.exception("Research task %s failed", task_id)
            db.rollback()
            task = db.get(ResearchTask, task_id)
            if task is None:  # deleted while it was running
                return
            task.status = TaskStatus.FAILED
        task.completed_at = datetime.now(UTC)
        db.commit()


def _final_status(state: ResearchState) -> TaskStatus:
    good = sum(run.status == AgentStatus.SUCCESS for run in state["runs"].values())
    if good == 0:
        return TaskStatus.FAILED
    return TaskStatus.COMPLETED if good == len(state["request"].agents) else TaskStatus.PARTIAL


def _as_json(model: BaseModel) -> dict:
    # Through JSON text on purpose: dates become strings and NaN becomes null.
    return json.loads(model.model_dump_json())


def save_agent_result(db: Session, task_id: int, name: str, status: AgentStatus,
                      output: BaseModel | None, error: str | None = None) -> None:
    row = db.scalar(select(AgentResult).where(AgentResult.task_id == task_id, AgentResult.agent_name == name))
    if row is None:
        row = AgentResult(task_id=task_id, agent_name=name)
        db.add(row)
    row.status, row.error_message = status, error
    row.output_json = None if output is None else _as_json(output)


def _save_progress(db: Session, task_id: int, state: ResearchState, seconds: float) -> None:
    for agent, run in state["runs"].items():
        save_agent_result(db, task_id, agent, run.status, state["results"].get(agent), run.error)
    save_agent_result(db, task_id, SUPERVISOR, AgentStatus.SUCCESS, build_trace(state, seconds))
    db.commit()


def _save_sources(db: Session, task_id: int, state: ResearchState) -> None:
    seen = set()

    def add(source_type, title, url, published_at, retrieved_at):
        key = hashlib.sha256(f"{source_type}|{title}|{url}".encode()).hexdigest()
        if key in seen:
            return
        seen.add(key)
        db.add(SourceDocument(task_id=task_id, source_type=source_type, title=title and title[:500],
                              source_url=url and url[:2048], published_at=published_at,
                              retrieved_at=retrieved_at, content_hash=key))

    for result in state["results"].values():
        if result is None:
            continue
        for source in result.sources:
            add("market_data", source.provider + (f": {source.note}" if source.note else ""), source.url, None, source.retrieved_at)
        for article in getattr(result, "articles", []):
            add("filing" if article.kind == "official" else "news", article.title, article.url,
                article.published_at, result.generated_at)


def _save_report(db: Session, task_id: int, report: ResearchReportDocument) -> None:
    save_agent_result(db, task_id, REPORT, AgentStatus.SUCCESS, report)
    db.add(ResearchReport(task_id=task_id, report_content=render_markdown(report), summary=report.summary.text,
                          limitations="\n".join([*report.gaps, *report.limitations])))


# ---------- reading ----------


def get_task(db: Session, user: User, task_id: int) -> ResearchTask | None:
    """The user's own task, or None (also when it belongs to someone else)."""
    return db.scalar(select(ResearchTask).where(ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id))


def get_agent_output(db: Session, task_id: int, name: str) -> AgentResult | None:
    return db.scalar(select(AgentResult).where(AgentResult.task_id == task_id, AgentResult.agent_name == name))


def get_report(db: Session, task_id: int) -> ResearchReportDocument | None:
    row = get_agent_output(db, task_id, REPORT)
    return ResearchReportDocument.model_validate(row.output_json) if row and row.output_json else None


def get_report_markdown(db: Session, task_id: int) -> str | None:
    return db.scalar(select(ResearchReport.report_content).where(ResearchReport.task_id == task_id))


def task_detail(db: Session, task: ResearchTask) -> ResearchTaskDetail:
    row = get_agent_output(db, task.task_id, SUPERVISOR)
    trace = SupervisorTrace.model_validate(row.output_json) if row and row.output_json else None
    runs = trace.runs if trace else []
    wanted = trace.request.agents if trace else list(ALL_AGENTS)
    done = {run.agent for run in runs}
    return ResearchTaskDetail(
        task_id=task.task_id, ticker=task.ticker, market=task.market, requested_period=task.requested_period,
        status=task.status, created_at=task.created_at, completed_at=task.completed_at,
        agents=runs, pending_agents=[a for a in wanted if a not in done] if task.status in ACTIVE else [], trace=trace,
        has_report=get_report_markdown(db, task.task_id) is not None,
    )


def delete_task(db: Session, task: ResearchTask) -> None:
    # The database removes agent results, sources and the report with the task (ON DELETE CASCADE).
    db.execute(delete(ResearchTask).where(ResearchTask.task_id == task.task_id))
    db.commit()


def list_research_history(
    db: Session, user: User, limit: int, offset: int
) -> tuple[list[ResearchTask], int]:
    base = select(ResearchTask).where(ResearchTask.user_id == user.user_id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    items = db.scalars(
        base.order_by(ResearchTask.created_at.desc(), ResearchTask.task_id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(items), total
