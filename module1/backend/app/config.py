from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_SECRET = "change-me-change-me-change-me-change-me-please"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/stockresearch"
    secret_key: str = _DEFAULT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    cookie_name: str = "access_token"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    cors_origins: list[str] = ["http://localhost:5173"]
    expose_token_in_body: bool = True

    # --- "Continue with Google / Apple" (leave blank to hide/disable the button) ---
    public_base_url: str = "http://localhost:5173"   # where the BROWSER reaches the app (Vite dev server / your domain)
    google_client_id: str = ""
    google_client_secret: str = ""
    apple_client_id: str = ""      # the Services ID, e.g. com.example.stockresearch.web
    apple_team_id: str = ""
    apple_key_id: str = ""
    apple_private_key: str = ""    # contents of the .p8 file; newlines may be written as \n

    # Kaggle "Financial Statements of Major Companies (2009-2023)" CSV (optional; default backend/data/financial_statements.csv)
    financials_dataset_path: str = ""

    market_data_provider: str = "yahoo"  # "yahoo" (real data, the default) | "demo" (labelled SYNTHETIC data, works offline)
    news_provider: str = "yahoo"         # "yahoo" (RSS, no key) | "newsapi" (needs NEWSAPI_KEY) | "demo" (clearly-labelled SAMPLE headlines)
    newsapi_key: str = ""
    # Official company announcements: "auto" = SEC EDGAR for NASDAQ/NYSE + BSE announcements for NSE/BSE | "demo" | "none"
    announcements_provider: str = "auto"
    # SEC EDGAR requires every client to identify itself, e.g. "Palak Mishra palak@example.com". Without it US filings are skipped.
    sec_user_agent: str = ""
    workflow_delay_seconds: float = 3.0
    # Supervisor: a failed agent step is retried at most this many times (so up to 1 + N attempts), waiting backoff * 2^(n-1) seconds
    agent_max_retries: int = 2
    agent_retry_backoff_seconds: float = 0.5
    # Optional LLM for the executive summary only ("none" = deterministic summary; "anthropic" needs ANTHROPIC_API_KEY)
    llm_provider: str = "none"
    anthropic_api_key: str = ""
    llm_model: str = "claude-sonnet-5-5"
    # Cost per million tokens in USD, used only to estimate the cost of the optional LLM summary (0 = unknown / free). See docs/EVALUATION.md.
    llm_input_price_per_mtok: float = 0.0
    llm_output_price_per_mtok: float = 0.0
    log_level: str = "INFO"
    # If set to a built frontend folder (frontend/dist), the API also serves the web app from the same origin (one-container deployment).
    frontend_dist: str = ""
    # Simple in-memory rate limits (per client IP, per minute); 0 turns a limit off. Protects login and the costly research endpoint.
    rate_limit_auth_per_minute: int = 20
    rate_limit_research_per_minute: int = 10
    bcrypt_rounds: int = 12


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.cookie_secure and s.secret_key == _DEFAULT_SECRET:
        raise RuntimeError("Set a real SECRET_KEY before running with COOKIE_SECURE=true (production).")
    return s


settings = get_settings()
