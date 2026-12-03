"""User preferences: default market and analysis period."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.market_data.markets import MARKET_LABELS, PERIOD_LABELS
from app.models import User, UserPreferences
from app.schemas import OptionOut, PreferenceOptions, PreferencesOut, PreferencesUpdate

router = APIRouter(prefix="/api/preferences", tags=["preferences"])


def get_or_create_preferences(db: Session, user: User) -> UserPreferences:
    prefs = db.get(UserPreferences, user.user_id)
    if prefs is None:
        prefs = UserPreferences(user_id=user.user_id)
        db.add(prefs)
        db.commit()
        db.refresh(prefs)
    return prefs


@router.get("/options", response_model=PreferenceOptions)
def options() -> PreferenceOptions:
    return PreferenceOptions(
        markets=[OptionOut(value=m.value, label=label) for m, label in MARKET_LABELS.items()],
        periods=[OptionOut(value=p.value, label=label) for p, label in PERIOD_LABELS.items()],
        experience_levels=[
            OptionOut(value="beginner", label="New trader - plain-language explanations"),
            OptionOut(value="professional", label="Professional - full metrics and indicators"),
        ],
    )


@router.get("", response_model=PreferencesOut)
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserPreferences:
    return get_or_create_preferences(db, user)


@router.put("", response_model=PreferencesOut)
def update_preferences(
    body: PreferencesUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> UserPreferences:
    prefs = get_or_create_preferences(db, user)
    prefs.market = body.market.value
    prefs.analysis_period = body.analysis_period.value
    prefs.experience_level = body.experience_level
    db.commit()
    db.refresh(prefs)
    return prefs
