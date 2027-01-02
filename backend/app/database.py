from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings


database_url = make_url(settings.database_url)
if database_url.drivername in {"postgresql", "postgresql+psycopg", "postgresql+psycopg2"}:
    if "connect_timeout" not in database_url.query:
        database_url = database_url.update_query_dict({"connect_timeout": "5"})

engine = create_engine(
    database_url,
    pool_pre_ping=True,
    pool_recycle=300,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_schema_columns(target_engine=engine):
    """Add any newly aligned columns to existing tables without destructive migrations."""
    expected = {
        "research_tasks": {"completed_at": "TIMESTAMP"},
        "research_reports": {"summary": "TEXT", "limitations": "TEXT"},
        "agent_results": {"error_message": "TEXT"},
        "source_documents": {
            "source_type": "VARCHAR(100)",
            "published_at": "TIMESTAMP",
            "retrieved_at": "TIMESTAMP",
            "content_hash": "VARCHAR(64)",
        },
    }
    inspector = inspect(target_engine)
    existing_tables = set(inspector.get_table_names())
    with target_engine.begin() as conn:
        for table, columns in expected.items():
            if table not in existing_tables:
                continue
            existing_cols = {col["name"] for col in inspector.get_columns(table)}
            for col_name, col_type in columns.items():
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}"))
