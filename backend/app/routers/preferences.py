from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import User, UserPreference, get_db
from ..schemas import PreferencesIn
from ..security import get_current_user

router = APIRouter(prefix="/api/preferences", tags=["preferences"])


def _get_or_create(db: Session, user: User) -> UserPreference:
    pref = db.query(UserPreference).filter(UserPreference.user_id == user.user_id).first()
    if pref is None:
        pref = UserPreference(user_id=user.user_id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def _out(p: UserPreference):
    return {"preferred_market": p.preferred_market, "analysis_period": p.analysis_period}


@router.get("")
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _out(_get_or_create(db, user))


@router.put("")
def put_preferences(body: PreferencesIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = _get_or_create(db, user)
    pref.preferred_market, pref.analysis_period = body.preferred_market, body.analysis_period
    db.commit()
    return _out(pref)
