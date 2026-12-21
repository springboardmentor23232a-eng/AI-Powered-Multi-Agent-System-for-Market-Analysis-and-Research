from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..risk import service
from ..marketdata import get_provider
from ..marketdata.collector import NoUsableData
from ..marketdata.providers.base import ProviderError, SymbolNotFound
from ..models import RiskAnalysis, User
from ..schemas import AnalyzeIn, RiskDetail, RiskOut

router = APIRouter(prefix="/risk", tags=["risk"])


@router.post("/analyze", response_model=RiskDetail, status_code=201)
def analyze_company(data: AnalyzeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return service.run(db, get_provider(), user.user_id, ticker=data.ticker,
                           market=data.market, company_name=data.company_name)
    except SymbolNotFound as e:
        raise HTTPException(404, str(e))
    except ProviderError as e:
        raise HTTPException(502, str(e))
    except (ValueError, NoUsableData) as e:
        raise HTTPException(422, str(e))


@router.get("", response_model=list[RiskOut])
def list_analyses(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(RiskAnalysis).where(RiskAnalysis.user_id == user.user_id).order_by(RiskAnalysis.created_at.desc())
    return db.scalars(stmt).all()


@router.get("/{analysis_id}", response_model=RiskDetail)
def analysis_detail(analysis_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(RiskAnalysis).where(RiskAnalysis.analysis_id == analysis_id, RiskAnalysis.user_id == user.user_id))
    if not row:
        raise HTTPException(404, "Analysis not found")
    return row
