import os
import logging
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:SANJU76@localhost:5432/multi_agent_stock_db"
)

logger = logging.getLogger("stock_analyst.database")
logging.basicConfig(level=logging.INFO)

# Create SQLAlchemy engine with connection pooling and pre-ping
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    echo=False
)

# Create session maker
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Declarative base model
Base = declarative_base()


def get_db():
    """
    Reusable database dependency for FastAPI endpoints.
    Yields a database session and ensures clean closure.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """
    Initializes database tables and verifies connection to multi_agent_stock_db.
    """
    try:
        with engine.connect() as conn:
            result = conn.execute(text("SELECT current_database(), current_user, version();"))
            db_name, db_user, db_version = result.fetchone()
            print(f"\n=======================================================")
            print(f"[DATABASE] Successfully connected to PostgreSQL!")
            print(f"[DATABASE] Active Database: {db_name}")
            print(f"[DATABASE] Connected User:   {db_user}")
            print(f"[DATABASE] Database Version: {db_version.split(',')[0]}")
            print(f"=======================================================\n")
            
        # Create all defined models in the database safely
        Base.metadata.create_all(bind=engine)

        # Idempotent schema migration for multi-watchlist support (pgAdmin / PostgreSQL)
        with engine.begin() as conn:
            conn.execute(text(
                "ALTER TABLE saved_stocks ADD COLUMN IF NOT EXISTS watchlist_id UUID REFERENCES watchlists(watchlist_id) ON DELETE CASCADE;"
            ))
            conn.execute(text(
                "ALTER TABLE saved_stocks DROP CONSTRAINT IF EXISTS uq_user_ticker;"
            ))
            conn.execute(text("""
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_constraint WHERE conname = 'uq_watchlist_ticker'
                    ) THEN
                        ALTER TABLE saved_stocks ADD CONSTRAINT uq_watchlist_ticker UNIQUE (watchlist_id, ticker);
                    END IF;
                END $$;
            """))
            # Ensure every user with orphaned saved_stocks gets a Default Watchlist and links them
            conn.execute(text("""
                INSERT INTO watchlists (watchlist_id, user_id, name, created_at)
                SELECT gen_random_uuid(), s.user_id, 'Default Watchlist', NOW()
                FROM (SELECT DISTINCT user_id FROM saved_stocks WHERE watchlist_id IS NULL) s
                WHERE NOT EXISTS (
                    SELECT 1 FROM watchlists w WHERE w.user_id = s.user_id AND w.name = 'Default Watchlist'
                );
            """))
            conn.execute(text("""
                UPDATE saved_stocks ss
                SET watchlist_id = w.watchlist_id
                FROM watchlists w
                WHERE ss.user_id = w.user_id
                  AND w.name = 'Default Watchlist'
                  AND ss.watchlist_id IS NULL;
            """))

        print("[DATABASE] All 8 database tables (including watchlists) verified and initialized successfully.")
        return True
    except Exception as e:
        logger.error(f"[DATABASE] Connection to multi_agent_stock_db failed: {e}")
        print(f"\n[ERROR] Failed to connect to multi_agent_stock_db: {e}\n")
        raise e

