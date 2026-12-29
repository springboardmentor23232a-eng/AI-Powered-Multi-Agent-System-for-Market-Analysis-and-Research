"""Creates the PostgreSQL database (if missing) and all tables.

Usage: python init_db.py
"""
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from app.config import DATABASE_URL
from app.database import Base, engine
from app import models  # noqa: F401  (registers the tables)


def create_database():
    url = make_url(DATABASE_URL)
    if url.get_backend_name() != "postgresql":
        return
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database})
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
            print(f"Created database {url.database}")
    admin.dispose()


def add_missing_columns():
    """create_all never alters existing tables, so columns added in later modules are added here (safe to run repeatedly)."""
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                ddl = f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col.type.compile(engine.dialect)}'
                if col.server_default is not None:
                    ddl += f" DEFAULT {col.server_default.arg}" + ("" if col.nullable else " NOT NULL")
                conn.execute(text(ddl))
                print(f"Added column {table.name}.{col.name}")


if __name__ == "__main__":
    create_database()
    Base.metadata.create_all(engine)
    add_missing_columns()
    print("Tables ready:", ", ".join(Base.metadata.tables))
