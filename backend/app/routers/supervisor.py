from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import ResearchReport, ResearchTask, User, UserPreference
from ..reporting.pdf import to_pdf
from ..schemas import SupervisorDetail, SupervisorIn, SupervisorOut
from ..supervisor import service

router = APIRouter(prefix="/supervisor", tags=["supervisor"])


def _task(db: Session, task_id: int, user: User) -> ResearchTask:
    t = db.scalar(select(ResearchTask).where(ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id))
    if not t:
        raise HTTPException(404, "Research task not found")
    return t


def _report(db: Session, task_id: int) -> ResearchReport | None:
    return db.scalar(select(ResearchReport).where(ResearchReport.task_id == task_id).order_by(ResearchReport.created_at.desc()).limit(1))


def _detail(db: Session, t: ResearchTask) -> SupervisorDetail:
    d = SupervisorDetail.model_validate(t)
    rep = _report(db, t.task_id)
    d.result = {**(t.result or {}), "report": rep.report_content if rep else None}
    return d


@router.post("/run", response_model=SupervisorDetail, status_code=202)
def run_research(data: SupervisorIn, background: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Starts the research and returns at once. The task runs in the background; poll GET /supervisor/{id} for live progress."""
    pref = db.get(UserPreference, user.user_id)
    try:
        task = service.create_task(db, user.user_id, request=data.request, ticker=data.ticker, market=data.market, default_market=pref.market if pref else "NASDAQ")
    except ValueError as e:  # the request could not be understood (no ticker)
        raise HTTPException(422, str(e))
    background.add_task(service.run_task, task.task_id, user.user_id)
    return _detail(db, task)


@router.get("", response_model=list[SupervisorOut])
def list_tasks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(ResearchTask).where(ResearchTask.user_id == user.user_id, ResearchTask.request.is_not(None)).order_by(ResearchTask.created_at.desc())).all()


@router.get("/{task_id}", response_model=SupervisorDetail)
def get_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _detail(db, _task(db, task_id, user))


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = _task(db, task_id, user)
    if t.status in ("Pending", "Processing"):
        raise HTTPException(409, "This research is still running")
    for model in (ResearchReport,):  # children are removed by the database cascade; the explicit delete keeps SQLite (tests) consistent
        for r in db.scalars(select(model).where(model.task_id == task_id)):
            db.delete(r)
    db.delete(t)
    db.commit()


def _rep(db: Session, task_id: int, user: User):
    t = _task(db, task_id, user)
    rep = _report(db, task_id)
    if not rep or rep.report_content.get("version") != 2:
        raise HTTPException(404, "This task has no downloadable report (it is still running, or no analysis could be completed)")
    return t, rep.report_content


@router.get("/{task_id}/report.md")
def report_markdown(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t, rep = _rep(db, task_id, user)
    return Response(rep["markdown"], media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{t.ticker}-research-report.md"'})


@router.get("/{task_id}/report.pdf")
def report_pdf(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t, rep = _rep(db, task_id, user)
    return Response(to_pdf(rep), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{t.ticker}-research-report.pdf"'})
