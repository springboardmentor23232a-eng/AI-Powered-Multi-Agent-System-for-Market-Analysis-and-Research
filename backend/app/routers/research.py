from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import ResearchTask, User
from ..schemas import ResearchDetail, ResearchIn, ResearchOut

router = APIRouter(prefix="/research", tags=["research"])


def _out(task: ResearchTask, schema):
    obj = schema.model_validate(task)
    obj.has_report = bool(task.report)
    return obj


@router.get("", response_model=list[ResearchOut])
def history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # user identity always comes from the verified JWT, never from the request
    stmt = select(ResearchTask).where(ResearchTask.user_id == user.user_id, ResearchTask.request.is_not(None)).order_by(ResearchTask.created_at.desc())
    return [_out(t, ResearchOut) for t in db.scalars(stmt)]


@router.get("/{task_id}", response_model=ResearchDetail)
def open_report(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = db.scalar(select(ResearchTask).where(ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id))
    if not task:
        raise HTTPException(404, "Research task not found")
    return _out(task, ResearchDetail)
