"""Table for the Kaggle financial-statements dataset (separate file: Modules 1-3 schema files are untouched)."""
from sqlalchemy import JSON, Column, DateTime, Float, Integer, String, UniqueConstraint

from .database import Base, utcnow


class KaggleFinancial(Base):
    __tablename__ = "kaggle_financials"
    __table_args__ = (UniqueConstraint("company_key", "year", name="uq_kaggle_company_year"),)
    id = Column(Integer, primary_key=True)
    company = Column(String, nullable=False)
    company_key = Column(String, nullable=False, index=True)   # normalised name used for lookups
    category = Column(String, nullable=True)
    year = Column(Integer, nullable=False)
    data = Column(JSON, nullable=False)       # mapped standard fields (multiplier already applied)
    raw = Column(JSON, nullable=False)        # the original CSV row, unchanged
    dataset = Column(String, nullable=False)  # Kaggle slug
    multiplier = Column(Float, nullable=False, default=1.0)
    loaded_at = Column(DateTime, default=utcnow)
