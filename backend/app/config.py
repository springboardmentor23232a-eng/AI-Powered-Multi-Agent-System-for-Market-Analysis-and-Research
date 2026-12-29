import json
import os
from pathlib import Path
from typing import List, Optional, Union
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Base directory for backend (parent of app/)
BASE_DIR = Path(__file__).resolve().parent.parent

VALID_LLM_PROVIDERS = {"openai", "gemini", "anthropic", "openai_compatible", "disabled"}
_INSECURE_SECRET_MARKERS = ("default-insecure-key", "replace_with", "changeme", "your_secret")
_PLACEHOLDER_MARKERS = ("replace_with", "your_password", "your_llm_api_key", "your_api_key")


def normalize_database_url(url: str) -> str:
    """
    Normalizes postgres:// and postgresql:// connection URLs to SQLAlchemy's psycopg 3 driver
    (postgresql+psycopg://) for managed PostgreSQL compatibility.
    """
    cleaned = (url or "").strip()
    if cleaned.startswith("postgres://"):
        return cleaned.replace("postgres://", "postgresql+psycopg://", 1)
    if cleaned.startswith("postgresql://"):
        return cleaned.replace("postgresql://", "postgresql+psycopg://", 1)
    return cleaned


class Settings(BaseSettings):
    """
    Application Settings for FinCrew.
    Automatically loads configuration from environment variables or .env file.
    """

    APP_NAME: str = "FinCrew"
    ENV: str = "development"
    DEBUG: bool = True
    PORT: int = 8000

    # PostgreSQL Database URL (reads from backend/.env or environment variable; generic fallback for developers)
    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/fincrew_db"

    # CORS Allowed Origins for Frontend (React / Vite / Vercel)
    CORS_ORIGINS: Union[str, List[str]] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # JWT Authentication Settings (Module 1 Auth stage)
    SECRET_KEY: str = "default-insecure-key-must-be-set-in-env"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Module 8: AI Research Report Generator (Configurable LLM Provider)
    LLM_PROVIDER: str = "openai"  # openai | gemini | anthropic | openai_compatible | disabled
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_API_KEY: Optional[str] = None
    LLM_BASE_URL: Optional[str] = None
    LLM_TIMEOUT_SECONDS: float = 25.0
    OPENAI_API_KEY: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None

    # Profile Avatar Upload Settings
    AVATAR_UPLOAD_DIR: str = str(BASE_DIR / "uploads" / "avatars")
    AVATAR_MAX_BYTES: int = 2 * 1024 * 1024  # 2 MB

    # SMS / Phone OTP Settings (Server-Side Only — Never Expose to Frontend)
    SMS_PROVIDER: str = "disabled"  # disabled | twilio | msg91
    TWILIO_ACCOUNT_SID: Optional[str] = None
    TWILIO_AUTH_TOKEN: Optional[str] = None
    TWILIO_FROM_NUMBER: Optional[str] = None
    MSG91_AUTH_KEY: Optional[str] = None
    MSG91_TEMPLATE_ID: Optional[str] = None
    SMS_TIMEOUT_SECONDS: float = 15.0

    # Email OTP Verification & Login Settings (Server-Side Only — Never Expose to Frontend)
    EMAIL_PROVIDER: str = "disabled"  # disabled | resend | sendgrid | smtp
    EMAIL_API_KEY: Optional[str] = None
    EMAIL_FROM: Optional[str] = None
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_USE_TLS: bool = True
    EMAIL_TIMEOUT_SECONDS: float = 15.0

    OTP_EXPIRY_SECONDS: int = 300
    OTP_RESEND_COOLDOWN_SECONDS: int = 60
    OTP_MAX_ATTEMPTS: int = 5
    OTP_RATE_LIMIT_PER_HOUR: int = 5

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        """Parse comma-separated or JSON-array strings into normalized allowed origins."""
        if isinstance(v, str):
            raw = v.strip()
            if raw.startswith("["):
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, list):
                        return [str(o).strip().rstrip("/") for o in parsed if str(o).strip()]
                except json.JSONDecodeError:
                    pass
            return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
        if isinstance(v, list):
            return [str(origin).strip().rstrip("/") for origin in v if str(origin).strip()]
        return v

    @property
    def is_production(self) -> bool:
        """Returns True when running in production mode."""
        return (self.ENV or "").strip().lower() == "production"

    @property
    def normalized_database_url(self) -> str:
        """Returns DATABASE_URL normalized for SQLAlchemy + psycopg 3."""
        return normalize_database_url(self.DATABASE_URL)

    def _has_configured_llm_key(self) -> bool:
        """Checks server-side LLM API key presence without exposing any secret value."""
        provider = (self.LLM_PROVIDER or "").strip().lower()
        candidates: List[Optional[str]] = [self.LLM_API_KEY]
        if provider == "openai":
            candidates.extend([self.OPENAI_API_KEY, os.getenv("OPENAI_API_KEY")])
        elif provider == "gemini":
            candidates.extend([self.GEMINI_API_KEY, os.getenv("GEMINI_API_KEY")])
        elif provider == "anthropic":
            candidates.extend([self.ANTHROPIC_API_KEY, os.getenv("ANTHROPIC_API_KEY")])

        for candidate in candidates:
            if isinstance(candidate, str):
                cleaned = candidate.strip()
                if cleaned and not any(m in cleaned.lower() for m in _PLACEHOLDER_MARKERS):
                    return True
        return False

    def validate_production_readiness(self) -> None:
        """
        Validates required production settings when ENV=production.
        Fails fast with actionable, secret-free error messages.
        No-op in non-production environments so local dev and unit tests remain unaffected.
        """
        if not self.is_production:
            return

        errors: List[str] = []

        if self.DEBUG:
            errors.append("DEBUG must be False when ENV=production.")

        secret = (self.SECRET_KEY or "").strip()
        if (
            len(secret) < 32
            or any(marker in secret.lower() for marker in _INSECURE_SECRET_MARKERS)
        ):
            errors.append(
                "SECRET_KEY must be set to a secure random string of at least 32 characters in production."
            )

        db_url = self.normalized_database_url
        if (
            not db_url
            or not db_url.startswith("postgresql+psycopg://")
            or any(marker in db_url.lower() for marker in _PLACEHOLDER_MARKERS)
        ):
            errors.append(
                "DATABASE_URL must be a valid PostgreSQL connection URL in production."
            )

        origins = self.CORS_ORIGINS if isinstance(self.CORS_ORIGINS, list) else []
        if not origins:
            errors.append("CORS_ORIGINS must define at least one allowed frontend origin in production.")
        else:
            for origin in origins:
                if origin == "*":
                    errors.append(
                        "CORS_ORIGINS cannot contain wildcard '*' when allow_credentials=True in production."
                    )
                    break
                if not (origin.startswith("https://") or origin.startswith("http://")):
                    errors.append("Each entry in CORS_ORIGINS must begin with https:// or http://.")
                    break

        provider = (self.LLM_PROVIDER or "").strip().lower()
        if provider not in VALID_LLM_PROVIDERS:
            errors.append(
                f"LLM_PROVIDER must be one of {sorted(VALID_LLM_PROVIDERS)}."
            )
        elif provider in ("openai", "gemini", "anthropic") and not self._has_configured_llm_key():
            errors.append(
                f"LLM_API_KEY (or provider API key) must be configured server-side when LLM_PROVIDER='{provider}' in production."
            )

        if errors:
            raise ValueError("Invalid FinCrew production configuration: " + " ".join(errors))

    model_config = SettingsConfigDict(
        # Check both backend/.env and current working directory .env
        env_file=(BASE_DIR / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


# Singleton instance of settings to import across the application
settings = Settings()

