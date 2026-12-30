"""Research task and consolidated report API schemas."""

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.schemas.agent import ConsolidatedReportContent, SourceReference


class ResearchCreateRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=32)
    market: Literal["US", "NYSE", "NASDAQ", "NSE", "BSE"] = "US"
    period: Literal["1mo", "3mo", "6mo", "1y", "2y", "5y"] = "1y"


class AgentExecutionSummary(BaseModel):
    agent_name: str
    status: str
    output_json: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = None
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class ResearchReportSummary(BaseModel):
    report_id: str
    task_id: str
    report_content: ConsolidatedReportContent | dict[str, Any]
    summary: str
    limitations: list[str] = Field(default_factory=list)
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("report_content", mode="before")
    @classmethod
    def _coerce_report_content(cls, value: Any) -> Any:
        """Validate persisted report JSON against the typed schema when possible.

        Legacy or partially-written rows that lack required sections must not
        blow up serialization with a 500; fall back to returning the raw dict.
        """
        if isinstance(value, ConsolidatedReportContent):
            return value
        if isinstance(value, dict):
            try:
                return ConsolidatedReportContent.model_validate(value)
            except ValidationError:
                return value
        return value


class ResearchTaskResponse(BaseModel):
    task_id: str
    user_id: str
    ticker: str
    market: str
    requested_period: str
    status: str
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None = None
    agent_results: list[AgentExecutionSummary] = Field(default_factory=list)
    source_documents: list[SourceReference] = Field(default_factory=list)
    report: ResearchReportSummary | None = None

    model_config = ConfigDict(from_attributes=True)


class ResearchHistoryItem(BaseModel):
    task_id: str
    ticker: str
    market: str
    requested_period: str
    status: str
    created_at: datetime
    completed_at: datetime | None = None
    report_id: str | None = None
    summary: str | None = None
    overall_risk: str | None = None
    overall_sentiment: str | None = None


class ResearchHistoryResponse(BaseModel):
    items: list[ResearchHistoryItem]
    total: int


class ResearchTaskStatusResponse(BaseModel):
    task_id: str
    status: str
    completed_at: datetime | None = None
    error_message: str | None = None
    has_report: bool
