"""Database engine, session management, and PostgreSQL/SQLite configuration."""

from collections.abc import Generator
import logging
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Base declarative class for all ORM models."""


def build_engine(database_url: str, app_settings: Settings | None = None) -> Engine:
    """Create a SQLAlchemy Engine tuned for PostgreSQL (primary) or SQLite (optional dev)."""
    cfg = app_settings or get_settings()
    is_sqlite = database_url.startswith("sqlite")
    if is_sqlite:
        engine = create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            echo=cfg.db_echo,
            future=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    # PostgreSQL configuration: connection pooling + pre-ping, never silent SQLite fallback
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=cfg.db_pool_size,
        max_overflow=cfg.db_max_overflow,
        pool_recycle=cfg.db_pool_recycle,
        echo=cfg.db_echo,
        future=True,
    )


settings = get_settings()
engine = build_engine(settings.effective_database_url, settings)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def get_db() -> Generator[Session, None, None]:
    """Yield a transactional database session per request with automatic rollback on error."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_database_connection(target_engine: Engine | None = None) -> None:
    """Verify database connectivity; raises explicitly instead of falling back to SQLite."""
    eng = target_engine or engine
    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.error(
            "Database connection failed for %s: %s",
            settings.masked_database_url,
            type(exc).__name__,
        )
        raise RuntimeError(
            f"Unable to connect to configured {settings.database_backend} database "
            f"({settings.masked_database_url}). Verify the server is running and credentials are valid."
        ) from exc


def init_db(target_engine: Engine | None = None) -> None:
    """Verify connection and initialize schema tables without silent SQLite fallback."""
    from app import models  # noqa: F401

    eng = target_engine or engine
    check_database_connection(eng)
    Base.metadata.create_all(bind=eng)
    logger.info(
        "Database schema initialized (%s: %s)",
        settings.database_backend,
        settings.masked_database_url,
    )
