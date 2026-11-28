from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, ResearchTask, ResearchReport, UserPreference, utcnow
from app.schemas import ResearchCreate, ResearchOut
from app.services.fundamental_analysis import get_fundamental_agent
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/research", tags=["Research history"])

@router.post("", response_model=ResearchOut, status_code=201)
@router.post("/start", response_model=ResearchOut, status_code=201)
def create_research(payload: ResearchCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    preference = db.query(UserPreference).filter_by(user_id=user.id).first()
    market = payload.market or (preference.default_market if preference else "NASDAQ")
    analysis_period = payload.analysis_period or (preference.default_analysis_period if preference else "1 Year")
    
    clean_ticker = payload.ticker.strip().upper()
    clean_company = payload.company_name.strip()
    
    task = ResearchTask(
        user_id=user.id,
        company_name=clean_company,
        ticker=clean_ticker,
        market=market,
        analysis_period=analysis_period,
        status="processing"
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    try:
        agent = get_fundamental_agent()
        report_data = agent.run_analysis(
            company_name=clean_company,
            ticker=clean_ticker,
            market=market,
            analysis_period=analysis_period
        )
        
        assessment = report_data.get("overall_fundamental_assessment", {})
        summary_text = assessment.get("synopsis") or f"Fundamental analysis completed for {clean_company} ({clean_ticker})."
        ml_sec = report_data.get("ml_financial_health_classification", {})
        limits_text = ml_sec.get("disclaimer") or "Automated fundamental research report."

        report_record = ResearchReport(
            task_id=task.id,
            summary=summary_text,
            report_content=report_data,
            limitations=limits_text
        )
        db.add(report_record)
        task.status = "completed"
        task.completed_at = utcnow()
        db.commit()
        db.refresh(task)
    except ValueError as ve:
        logger.warning(f"Research analysis rejected for {clean_ticker}: {ve}")
        task.status = "failed"
        task.completed_at = utcnow()
        err_report = ResearchReport(
            task_id=task.id,
            summary=f"Analysis failed: {ve}",
            report_content={
                "error": str(ve),
                "ticker": clean_ticker,
                "company_name": clean_company,
                "market": market,
                "status": "failed"
            },
            limitations="Company not covered in dataset and external provider feeds returned no financial statements."
        )
        db.add(err_report)
        db.commit()
        db.refresh(task)
    except Exception as exc:
        logger.error(f"Unexpected error executing Fundamental Analysis Agent for {clean_ticker}: {exc}", exc_info=True)
        task.status = "failed"
        task.completed_at = utcnow()
        db.commit()
        db.refresh(task)

    return task

@router.get("/history", response_model=list[ResearchOut])
def history(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.query(ResearchTask).filter(ResearchTask.user_id == user.id).order_by(ResearchTask.created_at.desc()).all()

@router.get("/{task_id}", response_model=ResearchOut)
def get_task(task_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    task = db.query(ResearchTask).filter(ResearchTask.id == task_id, ResearchTask.user_id == user.id).first()
    if not task:
        raise HTTPException(404, "Research task not found.")
    return task

@router.get("/{task_id}/report")
def get_report(task_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    task = db.query(ResearchTask).filter(ResearchTask.id == task_id, ResearchTask.user_id == user.id).first()
    if not task:
        raise HTTPException(404, "Research task not found.")
    if not task.report:
        raise HTTPException(404, "A report is not available yet for this task.")
    return task.report.report_content
