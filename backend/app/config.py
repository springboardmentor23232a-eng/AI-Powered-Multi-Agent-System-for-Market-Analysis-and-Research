import os
import secrets
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite:///./research.db"
    jwt_secret: str = ""
    jwt_expire_minutes: int = 720
    cors_origins: str = "http://localhost:5173"
    data_provider: str = "yahoo"
    llm_base_url: str = ""
    llm_model: str = "qwen2.5:7b"
    llm_api_key: str = "ollama"
    llm_cost_per_1k_tokens: float = 0.0
    sentiment_model: str = "lexicon"
    sec_user_agent: str = ""
    max_agent_retries: int = 2


settings = Settings()
ON_VERCEL = bool(os.getenv("VERCEL"))
# hosted Postgres URLs come as postgres:// or postgresql://
for prefix in ("postgres://", "postgresql://"):
    if settings.database_url.startswith(prefix):
        settings.database_url = "postgresql+psycopg2://" + settings.database_url[len(prefix):]
if ON_VERCEL and settings.database_url.startswith("sqlite"):
    raise RuntimeError("Set DATABASE_URL to a Postgres database: SQLite does not persist on Vercel")
if not settings.jwt_secret:
    if ON_VERCEL:
        raise RuntimeError("Set JWT_SECRET in the Vercel environment variables")
    settings.jwt_secret = secrets.token_hex(32)  # local only: logins expire on restart
