from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from .. import evaluation
from ..database import get_db
from ..deps import get_current_user
from ..models import User

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])


@router.get("/summary")
def my_summary(limit: int = Query(50, ge=1, le=200), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Completion rate, error recovery, response time, cost, accuracy, citation and completeness metrics over MY recent tasks only."""
    return evaluation.summarize(db, user.user_id, limit)
