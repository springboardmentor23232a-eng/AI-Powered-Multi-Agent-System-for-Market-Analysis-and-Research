import datetime as dt

from sqlalchemy import (JSON, BigInteger, Date, DateTime, Float, ForeignKey, Integer,
                        String, Text, UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    preferences: Mapped["UserPreference"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class UserPreference(Base):
    __tablename__ = "user_preferences"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    market: Mapped[str] = mapped_column(String(10), default="NASDAQ")
    analysis_period: Mapped[str] = mapped_column(String(3), default="1Y")

    user: Mapped[User] = relationship(back_populates="preferences")


class SavedStock(Base):
    __tablename__ = "saved_stocks"
    __table_args__ = (UniqueConstraint("user_id", "ticker", name="uq_saved_stock_user_ticker"),)

    saved_stock_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    ticker: Mapped[str] = mapped_column(String(20))
    company_name: Mapped[str] = mapped_column(String(200))
    market: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ResearchTask(Base):
    """One research request (spec table research_tasks; the column analysis_period holds the requested period).
    The supervisor runs it in the background and updates status, progress and result here."""
    __tablename__ = "research_tasks"

    task_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    company_name: Mapped[str] = mapped_column(String(200))
    ticker: Mapped[str] = mapped_column(String(20))
    market: Mapped[str] = mapped_column(String(10))
    analysis_period: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(12), default="Pending")  # Pending, Processing, Completed, Partial, Failed
    report: Mapped[str | None] = mapped_column(Text, nullable=True)     # the Markdown report
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    request: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    completed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_tasks: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    total_tasks: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)    # plan, task states, retries, trace, conflicts

    @property
    def requested_period(self) -> str:
        return self.analysis_period


class AgentResult(Base):
    """The output of one agent for one research task (spec table agent_results)."""
    __tablename__ = "agent_results"

    result_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.task_id", ondelete="CASCADE"), index=True)
    agent_name: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(30))
    attempts: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    output_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=lambda: dt.datetime.now(dt.timezone.utc))


class SourceDocument(Base):
    """A source a task relied on: a news story, filing, price history or statement set (spec table source_documents)."""
    __tablename__ = "source_documents"

    source_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.task_id", ondelete="CASCADE"), index=True)
    source_type: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(500))
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieved_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    content_hash: Mapped[str] = mapped_column(String(64))


class ResearchReport(Base):
    """The final structured report of a task (spec table research_reports)."""
    __tablename__ = "research_reports"

    report_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.task_id", ondelete="CASCADE"), index=True)
    report_content: Mapped[dict] = mapped_column(JSON)
    summary: Mapped[str] = mapped_column(Text)
    limitations: Mapped[str] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=lambda: dt.datetime.now(dt.timezone.utc))


class DataCollection(Base):
    """One retrieval of market data for a ticker, with where it came from and when."""
    __tablename__ = "data_collections"

    collection_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    ticker: Mapped[str] = mapped_column(String(20))
    company_name: Mapped[str] = mapped_column(String(200))
    market: Mapped[str] = mapped_column(String(10))
    analysis_period: Mapped[str] = mapped_column(String(3))
    source: Mapped[str] = mapped_column(String(80))
    retrieved_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    rows_raw: Mapped[int] = mapped_column(Integer)
    rows_clean: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10))  # Clean, or Cleaned when problems were found and fixed
    report: Mapped[dict] = mapped_column(JSON)       # validation report
    profile: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    financials: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class PriceBar(Base):
    """One cleaned OHLCV row belonging to a collection."""
    __tablename__ = "price_bars"
    __table_args__ = (UniqueConstraint("collection_id", "date", name="uq_price_bar_collection_date"),)

    bar_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    collection_id: Mapped[int] = mapped_column(ForeignKey("data_collections.collection_id", ondelete="CASCADE"), index=True)
    date: Mapped[dt.date] = mapped_column(Date)
    open: Mapped[float] = mapped_column(Float)
    high: Mapped[float] = mapped_column(Float)
    low: Mapped[float] = mapped_column(Float)
    close: Mapped[float] = mapped_column(Float)
    volume: Mapped[int] = mapped_column(BigInteger)


class FundamentalAnalysis(Base):
    """The output of one run of the fundamental analysis agent."""
    __tablename__ = "fundamental_analyses"

    analysis_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    collection_id: Mapped[int] = mapped_column(ForeignKey("data_collections.collection_id", ondelete="CASCADE"), index=True)
    ticker: Mapped[str] = mapped_column(String(20))
    company_name: Mapped[str] = mapped_column(String(200))
    market: Mapped[str] = mapped_column(String(10))
    source: Mapped[str] = mapped_column(String(80))
    fiscal_year: Mapped[str] = mapped_column(String(10))   # latest fiscal year end analysed
    issue_count: Mapped[int] = mapped_column(Integer)      # missing or inconsistent figures found
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=lambda: dt.datetime.now(dt.timezone.utc))
    result: Mapped[dict] = mapped_column(JSON)


class TechnicalAnalysis(Base):
    """The output of one run of the technical analysis agent."""
    __tablename__ = "technical_analyses"

    analysis_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    collection_id: Mapped[int] = mapped_column(ForeignKey("data_collections.collection_id", ondelete="CASCADE"), index=True)
    ticker: Mapped[str] = mapped_column(String(20))
    company_name: Mapped[str] = mapped_column(String(200))
    market: Mapped[str] = mapped_column(String(10))
    source: Mapped[str] = mapped_column(String(80))
    as_of: Mapped[str] = mapped_column(String(10))        # date of the latest price bar
    verdict: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=lambda: dt.datetime.now(dt.timezone.utc))
    result: Mapped[dict] = mapped_column(JSON)


class NewsAnalysis(Base):
    """The output of one run of the news and sentiment agent."""
    __tablename__ = "news_analyses"

    analysis_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    ticker: Mapped[str] = mapped_column(String(20))
    company_name: Mapped[str] = mapped_column(String(200))
    market: Mapped[str] = mapped_column(String(10))
    as_of: Mapped[str] = mapped_column(String(10))        # date of the newest article
    overall_label: Mapped[str] = mapped_column(String(20))
    overall_score: Mapped[float] = mapped_column(Float)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=lambda: dt.datetime.now(dt.timezone.utc))
    result: Mapped[dict] = mapped_column(JSON)



class RiskAnalysis(Base):
    """The output of one run of the risk analysis agent (which also records which agent analyses it combined)."""
    __tablename__ = "risk_analyses"

    analysis_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    collection_id: Mapped[int] = mapped_column(ForeignKey("data_collections.collection_id", ondelete="CASCADE"), index=True)
    ticker: Mapped[str] = mapped_column(String(20))
    company_name: Mapped[str] = mapped_column(String(200))
    market: Mapped[str] = mapped_column(String(10))
    source: Mapped[str] = mapped_column(String(80))
    as_of: Mapped[str] = mapped_column(String(10))
    risk_score: Mapped[int] = mapped_column(Integer)
    reliability_score: Mapped[int] = mapped_column(Integer)
    verdict: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=lambda: dt.datetime.now(dt.timezone.utc))
    result: Mapped[dict] = mapped_column(JSON)

