"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
import secrets
from typing import List
from dotenv import load_dotenv
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

# Explicitly load backend/.env (and root .env as fallback) via python-dotenv regardless of CWD
_BACKEND_DIR = Path(__file__).resolve().parent.parent
_PROJECT_ROOT = _BACKEND_DIR.parent
load_dotenv(_BACKEND_DIR / ".env", override=False)
load_dotenv(_PROJECT_ROOT / ".env", override=False)

# Per-process cryptographic fallback used ONLY outside production when JWT_SECRET_KEY is omitted.
# Never a hardcoded static literal in source code.
_EPHEMERAL_DEV_JWT_SECRET = secrets.token_urlsafe(48)

_KNOWN_INSECURE_JWT_SECRETS = frozenset(
    {
        "",
        "change-me-in-production-use-strong-random-secret",
        "replace-with-a-secure-random-256-bit-secret",
        "secret",
        "dev-secret",
        "changeme",
    }
)


def is_placeholder_secret(value: str) -> bool:
    """Detect common placeholder strings so fake keys are never sent to external APIs."""
    cleaned = (value or "").strip().lower()
    if not cleaned:
        return True
    placeholder_markers = (
        "your-openai-api-key",
        "your-api-key",
        "your_api_key",
        "your_news_api_key",
        "your-news-api-key",
        "your_newsapi_key",
        "your-newsapi-key",
        "api_key_here",
        "api-key-here",
        "sk-your-",
        "replace-with",
        "changeme",
        "<openai_api_key>",
        "sk-proj-your",
        "paste-your",
        "...",
        "***",
    )
    return any(marker in cleaned for marker in placeholder_markers)


class Settings(BaseSettings):
    """Typed environment settings with safe local defaults."""

    app_name: str = "Multi-Agent Stock Research Analyst"
    app_version: str = "1.0.0"
    environment: str = "development"
    log_level: str = "INFO"

    # Database: PostgreSQL primary (postgresql+psycopg://...), SQLite optional local dev fallback
    database_url: str = "sqlite:///./stock_analyst.db"
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_recycle: int = 1800
    db_echo: bool = False

    # JWT Security (no insecure static fallback; strong explicit secret required in production)
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 120
    _jwt_auto_generated: bool = False

    # CORS & Transport Security
    frontend_origin: str = "http://localhost:5173"
    enforce_https: bool = False
    trusted_hosts: str = "*"

    # Market Data & Supervisor Orchestration
    market_data_provider: str = "yfinance"
    supervisor_max_attempts: int = 2
    # Set to true to force agents to run one at a time (prevents TPM exhaustion on
    # Groq free-tier models like openai/gpt-oss-120b which have an 8K TPM limit).
    # Automatically derived from is_groq when not explicitly set via env.
    llm_sequential_agents: bool = False

    # LLM Configuration (OPENAI_API_KEY primary, LLM_API_KEY alias; deterministic fallback when omitted/unreachable)
    llm_provider: str = "auto"
    openai_api_key: str = ""
    llm_api_key: str = ""
    groq_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_base_url: str = ""
    llm_temperature: float = 0.1
    llm_timeout_seconds: float = 75
    llm_max_retries: int = 2
    llm_verify_connectivity: bool = True

    # News API Configuration (optional - Yahoo/yfinance & graceful degradation when omitted)
    news_api_key: str = ""
    news_api_base_url: str = "https://newsapi.org/v2"

    model_config = SettingsConfigDict(
        env_file=str(_BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @model_validator(mode="after")
    def _apply_provider_and_security_defaults(self) -> "Settings":
        """Apply Ollama/Groq model defaults and non-production ephemeral JWT fallback without static secrets."""
        provider = (self.llm_provider or "auto").strip().lower()
        model_explicit = "llm_model" in self.model_fields_set and bool((self.llm_model or "").strip())
        if provider == "ollama" and not model_explicit:
            self.llm_model = "llama3.2"
        elif provider == "groq" and not model_explicit:
            # llama-3.3-70b-versatile: production-tier, 280 T/s, 131k context window
            self.llm_model = "llama-3.3-70b-versatile"

        raw_jwt = (self.jwt_secret_key or "").strip()
        if not raw_jwt:
            self._jwt_auto_generated = True
            if not self.is_production:
                self.jwt_secret_key = _EPHEMERAL_DEV_JWT_SECRET
        return self

    @property
    def is_production(self) -> bool:
        return (self.environment or "").strip().lower() in {"production", "prod"}

    @property
    def effective_database_url(self) -> str:
        """Normalize bare postgresql:// or postgres:// URLs to use the psycopg v3 driver."""
        raw = (self.database_url or "").strip()
        if raw.startswith("postgres://"):
            return "postgresql+psycopg://" + raw[len("postgres://") :]
        if raw.startswith("postgresql://"):
            return "postgresql+psycopg://" + raw[len("postgresql://") :]
        return raw

    @property
    def is_postgresql(self) -> bool:
        return self.effective_database_url.startswith("postgresql")

    @property
    def database_backend(self) -> str:
        return "postgresql" if self.is_postgresql else "sqlite"

    @property
    def masked_database_url(self) -> str:
        """Return database URL with any password redacted for safe logging."""
        try:
            url_obj = make_url(self.effective_database_url)
            return url_obj.render_as_string(hide_password=True)
        except Exception:
            return f"{self.database_backend}://<redacted>"

    @property
    def cors_origins(self) -> List[str]:
        origins = [
            origin.strip()
            for origin in self.frontend_origin.split(",")
            if origin.strip()
        ]
        return origins or ["http://localhost:5173"]

    @property
    def allowed_hosts(self) -> List[str]:
        hosts = [
            host.strip()
            for host in (self.trusted_hosts or "").split(",")
            if host.strip()
        ]
        return hosts or ["*"]

    @property
    def uses_default_jwt_secret(self) -> bool:
        raw = (self.jwt_secret_key or "").strip()
        return (
            self._jwt_auto_generated
            or raw in _KNOWN_INSECURE_JWT_SECRETS
            or is_placeholder_secret(raw)
        )

    @property
    def has_strong_jwt_secret(self) -> bool:
        raw = (self.jwt_secret_key or "").strip()
        return not self.uses_default_jwt_secret and len(raw) >= 32

    def validate_production_security(self) -> None:
        """Fail closed at startup when production environment lacks required security settings."""
        if not self.is_production:
            return
        issues: list[str] = []
        if not self.has_strong_jwt_secret:
            issues.append(
                "JWT_SECRET_KEY must be explicitly set to a strong non-default secret of at least 32 characters in production."
            )
        if self.allowed_hosts == ["*"]:
            issues.append(
                "TRUSTED_HOSTS must specify explicit allowed hostnames (not wildcard '*') in production."
            )
        if "*" in self.cors_origins:
            issues.append(
                "FRONTEND_ORIGIN must not contain wildcard '*' when credentialed CORS is enabled in production."
            )
        if issues:
            raise RuntimeError("Production security configuration invalid: " + " ".join(issues))

    @property
    def effective_llm_api_key(self) -> str:
        """Return the active API key for the configured provider.

        When LLM_PROVIDER=groq, GROQ_API_KEY is used exclusively so that an
        ``OPENAI_API_KEY=ollama`` placeholder in .env does not bleed through.
        For all other providers OPENAI_API_KEY takes precedence, with LLM_API_KEY
        as an alias.
        """
        provider = (self.llm_provider or "auto").strip().lower()
        if provider == "groq":
            raw = (self.groq_api_key or "").strip()
        else:
            raw = (self.openai_api_key or self.llm_api_key or "").strip()
        return raw.strip('"').strip("'").strip()

    @property
    def is_placeholder_llm_key(self) -> bool:
        raw = self.effective_llm_api_key
        return bool(raw) and is_placeholder_secret(raw)

    @property
    def has_llm_key(self) -> bool:
        raw = self.effective_llm_api_key
        return bool(raw) and not is_placeholder_secret(raw)

    @property
    def is_local_ollama(self) -> bool:
        provider = (self.llm_provider or "auto").strip().lower()
        base_url = (self.llm_base_url or "").strip().lower()
        if provider in {"openai", "paid", "groq"}:
            return False
        if provider == "ollama":
            return True
        return any(
            marker in base_url
            for marker in ("11434", "ollama", "localhost:", "127.0.0.1:", "host.docker.internal:")
        )

    @property
    def is_groq(self) -> bool:
        """Return True when LLM_PROVIDER=groq is explicitly configured."""
        return (self.llm_provider or "auto").strip().lower() == "groq"

    @property
    def sequential_llm_calls(self) -> bool:
        """Return True when LLM calls must be serialized to avoid TPM quota exhaustion.

        Groq's free-tier models (e.g. openai/gpt-oss-120b at 8K TPM) cannot sustain
        four simultaneous agent calls.  When LLM_SEQUENTIAL_AGENTS is not explicitly
        set, we default to True for Groq so the supervisor routes agents one-at-a-time
        without the user needing to configure anything extra.
        """
        if self.llm_sequential_agents:
            return True
        # Auto-enable for Groq: parallel dispatch reliably hits 429 on the free tier.
        return self.is_groq

    @property
    def resolved_llm_base_url(self) -> str:
        provider = (self.llm_provider or "auto").strip().lower()
        raw = (self.llm_base_url or "").strip()
        if provider in {"openai", "paid"}:
            return raw
        if raw:
            return raw
        if provider == "ollama":
            return "http://localhost:11434/v1"
        return ""

    @property
    def resolved_llm_api_key(self) -> str:
        if self.has_llm_key:
            return self.effective_llm_api_key
        if self.is_local_ollama or (
            (self.llm_provider or "auto").strip().lower() not in {"openai", "paid"}
            and bool(self.resolved_llm_base_url)
        ):
            return "ollama"
        return ""

    @property
    def has_llm_config(self) -> bool:
        provider = (self.llm_provider or "auto").strip().lower()
        if provider in {"openai", "paid"}:
            return self.has_llm_key
        if provider == "groq":
            # Groq requires an explicit API key; there is no local/keyless mode.
            return self.has_llm_key
        return self.has_llm_key or self.is_local_ollama or bool(self.resolved_llm_base_url)

    @property
    def effective_news_api_key(self) -> str:
        raw = (self.news_api_key or "").strip()
        return raw.strip('"').strip("'").strip()

    @property
    def is_placeholder_news_api_key(self) -> bool:
        raw = self.effective_news_api_key
        return bool(raw) and is_placeholder_secret(raw)

    @property
    def has_news_api_key(self) -> bool:
        raw = self.effective_news_api_key
        return bool(raw) and not is_placeholder_secret(raw)


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
