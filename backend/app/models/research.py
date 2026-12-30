"""ResearchTask and SourceDocument ORM models."""

from datetime import datetime, timezone
import uuid
from sqlalchemy import DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _new_uuid() -> str:
    return str(uuid.uuid4())


class ResearchTask(Base):
    """Tracks a multi-agent stock research workflow execution."""

    __tablename__ = "research_tasks"
    __table_args__ = (
        Index("ix_research_tasks_user_created", "user_id", "created_at"),
        Index("ix_research_tasks_user_ticker", "user_id", "ticker"),
    )

    task_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    ticker: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    market: Mapped[str] = mapped_column(String(16), nullable=False, default="US")
    requested_period: Mapped[str] = mapped_column(String(16), nullable=False, default="1y")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    user = relationship("User", back_populates="research_tasks")
    agent_results = relationship(
        "AgentResult", back_populates="task", cascade="all, delete-orphan"
    )
    source_documents = relationship(
        "SourceDocument", back_populates="task", cascade="all, delete-orphan"
    )
    report = relationship(
        "ResearchReport", back_populates="task", uselist=False, cascade="all, delete-orphan"
    )


class SourceDocument(Base):
    """Tracks provenance, URLs, timestamps, and hashes of retrieved sources."""

    __tablename__ = "source_documents"
    __table_args__ = (
        Index("ix_source_documents_task_type", "task_id", "source_type"),
    )

    source_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_tasks.task_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    task = relationship("ResearchTask", back_populates="source_documents")
