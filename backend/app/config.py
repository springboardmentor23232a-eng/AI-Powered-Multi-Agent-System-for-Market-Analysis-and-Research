import os
os.environ.pop("SSLKEYLOGFILE", None)

from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent



class Settings(BaseSettings):
    app_name: str = "Stock Research Analyst API"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'workspace.db').as_posix()}"
    jwt_secret_key: str
    session_secret_key: str
    profitability_model_path: Path = BACKEND_DIR / "data" / "best_profitability_model.joblib"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    frontend_origin: str = "http://localhost:5173"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    research_agent_attempts: int = Field(default=2, ge=1, le=4)
    sec_edgar_user_agent: str = ""

    llm_provider: str = "auto"
    llm_model: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""

    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = (
        "http://localhost:8000/api/auth/google/callback"
    )

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

