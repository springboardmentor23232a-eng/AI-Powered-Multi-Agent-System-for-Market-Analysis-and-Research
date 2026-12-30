"""AgentResult ORM model storing structured output per specialized agent."""

from datetime import datetime, timezone
import uuid
from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _new_uuid() -> str:
    return str(uuid.uuid4())


class AgentResult(Base):
    """Persisted output and execution status of a single specialized agent."""

    __tablename__ = "agent_results"
    __table_args__ = (
        Index("ix_agent_results_task_agent", "task_id", "agent_name"),
    )

    result_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_tasks.task_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    output_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    task = relationship("ResearchTask", back_populates="agent_results")
