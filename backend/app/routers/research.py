import hashlib

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import ResearchReport, ResearchTask, SourceDocument, User, get_db, iso, utcnow
from ..market_data import DataError, fetch_history
from ..schemas import ResearchIn
from ..security import get_current_user

router = APIRouter(prefix="/api/research", tags=["research"])


def _out(t: ResearchTask, has_report: bool):
    return {"task_id": t.task_id, "name": t.company_name, "symbol": t.ticker, "market": t.market,
            "period": t.requested_period, "status": t.status, "error": t.error_message,
            "created_at": iso(t.created_at), "completed_at": iso(t.completed_at), "has_report": has_report}


@router.get("/history")
def history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tasks = db.query(ResearchTask).filter(ResearchTask.user_id == user.user_id).order_by(ResearchTask.task_id.desc()).limit(100).all()
    ids = [t.task_id for t in tasks]
    with_report = {r[0] for r in db.query(ResearchReport.task_id).filter(ResearchReport.task_id.in_(ids)).all()} if ids else set()
    return [_out(t, t.task_id in with_report) for t in tasks]


@router.post("", status_code=201)
def create_research(body: ResearchIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Creates a research request and collects + validates the market data for it.

    No AI analysis runs here (later module). 'completed' means data collection finished;
    a report is only offered once a row exists in research_reports.
    """
    from ..market_data import build_symbol
    try:
        symbol = build_symbol(body.symbol, body.market)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    task = ResearchTask(user_id=user.user_id, ticker=symbol, company_name=body.name, market=body.market,
                        requested_period=body.period, status="pending")
    db.add(task)
    db.commit()
    task.status = "processing"
    db.commit()
    try:
        res = fetch_history(db, symbol, body.market, body.period, user.user_id)
        db.add(SourceDocument(task_id=task.task_id, source_type="market_data",
                              title=f"{symbol} OHLCV ({body.period})", source_url=res["source_url"],
                              content_hash=res["content_hash"]))
        task.status, task.completed_at = "completed", utcnow()
    except (DataError, ValueError) as exc:
        task.status, task.error_message, task.completed_at = "failed", str(exc), utcnow()
    db.commit()
    return _out(task, False)


@router.get("/{task_id}/report")
def get_report(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = db.query(ResearchTask).filter(ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id).first()
    if not task:
        raise HTTPException(404, "Research request not found.")
    rep = db.query(ResearchReport).filter(ResearchReport.task_id == task_id).order_by(ResearchReport.report_id.desc()).first()
    if not rep:
        raise HTTPException(404, "No report exists for this request yet.")
    return {"task_id": task_id, "report": rep.report_content, "summary": rep.summary,
            "limitations": rep.limitations, "created_at": iso(rep.created_at)}
