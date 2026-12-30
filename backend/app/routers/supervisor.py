"""Module 7: Supervisor Agent API. Runs the Fundamental, Technical, News and Risk agents for one request, with bounded retries,
validation and honest 'unavailable' results. Progress and results are stored in the existing research_tasks, agent_results
and source_documents tables, so nothing new has to be created in the database.

The agents are the existing Module 3-5 report functions, called directly (their endpoints and behaviour are unchanged)."""
import os
import threading
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import ai_narrative, llm
from ..database import AgentResult, ResearchTask, SessionLocal, SourceDocument, User, get_db, iso, utcnow
from ..schemas import Market, Period
from ..security import get_current_user
from ..supervisor_core import (AGENT_LABEL, AGENT_MODULE, AGENTS, AgentError, Deps, agent_summary, extract_sources, is_transient_status,
                               json_safe, parse_iso, public_state, run_supervisor)
from . import fundamentals, news, reports, technical
from .risk import build_risk, clean_symbol

router = APIRouter(prefix="/api/supervisor", tags=["supervisor-agent"])
_RUNNING: Dict[int, int] = {}             # task_id -> user_id for tasks whose worker thread is alive in this process
_LOCK = threading.Lock()
ROWS = ("supervisor",) + AGENTS + ("risk",)


class SupervisorIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=30)
    market: Market
    period: Period = "1y"
    news_days: int = Field(default=30, ge=7, le=90)
    company_name: Optional[str] = Field(default=None, max_length=200)
    question: Optional[str] = Field(default=None, max_length=300)          # optional research focus, read by the AI planner when one is configured


def _settings():
    try:
        retries = max(0, min(5, int(os.environ.get("AGENT_MAX_RETRIES", "2"))))
    except ValueError:
        retries = 2
    try:
        delay = max(0.0, min(30.0, float(os.environ.get("AGENT_RETRY_DELAY", "2"))))
    except ValueError:
        delay = 2.0
    return retries, delay


# ------------------------------------------------------------------ agent adapters
def _call_agent(name: str, req: Dict[str, Any], user_id: int) -> Dict[str, Any]:
    """Run one Module 3-5 agent with its own database session. HTTP errors become AgentError, marked transient only when a retry can help."""
    from fastapi import HTTPException as HE
    with SessionLocal() as db:
        user = db.get(User, user_id)
        try:
            if name == "fundamental":
                out = fundamentals.fundamental_report(req["symbol"], req["market"], user=user, db=db)
            elif name == "technical":
                out = technical.technical_report(req["symbol"], req["market"], req["period"], user=user, db=db)
            elif name == "news":
                out = news.news_report(req["symbol"], req["market"], req["news_days"], user=user, db=db)
            else:
                raise AgentError(f"Unknown agent '{name}'.", False)
        except HE as exc:
            db.rollback()
            raise AgentError(f"{exc.detail}", is_transient_status(exc.status_code))
        except (OSError, TimeoutError) as exc:                      # network trouble: a retry may work
            db.rollback()
            raise AgentError(f"Network error ({type(exc).__name__}): {exc}", True)
        out = json_safe(out)
        out.pop("series", None)                                     # chart rows are not needed here and are large
        return out


def _call_risk(view: Dict[str, Dict[str, Any]], req: Dict[str, Any], user_id: int) -> Dict[str, Any]:
    with SessionLocal() as db:
        user = db.get(User, user_id)
        sym = clean_symbol(req["symbol"], req["market"])
        return json_safe(build_risk(db, user, sym, req["market"], view))


# ------------------------------------------------------------------ persistence
class _Store:
    """Writes the supervisor's progress into the existing tables. One instance per task, used only by the worker thread."""

    def __init__(self, task_id: int):
        self.task_id, self.written = task_id, set()

    def _rows(self, db: Session) -> Dict[str, AgentResult]:
        return {r.agent_name: r for r in db.query(AgentResult).filter(AgentResult.task_id == self.task_id).all()}

    def update(self, state: Dict[str, Any]):
        with SessionLocal() as db:
            rows = self._rows(db)
            pub = public_state(state)
            sup = rows.get("supervisor")
            if sup:
                sup.status = "running" if state["status"] == "running" else state["status"]
                sup.output_json = json_safe({k: v for k, v in pub.items() if k != "agents"} | {"agent_status": {n: a["status"] for n, a in pub["agents"].items()}})
                sup.error_message = state.get("error")
            for name in AGENTS + ("risk",):
                a, row = state["agents"][name], rows.get(name)
                if not row:
                    continue
                row.status = "running" if a["status"] == "failed" else a["status"]      # 'failed' only exists between an attempt and 'unavailable'
                row.error_message = a.get("reason") if a["status"] in ("unavailable", "retrying", "failed") else None
                terminal = a["status"] in ("completed", "unavailable")
                meta = {k: a.get(k) for k in ("attempts", "duration_s", "started_at", "finished_at", "problems")}
                if terminal and name not in self.written:
                    row.output_json = json_safe({"output": a.get("output"), "meta": meta})
                    self.written.add(name)
                elif not terminal:
                    row.output_json = json_safe({"output": None, "meta": meta})
            db.commit()

    def save_sources(self, state: Dict[str, Any]):
        with SessionLocal() as db:
            task = db.get(ResearchTask, self.task_id)
            for a in AGENTS:
                o = state["agents"][a].get("output") or {}
                name = o.get("name") or o.get("company")
                if name and name != task.ticker:
                    task.company_name = task.company_name or name
                    break
            for doc in extract_sources(state["agents"]):
                db.add(SourceDocument(task_id=self.task_id, source_type=doc["source_type"], title=doc["title"] or "(untitled)",
                                      source_url=doc["source_url"], published_at=parse_iso(doc["published_at"]),
                                      retrieved_at=parse_iso(doc["retrieved_at"]) or utcnow(), content_hash=doc["content_hash"]))
            db.commit()

    def close(self, state: Dict[str, Any]):
        """Marks the task finished. Done last, after the report exists, because the page stops polling once the task is not 'processing'."""
        with SessionLocal() as db:
            task = db.get(ResearchTask, self.task_id)
            task.status = state["status"] if state["status"] in ("completed", "failed") else "failed"
            task.error_message = state.get("error")
            task.completed_at = utcnow()
            db.commit()


def _worker(task_id: int, user_id: int, request: Dict[str, Any]):
    store = _Store(task_id)
    retries, delay = _settings()
    deps = Deps(run_agent=lambda name, req: _call_agent(name, req, user_id), run_risk=lambda view, req: _call_risk(view, req, user_id),
                on_update=store.update, max_retries=retries, retry_delay=delay,
                plan_llm=(lambda req, purposes: ai_narrative.plan_with_model(req, purposes, llm.generate)) if llm.available() else None)
    try:
        final = run_supervisor(request, deps)
        store.update(final)
        store.save_sources(final)
        reports.auto_generate(task_id)                                       # Module 8: build the report once the analyses are finished
        store.close(final)
    except Exception as exc:                                                 # last resort: never leave a task 'processing' forever
        with SessionLocal() as db:
            t = db.get(ResearchTask, task_id)
            if t:
                t.status, t.error_message, t.completed_at = "failed", f"The supervisor stopped unexpectedly ({type(exc).__name__}): {exc}", utcnow()
                db.commit()
    finally:
        with _LOCK:
            _RUNNING.pop(task_id, None)


# ------------------------------------------------------------------ API
def _own_task(db: Session, user: User, task_id: int) -> ResearchTask:
    t = db.get(ResearchTask, task_id)
    if not t or t.user_id != user.user_id:
        raise HTTPException(404, "Research task not found.")
    return t


def _expire_orphan(db: Session, task: ResearchTask):
    """A task still 'processing' with no live worker (the server restarted) would otherwise look busy forever."""
    if task.status == "processing" and task.task_id not in _RUNNING:
        task.status, task.error_message, task.completed_at = "failed", "The task was interrupted (the server restarted). Start it again.", utcnow()
        db.commit()


def _task_json(t: ResearchTask) -> Dict[str, Any]:
    return {"task_id": t.task_id, "ticker": t.ticker, "company_name": t.company_name, "market": t.market, "period": t.requested_period,
            "status": t.status, "error_message": t.error_message, "created_at": iso(t.created_at), "completed_at": iso(t.completed_at)}


@router.get("/ai")
def ai_status(user: User = Depends(get_current_user)):
    """Whether a language model is configured (never the key). The pages use it to say what will write the plan and report wording."""
    return llm.status()


@router.post("/ai/test")
def ai_test(user: User = Depends(get_current_user)):
    """One tiny call to the model so a wrong key or model name shows its real error before a research run."""
    try:
        res = llm.generate("Answer with JSON only.", 'Return {"ok": true}', max_tokens=2048)
        return {"ok": True, "model": res["model"], "message": "The language model answered.", "usage": res["usage"]}
    except llm.LLMError as exc:
        return {"ok": False, "model": llm.status()["model"], "message": str(exc)}


@router.post("/tasks", status_code=202)
def start_task(body: SupervisorIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sym = clean_symbol(body.ticker, body.market)
    with _LOCK:
        if any(uid == user.user_id for uid in _RUNNING.values()):
            raise HTTPException(409, "A research task is already running for your account. Wait for it to finish.")
        task = ResearchTask(user_id=user.user_id, ticker=sym, company_name=body.company_name, market=body.market,
                            requested_period=body.period, status="processing")
        db.add(task)
        db.flush()
        for name in ROWS:
            db.add(AgentResult(task_id=task.task_id, agent_name=name, status="running" if name == "supervisor" else "pending"))
        db.commit()
        _RUNNING[task.task_id] = user.user_id
    question = " ".join((body.question or "").split())[:300] or None
    request = {"symbol": body.ticker.strip(), "market": body.market, "period": body.period, "news_days": body.news_days, "question": question}
    threading.Thread(target=_worker, args=(task.task_id, user.user_id, request), daemon=True).start()
    return _task_json(task)


@router.get("/tasks")
def list_tasks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The caller's own supervisor runs, newest first."""
    ids = {r.task_id for r in db.query(AgentResult.task_id).filter(AgentResult.agent_name == "supervisor").all()}
    rows = (db.query(ResearchTask).filter(ResearchTask.user_id == user.user_id).order_by(ResearchTask.task_id.desc()).limit(60).all())
    out = []
    for t in rows:
        if t.task_id not in ids:
            continue
        _expire_orphan(db, t)
        out.append(_task_json(t))
        if len(out) == 15:
            break
    return out


@router.get("/tasks/{task_id}")
def task_detail(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = _own_task(db, user, task_id)
    _expire_orphan(db, t)
    db.refresh(t)
    rows = {r.agent_name: r for r in db.query(AgentResult).filter(AgentResult.task_id == task_id).all()}
    sup = (rows.get("supervisor").output_json if rows.get("supervisor") else None) or {}
    agents = []
    for name in AGENTS + ("risk",):
        r = rows.get(name)
        payload = (r.output_json if r else None) or {}
        meta, output = payload.get("meta") or {}, payload.get("output")
        agents.append({"agent": name, "label": AGENT_LABEL[name], "module": AGENT_MODULE[name], "status": r.status if r else "pending",
                       "reason": r.error_message if r else None, "attempts": meta.get("attempts", 0), "duration_s": meta.get("duration_s"),
                       "started_at": meta.get("started_at"), "finished_at": meta.get("finished_at"), "problems": meta.get("problems") or [],
                       "summary": agent_summary(name, output)})
    risk_row = rows.get("risk")
    risk = ((risk_row.output_json or {}).get("output") if risk_row else None)
    n_sources = db.query(SourceDocument).filter(SourceDocument.task_id == task_id).count()
    rep_row = rows.get("report")
    report = {"available": bool(rep_row and rep_row.status == "completed"), "error": rep_row.error_message if rep_row and rep_row.status != "completed" else None,
              "generated_at": ((rep_row.output_json or {}).get("meta") or {}).get("generated_at") if rep_row else None}
    return {"task": _task_json(t), "interpretation": sup.get("interpretation"), "plan": sup.get("plan") or [], "events": sup.get("events") or [],
            "orchestrator": sup.get("orchestrator"), "report_trigger": sup.get("report_trigger"), "conflicts": sup.get("conflicts") or [],
            "agents": agents, "risk": risk, "source_count": n_sources, "report": report,
            "running": t.status == "processing"}


@router.get("/tasks/{task_id}/agents/{agent}")
def agent_output(task_id: int, agent: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _own_task(db, user, task_id)
    if agent not in AGENTS + ("risk",):
        raise HTTPException(404, "Unknown agent.")
    r = db.query(AgentResult).filter(AgentResult.task_id == task_id, AgentResult.agent_name == agent).first()
    payload = (r.output_json if r else None) or {}
    if payload.get("output") is None:
        raise HTTPException(404, f"The {AGENT_LABEL[agent]} agent has no result for this task"
                                 + (f": {r.error_message}" if r and r.error_message else "."))
    return {"agent": agent, "status": r.status, "meta": payload.get("meta"), "output": payload["output"]}


@router.get("/tasks/{task_id}/sources")
def task_sources(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _own_task(db, user, task_id)
    rows = db.query(SourceDocument).filter(SourceDocument.task_id == task_id).order_by(SourceDocument.source_id).all()
    return [{"source_type": s.source_type, "title": s.title, "url": s.source_url, "published_at": iso(s.published_at),
             "retrieved_at": iso(s.retrieved_at), "content_hash": s.content_hash} for s in rows]
