"""Authentication & user workspace endpoints: register, login, profile, preferences."""

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.api.deps import get_current_user
from app.config import get_settings
from app.database import get_db
from app.models.user import (
    PREFERENCES_COLLECTION,
    USERS_COLLECTION,
    build_preference_document,
    build_user_document,
    serialize_doc,
    utc_now,
)
from app.schemas.auth import (
    PreferenceResponse,
    PreferenceUpdate,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserResponse,
)
from app.services.auth_service import (
    create_access_token,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
settings = get_settings()


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserCreate, db: Database = Depends(get_db)):
    """Register a new user account in MongoDB and initialize default preferences."""
    normalized_email = payload.email.lower()
    existing = db[USERS_COLLECTION].find_one({"email": normalized_email})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user_doc = build_user_document(
        full_name=payload.full_name,
        email=normalized_email,
        hashed_password=hash_password(payload.password),
    )

    try:
        result = db[USERS_COLLECTION].insert_one(user_doc)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user_id = str(result.inserted_id)
    prefs_doc = build_preference_document(user_id=user_id)
    db[PREFERENCES_COLLECTION].insert_one(prefs_doc)

    created_user = serialize_doc(db[USERS_COLLECTION].find_one({"_id": result.inserted_id}))
    created_user["preferences"] = serialize_doc(prefs_doc)
    return created_user


@router.post("/login", response_model=TokenResponse)
def login_user(payload: UserLogin, db: Database = Depends(get_db)):
    """Verify email + password and issue a signed JWT access token."""
    user_doc = db[USERS_COLLECTION].find_one({"email": payload.email.lower()})
    if not user_doc or not verify_password(payload.password, user_doc["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    user = serialize_doc(user_doc)
    prefs_doc = db[PREFERENCES_COLLECTION].find_one({"user_id": user["id"]})
    user["preferences"] = serialize_doc(prefs_doc)

    access_token = create_access_token(subject=user["id"])
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=user,
    )


@router.get("/me", response_model=UserResponse)
def get_my_profile(current_user: Dict[str, Any] = Depends(get_current_user)):
    """Return the authenticated user's profile and workspace preferences."""
    return current_user


@router.put("/preferences", response_model=PreferenceResponse)
def update_my_preferences(
    payload: PreferenceUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Update preferred market (ALL / INDIA / US) and default analysis period."""
    updates: Dict[str, Any] = {"updated_at": utc_now()}
    if payload.preferred_market is not None:
        updates["preferred_market"] = payload.preferred_market
    if payload.default_period is not None:
        updates["default_period"] = payload.default_period

    updated_prefs = db[PREFERENCES_COLLECTION].find_one_and_update(
        {"user_id": current_user["id"]},
        {
            "$set": updates,
            "$setOnInsert": {
                "user_id": current_user["id"],
                **(
                    {}
                    if "preferred_market" in updates
                    else {"preferred_market": "ALL"}
                ),
                **(
                    {}
                    if "default_period" in updates
                    else {"default_period": "1y"}
                ),
            },
        },
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return serialize_doc(updated_prefs)
