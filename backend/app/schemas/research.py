"""Pydantic schemas for LangGraph Supervisor orchestration, research tasks, and saved reports."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class ResearchRunRequest(BaseModel):
    """Input payload to run the multi-agent LangGraph orchestration workflow."""

    ticker: str = Field(..., min_length=1, max_length=32, examples=["RELIANCE.NS"])
    period: Literal["3mo", "6mo", "1y", "3y", "5y"] = "1y"
    peers: List[str] = Field(default_factory=list)
    research_query: Optional[str] = Field(
        default=None,
        max_length=300,
        description="Optional natural-language research focus for dynamic agent selection.",
    )
    selected_agents: Optional[
        List[Literal["fundamental", "technical", "news_sentiment", "risk"]]
    ] = Field(
        default=None,
        description="Optional explicit subset of specialized agents to run.",
    )
    max_retries: int = Field(
        default=1,
        ge=0,
        le=3,
        description="Maximum retry attempts per failed or incomplete agent.",
    )


class ResearchSourceItem(BaseModel):
    """Source attribution entry stored on a research report."""

    label: str
    url: str


class AgentSummaryResult(BaseModel):
    """Compact summary of an individual agent execution saved in MongoDB."""

    id: str
    task_id: str
    agent_name: str
    input_payload: Dict[str, Any]
    output_payload: Dict[str, Any]
    source_links: List[Dict[str, Any]] = []
    status: str
    created_at: datetime


class ResearchReportResponse(BaseModel):
    """Full synthesized research report stored in MongoDB."""

    id: str
    task_id: str
    user_id: str
    ticker: str
    company_name: Optional[str] = None
    report_status: Optional[str] = None
    executive_summary: str
    report_markdown: str
    structured_report: Dict[str, Any] = {}
    pdf_path: Optional[str] = None
    markdown_path: Optional[str] = None
    sources: List[Dict[str, Any]] = []
    generated_at: datetime


class AnalysisTaskResponse(BaseModel):
    """Research task metadata stored in MongoDB."""

    id: str
    user_id: str
    ticker: str
    exchange: Optional[str] = None
    analysis_period: str
    status: str
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None


class FullResearchResponse(BaseModel):
    """Complete multi-agent research output including task, all agent results, and final report."""

    task: AnalysisTaskResponse
    report: ResearchReportResponse
    agent_results: List[AgentSummaryResult]


class ResearchHistoryItem(BaseModel):
    """Lightweight history entry for listing past reports in the dashboard."""

    task_id: str
    report_id: Optional[str] = None
    ticker: str
    company_name: Optional[str] = None
    analysis_period: str
    status: str
    report_status: Optional[str] = None
    export_formats: List[str] = []
    executive_summary: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None


class ResearchHistoryResponse(BaseModel):
    """List of past multi-agent research runs for the authenticated user."""

    count: int
    items: List[ResearchHistoryItem]


class ResearchStartResponse(BaseModel):
    """Immediate response returned when launching background research with SSE."""

    task_id: str
    ticker: str
    status: str
    stream_url: str
