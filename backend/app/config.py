import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL

load_dotenv()

# Either set DATABASE_URL directly, or set the DB_* values below.
# Using DB_* is safer because the password can contain any characters.
DATABASE_URL = os.getenv("DATABASE_URL") or URL.create(
    "postgresql+psycopg2",
    username=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD", ""),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME", "stock_research"),
)
SECRET_KEY = os.environ["SECRET_KEY"]
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"

# Where market data is collected from: "kaggle" (downloaded dataset), "yfinance" (live) or "sample" (test data).
DATA_SOURCE = os.getenv("DATA_SOURCE", "yfinance").lower()
if DATA_SOURCE not in ("kaggle", "yfinance", "sample"):
    raise RuntimeError('DATA_SOURCE must be "kaggle", "yfinance" or "sample"')
KAGGLE_DATA_DIR = os.getenv("KAGGLE_DATA_DIR") or str(Path(__file__).resolve().parents[1] / "data" / "kaggle")
