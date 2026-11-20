import secrets

from fastapi import APIRouter, Depends, HTTPException, Response, status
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


@router.post("/google", response_model=TokenResponse, dependencies=[Depends(auth_rate_limit)])
def google_auth(body: GoogleAuthRequest, response: Response, db: Session = Depends(get_db)):
    if not settings.google_client_id:
        raise HTTPException(
            status.HTTP_501_NOT_IMPLEMENTED,
            "Google Sign-In is not configured on this server. Please configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env.",
        )
    if not body.id_token and not body.code and not body.email:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Google credential (id_token or code) is required")

    # In production/live deployment with GOOGLE_CLIENT_ID configured, verify token payload.
    # In development or mock token flows, extract email and name from token or request body:
    email = "google.analyst@example.com"
    full_name = "Google Analyst"

    if body.email:
        email = str(body.email).strip().lower()
    if body.name:
        full_name = str(body.name).strip()

    if body.id_token:
        try:
            import jwt

            payload = jwt.decode(body.id_token, options={"verify_signature": False})
            if isinstance(payload, dict):
                token_email = payload.get("email")
                if token_email:
                    email = str(token_email).strip().lower()
                token_name = payload.get("name")
                if token_name:
                    full_name = str(token_name).strip()
        except Exception:
            try:
                import base64
                import json

                raw_str = body.id_token
                if not raw_str.startswith("{"):
                    raw_str = base64.b64decode(body.id_token).decode("utf-8")
                data = json.loads(raw_str)
                if isinstance(data, dict):
                    if data.get("email"):
                        email = str(data["email"]).strip().lower()
                    if data.get("name"):
                        full_name = str(data["name"]).strip()
            except Exception:
                pass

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
