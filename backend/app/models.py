from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def now():
    return datetime.now(timezone.utc)


def stamp():
    return mapped_column(DateTime(timezone=True), default=now)


class User(Base):
    __tablename__ = "users"
    user_id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    preferred_market: Mapped[str] = mapped_column(String(10), default="NSE")
    analysis_period: Mapped[str] = mapped_column(String(5), default="2y")
    created_at: Mapped[datetime] = stamp()


class ResearchTask(Base):
    __tablename__ = "research_tasks"
    task_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    ticker: Mapped[str] = mapped_column(String(30))
    market: Mapped[str] = mapped_column(String(10))
    requested_period: Mapped[str] = mapped_column(String(5))
    request_text: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="queued")
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    llm_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = stamp()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentResultRow(Base):
    __tablename__ = "agent_results"
    result_id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.task_id"), index=True)
    agent_name: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20))
    output_json: Mapped[dict] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = stamp()


class SourceDocument(Base):
    __tablename__ = "source_documents"
    source_id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.task_id"), index=True)
    source_type: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text)
    published_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    retrieved_at: Mapped[str] = mapped_column(String(40))
    content_hash: Mapped[str] = mapped_column(String(64))


class ResearchReport(Base):
    __tablename__ = "research_reports"
    report_id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.task_id"), unique=True)
    report_content: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    limitations: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = stamp()


class SavedStock(Base):
    __tablename__ = "saved_stocks"
    __table_args__ = (UniqueConstraint("user_id", "ticker"),)
    saved_stock_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    ticker: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = stamp()
