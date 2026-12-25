"""Application configuration loaded from environment variables (.env).

Keeping secrets and environment-specific settings in .env ensures
no API keys, database credentials, or JWT secrets are hardcoded in source code.
"""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration settings read from backend/.env."""

    APP_NAME: str = "AI Multi-Agent Stock Research Platform"
    DEBUG: bool = True
    FRONTEND_ORIGIN: str = "http://localhost:5173"

    # MongoDB configuration
    MONGODB_URI: str = "mongodb://localhost:27017"
    MONGODB_DB_NAME: str = "stock_research_db"

    # JWT configuration
    JWT_SECRET_KEY: str = "dev-only-change-in-env"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # API keys for later phases (kept optional in Phase 1)
    LLM_API_KEY: str = ""
    NEWS_API_KEY: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance so .env is parsed once."""
    return Settings()
