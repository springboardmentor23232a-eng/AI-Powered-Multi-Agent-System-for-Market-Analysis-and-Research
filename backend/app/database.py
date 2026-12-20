from sqlalchemy import create_engine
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
