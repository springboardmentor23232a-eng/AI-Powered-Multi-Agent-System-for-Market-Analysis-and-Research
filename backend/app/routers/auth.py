"""Authentication endpoints: register, login, and current user profile."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.user import User, UserPreference
from app.schemas.auth import (
    AuthTokenResponse,
    UserLoginRequest,
    UserPreferenceResponse,
    UserPreferenceUpdateRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.utils.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)):
    """Register a new user account and return a JWT access token."""
    normalized_email = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip() if payload.full_name else None,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        # Concurrent registration can slip past the pre-check above; collapse to 409.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        ) from None

    settings = get_settings()
    token = create_access_token(user_id=user.user_id, email=user.email)
    return AuthTokenResponse(
        access_token=token,
        expires_in_minutes=settings.access_token_expire_minutes,
        user=UserResponse.model_validate(user),
    )


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)):
    """Authenticate an existing user and return a JWT access token."""
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    settings = get_settings()
    token = create_access_token(user_id=user.user_id, email=user.email)
    return AuthTokenResponse(
        access_token=token,
        expires_in_minutes=settings.access_token_expire_minutes,
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile."""
    return UserResponse.model_validate(current_user)


def _load_or_create_preferences(db: Session, user: User) -> UserPreference:
    """Return the caller's preference row, creating sensible defaults for new users."""
    prefs = (
        db.query(UserPreference)
        .filter(UserPreference.user_id == user.user_id)
        .first()
    )
    if prefs is None:
        prefs = UserPreference(
            user_id=user.user_id,
            preferred_market="US",
            preferred_analysis_period="1y",
            default_ticker=None,
        )
        db.add(prefs)
        db.commit()
        db.refresh(prefs)
    return prefs


@router.get("/preferences", response_model=UserPreferenceResponse)
def get_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the authenticated user's saved research preferences (defaults created on first read)."""
    prefs = _load_or_create_preferences(db, current_user)
    return UserPreferenceResponse.model_validate(prefs)


@router.put("/preferences", response_model=UserPreferenceResponse)
def update_preferences(
    payload: UserPreferenceUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update the authenticated user's own preferences only."""
    prefs = _load_or_create_preferences(db, current_user)
    prefs.preferred_market = payload.preferred_market
    prefs.preferred_analysis_period = payload.preferred_analysis_period
    normalized_ticker = (payload.default_ticker or "").strip()
    prefs.default_ticker = normalized_ticker.upper() or None
    db.commit()
    db.refresh(prefs)
    return UserPreferenceResponse.model_validate(prefs)
