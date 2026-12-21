import re

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..marketdata import get_provider
from ..models import FundamentalAnalysis, NewsAnalysis, RiskAnalysis, SupervisorRun, TechnicalAnalysis, User, UserPreference
from ..schemas import SupervisorDetail, SupervisorIn, SupervisorOut
from ..supervisor import service
from ..supervisor.pdf import build_pdf

router = APIRouter(prefix="/supervisor", tags=["supervisor"])


@router.post("/run", response_model=SupervisorDetail, status_code=201)
def run_research(data: SupervisorIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = db.get(UserPreference, user.user_id)
    try:
        return service.run(db, get_provider(), user.user_id, request=data.request, ticker=data.ticker, market=data.market,
                           default_market=pref.market if pref else "NASDAQ")
    except ValueError as e:  # the request could not be understood (no ticker)
        raise HTTPException(422, str(e))


@router.get("", response_model=list[SupervisorOut])
def list_runs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(SupervisorRun).where(SupervisorRun.user_id == user.user_id).order_by(SupervisorRun.created_at.desc())).all()


@router.get("/{run_id}", response_model=SupervisorDetail)
def get_run(run_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(SupervisorRun).where(SupervisorRun.run_id == run_id, SupervisorRun.user_id == user.user_id))
    if not row:
        raise HTTPException(404, "Run not found")
    return row


@router.get("/{run_id}/report.pdf")
def download_report_pdf(run_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(SupervisorRun).where(SupervisorRun.run_id == run_id, SupervisorRun.user_id == user.user_id))
    if not row:
        raise HTTPException(404, "Run not found")
    if not (row.result or {}).get("report"):
        raise HTTPException(409, "No report was written for this run, so there is nothing to download")
    analyses = {}  # the stored analyses this run produced; they hold the data the PDF charts are drawn from
    for name, model in (("Fundamental", FundamentalAnalysis), ("Technical", TechnicalAnalysis), ("News", NewsAnalysis), ("Risk", RiskAnalysis)):
        aid = (row.result.get("links") or {}).get(name)
        a = db.scalar(select(model).where(model.analysis_id == aid, model.user_id == user.user_id)) if aid else None
        if a:
            analyses[name] = a.result
    pdf = build_pdf(ticker=row.ticker, market=row.market, company=row.company_name, request=row.request, run_at=row.created_at, result=row.result, analyses=analyses)
    name = re.sub(r"[^A-Za-z0-9._-]", "_", f"{row.ticker}-research-report.pdf")
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})
