"""SQLAlchemy engine and session management."""

import logging
import os
import threading
from collections.abc import Iterator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

log = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


engine: Engine | None = None
SessionLocal: sessionmaker[Session] | None = None
_ready = False  # tables created for the current engine
_init_lock = threading.Lock()
_SCHEMA_LOCK_KEY = 72_610_401  # any constant: serialises table creation when several instances start at once


def _engine_options(url: str) -> dict:
    """SQLite: one file, any thread. PostgreSQL: pre-ping (Neon closes idle connections), a connect timeout, and a small pool
    on Vercel, where every instance keeps its own pool against Neon's pooler."""
    if url.startswith("sqlite"):
        return {"connect_args": {"check_same_thread": False}}
    s = get_settings()
    opts: dict = {"connect_args": {"connect_timeout": s.db_connect_timeout}, "pool_recycle": 300}
    serverless = bool(os.environ.get("VERCEL"))
    pool_size = s.db_pool_size if s.db_pool_size is not None else (1 if serverless else None)
    max_overflow = s.db_max_overflow if s.db_max_overflow is not None else (2 if serverless else None)
    if pool_size is not None:
        opts["pool_size"] = pool_size
    if max_overflow is not None:
        opts["max_overflow"] = max_overflow
    return opts


def init_engine(database_url: str | None = None) -> Engine:
    """(Re)create the engine and session factory. Tests call this with a SQLite URL."""
    global engine, SessionLocal, _ready
    if engine is not None:
        engine.dispose()  # close the old pool's connections (tests switch databases); otherwise they leak until GC
    url = database_url or get_settings().database_url
    engine = create_engine(url, pool_pre_ping=True, **_engine_options(url))
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    _ready = False
    return engine


def create_tables() -> None:
    """Create missing tables and columns. Safe when several instances start at the same time: on PostgreSQL the whole
    step runs in one transaction holding an advisory lock (a transaction-level lock also works through a pooler)."""
    global _ready
    # Import models so they register with Base.metadata
    from app import models  # noqa: F401

    assert engine is not None, "init_engine() must be called first"
    with engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _SCHEMA_LOCK_KEY})
        Base.metadata.create_all(bind=conn)
        _add_missing_columns(conn)
    _ready = True


def ensure_initialized() -> None:
    """Engine and tables, once per process. The app's startup does this; this is the fallback for a platform that serves
    requests without running the ASGI lifespan."""
    if engine is not None and _ready:
        return
    with _init_lock:
        if engine is None:
            init_engine()
        if not _ready:
            create_tables()


def _add_missing_columns(conn: Connection) -> None:
    """create_all never alters existing tables, so add columns introduced after a database was created.
    Each entry is additive and nullable, so old rows simply have no value."""
    additions = {
        "source_documents": [("data_as_of", "VARCHAR(10)")],
        "research_tasks": [("resource_usage", "JSON"), ("heartbeat_at", "DATETIME"), ("run_token", "VARCHAR(32)"),
                           ("pending_rerun_step", "VARCHAR(32)")],
        "task_steps": [("attempt_log", "JSON"), ("validation", "JSON")],
        "research_requests": [("report_status", "VARCHAR(16)"), ("report_note", "TEXT"), ("report_triggered_at", "DATETIME"),
                              ("supervisor_conflicts", "JSON")],
    }
    postgres = conn.dialect.name == "postgresql"
    insp = inspect(conn)
    for table, columns in additions.items():
        if not insp.has_table(table):
            continue
        existing = {c["name"] for c in insp.get_columns(table)}
        for name, ddl in columns:
            if name not in existing:
                if postgres and ddl == "DATETIME":  # PostgreSQL has no DATETIME type
                    ddl = "TIMESTAMP WITH TIME ZONE"
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def ping() -> bool:
    """True when the database answers a trivial query (used by /api/health)."""
    try:
        ensure_initialized()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        log.warning("Database ping failed", exc_info=True)
        return False


def new_session() -> Session:
    if SessionLocal is None or not _ready:
        ensure_initialized()
    return SessionLocal()


def get_db() -> Iterator[Session]:
    db = new_session()
    try:
        yield db
    finally:
        db.close()
