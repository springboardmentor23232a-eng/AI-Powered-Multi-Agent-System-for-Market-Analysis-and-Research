"""Research tasks and user-specific research history."""

from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import get_current_user, get_provider
from app.market_data.base import MarketDataProvider
from app.market_data.markets import AnalysisPeriod, InvalidTickerError, Market, normalize_ticker
from app.models import AgentResult, ResearchTask, TaskStatus, TaskStep, User
from app.routers.preferences import get_or_create_preferences
from app.config import get_settings
from app.schemas import ParseBody, ResearchCreate, ResearchTaskDetail, ResearchTaskOut
from app.supervisor import store
from app.supervisor.planner import build_plan
from app.supervisor.request_parser import ProviderSearchError, from_structured, parse_request
from app.supervisor.types import ParsedRequest
from app.workflow import report_cache
from app.workflow.pdf_export import full_pdf, simple_pdf
from app.workflow.xlsx_report import build_xlsx
from app.supervisor.registry import AGENTS, SIMULATE_MODES, SIMULATE_STEPS
from app.workflow.research_runner import execute_task, rerun_research_step, run_research_task

router = APIRouter(prefix="/api/research", tags=["research"])


def report_filename(task: ResearchTask, ext: str) -> str:
    """StockIT_TCS_2026-12-24_report.pdf: ticker and the day the report was generated (UTC)."""
    when = (task.report.created_at if task.report and task.report.created_at else task.created_at)
    safe = "".join(ch if ch.isalnum() or ch in "-." else "_" for ch in task.ticker)
    return f"StockIT_{safe}_{when:%Y-%m-%d}_report.{ext}"


def _to_out(task: ResearchTask, model=ResearchTaskOut):
    out = model.model_validate(task)
    out.has_report = task.report is not None
    out.stalled = store.is_stalled(task)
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


def _clean_simulate(sim: dict[str, str] | None) -> dict[str, str]:
    """Demo faults are honoured only when DEMO_FAULTS_ENABLED=true; otherwise the field is ignored.
    Allowed: {"news" | "fundamental" | "technical": "fail_once" | "fail_always" | "incomplete"} ("fail" means fail_always)."""
    if not sim or not get_settings().demo_faults_enabled:
        return {}
    cleaned = {k: ("fail_always" if v == "fail" else v) for k, v in sim.items()}
    return {k: v for k, v in cleaned.items() if k in SIMULATE_STEPS and v in SIMULATE_MODES}


def _understand(body_text, body_choice_ticker, body_choice_market, provider, prefs):
    try:
        return parse_request(body_text, provider, prefs.market, prefs.analysis_period, prefs.experience_level,
                             override_ticker=body_choice_ticker, override_market=body_choice_market.value if body_choice_market else None)
    except ProviderSearchError as exc:
        raise HTTPException(status_code=502, detail=f"Could not look up the company right now: {exc}") from exc


def _outcome_error(outcome) -> HTTPException:
    return HTTPException(status_code=422, detail={"message": outcome.message or "Could not understand the request",
                                                  "status": outcome.status, "choices": [c.model_dump() for c in outcome.choices]})


@router.get("/capabilities")
def capabilities(user: User = Depends(get_current_user)) -> dict:
    """run_mode "request": after starting a task the browser calls POST /api/research/{id}/execute, which runs it."""
    s = get_settings()
    return {"demo_faults_enabled": s.demo_faults_enabled, "run_mode": s.run_mode}


@router.post("/parse")
def parse_only(body: ParseBody, user: User = Depends(get_current_user), db: Session = Depends(get_db),
               provider: MarketDataProvider = Depends(get_provider)) -> dict:
    """Understand a request and preview the plan without running anything."""
    prefs = get_or_create_preferences(db, user)
    outcome = _understand(body.request_text, body.choice_ticker, body.choice_market, provider, prefs)
    plan = build_plan(outcome.parsed, provider) if outcome.status == "ok" else None
    return {"outcome": outcome.model_dump(mode="json"), "plan": plan.model_dump(mode="json") if plan else None,
            "demo_faults_enabled": get_settings().demo_faults_enabled}


@router.post("", response_model=ResearchTaskOut, status_code=status.HTTP_202_ACCEPTED)
def start_research(
    body: ResearchCreate,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    provider: MarketDataProvider = Depends(get_provider),
) -> ResearchTaskOut:
    prefs = get_or_create_preferences(db, user)
    if body.request_text and body.request_text.strip() and not body.ticker:
        outcome = _understand(body.request_text, body.choice_ticker, body.choice_market, provider, prefs)
        if outcome.status != "ok":
            raise _outcome_error(outcome)
        parsed = outcome.parsed
        market, period = Market(parsed.market), AnalysisPeriod(parsed.period)
        ticker = parsed.ticker
        peers = [p.ticker for p in parsed.peers] or None
    else:
        market = body.market or Market(prefs.market)
        period = body.period or AnalysisPeriod(prefs.analysis_period)
        try:
            ticker = normalize_ticker(body.ticker, market)
            peers = [normalize_ticker(p, market) for p in body.peers] if body.peers else None
        except InvalidTickerError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        parsed = from_structured(ticker, market, period, peers, body.focus, prefs.experience_level,
                                 market_defaulted=body.market is None, period_defaulted=body.period is None)
        parsed.request_text = body.request_text
    parsed.simulate = _clean_simulate(body.simulate)
    return _queue_task(parsed, ticker, market, period, peers, user, db, provider, background)


def _queue_task(parsed: ParsedRequest, ticker: str, market: Market, period: AnalysisPeriod, peers: list[str] | None, user: User,
                db: Session, provider: MarketDataProvider, background: BackgroundTasks) -> ResearchTaskOut:
    plan = build_plan(parsed, provider)
    task = ResearchTask(
        user_id=user.user_id,
        ticker=ticker,
        company_name=parsed.company_name,
        market=market.value,
        requested_period=period.value,
        peers=peers,
        status=TaskStatus.PENDING,
    )
    db.add(task)
    db.flush()
    store.create_request_and_steps(db, task, parsed, plan)
    db.commit()
    db.refresh(task)
    if not get_settings().inline_execution:  # RUN_MODE=request: the browser's POST .../execute runs it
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


RAN = ("completed", "completed_with_gaps", "unavailable", "failed")  # a step that was attempted and finished one way or another
GOOD_STEPS = ("completed", "completed_with_gaps")


@router.get("/stats")
def research_stats(limit: int = Query(default=5, ge=1, le=12), user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """Dashboard numbers from the user's own tasks: tasks run, agent success rate, and the latest runs with each step's outcome."""
    total = db.scalar(select(func.count()).select_from(ResearchTask).where(ResearchTask.user_id == user.user_id)) or 0
    rows = db.execute(
        select(TaskStep.status, func.count()).join(ResearchTask, ResearchTask.task_id == TaskStep.task_id)
        .where(ResearchTask.user_id == user.user_id, TaskStep.step != "report", TaskStep.attempts > 0).group_by(TaskStep.status)).all()
    counts = {st: n for st, n in rows}
    ran = sum(n for st, n in counts.items() if st in RAN)
    good = sum(n for st, n in counts.items() if st in GOOD_STEPS)
    tasks = db.scalars(
        select(ResearchTask).where(ResearchTask.user_id == user.user_id)
        .options(selectinload(ResearchTask.request), selectinload(ResearchTask.steps), selectinload(ResearchTask.agent_results),
                 selectinload(ResearchTask.report))
        .order_by(ResearchTask.created_at.desc(), ResearchTask.task_id.desc()).limit(limit)).all()
    recent = []
    for t in tasks:
        view = store.steps_view(t) if t.request else {"steps": [], "scope": None, "mode": None}
        res = {a.agent_name: a.output_json for a in t.agent_results if a.status == "completed" and a.output_json}
        risk, news = res.get("risk_analysis"), res.get("news_analysis")
        recent.append({
            "task_id": t.task_id, "ticker": t.ticker, "company_name": t.company_name, "market": t.market, "period": t.requested_period,
            "created_at": t.created_at.isoformat() if t.created_at else None, "has_report": t.report is not None,
            "status": "Partial" if t.status == TaskStatus.COMPLETED and t.request and t.request.report_status == "Partial" else t.status,
            "scope": view.get("scope") or "Full analysis", "mode": view.get("mode") or "full",
            "companies": [c["ticker"] for c in view.get("companies", [])],
            "report_status": t.request.report_status if t.request else None,
            "risk_level": risk["overall_risk"]["level"] if risk else None,
            "sentiment": (news.get("overall") or {}).get("label") if news and news.get("items") else None,
            "steps": [{"step": s_["step"], "label": s_["label"], "status": s_["status"], "role": s_.get("role")} for s_ in view["steps"]],
        })
    return {"tasks_run": total, "steps_ran": ran, "steps_succeeded": good,
            "agent_success_rate": (good / ran) if ran else None,
            "success_rate_basis": "finished agent steps (completed or completed with gaps) / agent steps that ran; not-needed and skipped steps are left out",
            "recent": recent}


HISTORY_STATUSES = ("Pending", "Processing", "Completed", "Partial", "Failed")
ROUTES = ("full", "focus", "comparison")


def history_row(t: ResearchTask, risk_level: str | None = None) -> dict:
    """One research-history row: what was asked, how it was routed, how it ended."""
    req = t.request
    plan = (req.plan if req else None) or {}
    status = t.status
    if status == TaskStatus.COMPLETED and req and req.report_status == "Partial":
        status = "Partial"
    return {"task_id": t.task_id, "ticker": t.ticker, "company_name": t.company_name, "market": t.market, "period": t.requested_period,
            "request_text": req.request_text if req else None, "scope": plan.get("scope") or "Full analysis", "mode": plan.get("mode") or "full",
            "companies": [c["ticker"] for c in plan.get("companies", [])], "status": status, "task_status": t.status,
            "report_status": req.report_status if req else None, "report_note": req.report_note if req else None,
            "error_message": t.error_message, "risk_level": risk_level, "has_report": t.report is not None,
            "created_at": t.created_at.isoformat() if t.created_at else None, "completed_at": t.completed_at.isoformat() if t.completed_at else None}


@router.get("/history")
def research_history_page(
    q: str | None = Query(default=None, max_length=100, description="ticker, company name or request text"),
    status_: str | None = Query(default=None, alias="status", description="Pending | Processing | Completed | Partial | Failed"),
    route: str | None = Query(default=None, description="full | focus | comparison"),
    sort: str = Query(default="newest", pattern="^(newest|oldest)$"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Previous research reports, searchable and filterable, newest first, 20 at a time. Only the user's own tasks."""
    if status_ and status_ not in HISTORY_STATUSES:
        raise HTTPException(status_code=422, detail=f"status must be one of {', '.join(HISTORY_STATUSES)}")
    if route and route not in ROUTES:
        raise HTTPException(status_code=422, detail=f"route must be one of {', '.join(ROUTES)}")
    order = (ResearchTask.created_at.desc(), ResearchTask.task_id.desc()) if sort == "newest" else (ResearchTask.created_at.asc(), ResearchTask.task_id.asc())
    tasks = db.scalars(select(ResearchTask).where(ResearchTask.user_id == user.user_id)
                       .options(selectinload(ResearchTask.request), selectinload(ResearchTask.report)).order_by(*order)).all()
    rows = [history_row(t) for t in tasks]
    if q and q.strip():
        needle = q.strip().lower()
        rows = [r for r in rows if needle in " ".join(str(x or "") for x in (r["ticker"], r["company_name"], r["request_text"], " ".join(r["companies"]))).lower()]
    if status_:
        rows = [r for r in rows if r["status"] == status_]
    if route:
        rows = [r for r in rows if r["mode"] == route]
    page = rows[offset: offset + limit]
    ids = [r["task_id"] for r in page]
    if ids:  # the risk level of each row on this page, read from its stored risk analysis
        for tid, out in db.execute(select(AgentResult.task_id, AgentResult.output_json).where(
                AgentResult.task_id.in_(ids), AgentResult.agent_name == "risk_analysis", AgentResult.status == "completed")).all():
            level = ((out or {}).get("overall_risk") or {}).get("level")
            next(r for r in page if r["task_id"] == tid)["risk_level"] = level
    counts = {s_: 0 for s_ in HISTORY_STATUSES}
    for r in [history_row(t) for t in tasks]:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {"items": page, "total": len(rows), "offset": offset, "limit": limit, "has_more": offset + limit < len(rows),
            "status_counts": counts, "all_total": len(tasks)}


@router.post("/{task_id}/rerun", response_model=ResearchTaskOut, status_code=status.HTTP_202_ACCEPTED)
def rerun_research(task_id: int, background: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                   provider: MarketDataProvider = Depends(get_provider)) -> ResearchTaskOut:
    """Run the same request again as a new task (fresh data); the old task and its report are kept."""
    stmt = select(ResearchTask).where(ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id)
    old = db.scalar(stmt.options(selectinload(ResearchTask.request)))
    if old is None:
        raise HTTPException(status_code=404, detail="Research task not found")
    if old.request is not None:
        parsed = ParsedRequest.model_validate(old.request.parsed)
    else:  # tasks from before the Supervisor: rebuild the request from the task's own fields
        prefs = get_or_create_preferences(db, user)
        parsed = from_structured(old.ticker, Market(old.market), AnalysisPeriod(old.requested_period), old.peers, None, prefs.experience_level)
    parsed.simulate = _clean_simulate(parsed.simulate)
    return _queue_task(parsed, old.ticker, Market(old.market), AnalysisPeriod(old.requested_period), old.peers, user, db, provider, background)


@router.get("/{task_id}", response_model=ResearchTaskDetail)
def research_detail(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _to_out(_get_owned_task(db, user, task_id, detail=True), ResearchTaskDetail)


@router.get("/{task_id}/steps")
def research_steps(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    stmt = select(ResearchTask).where(ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id)
    task = db.scalar(stmt.options(selectinload(ResearchTask.request), selectinload(ResearchTask.steps)))
    if task is None:
        raise HTTPException(status_code=404, detail="Research task not found")
    return store.steps_view(task)


@router.post("/{task_id}/steps/{step}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_step(task_id: int, step: str, background: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db),
               provider: MarketDataProvider = Depends(get_provider)) -> dict:
    """Run one failed or unavailable step again (one manual attempt beyond the automatic limit) and rebuild the report."""
    stmt = select(ResearchTask).where(ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id)
    task = db.scalar(stmt.options(selectinload(ResearchTask.request), selectinload(ResearchTask.steps)))
    if task is None:
        raise HTTPException(status_code=404, detail="Research task not found")
    row = next((r for r in task.steps if r.step == step), None)
    if row is None or step == "report":
        raise HTTPException(status_code=404, detail="Unknown step")
    if row.status == "not_needed":
        raise HTTPException(status_code=409, detail="This step was not needed for this request, so there is nothing to retry")
    if task.status in (TaskStatus.PENDING, TaskStatus.PROCESSING):
        raise HTTPException(status_code=409, detail="Task is still running")
    if step == "market_data":
        raise HTTPException(status_code=409, detail="Market data failed, so there is nothing to build on. Start a new research task.")
    if row.status not in ("failed", "unavailable"):
        raise HTTPException(status_code=409, detail="Only a failed or unavailable step can be retried")
    if row.attempts == 0:
        raise HTTPException(status_code=409, detail="This step is not available for this data source, so retrying cannot help")
    if get_settings().inline_execution:
        # RUN_MODE=request: waits as Pending for POST .../execute, which runs this step (the page polls while it waits)
        task.status = TaskStatus.PENDING
        task.pending_rerun_step = step
        db.commit()
        return {"task_id": task.task_id, "step": step, "status": "retry queued"}
    task.status = TaskStatus.PROCESSING  # the page polls while the task is processing
    db.commit()
    background.add_task(rerun_research_step, task.task_id, step, provider)
    return {"task_id": task.task_id, "step": step, "status": "retry started"}


@router.post("/{task_id}/execute", response_model=ResearchTaskOut)
def execute_research(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                     provider: MarketDataProvider = Depends(get_provider)) -> ResearchTaskOut:
    """Run the task inside this request and return its final status (RUN_MODE=request; works in either mode).

    Safe to call twice: the task is taken with one atomic claim, so only one call runs it. A finished task is returned as
    it is; one that is running elsewhere gives 409; one whose run died (no heartbeat for a while) is started again."""
    task = _get_owned_task(db, user, task_id)
    if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
        return _to_out(task)
    db.close()  # the run uses its own session; don't hold this connection for minutes
    outcome = execute_task(task_id, provider)
    db.expire_all()
    task = _get_owned_task(db, user, task_id)
    if outcome == "busy" and task.status not in (TaskStatus.COMPLETED, TaskStatus.FAILED):
        raise HTTPException(status_code=409, detail="This research is already running")
    return _to_out(task)


@router.get("/{task_id}/report.md", response_class=PlainTextResponse)
def download_report(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = _get_owned_task(db, user, task_id)
    if task.report is None:
        raise HTTPException(status_code=404, detail="Report not ready")
    filename = report_filename(task, "md")
    return PlainTextResponse(
        task.report.report_content,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _cache_key(task, kind: str, variant: str) -> tuple:
    """One report is one row: its id and creation time change whenever the report is generated again."""
    return (kind, variant, task.task_id, task.report.report_id, task.report.created_at)


@router.get("/{task_id}/report.pdf")
def download_report_pdf(task_id: int, variant: Literal["full", "simple"] = "full", user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    """The full detailed report (cover page, every section, charts), or variant=simple: summaries, key numbers, charts, sources."""
    stmt = select(ResearchTask).where(ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id)
    task = db.scalar(stmt.options(selectinload(ResearchTask.report), selectinload(ResearchTask.request), selectinload(ResearchTask.agent_results)))
    if task is None:
        raise HTTPException(status_code=404, detail="Research task not found")
    if task.report is None:
        raise HTTPException(status_code=404, detail="Report not ready")
    filename = report_filename(task, "pdf")
    if variant == "simple":
        filename = filename.replace("_report.pdf", "_simple_summary.pdf")
    body = report_cache.get_or_build(_cache_key(task, "pdf", variant), lambda: simple_pdf(task) if variant == "simple" else full_pdf(task))
    return Response(
        body,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{task_id}/report.xlsx")
def download_report_xlsx(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(ResearchTask).where(ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id)
    task = db.scalar(stmt.options(selectinload(ResearchTask.report), selectinload(ResearchTask.request), selectinload(ResearchTask.steps),
                                  selectinload(ResearchTask.agent_results), selectinload(ResearchTask.source_documents)))
    if task is None:
        raise HTTPException(status_code=404, detail="Research task not found")
    if task.report is None:
        raise HTTPException(status_code=404, detail="Report not ready")
    results = {a.agent_name: a.output_json for a in task.agent_results if a.status == "completed"}
    failures = {a.agent_name: a.error_message for a in task.agent_results if a.status == "failed" and a.error_message}
    filename = report_filename(task, "xlsx")
    body = report_cache.get_or_build(_cache_key(task, "xlsx", "full"), lambda: build_xlsx(task, results, failures))
    return Response(
        body,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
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
