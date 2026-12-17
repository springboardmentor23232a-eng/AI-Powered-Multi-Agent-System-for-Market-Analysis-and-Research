"""Application settings, loaded from environment variables or a .env file."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_DEFAULT_SECRET = "change-me-in-env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "StockIT"
    environment: str = "development"  # "development" | "production" | "test"

    # Database: PostgreSQL in normal use, SQLite allowed for quick local runs and tests.
    database_url: str = "postgresql+psycopg2://stock:stock@localhost:5432/stock_research"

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

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def llm_enabled(self) -> bool:
        return bool(self.gemini_api_key)

    def check_production_safety(self) -> None:
        if self.environment == "production":
            if self.jwt_secret_key == _INSECURE_DEFAULT_SECRET or len(self.jwt_secret_key) < 32:
                raise RuntimeError("Set a strong JWT_SECRET_KEY (32+ characters) before running in production.")
            if not self.cookie_secure:
                raise RuntimeError("COOKIE_SECURE must be true in production (HTTPS).")


@lru_cache
def get_settings() -> Settings:
    return Settings()
