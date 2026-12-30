"""Module 8: Report Generation API. Builds a research report from the Supervisor's stored results (it never re-runs the agents and
never adds content of its own). The structured report is kept on a `report` row in agent_results, and a Markdown copy is kept in the
existing research_reports table, so the Module 1 report page also shows it."""
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .. import ai_narrative, llm
from ..database import AgentResult, ResearchReport, ResearchTask, SessionLocal, SourceDocument, User, get_db, iso, utcnow
from ..report_builder import apply_ai_status, apply_narrative, build_report, filename, summary_text, to_markdown, to_pdf
from ..security import get_current_user
from ..supervisor_core import AGENTS, json_safe

router = APIRouter(prefix="/api/reports", tags=["report-generation"])


def _own_task(db: Session, user: User, task_id: int) -> ResearchTask:
    t = db.get(ResearchTask, task_id)
    if not t or t.user_id != user.user_id:
        raise HTTPException(404, "Research task not found.")
    return t


def _rows(db: Session, task_id: int) -> Dict[str, AgentResult]:
    return {r.agent_name: r for r in db.query(AgentResult).filter(AgentResult.task_id == task_id).all()}


def _payload(row: Optional[AgentResult]) -> Dict[str, Any]:
    return (row.output_json if row is not None and row.output_json else None) or {}


def collect_inputs(db: Session, task: ResearchTask):
    """The supervisor's stored results for this task, in the shape the report builder expects."""
    rows = _rows(db, task.task_id)
    sup = _payload(rows.get("supervisor"))
    if "supervisor" not in rows:
        raise HTTPException(409, "This task was not run by the Supervisor, so there are no analyses to report on. Use Multi-Agent Research.")
    agents: Dict[str, Dict[str, Any]] = {}
    for name in AGENTS:
        r = rows.get(name)
        out = _payload(r).get("output")
        done = bool(r and r.status == "completed" and out)
        agents[name] = {"status": "completed" if done else "unavailable", "output": out if done else None,
                        "reason": None if done else (r.error_message if r and r.error_message else "the agent did not return a result.")}
    rr = rows.get("risk")
    risk = _payload(rr).get("output") if rr is not None and rr.status == "completed" else None
    agents["risk"] = {"status": "completed" if risk else "unavailable", "output": risk, "reason": None if risk else (rr.error_message if rr and rr.error_message else "the agent did not return a result.")}
    docs = db.query(SourceDocument).filter(SourceDocument.task_id == task.task_id).order_by(SourceDocument.source_id).all()
    sources = [{"source_type": s.source_type, "title": s.title, "source_url": s.source_url, "published_at": iso(s.published_at),
                "retrieved_at": iso(s.retrieved_at), "content_hash": s.content_hash} for s in docs]
    request = sup.get("request") or {}
    meta = {"task_id": task.task_id, "ticker": task.ticker, "market": task.market, "company_name": task.company_name, "period": task.requested_period,
            "news_days": request.get("news_days")}
    return meta, agents, risk, sources, sup.get("report_trigger") or {}


def _with_ai(rep: Dict[str, Any]) -> Dict[str, Any]:
    """Adds model-written wording when a key is set. Any failure leaves the report rule-based and says why."""
    if not llm.available():
        return apply_ai_status(rep, "No language model is configured (set GEMINI_API_KEY), so this report uses rule-based text only.")
    try:
        return apply_narrative(rep, ai_narrative.write_narrative(rep, llm.generate))
    except llm.LLMError as exc:
        return apply_ai_status(rep, f"AI wording was not used: {exc}")
    except Exception as exc:                                    # the report must never be lost because of the model
        return apply_ai_status(rep, f"AI wording was not used ({type(exc).__name__}).")


def generate_and_store(db: Session, task: ResearchTask, force: bool = False, use_ai: bool = True) -> Dict[str, Any]:
    meta, agents, risk, sources, trigger = collect_inputs(db, task)
    if not (any(agents[n]["status"] == "completed" for n in AGENTS) and risk) and not force:
        raise HTTPException(409, "No analysis finished successfully for this task, so there is nothing to report. Run the research again.")
    rep = build_report(meta, agents, risk, sources)
    if use_ai:
        rep = _with_ai(rep)
    rep = json_safe(rep)
    md = to_markdown(rep)
    rows = _rows(db, task.task_id)
    row = rows.get("report")
    if row is None:
        row = AgentResult(task_id=task.task_id, agent_name="report")
        db.add(row)
    row.status, row.error_message = "completed", None
    row.output_json = {"output": rep, "meta": {"generated_at": rep["generated_at"], "completeness_pct": rep["completeness"]["pct"], "ai": rep.get("ai")}}
    saved = db.query(ResearchReport).filter(ResearchReport.task_id == task.task_id).order_by(ResearchReport.report_id.desc()).first()
    if saved is None:
        saved = ResearchReport(task_id=task.task_id, report_content=md)
        db.add(saved)
    saved.report_content, saved.summary, saved.limitations, saved.created_at = md, summary_text(rep), " ".join(rep["limitations"][:6]), utcnow()
    db.commit()
    return rep


def auto_generate(task_id: int) -> None:
    """Called by the Supervisor when its analyses are finished. A failure is recorded on the task, never raised."""
    try:
        with SessionLocal() as db:
            task = db.get(ResearchTask, task_id)
            _, _, _, _, trigger = collect_inputs(db, task)
            if not trigger.get("ready"):
                return
            generate_and_store(db, task)
    except Exception as exc:
        try:
            with SessionLocal() as db:
                row = db.query(AgentResult).filter(AgentResult.task_id == task_id, AgentResult.agent_name == "report").first()
                if row is None:
                    row = AgentResult(task_id=task_id, agent_name="report")
                    db.add(row)
                detail = exc.detail if isinstance(exc, HTTPException) else f"{type(exc).__name__}: {exc}"
                row.status, row.error_message = "unavailable", f"Report generation failed: {detail}"
                db.commit()
        except Exception:
            pass


def _stored(db: Session, task_id: int) -> Dict[str, Any]:
    row = _rows(db, task_id).get("report")
    out = _payload(row).get("output")
    if not out:
        raise HTTPException(404, "No report exists for this task yet." + (f" {row.error_message}" if row is not None and row.error_message else ""))
    return out


@router.get("")
def list_reports(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The caller's own reports, newest first."""
    tasks = {t.task_id: t for t in db.query(ResearchTask).filter(ResearchTask.user_id == user.user_id).all()}
    if not tasks:
        return []
    rows = (db.query(AgentResult).filter(AgentResult.agent_name == "report", AgentResult.status == "completed", AgentResult.task_id.in_(list(tasks))).order_by(AgentResult.result_id.desc()).limit(40).all())
    out: List[Dict[str, Any]] = []
    for r in rows:
        t, meta = tasks[r.task_id], _payload(r).get("meta") or {}
        out.append({"task_id": t.task_id, "ticker": t.ticker, "company_name": t.company_name, "market": t.market,
                    "generated_at": meta.get("generated_at"), "completeness_pct": meta.get("completeness_pct")})
    return out


@router.post("/tasks/{task_id}", status_code=201)
def generate(task_id: int, ai: bool = True, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """(Re)generate the report from the task's stored results."""
    task = _own_task(db, user, task_id)
    if task.status == "processing":
        raise HTTPException(409, "The research task is still running. Wait for it to finish.")
    return generate_and_store(db, task, use_ai=ai)


@router.get("/tasks/{task_id}")
def get_report(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _own_task(db, user, task_id)
    return _stored(db, task_id)


@router.get("/tasks/{task_id}/download")
def download(task_id: int, format: str = Query("pdf", pattern="^(pdf|md)$"), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _own_task(db, user, task_id)
    rep = _stored(db, task_id)
    if format == "md":
        body, media = to_markdown(rep).encode("utf-8"), "text/markdown; charset=utf-8"
    else:
        try:
            body, media = to_pdf(rep), "application/pdf"
        except ImportError:
            raise HTTPException(501, "PDF export needs the 'reportlab' package (pip install reportlab). The Markdown download still works.")
    return Response(content=body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename(rep, format)}"', "Cache-Control": "no-store"})
