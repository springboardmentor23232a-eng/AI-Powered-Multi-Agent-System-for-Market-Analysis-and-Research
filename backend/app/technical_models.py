"""Database table for Module 4. Own file so earlier modules' schema files stay untouched; created by init_db()
because the router imports this module before startup."""
from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String

from .database import Base, utcnow


class TechnicalAnalysis(Base):
    """One technical analysis run by a user: the summary (verdict, conditions, trend) without the long chart series."""
    __tablename__ = "technical_analyses"
    analysis_id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False, index=True)
    symbol = Column(String, nullable=False, index=True)
    market = Column(String, nullable=False)
    period = Column(String, nullable=False)
    as_of = Column(String, nullable=False)          # date of the latest price used
    verdict = Column(String, nullable=False)
    source = Column(String, nullable=False)
    content_hash = Column(String, nullable=True)
    summary_json = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=utcnow)
