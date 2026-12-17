"""SQLAlchemy engine and session management."""

from collections.abc import Iterator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


engine: Engine | None = None
SessionLocal: sessionmaker[Session] | None = None


def init_engine(database_url: str | None = None) -> Engine:
    """(Re)create the engine and session factory. Tests call this with a SQLite URL."""
    global engine, SessionLocal
    url = database_url or get_settings().database_url
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, pool_pre_ping=True, connect_args=connect_args)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    return engine


def create_tables() -> None:
    # Import models so they register with Base.metadata
    from app import models  # noqa: F401

    assert engine is not None, "init_engine() must be called first"
    Base.metadata.create_all(bind=engine)
    _add_missing_columns()


def _add_missing_columns() -> None:
    """create_all never alters existing tables, so add columns introduced after a database was created.
    Each entry is additive and nullable, so old rows simply have no value."""
    additions = {
        "source_documents": [("data_as_of", "VARCHAR(10)")],
        "task_steps": [("attempt_log", "JSON"), ("validation", "JSON")],
        "research_requests": [("report_status", "VARCHAR(16)"), ("report_note", "TEXT"), ("report_triggered_at", "DATETIME"),
                              ("supervisor_conflicts", "JSON")],
    }
    insp = inspect(engine)
    for table, columns in additions.items():
        if not insp.has_table(table):
            continue
        existing = {c["name"] for c in insp.get_columns(table)}
        for name, ddl in columns:
            if name not in existing:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def new_session() -> Session:
    assert SessionLocal is not None, "init_engine() must be called first"
    return SessionLocal()


def get_db() -> Iterator[Session]:
    db = new_session()
    try:
        yield db
    finally:
        db.close()
