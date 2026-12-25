import time
from datetime import datetime, timezone

from sqlalchemy import (
    JSON, BigInteger, Column, Date, DateTime, Float, ForeignKey, Index, Integer,
    String, Text, UniqueConstraint, create_engine,
)
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import settings


def utcnow() -> datetime:
    """Naive UTC timestamp (stored without tzinfo)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(dt):
    return dt.isoformat(timespec="seconds") + "Z" if dt else None


connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(settings.DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    user_id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    full_name = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=utcnow)


class UserPreference(Base):
    __tablename__ = "user_preferences"
    pref_id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False, unique=True)
    preferred_market = Column(String, nullable=False, default="NSE")
    analysis_period = Column(String, nullable=False, default="1y")
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class ResearchTask(Base):
    __tablename__ = "research_tasks"
    task_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False, index=True)
    ticker = Column(String, nullable=False)
    company_name = Column(String, nullable=True)
    market = Column(String, nullable=False)
    requested_period = Column(String, nullable=False)
    status = Column(String, default="pending")  # pending | processing | completed | failed
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    completed_at = Column(DateTime, nullable=True)


class AgentResult(Base):  # used by the later multi-agent module
    __tablename__ = "agent_results"
    result_id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("research_tasks.task_id"), nullable=False)
    agent_name = Column(String, nullable=False)
    status = Column(String, nullable=False)
    output_json = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class SourceDocument(Base):
    __tablename__ = "source_documents"
    source_id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("research_tasks.task_id"), nullable=False)
    source_type = Column(String, nullable=False)
    title = Column(String, nullable=False)
    source_url = Column(String, nullable=True)
    published_at = Column(DateTime, nullable=True)
    retrieved_at = Column(DateTime, default=utcnow)
    content_hash = Column(String, nullable=True)


class ResearchReport(Base):  # written by the later multi-agent module
    __tablename__ = "research_reports"
    report_id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("research_tasks.task_id"), nullable=False, index=True)
    report_content = Column(Text, nullable=False)
    summary = Column(Text, nullable=True)
    limitations = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class SavedStock(Base):
    __tablename__ = "saved_stocks"
    __table_args__ = (UniqueConstraint("user_id", "ticker", name="uq_saved_user_ticker"),)
    saved_stock_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False, index=True)
    ticker = Column(String, nullable=False)
    company_name = Column(String, nullable=True)
    market = Column(String, nullable=False)
    created_at = Column(DateTime, default=utcnow)


class PriceBar(Base):
    """Daily OHLCV rows stored from Yahoo Finance ('yahoo') or the Kaggle dataset ('kaggle')."""
    __tablename__ = "price_bars"
    __table_args__ = (
        UniqueConstraint("symbol", "trade_date", "source", name="uq_bar_symbol_date_source"),
        Index("ix_bar_symbol_date", "symbol", "trade_date"),
    )
    bar_id = Column(Integer, primary_key=True)
    symbol = Column(String, nullable=False)
    market = Column(String, nullable=False)
    trade_date = Column(Date, nullable=False)
    open = Column(Float, nullable=False)
    high = Column(Float, nullable=False)
    low = Column(Float, nullable=False)
    close = Column(Float, nullable=False)
    volume = Column(BigInteger, nullable=False)
    source = Column(String, nullable=False)
    retrieved_at = Column(DateTime, default=utcnow)


class MarketDataAudit(Base):
    __tablename__ = "market_data_audit"
    audit_id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=True, index=True)
    symbol = Column(String, nullable=False)
    endpoint = Column(String, nullable=False)
    source = Column(String, nullable=True)
    status = Column(String, nullable=False)  # live | stored | error
    rows_received = Column(Integer, nullable=True)
    rows_returned = Column(Integer, nullable=True)
    warnings = Column(JSON, nullable=True)
    content_hash = Column(String, nullable=True)
    error_message = Column(Text, nullable=True)
    retrieved_at = Column(DateTime, default=utcnow)


def init_db(retries: int = 20, delay: float = 2.0):
    """Create tables; retry while the database container is still starting."""
    for attempt in range(retries):
        try:
            Base.metadata.create_all(bind=engine)
            return
        except OperationalError:
            if attempt == retries - 1:
                raise
            time.sleep(delay)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
