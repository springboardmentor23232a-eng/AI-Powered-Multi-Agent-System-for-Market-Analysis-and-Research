from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field

from app.schemas.claims import ClaimDraft


class AgentStatus(str, Enum):
    success = "success"
    unavailable = "unavailable"
    failed = "failed"


class AgentResult(BaseModel):
    agent: str
    status: AgentStatus
    data: dict = Field(default_factory=dict)
    claims: list[ClaimDraft] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    error: str | None = None
    attempts: int = 1
    latency_ms: int | None = None
    tokens_used: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None


class Signal(str, Enum):
    bullish = "bullish"
    bearish = "bearish"
    neutral = "neutral"


class FundamentalCriterion(BaseModel):
    key: str
    label: str
    status: str  # "met" | "not_met" | "n/a"
    value: float | None = None


class FundamentalOutput(BaseModel):
    metrics: dict[str, float | None]
    trend: dict[str, list[float]] = Field(default_factory=dict)
    signal: Signal
    summary: str
    criteria: list[FundamentalCriterion] = Field(default_factory=list)
    sections_summary: dict[str, str] = Field(default_factory=dict)
    valuation_basis: str | None = None
    data_quality_issues: list[str] = Field(default_factory=list)
    health_signals: list[dict] = Field(default_factory=list)
    model_insights: dict | None = None


class TechnicalOutput(BaseModel):
    indicators: dict[str, float | None]
    conditions: list[str] = Field(default_factory=list)
    signal: Signal
    summary: str
    chart: dict = Field(default_factory=dict)
    trend_label: str | None = None
    sections_summary: dict[str, str] = Field(default_factory=dict)
    condition_results: list[dict] = Field(default_factory=list)
    disclaimer: str | None = None
    market_behaviour: dict = Field(default_factory=dict)
    model_insights: dict | None = None


class NewsItem(BaseModel):
    title: str
    url: str
    published_at: datetime | None
    sentiment: str  # positive | negative | neutral
    event_type: str | None = None  # includes roundup and price_commentary
    content_hash: str
    publisher: str | None = None
    source_tier: str = "secondary"  # official | secondary
    confidence: float | None = None


class NewsOutput(BaseModel):
    items: list[NewsItem]
    signal: Signal
    summary: str
    corporate_events: list[dict] = Field(default_factory=list)
    event_timeline: list[dict] = Field(default_factory=list)
    narrative_clusters: list[dict] = Field(default_factory=list)
    model_insights: dict | None = None


class RiskOutput(BaseModel):
    volatility_annualized: float | None
    max_drawdown: float | None
    risks: list[str]
    scenarios: list[str]
    stale_or_missing: list[str]
    contradictions: list["ContradictionOut"] = Field(default_factory=list)
    summary: str
    drawdown_detail: dict | None = None
    hidden_risks: list[dict] = Field(default_factory=list)
    model_insights: dict | None = None


class ContradictionOut(BaseModel):
    agent_a: str
    agent_b: str
    description: str
    severity: str = "medium"
    disagreement_type: str = "interpretive"
    claim_a: str | None = None
    claim_b: str | None = None
    evidence_a: list[str] = Field(default_factory=list)
    evidence_b: list[str] = Field(default_factory=list)
    periods: str | None = None
    resolution_needed: str | None = None


RiskOutput.model_rebuild()
