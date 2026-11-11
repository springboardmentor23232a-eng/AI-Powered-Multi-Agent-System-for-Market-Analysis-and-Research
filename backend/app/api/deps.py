import secrets
import uuid

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import User

bearer = HTTPBearer(auto_error=False)


def current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    token: str | None = None
    from_cookie = False

    # 1. Prefer Authorization: Bearer <token> if explicitly provided (e.g. tests, Postman, non-browser callers)
    if creds is not None and creds.credentials:
        token = creds.credentials
        from_cookie = False
    elif request.cookies.get("access_token"):
        # 2. Fall back to HttpOnly access_token cookie
        token = request.cookies.get("access_token")
        from_cookie = True

    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")

    # 3. If authenticated via cookie, enforce double-submit CSRF protection on mutating methods
    if from_cookie and request.method in ("POST", "PUT", "DELETE", "PATCH"):
        cookie_csrf = request.cookies.get("csrf_token")
        header_csrf = request.headers.get("X-CSRF-Token") or request.headers.get("x-csrf-token")
        if not cookie_csrf or not header_csrf or not secrets.compare_digest(cookie_csrf, header_csrf):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF token missing or invalid")

    # 4. Verify JWT signature & expiration
    sub = decode_access_token(token)
    if sub is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")

    try:
        user_uuid = uuid.UUID(sub)
    except (ValueError, TypeError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid user identifier in token")

    user = db.get(User, user_uuid)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    return user
