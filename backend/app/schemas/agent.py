"""Structured Pydantic schemas for all specialized AI agents and consolidated reports."""

from typing import Any, Literal
from pydantic import BaseModel, Field


AgentStatus = Literal["pending", "running", "completed", "unavailable", "failed", "skipped"]
ExecutionMode = Literal["REAL_LLM", "DETERMINISTIC_FALLBACK", "FAILED"]
SchemaValidationStatus = Literal["VALIDATED", "VALIDATION_FAILED", "NOT_RUN"]


class FundamentalAgentOutput(BaseModel):
    agent_name: str = "Fundamental Analysis"
    status: AgentStatus = "completed"
    execution_mode: ExecutionMode = "DETERMINISTIC_FALLBACK"
    llm_model: str | None = None
    duration_ms: float = 0.0
    retry_count: int = 0
    schema_validation_status: SchemaValidationStatus = "VALIDATED"
    fallback_reason: str | None = None
    financial_metrics: dict[str, Any] = Field(default_factory=dict)
    fundamental_outlook: str = ""
    bullish_factors: list[str] = Field(default_factory=list)
    bearish_factors: list[str] = Field(default_factory=list)
    valuation_observations: list[str] = Field(default_factory=list)
    balance_sheet_assessment: str = ""
    cash_flow_assessment: str = ""
    observations: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)
    explanation: str = ""
    sources: list[dict[str, Any]] = Field(default_factory=list)
    generation_mode: str = "deterministic_fallback"


class TechnicalAgentOutput(BaseModel):
    agent_name: str = "Technical Analysis"
    status: AgentStatus = "completed"
    execution_mode: ExecutionMode = "DETERMINISTIC_FALLBACK"
    llm_model: str | None = None
    duration_ms: float = 0.0
    retry_count: int = 0
    schema_validation_status: SchemaValidationStatus = "VALIDATED"
    fallback_reason: str | None = None
    indicator_values: dict[str, Any] = Field(default_factory=dict)
    trend_interpretation: str = "sideways"
    momentum_analysis: str = ""
    potential_scenarios: list[str] = Field(default_factory=list)
    detected_conditions: list[str] = Field(default_factory=list)
    bullish_signals: list[str] = Field(default_factory=list)
    bearish_signals: list[str] = Field(default_factory=list)
    historical_observations: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    explanation: str = ""
    sources: list[dict[str, Any]] = Field(default_factory=list)
    generation_mode: str = "deterministic_fallback"


class NewsItem(BaseModel):
    title: str
    source: str
    published_at: str | None = None
    url: str | None = None
    sentiment: Literal["positive", "negative", "neutral"] = "neutral"
    category: Literal[
        "earnings",
        "acquisition_merger",
        "regulatory",
        "capital_allocation",
        "official_filing",
        "general",
    ] = "general"
    is_official_announcement: bool = False
    explanation: str = ""


class CorporateEventSummary(BaseModel):
    event_type: Literal[
        "earnings",
        "acquisition_merger",
        "regulatory",
        "capital_allocation",
        "official_filing",
        "other",
    ]
    title: str
    source: str
    published_at: str | None = None
    url: str | None = None
    summary: str
    investor_relevance: str


class NewsAgentOutput(BaseModel):
    agent_name: str = "News Analysis"
    status: AgentStatus = "completed"
    execution_mode: ExecutionMode = "DETERMINISTIC_FALLBACK"
    llm_model: str | None = None
    duration_ms: float = 0.0
    retry_count: int = 0
    schema_validation_status: SchemaValidationStatus = "VALIDATED"
    fallback_reason: str | None = None
    overall_sentiment: Literal["positive", "negative", "neutral", "mixed"] = "neutral"
    sentiment_score: float = 0.0
    positive_news: list[NewsItem] = Field(default_factory=list)
    negative_news: list[NewsItem] = Field(default_factory=list)
    neutral_news: list[NewsItem] = Field(default_factory=list)
    company_announcements: list[NewsItem] = Field(default_factory=list)
    corporate_events: list[CorporateEventSummary] = Field(default_factory=list)
    important_events: list[str] = Field(default_factory=list)
    positive_catalysts: list[str] = Field(default_factory=list)
    negative_catalysts: list[str] = Field(default_factory=list)
    market_implications: str = ""
    event_breakdown: dict[str, int] = Field(default_factory=dict)
    contradictory_news: list[str] = Field(default_factory=list)
    uncertain_information: list[str] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    explanation: str = ""
    generation_mode: str = "deterministic_fallback"


class RiskFactor(BaseModel):
    category: str
    severity: Literal["low", "medium", "high"]
    score_contribution: float
    rationale: str


class AlternativeScenario(BaseModel):
    scenario: Literal["Bull Case", "Base Case", "Bear Case"]
    trigger_conditions: str
    risk_implication: str
    caveat: str


class RiskAgentOutput(BaseModel):
    agent_name: str = "Risk Analysis"
    status: AgentStatus = "completed"
    execution_mode: ExecutionMode = "DETERMINISTIC_FALLBACK"
    llm_model: str | None = None
    duration_ms: float = 0.0
    retry_count: int = 0
    schema_validation_status: SchemaValidationStatus = "VALIDATED"
    fallback_reason: str | None = None
    overall_risk: Literal["low", "medium", "high"] = "medium"
    risk_score: float = 50.0
    historical_volatility_pct: float | None = None
    max_drawdown_pct: float | None = None
    identified_risks: list[str] = Field(default_factory=list)
    sector_risks: list[str] = Field(default_factory=list)
    risk_factors: list[RiskFactor] = Field(default_factory=list)
    conflicting_evidence: list[str] = Field(default_factory=list)
    missing_or_outdated_data: list[str] = Field(default_factory=list)
    alternative_scenarios: list[AlternativeScenario] = Field(default_factory=list)
    uncertainty_explanation: str = ""
    limitations: list[str] = Field(default_factory=list)
    explanation: str = ""
    generation_mode: str = "deterministic_fallback"


class SourceReference(BaseModel):
    source_type: str
    title: str
    source_url: str | None = None
    published_at: str | None = None
    retrieved_at: str
    content_hash: str


class ConsolidatedReportContent(BaseModel):
    ticker: str
    market: str
    company_name: str | None = None
    requested_period: str
    executive_summary: str
    company_overview: str
    fundamental_analysis: str
    technical_analysis: str
    news_and_sentiment_analysis: str
    risk_assessment: str
    conflicting_evidence: list[str] = Field(default_factory=list)
    bullish_factors: list[str] = Field(default_factory=list)
    bearish_factors: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    data_source_references: list[SourceReference] = Field(default_factory=list)
    research_timestamp: str
    overall_research_conclusion: str
    verified_numerical_data: dict[str, Any] = Field(default_factory=dict)
    historical_observations: list[str] = Field(default_factory=list)
    ai_generated_interpretations: list[str] = Field(default_factory=list)
    unverified_assumptions: list[str] = Field(default_factory=list)
    supervisor_summary: dict[str, Any] = Field(default_factory=dict)
    agent_execution_modes: dict[str, dict[str, Any]] = Field(default_factory=dict)
    evaluation_metrics: dict[str, Any] = Field(default_factory=dict)
    generation_mode: str = "deterministic_fallback"
    disclaimer: str
