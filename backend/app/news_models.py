"""Database table for Module 5. Own file so earlier modules' schema files stay untouched; created by init_db()
because the router imports this module before startup."""
from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String

from .database import Base, utcnow


class NewsAnalysis(Base):
    """One news & sentiment analysis run by a user. The full report (items, links, dates, labels) is kept as JSON so an
    earlier result can be shown if the news sources are unreachable later. Private to the user who ran it."""
    __tablename__ = "news_analyses"
    analysis_id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False, index=True)
    symbol = Column(String, nullable=False, index=True)
    market = Column(String, nullable=False)
    company = Column(String, nullable=True)
    window_days = Column(Integer, nullable=False)
    overall_label = Column(String, nullable=False)
    score = Column(Integer, nullable=True)
    total_items = Column(Integer, nullable=False, default=0)
    content_hash = Column(String, nullable=True)
    report_json = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=utcnow)
