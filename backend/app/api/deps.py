"""Shared API dependencies (e.g., JWT authentication guard)."""

from typing import Any, Dict, Optional

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database

from app.database import get_db
from app.models.user import PREFERENCES_COLLECTION, USERS_COLLECTION, serialize_doc
from app.services.auth_service import decode_access_token

# HTTPBearer extracts the token from "Authorization: Bearer <token>"
security = HTTPBearer()
optional_security = HTTPBearer(auto_error=False)


def _resolve_user_from_token(token: str, db: Database) -> Dict[str, Any]:
    user_id = decode_access_token(token)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        object_id = ObjectId(user_id)
    except InvalidId:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user identifier in token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_doc = db[USERS_COLLECTION].find_one({"_id": object_id})
    if user_doc is None or not user_doc.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = serialize_doc(user_doc)
    prefs_doc = db[PREFERENCES_COLLECTION].find_one({"user_id": user["id"]})
    user["preferences"] = serialize_doc(prefs_doc)
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Database = Depends(get_db),
) -> Dict[str, Any]:
    """Validate the Bearer JWT token and return the authenticated user document."""
    return _resolve_user_from_token(credentials.credentials, db)


def get_current_user_sse_or_header(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_security),
    token: Optional[str] = Query(default=None, description="Optional JWT token for EventSource SSE"),
    db: Database = Depends(get_db),
) -> Dict[str, Any]:
    """Authenticate via Authorization Bearer header or ?token= query param for EventSource streams."""
    raw_token = credentials.credentials if credentials else token
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _resolve_user_from_token(raw_token, db)
