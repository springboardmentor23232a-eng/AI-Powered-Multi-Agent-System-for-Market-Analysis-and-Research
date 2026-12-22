
from sqlalchemy import (
    String,
    Integer,
    DateTime,
    Text,
    Boolean,
    ForeignKey,
    UniqueConstraint,
    func,
    JSON
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


# ============================================================
# USER MODEL
# ============================================================

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    full_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=False
    )

    hashed_password: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )

    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )


# ============================================================
# SAVED STOCK MODEL
# ============================================================

class SavedStock(Base):
    __tablename__ = "saved_stocks"

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "ticker",
            name="unique_user_stock"
        ),
    )

    saved_stock_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False
    )

    ticker: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    market: Mapped[str] = mapped_column(
        String(50),
        default="NSI",
        server_default="NSI",
        nullable=False
    )

    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )


# ============================================================
# RESEARCH TASK MODEL
# Parent record for combined research or independent agent runs
# ============================================================

class ResearchTask(Base):
    __tablename__ = "research_tasks"

    research_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    company_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    ticker: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    market: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    analysis_period: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="Pending",
        nullable=False
    )

    report_content: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    research_date: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    # Relationship with individual agent executions
    agent_tasks: Mapped[list["AgentTask"]] = relationship(
        "AgentTask",
        back_populates="research_task",
        cascade="all, delete-orphan",
        passive_deletes=True
    )


# ============================================================
# AGENT TASK MODEL
# Stores the latest execution state and result of each agent
# ============================================================

class AgentTask(Base):
    __tablename__ = "agent_tasks"

    __table_args__ = (
        UniqueConstraint(
            "research_id",
            "agent_name",
            name="unique_research_agent"
        ),
    )

    agent_task_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    research_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "research_tasks.research_id",
            ondelete="CASCADE"
        ),
        nullable=False,
        index=True
    )

    # Examples: technical, fundamental, news, risk
    agent_name: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="Pending",
        server_default="Pending",
        nullable=False
    )

    # Store structured agent output as JSON
    result: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True
    )

    # Store the latest execution error, if any
    error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    # Number of retries after the initial attempt
    retry_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False
    )

    started_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    completed_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    # Parent research task
    research_task: Mapped["ResearchTask"] = relationship(
        "ResearchTask",
        back_populates="agent_tasks"
    )

    # Individual execution attempts
    attempts: Mapped[list["AgentTaskAttempt"]] = relationship(
        "AgentTaskAttempt",
        back_populates="agent_task",
        cascade="all, delete-orphan",
        passive_deletes=True
    )


# ============================================================
# AGENT TASK ATTEMPT MODEL
# Stores the history of initial runs and retries
# ============================================================

class AgentTaskAttempt(Base):
    __tablename__ = "agent_task_attempts"

    __table_args__ = (
        UniqueConstraint(
            "agent_task_id",
            "attempt_number",
            name="unique_agent_attempt"
        ),
    )

    attempt_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    agent_task_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "agent_tasks.agent_task_id",
            ondelete="CASCADE"
        ),
        nullable=False,
        index=True
    )

    attempt_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    started_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    completed_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    # Parent agent task
    agent_task: Mapped["AgentTask"] = relationship(
        "AgentTask",
        back_populates="attempts"
    )


# ============================================================
# USER PREFERENCE MODEL
# ============================================================

class UserPreference(Base):
    __tablename__ = "user_preferences"

    preference_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True
    )

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True
    )

    market: Mapped[str] = mapped_column(
        String(50),
        default="NSI",
        server_default="NSI",
        nullable=False
    )

    analysis_period: Mapped[str] = mapped_column(
        String(20),
        default="1y",
        server_default="1y",
        nullable=False
    )

    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
