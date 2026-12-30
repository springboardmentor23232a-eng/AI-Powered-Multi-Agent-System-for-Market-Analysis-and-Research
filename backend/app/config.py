"""Application settings, loaded from environment variables or a .env file."""

from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_DEFAULT_SECRET = "change-me-in-env"
APP_VERSION = "0.4.0"
DEV_ENVIRONMENTS = ("development", "test")  # the only places the default JWT secret is accepted
STALE_RUN_SECONDS = 330  # a run with no heartbeat for this long has died (Vercel stops a function after 300 s)


def _libpq_supports_channel_binding() -> bool:
    """channel_binding needs libpq 13 or newer (psycopg2-binary ships its own libpq)."""
    try:
        import psycopg2.extensions

        return psycopg2.extensions.libpq_version() >= 130000
    except Exception:
        return False


def normalize_database_url(url: str, channel_binding_supported: bool | None = None) -> str:
    """Accept the URL forms Neon and Vercel hand out and return one SQLAlchemy + psycopg2 can use.

    postgres://... and postgresql://... become postgresql+psycopg2://...; sslmode is kept (and set to require for a
    neon.tech host that has none); channel_binding is dropped only when the installed libpq cannot use it.
    Any other URL (sqlite:///..., postgresql+psycopg2://... without options) is returned unchanged.
    """
    url = (url or "").strip()
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg2://" + url[len(prefix):]
            break
    if not url.startswith("postgresql"):
        return url
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    changed = False
    if "channel_binding" in query:
        if channel_binding_supported is None:
            channel_binding_supported = _libpq_supports_channel_binding()
        if not channel_binding_supported:
            query.pop("channel_binding")
            changed = True
    if (parts.hostname or "").endswith(".neon.tech") and "sslmode" not in query:
        query["sslmode"] = "require"
        changed = True
    return urlunsplit(parts._replace(query=urlencode(query))) if changed else url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True)

    app_name: str = "StockIT"
    environment: str = "development"  # "development" | "production" | "test"
    log_level: str = "INFO"  # LOG_LEVEL: DEBUG | INFO | WARNING | ERROR

    # Database: PostgreSQL in normal use, SQLite allowed for quick local runs and tests.
    # DATABASE_URL first; Vercel's Neon integration also sets POSTGRES_URL (pooled) and DATABASE_URL_UNPOOLED.
    database_url: str = Field(default="postgresql+psycopg2://stock:stock@localhost:5432/stock_research",
                              validation_alias=AliasChoices("DATABASE_URL", "POSTGRES_URL", "DATABASE_URL_UNPOOLED", "database_url"))
    # Connection pool. None = SQLAlchemy's defaults locally, and a small pool on Vercel (VERCEL is set there), where
    # many short-lived instances share Neon's pooler.
    db_pool_size: int | None = None
    db_max_overflow: int | None = None
    db_connect_timeout: int = 10  # seconds, PostgreSQL only

    # How research tasks run. "background": after the response, in the same process (local uvicorn).
    # "request": POST /api/research only creates the task; the browser then calls POST /api/research/{id}/execute and the
    # Supervisor runs inside that request (Vercel has no process that lives on after a response).
    run_mode: Literal["background", "request"] = "background"

    # Authentication
    jwt_secret_key: str = _INSECURE_DEFAULT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    cookie_secure: bool = False  # must be True when served over HTTPS
    cookie_samesite: str = "lax"

    # Comma-separated list of allowed frontend origins
    cors_origins: str = "http://localhost:5173"

    # LLM (Gemini)
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"

    # Market data
    market_data_provider: str = "yfinance"  # "yfinance" (live) or "dataset" (offline NIFTY-50 data)
    dataset_path: str = "../data/processed/nifty50_clean.csv.gz"
    market_data_cache_seconds: int = 900
    max_peers: int = 3
    max_step_retries: int = 2  # Supervisor: automatic retries of a step after a transient failure
    retry_backoff_seconds: float = 1.0  # first wait; doubles each retry (0 in tests)

    # Demo mode (Module 7): lets a research request ask an agent to fail on purpose, to show how the Supervisor
    # handles a missing step. Always off unless DEMO_FAULTS_ENABLED=true.
    demo_faults_enabled: bool = False

    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, v: str) -> str:
        return normalize_database_url(v)

    @property
    def inline_execution(self) -> bool:
        return self.run_mode == "request"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def llm_enabled(self) -> bool:
        return bool(self.gemini_api_key)

    def check_production_safety(self) -> None:
        """Outside development and test, a real JWT secret is required (any other ENVIRONMENT value counts as deployed)."""
        if self.environment not in DEV_ENVIRONMENTS:
            if self.jwt_secret_key == _INSECURE_DEFAULT_SECRET or len(self.jwt_secret_key) < 32:
                raise RuntimeError(f"Set a strong JWT_SECRET_KEY (32+ characters) before running with ENVIRONMENT={self.environment}.")
        if self.environment == "production":
            if not self.cookie_secure:
                raise RuntimeError("COOKIE_SECURE must be true in production (HTTPS).")


@lru_cache
def get_settings() -> Settings:
    return Settings()
