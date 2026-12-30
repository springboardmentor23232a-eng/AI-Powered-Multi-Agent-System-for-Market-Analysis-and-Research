"""Authentication, password hashing, and JWT utilities."""

from datetime import datetime, timedelta, timezone
import re
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.user import User

password_hasher = PasswordHash.recommended()
bearer_scheme = HTTPBearer(auto_error=False)

_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # OpenAI / provider sk-* keys and masked key fragments
    (re.compile(r"sk-[A-Za-z0-9*_-]{6,}"), "[REDACTED_API_KEY]"),
    # Bearer & JWT tokens
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._-]+", re.IGNORECASE), r"\1[REDACTED_TOKEN]"),
    (re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{6,}"), "[REDACTED_JWT]"),
    # Query parameters or key=value pairs for secrets/passwords
    (
        re.compile(r"((?:api[_-]?key|password|passwd|secret|jwt[_-]?secret|access_token|token)\s*[:=]\s*['\"]?)([^'\"\s&]+)", re.IGNORECASE),
        r"\1[REDACTED]",
    ),
    # Database connection strings containing embedded passwords
    (
        re.compile(r"((?:postgresql(?:\+[a-z0-9]+)?|postgres)://[^:@/\s]+:)([^@/\s]+)(@)", re.IGNORECASE),
        r"\1[REDACTED]\3",
    ),
)


def redact_sensitive_text(text: str) -> str:
    """Scrub API keys, JWTs, Bearer tokens, passwords, and DB credentials from strings."""
    cleaned = str(text or "")
    for pattern, repl in _REDACTION_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned


def hash_password(password: str) -> str:
    """Hash a plain-text password using Argon2/Bcrypt recommended settings."""
    return password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against a stored hash."""
    try:
        return password_hasher.verify(plain_password, hashed_password)
    except Exception:
        return False


def create_access_token(user_id: str, email: str) -> str:
    """Create a signed JWT access token."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": user_id,
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve the currently authenticated user from a Bearer JWT token."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token subject is missing.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.user_id == user_id).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
