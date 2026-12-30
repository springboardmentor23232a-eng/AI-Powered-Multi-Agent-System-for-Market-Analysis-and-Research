"""Module 10: Testing and Evaluation API. Measures the system from what it has already stored. It never re-runs an agent: accuracy is checked by
recomputing each reported figure with independent formulas, and operational metrics come from the Supervisor's own records."""
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .. import llm
from ..database import AgentResult, ResearchTask, User, get_db
from ..evaluation import evaluate_task, operational, to_markdown
from ..security import get_current_user
from ..supervisor_core import AGENTS
from . import reports, risk as risk_router

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])
EXPORT_TASKS = 5


def _task_records(db: Session, user: User) -> List[Dict[str, Any]]:
    tasks = db.query(ResearchTask).filter(ResearchTask.user_id == user.user_id).order_by(ResearchTask.task_id.desc()).limit(200).all()
    if not tasks:
        return []
    rows: Dict[int, Dict[str, AgentResult]] = {}
    for r in db.query(AgentResult).filter(AgentResult.task_id.in_([t.task_id for t in tasks])).all():
        rows.setdefault(r.task_id, {})[r.agent_name] = r
    out = []
    for t in tasks:
        tr = rows.get(t.task_id, {})
        if "supervisor" not in tr:
            continue                                         # tasks from the older single-agent flow are not part of this evaluation
        agents = {}
        for name in AGENTS:
            r = tr.get(name)
            meta = reports._payload(r).get("meta") or {}
            agents[name] = {"status": r.status if r else "unavailable", "attempts": meta.get("attempts") or 0, "duration_s": meta.get("duration_s")}
        rep = tr.get("report")
        rmeta = reports._payload(rep).get("meta") or {}
        splan = (reports._payload(tr.get("supervisor")).get("output") or {}).get("ai_plan") or {}
        ai_usage = llm.add_usage(splan.get("usage") if splan.get("used") else None, (rmeta.get("ai") or {}).get("usage") if (rmeta.get("ai") or {}).get("used") else None)
        out.append({"task_id": t.task_id, "ai_usage": ai_usage, "ticker": t.ticker, "market": t.market, "status": t.status, "created_at": t.created_at, "completed_at": t.completed_at,
                    "agents": agents, "report": bool(rep and rep.status == "completed"), "report_pct": rmeta.get("completeness_pct")})
    return out


def _evaluate(db: Session, user: User, task: ResearchTask) -> Dict[str, Any]:
    meta, agents, risk, _, _ = reports.collect_inputs(db, task)
    try:
        report = reports._stored(db, task.task_id)
    except HTTPException:
        report = None
    prices, _, err = risk_router.load_prices(db, task.ticker, task.market, user.user_id)
    ev = evaluate_task(meta, agents, risk, report, prices, err)
    ev["company_name"] = task.company_name
    return ev


@router.get("")
def overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Operational metrics over the caller's finished Multi-Agent Research tasks, plus a per-task list."""
    recs = _task_records(db, user)
    op = operational(recs)
    listing = [{"task_id": r["task_id"], "ticker": r["ticker"], "market": r["market"], "status": r["status"], "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                "report": r["report"], "report_pct": r["report_pct"]} for r in recs[:40]]
    return {"operational": op, "tasks": listing}


@router.get("/tasks/{task_id}")
def evaluate_one(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Accuracy, citation and completeness checks for one task."""
    return _evaluate(db, user, reports._own_task(db, user, task_id))


@router.get("/export")
def export(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """A Markdown document of the aggregate metrics and the latest completed tasks' checks, for the project report."""
    recs = _task_records(db, user)
    evals = []
    for r in [x for x in recs if x["status"] == "completed"][:EXPORT_TASKS]:
        try:
            evals.append(_evaluate(db, user, reports._own_task(db, user, r["task_id"])))
        except HTTPException:
            continue
    body = to_markdown(operational(recs), evals).encode("utf-8")
    return Response(content=body, media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="evaluation_results.md"', "Cache-Control": "no-store"})
