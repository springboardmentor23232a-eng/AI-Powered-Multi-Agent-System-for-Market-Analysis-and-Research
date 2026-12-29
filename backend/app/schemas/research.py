import re
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class ResearchCreateRequest(BaseModel):
    """
    Request payload to initiate stock equity research.
    Validates ticker symbols (1-30 alphanumeric characters, permitting '.' and '-').
    """
    ticker: str = Field(
        ...,
        min_length=1,
        max_length=30,
        description="Stock ticker symbol (e.g. AAPL, MSFT, GOOGL, NVDA, RELIANCE.NS, TATAMOTORS.NS, BRK.B)",
        examples=["AAPL"],
    )
    analysis_period: Optional[str] = Field(
        None,
        description="Optional historical analysis period ('6mo', '1y', '2y'). Defaults to user preference.",
    )

    @field_validator("ticker")
    @classmethod
    def validate_ticker(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Ticker symbol cannot be empty.")
        cleaned = v.strip().upper()
        if not re.match(r"^[A-Z0-9.\-]{1,30}$", cleaned):
            raise ValueError(
                f"Invalid ticker symbol format: '{v}'. Ticker must be 1 to 30 alphanumeric characters."
            )
        return cleaned

    @field_validator("analysis_period")
    @classmethod
    def validate_period(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip().lower()
        if cleaned not in ("6mo", "1y", "2y"):
            raise ValueError("analysis_period must be one of '6mo', '1y', or '2y'.")
        return cleaned


class ResearchReportResponse(BaseModel):
    """
    Consolidated equity research report response schema.
    Contains consensus recommendation, price targets, executive narrative,
    and structured specialist agent outputs.
    """
    id: int
    session_id: int
    ticker: str
    company_name: str
    current_price: Optional[float] = None
    target_price: Optional[float] = None
    recommendation: str  # STRONG_BUY, BUY, HOLD, SELL, STRONG_SELL
    confidence_score: float  # 0.0 to 1.0
    executive_summary: str
    fundamental_data: Optional[Dict[str, Any]] = None
    technical_data: Optional[Dict[str, Any]] = None
    sentiment_data: Optional[Dict[str, Any]] = None
    risk_data: Optional[Dict[str, Any]] = None
    supervisor_data: Optional[Dict[str, Any]] = None
    ai_report_data: Optional[Dict[str, Any]] = None
    data_source: Optional[str] = None
    data_fetched_at: Optional[datetime] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ResearchSessionResponse(BaseModel):
    """
    Summary representation of a stock research session.
    Used for session lists and creation responses.
    """
    id: int
    user_id: int
    ticker: str
    company_name: Optional[str] = None
    analysis_period: str = "1y"
    status: str  # PENDING, IN_PROGRESS, COMPLETED, FAILED
    error_message: Optional[str] = None
    workflow_telemetry: Optional[Dict[str, Any]] = None
    recommendation: Optional[str] = None
    confidence_score: Optional[float] = None
    created_at: datetime
    completed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ResearchSessionDetailResponse(BaseModel):
    """
    Detailed session representation including status, error info,
    and the associated research report if completed.
    """
    id: int
    user_id: int
    ticker: str
    company_name: Optional[str] = None
    analysis_period: str = "1y"
    status: str
    error_message: Optional[str] = None
    workflow_telemetry: Optional[Dict[str, Any]] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    report: Optional[ResearchReportResponse] = None

    model_config = ConfigDict(from_attributes=True)


class ResearchSessionListResponse(BaseModel):
    """Paginated or bounded list of research sessions for the authenticated user."""
    total: int
    sessions: List[ResearchSessionResponse]


class AIReportGenerateRequest(BaseModel):
    """Request payload for explicit AI research report generation/regeneration."""
    regenerate: bool = Field(
        False,
        description="Set true to regenerate AI interpretations for a session that already has a generated report.",
    )

