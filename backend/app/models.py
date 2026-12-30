"""Database tables.

Users own preferences, saved stocks and research tasks (via user_id).
Agent results, source documents and reports belong to a research task (via task_id).
"""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Timestamps always stored and returned in UTC.

    PostgreSQL keeps the timezone, but SQLite drops it, which made browsers read UTC
    times as local times (e.g. "5 h ago" in India for something just created).
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value


class TaskStatus:
    PENDING = "Pending"
    PROCESSING = "Processing"
    COMPLETED = "Completed"
    FAILED = "Failed"


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    preferences: Mapped["UserPreferences | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    saved_stocks: Mapped[list["SavedStock"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    research_tasks: Mapped[list["ResearchTask"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    search_history: Mapped[list["SearchHistory"]] = relationship(cascade="all, delete-orphan")
    comparison_history: Mapped[list["ComparisonHistory"]] = relationship(cascade="all, delete-orphan")


class UserPreferences(Base):
    __tablename__ = "user_preferences"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    market: Mapped[str] = mapped_column(String(16), default="NASDAQ")
    analysis_period: Mapped[str] = mapped_column(String(8), default="1Y")
    experience_level: Mapped[str] = mapped_column(String(16), default="beginner")  # beginner | professional
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)

    user: Mapped[User] = relationship(back_populates="preferences")


class SavedStock(Base):
    __tablename__ = "saved_stocks"
    __table_args__ = (UniqueConstraint("user_id", "ticker", "market", name="uq_saved_stock_user_ticker_market"),)

    saved_stock_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    ticker: Mapped[str] = mapped_column(String(32))
    market: Mapped[str] = mapped_column(String(16))
    company_name: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    user: Mapped[User] = relationship(back_populates="saved_stocks")


class ResearchTask(Base):
    __tablename__ = "research_tasks"
    __table_args__ = (Index("ix_research_tasks_user_created", "user_id", "created_at"),)

    task_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    ticker: Mapped[str] = mapped_column(String(32))
    company_name: Mapped[str | None] = mapped_column(String(255))
    market: Mapped[str] = mapped_column(String(16))
    requested_period: Mapped[str] = mapped_column(String(8))
    peers: Mapped[list[str] | None] = mapped_column(JSON, default=None)
    status: Mapped[str] = mapped_column(String(16), default=TaskStatus.PENDING, index=True)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    # Measured while the task ran: {external_requests, cache_hits, by_kind, provider} (Module 10 evaluation)
    resource_usage: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    # Who is running the task (RUN_MODE=request): set by the atomic claim, the heartbeat moves on with every step update;
    # a run with an old heartbeat has died and may be claimed again. pending_rerun_step: a manual step retry waiting to run.
    heartbeat_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    run_token: Mapped[str | None] = mapped_column(String(32))
    pending_rerun_step: Mapped[str | None] = mapped_column(String(32))

    user: Mapped[User] = relationship(back_populates="research_tasks")
    agent_results: Mapped[list["AgentResult"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", order_by="AgentResult.result_id"
    )
    source_documents: Mapped[list["SourceDocument"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", order_by="SourceDocument.source_id"
    )
    report: Mapped["ResearchReport | None"] = relationship(
        back_populates="task", uselist=False, cascade="all, delete-orphan"
    )
    request: Mapped["ResearchRequest | None"] = relationship(
        back_populates="task", uselist=False, cascade="all, delete-orphan"
    )
    steps: Mapped[list["TaskStep"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", order_by="TaskStep.step_id"
    )


class AgentResult(Base):
    __tablename__ = "agent_results"

    result_id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.task_id", ondelete="CASCADE"), index=True)
    agent_name: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))  # "completed" | "failed"
    output_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    task: Mapped[ResearchTask] = relationship(back_populates="agent_results")


class SourceDocument(Base):
    __tablename__ = "source_documents"

    source_id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.task_id", ondelete="CASCADE"), index=True)
    source_type: Mapped[str] = mapped_column(String(32))  # price_history | company_profile | financial_statements | ...
    title: Mapped[str] = mapped_column(String(500))
    source_url: Mapped[str | None] = mapped_column(String(1000))
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime())  # news and press releases
    retrieved_at: Mapped[datetime] = mapped_column(UTCDateTime())
    content_hash: Mapped[str] = mapped_column(String(64))
    data_as_of: Mapped[str | None] = mapped_column(String(10))  # market data: last price date / latest statement period

    task: Mapped[ResearchTask] = relationship(back_populates="source_documents")


class ResearchReport(Base):
    __tablename__ = "research_reports"

    report_id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("research_tasks.task_id", ondelete="CASCADE"), unique=True, index=True
    )
    report_content: Mapped[str] = mapped_column(Text)  # Markdown
    summary: Mapped[str] = mapped_column(Text)
    limitations: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    task: Mapped[ResearchTask] = relationship(back_populates="report")


class ResearchRequest(Base):
    """What the user asked for and how the Supervisor understood and planned it (Module 7)."""

    __tablename__ = "research_requests"

    request_id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("research_tasks.task_id", ondelete="CASCADE"), unique=True, index=True
    )
    request_text: Mapped[str | None] = mapped_column(Text)  # None when the structured form was used
    parsed: Mapped[dict[str, Any]] = mapped_column(JSON)  # ParsedRequest
    plan: Mapped[dict[str, Any]] = mapped_column(JSON)  # ResearchPlan
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    report_status: Mapped[str | None] = mapped_column(String(16))  # Complete | Partial, set when the report is triggered
    report_note: Mapped[str | None] = mapped_column(Text)  # e.g. 'Partial - unavailable: news'
    report_triggered_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    supervisor_conflicts: Mapped[list[Any] | None] = mapped_column(JSON)

    task: Mapped[ResearchTask] = relationship(back_populates="request")


class TaskStep(Base):
    """One planned step of a research task; every status change is written immediately so the UI can poll it."""

    __tablename__ = "task_steps"

    step_id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.task_id", ondelete="CASCADE"), index=True)
    step: Mapped[str] = mapped_column(String(32))  # market_data | technical | fundamental | news | risk | report
    agent: Mapped[str] = mapped_column(String(64))
    required: Mapped[bool] = mapped_column(default=True)
    status: Mapped[str] = mapped_column(String(24), default="pending")  # pending|running|completed|completed_with_gaps|retrying|failed|unavailable|skipped
    attempts: Mapped[int] = mapped_column(default=0)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    duration_ms: Mapped[int | None] = mapped_column()
    error_message: Mapped[str | None] = mapped_column(Text)
    attempt_log: Mapped[list[Any] | None] = mapped_column(JSON)  # [{n, started, ended, outcome, error_type, error}]
    validation: Mapped[dict[str, Any] | None] = mapped_column(JSON)  # {status, issues[]}
    input_summary: Mapped[str | None] = mapped_column(Text)  # set when the step is assigned to its agent
    output_summary: Mapped[str | None] = mapped_column(Text)

    task: Mapped[ResearchTask] = relationship(back_populates="steps")


class SearchHistory(Base):
    """Stocks a user has opened. One row per stock; revisiting updates the time and count."""

    __tablename__ = "search_history"
    __table_args__ = (UniqueConstraint("user_id", "ticker", "market", name="uq_search_user_ticker_market"),)

    search_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    ticker: Mapped[str] = mapped_column(String(32))
    market: Mapped[str] = mapped_column(String(16))
    company_name: Mapped[str | None] = mapped_column(String(255))
    view_count: Mapped[int] = mapped_column(default=1)
    last_viewed_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)


class ComparisonHistory(Base):
    """Multi-stock comparisons a user has run, with the trend labels seen at the time."""

    __tablename__ = "comparison_history"
    __table_args__ = (UniqueConstraint("user_id", "market", "period", "tickers_key", name="uq_comparison_user_key"),)

    comparison_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    market: Mapped[str] = mapped_column(String(16))
    period: Mapped[str] = mapped_column(String(8))
    tickers: Mapped[list[str]] = mapped_column(JSON)  # in the order the user added them
    tickers_key: Mapped[str] = mapped_column(String(255))  # sorted, comma-joined: same set = same comparison
    results: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)  # [{ticker, name, label, period_return}]
    view_count: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    last_viewed_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)


class LinkCheck(Base):
    """Cached result of the optional live link check (Module 10). One row per URL, reused for 24 hours.
    Holds only public source URLs and what the site answered, no user data."""

    __tablename__ = "link_checks"

    link_check_id: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column(String(2048), unique=True)
    outcome: Mapped[str] = mapped_column(String(16))  # reachable | redirected | broken | skipped
    status_code: Mapped[int | None] = mapped_column(default=None)
    final_url: Mapped[str | None] = mapped_column(String(2048), default=None)
    detail: Mapped[str | None] = mapped_column(String(255), default=None)
    method: Mapped[str | None] = mapped_column(String(8), default=None)  # HEAD, or GET when HEAD was refused
    checked_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)
