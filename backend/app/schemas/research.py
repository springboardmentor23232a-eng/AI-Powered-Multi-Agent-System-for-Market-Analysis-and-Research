"""Research requests, the Supervisor's plan and trace, and task responses (Module 7)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import AgentStatus, AnalysisPeriod, Market, TaskStatus
from app.schemas import TICKER_PATTERN, UtcDatetime

AgentKey = Literal["fundamental", "technical", "news", "risk"]
ALL_AGENTS: tuple[AgentKey, ...] = ("fundamental", "technical", "news", "risk")


class ResearchRequest(BaseModel):
    """Either a sentence ("Analyse Infosys over 6 months") or an exact ticker and market."""

    model_config = ConfigDict(extra="forbid")

    query: str | None = Field(default=None, min_length=2, max_length=200)
    ticker: str | None = Field(default=None, max_length=20)
    market: Market | None = None
    period: AnalysisPeriod | None = None
    agents: list[AgentKey] | None = Field(default=None, min_length=1, description="Leave out to run all four")

    @field_validator("ticker")
    @classmethod
    def normalise_ticker(cls, value: str | None) -> str | None:
        if value is None:
            return None
        ticker = value.strip().upper()
        if not TICKER_PATTERN.fullmatch(ticker):
            raise ValueError("Ticker may contain only letters, digits, '.', '-' or '&' (max 20 characters)")
        return ticker

    @model_validator(mode="after")
    def needs_a_target(self):
        if not self.query and not (self.ticker and self.market):
            raise ValueError("Send a query, or a ticker together with its market")
        return self


class ResolvedRequest(BaseModel):
    """What the Supervisor understood from the request."""

    ticker: str
    market: Market
    company_name: str | None = None
    period: AnalysisPeriod
    agents: list[AgentKey]
    notes: list[str] = Field(default_factory=list, description="How each choice was made")


class PlanStep(BaseModel):
    agent: AgentKey
    purpose: str
    depends_on: list[AgentKey] = Field(default_factory=list)


class TraceEvent(BaseModel):
    """One line of the Supervisor's log, in the order things happened."""

    at: datetime
    node: str
    message: str
    level: Literal["info", "warning", "error"] = "info"


class AgentCheck(BaseModel):
    """Result of validating one agent's output."""

    agent: AgentKey
    passed: bool
    problems: list[str] = Field(default_factory=list)


class AgentRun(BaseModel):
    agent: AgentKey
    status: AgentStatus
    attempts: int
    seconds: float
    summary: str | None = None
    error: str | None = None


class SupervisorTrace(BaseModel):
    """Stored in agent_results under the name 'supervisor'."""

    request: ResolvedRequest
    plan: list[PlanStep]
    runs: list[AgentRun]
    checks: list[AgentCheck]
    conflicts: list[str]
    events: list[TraceEvent]
    total_seconds: float


class ResearchTaskDetail(BaseModel):
    task_id: int
    ticker: str
    market: Market
    requested_period: AnalysisPeriod
    status: TaskStatus
    created_at: UtcDatetime
    completed_at: UtcDatetime | None
    agents: list[AgentRun] = Field(description="Agents finished so far")
    pending_agents: list[AgentKey]
    trace: SupervisorTrace | None = Field(description="Plan, runs, checks and log so far")
    has_report: bool = False
