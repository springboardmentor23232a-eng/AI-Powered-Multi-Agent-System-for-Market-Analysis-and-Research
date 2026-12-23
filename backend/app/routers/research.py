from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from ..database import get_db
from ..deps import get_current_user
from ..models import User, UserPreference, ResearchTask
from ..schemas import ResearchCreate, ResearchOut, ResearchDetail
from ..services.tickers import normalize_ticker
from ..services.supervised_research import run_supervised_research

router = APIRouter(prefix="/research", tags=["research"])


@router.post("", response_model=ResearchOut, status_code=201)
def start_research(data: ResearchCreate, background: BackgroundTasks,
                   db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    pref = db.get(UserPreference, user.user_id)
    market = data.market or (pref.market if pref else "NSE")
    period = data.analysis_period or (pref.analysis_period if pref else "1y")

    task = ResearchTask(
        user_id=user.user_id,                       # JWT se, browser se nahi
        ticker=normalize_ticker(data.ticker, market),
        company_name=data.company_name,
        market=market,
        requested_period=period,
        status="pending",
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    background.add_task(run_supervised_research, task.task_id)
    return task


@router.get("", response_model=list[ResearchOut])
def my_history(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.scalars(select(ResearchTask).where(ResearchTask.user_id == user.user_id)
                      .order_by(ResearchTask.created_at.desc()).limit(100)).all()


@router.get("/{task_id}", response_model=ResearchDetail)
def open_report(task_id: int, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    task = db.scalar(select(ResearchTask).options(selectinload(ResearchTask.report))
                     .where(ResearchTask.task_id == task_id,
                            ResearchTask.user_id == user.user_id))
    if not task:
        raise HTTPException(404, "Research task not found.")  # dusre ka task bhi 404
    return task


@router.get("/{task_id}/export")
def export_report(task_id: int, format: str = "md", db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    task = db.scalar(select(ResearchTask).options(selectinload(ResearchTask.report))
                     .where(ResearchTask.task_id == task_id,
                            ResearchTask.user_id == user.user_id))
    if not task or not task.report:
        raise HTTPException(404, "Report not found.")
    if format == "pdf":
        from ..services.pdf_export import markdown_to_pdf
        pdf = markdown_to_pdf(task.report.report_content, f"{task.ticker} research report")
        return Response(
            content=pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{task.ticker}_research_{task.task_id}.pdf"'},
        )
    if format != "md":
        raise HTTPException(400, "Use format=md or format=pdf.")
    name = f"{task.ticker}_research_{task.task_id}.md"
    return Response(
        content=task.report.report_content,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
