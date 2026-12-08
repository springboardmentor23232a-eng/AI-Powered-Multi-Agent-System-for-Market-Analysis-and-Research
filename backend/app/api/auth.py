import secrets
import threading
import time

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.ratelimit import auth_rate_limit
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.schemas.research import GoogleAuthRequest, LoginRequest, RegisterRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])

_NONCE_TTL_SECONDS = 600
_NONCE_LOCK = threading.Lock()
_PENDING_NONCES: dict[str, float] = {}


def _issue_google_nonce() -> str:
    now = time.monotonic()
    nonce = secrets.token_urlsafe(32)
    with _NONCE_LOCK:
        expired = [k for k, exp in _PENDING_NONCES.items() if exp <= now]
        for k in expired:
            del _PENDING_NONCES[k]
        _PENDING_NONCES[nonce] = now + _NONCE_TTL_SECONDS
    return nonce


def _consume_google_nonce(nonce: str | None) -> bool:
    if not nonce:
        return False
    now = time.monotonic()
    with _NONCE_LOCK:
        exp = _PENDING_NONCES.pop(nonce, None)
    return exp is not None and exp > now


def set_auth_cookies(response: Response, token: str) -> str:
    csrf_token = secrets.token_urlsafe(32)
    max_age = settings.jwt_expire_minutes * 60
    # access_token cookie: HttpOnly, SameSite=Lax, Secure only in production
    response.set_cookie(
        key="access_token",
        value=token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
        path="/",
    )
    # csrf_token cookie: readable by frontend JS, SameSite=Lax, Secure only in production
    response.set_cookie(
        key="csrf_token",
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        samesite="lax",
        secure=settings.is_production,
        path="/",
    )
    return csrf_token


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(auth_rate_limit)])
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    user = User(email=email, password_hash=hash_password(body.password), full_name=body.full_name)
    db.add(user)
    db.commit()
    token = create_access_token(str(user.user_id))
    # Registration does not auto-login; auth cookies are set exclusively on POST /auth/login
    return TokenResponse(access_token=token)


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(auth_rate_limit)])
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
    token = create_access_token(str(user.user_id))
    csrf = set_auth_cookies(response, token)
    return TokenResponse(access_token=token, csrf_token=csrf)


@router.post("/google/nonce", dependencies=[Depends(auth_rate_limit)])
def create_google_nonce(response: Response):
    cid = (settings.google_client_id or "").strip()
    if not cid or cid.startswith("dev-") or "placeholder" in cid.lower():
        raise HTTPException(
            status.HTTP_501_NOT_IMPLEMENTED,
            "Google Sign-In is not configured on this server. Please configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env.",
        )
    nonce = _issue_google_nonce()
    response.set_cookie(
        key="google_oauth_nonce",
        value=nonce,
        max_age=_NONCE_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
        path="/",
    )
    return {"nonce": nonce}


@router.post("/google", response_model=TokenResponse, dependencies=[Depends(auth_rate_limit)])
def google_auth(
    body: GoogleAuthRequest,
    response: Response,
    db: Session = Depends(get_db),
    google_oauth_nonce: str | None = Cookie(default=None),
):
    cid = (settings.google_client_id or "").strip()
    if not cid or cid.startswith("dev-") or "placeholder" in cid.lower():
        raise HTTPException(
            status.HTTP_501_NOT_IMPLEMENTED,
            "Google Sign-In is not configured on this server. Please configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env.",
        )
    if not body.id_token:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Google id_token is required")
    if not body.nonce:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google login nonce is required")
    if not google_oauth_nonce:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing Google login nonce cookie")
    if google_oauth_nonce != body.nonce:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google login nonce binding")
    if not _consume_google_nonce(body.nonce):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid, expired, or replayed Google login nonce")
    response.delete_cookie(key="google_oauth_nonce", path="/", samesite="lax")

    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    try:
        payload = google_id_token.verify_oauth2_token(
            body.id_token,
            google_requests.Request(),
            audience=cid,
        )
    except Exception as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired Google ID token") from exc

    if not isinstance(payload, dict):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google ID token payload")
    if payload.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google token issuer")
    if payload.get("email_verified") is not True or not payload.get("email"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google account email is not verified")
    if payload.get("nonce") != body.nonce:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google token nonce")

    email = str(payload["email"]).strip().lower()
    full_name = str(payload.get("name") or email.split("@")[0]).strip()

    user = db.scalar(select(User).where(User.email == email))
    if not user:
        user = User(email=email, password_hash=hash_password(secrets.token_urlsafe(32)), full_name=full_name)
        db.add(user)
        db.commit()

    token = create_access_token(str(user.user_id))
    csrf = set_auth_cookies(response, token)
    return TokenResponse(access_token=token, csrf_token=csrf)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(key="access_token", path="/", samesite="lax")
    response.delete_cookie(key="csrf_token", path="/", samesite="lax")
    return {"status": "ok"}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"user_id": str(user.user_id), "email": user.email, "full_name": user.full_name, "preferences": user.preferences}


@router.get("/providers")
def auth_providers():
    return {
        "google": bool(settings.google_client_id),
        "google_client_id": settings.google_client_id if settings.google_client_id else None,
        "is_placeholder_client_id": bool(settings.google_client_id and ("dev-" in settings.google_client_id or "placeholder" in settings.google_client_id)),
        "email_password": True,
    }
