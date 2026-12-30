"""ResearchReport ORM model storing consolidated multi-agent research reports."""

from datetime import datetime, timezone
import uuid
from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _new_uuid() -> str:
    return str(uuid.uuid4())


class ResearchReport(Base):
    """Consolidated multi-agent research report persisted for a task."""

    __tablename__ = "research_reports"

    report_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_tasks.task_id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    report_content: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    task = relationship("ResearchTask", back_populates="report")
