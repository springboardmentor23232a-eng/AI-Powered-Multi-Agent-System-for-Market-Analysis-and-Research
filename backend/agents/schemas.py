
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, ConfigDict


# ============================================================
# COMMON TYPES
# ============================================================

AgentName = Literal[
    "technical",
    "fundamental",
    "news",
    "risk",
]

AgentStatus = Literal[
    "Pending",
    "Processing",
    "Completed",
    "Failed",
    "Skipped",
]

SupervisorStatus = Literal[
    "Pending",
    "Processing",
    "Completed",
    "Completed with warnings",
    "Failed",
    "Skipped",
]

ExecutionMode = Literal[
    "independent",
    "supervisor",
]


# ============================================================
# BASE SCHEMA
# ============================================================

class AgentBaseSchema(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


# ============================================================
# INDEPENDENT AGENT REQUEST
# ============================================================

class AgentExecutionRequest(AgentBaseSchema):
    company_name: str = Field(
        min_length=1,
        max_length=150,
    )

    ticker: str = Field(
        min_length=1,
        max_length=20,
    )

    market: str = Field(
        min_length=1,
        max_length=50,
    )

    analysis_period: str = Field(
        default="1y",
        min_length=1,
        max_length=20,
    )

    agent_name: AgentName


# ============================================================
# SUPERVISOR REQUEST
# ============================================================

class SupervisorExecutionRequest(AgentBaseSchema):
    company_name: str = Field(
        min_length=1,
        max_length=150,
    )

    ticker: str = Field(
        min_length=1,
        max_length=20,
    )

    market: str = Field(
        min_length=1,
        max_length=50,
    )

    analysis_period: str = Field(
        default="1y",
        min_length=1,
        max_length=20,
    )


# ============================================================
# AGENT RESULT
# ============================================================

class AgentResult(AgentBaseSchema):
    agent_name: AgentName

    status: AgentStatus

    result: dict[str, Any] | None = None

    error: str | None = None

    started_at: datetime | None = None

    completed_at: datetime | None = None

    retry_count: int = Field(
        default=0,
        ge=0,
    )


# ============================================================
# INDEPENDENT AGENT RESPONSE
# ============================================================

class AgentExecutionResponse(AgentBaseSchema):
    agent_task_id: int

    research_id: int

    company_name: str

    ticker: str

    market: str

    agent_name: AgentName

    status: AgentStatus

    result: dict[str, Any] | None = None

    error: str | None = None

    retry_count: int = 0

    started_at: datetime | None = None

    completed_at: datetime | None = None


# ============================================================
# SUPERVISOR RESPONSE
# ============================================================

class SupervisorExecutionResponse(AgentBaseSchema):
    research_id: int

    company_name: str

    ticker: str

    market: str

    status: SupervisorStatus

    agent_results: list[AgentResult] = Field(
        default_factory=list,
    )

    conflicts: list[dict[str, Any]] = Field(
        default_factory=list,
    )

    missing_information: list[str] = Field(
        default_factory=list,
    )

    final_report: dict[str, Any] | None = None

    error: str | None = None


# ============================================================
# AGENT ATTEMPT RESPONSE
# ============================================================

class AgentAttemptResponse(AgentBaseSchema):
    attempt_id: int

    agent_task_id: int

    attempt_number: int

    status: AgentStatus

    error: str | None = None

    started_at: datetime

    completed_at: datetime | None = None


# ============================================================
# AGENT HISTORY RESPONSE
# ============================================================

class AgentTaskHistoryResponse(AgentBaseSchema):
    agent_task_id: int

    research_id: int

    agent_name: AgentName

    status: AgentStatus

    result: dict[str, Any] | None = None

    error: str | None = None

    retry_count: int = 0

    started_at: datetime | None = None

    completed_at: datetime | None = None

    attempts: list[AgentAttemptResponse] = Field(
        default_factory=list,
    )


# ============================================================
# ERROR RESPONSE
# ============================================================

class AgentErrorResponse(AgentBaseSchema):
    agent_name: AgentName | None = None

    status: Literal["Failed"] = "Failed"

    error: str

    retry_count: int = Field(
        default=0,
        ge=0,
    )
