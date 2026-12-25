"""Database table for Module 3. Defined in its own file so the Module 1/2 schema file is untouched.
The table is created automatically by init_db() because the router imports this module before startup."""
from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String

from .database import Base, utcnow


class FundamentalSnapshot(Base):
    """One retrieval of financial statements for a symbol (raw data + the report built from it)."""
    __tablename__ = "fundamental_snapshots"
    snapshot_id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), nullable=False, index=True)
    symbol = Column(String, nullable=False, index=True)
    market = Column(String, nullable=False)
    company_name = Column(String, nullable=True)
    source = Column(String, nullable=False)
    content_hash = Column(String, nullable=True)
    raw_json = Column(JSON, nullable=False)      # statements exactly as retrieved
    report_json = Column(JSON, nullable=False)   # analysis produced from raw_json
    retrieved_at = Column(DateTime, default=utcnow)
