import os


class Settings:
    # Docker Compose sets this to the PostgreSQL service. SQLite is the local fallback.
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./stock_research.db")
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-only-change-me")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
    CORS_ORIGINS: list = [
        o.strip()
        for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")
        if o.strip()
    ]
    # Kaggle dataset used to seed/backfill historical prices (see kaggle_loader.py)
    KAGGLE_DATASET: str = os.getenv("KAGGLE_DATASET", "rohanrao/nifty50-stock-market-data")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")      # "production" turns on the start-up safety checks and HSTS
    KAGGLE_MARKET: str = os.getenv("KAGGLE_MARKET", "NSE")


settings = Settings()
