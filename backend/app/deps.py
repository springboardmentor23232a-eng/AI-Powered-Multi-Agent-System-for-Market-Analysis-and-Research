"""Shared FastAPI dependencies: database session, current user, market data provider."""

import secrets

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.market_data.base import MarketDataProvider
from app.market_data.provider import get_market_data_provider
from app.models import User
from app.security import ACCESS_COOKIE, CSRF_COOKIE, CSRF_HEADER, TokenError, decode_access_token

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": "Bearer"}
    )


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Identify the user from the verified JWT - never from a user_id sent by the client.

    Browsers send the token in an HTTP-only cookie; API clients may use an
    `Authorization: Bearer` header instead. Cookie-authenticated requests that
    change data must also send the CSRF token (double-submit cookie pattern).
    """
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token, via_cookie = auth_header[7:].strip(), False
    else:
        token, via_cookie = request.cookies.get(ACCESS_COOKIE), True

    if not token:
        raise _unauthorized("Not signed in")

    if via_cookie and request.method not in SAFE_METHODS:
        cookie_value = request.cookies.get(CSRF_COOKIE)
        header_value = request.headers.get(CSRF_HEADER)
        if not cookie_value or not header_value or not secrets.compare_digest(cookie_value, header_value):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token missing or invalid")

    try:
        user_id = decode_access_token(token)
    except TokenError as exc:
        raise _unauthorized(f"{exc}. Please sign in again.") from exc

    user = db.get(User, user_id)
    if user is None:
        raise _unauthorized("Account not found. Please sign in again.")
    return user


def get_provider() -> MarketDataProvider:
    return get_market_data_provider()
