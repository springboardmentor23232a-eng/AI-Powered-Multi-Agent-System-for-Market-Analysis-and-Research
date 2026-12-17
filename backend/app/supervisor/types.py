"""Data shapes shared by the Supervisor's parts (all JSON-serialisable; stored in research_requests)."""

from typing import Literal

from pydantic import BaseModel

STEP_ORDER = ["market_data", "technical", "fundamental", "news", "risk", "report"]
ANALYSES = ["technical", "fundamental", "news", "risk"]  # the focus areas a user can name
StepStatus = Literal["pending", "running", "completed", "failed", "unavailable", "skipped"]


class PeerRef(BaseModel):
    ticker: str
    name: str | None = None


class Choice(BaseModel):
    ticker: str
    market: str
    name: str
    exchange: str | None = None


class ParsedRequest(BaseModel):
    """What the Supervisor understood. Fields it could not work out stay empty; nothing is guessed."""

    source: Literal["text", "form"] = "text"
    request_text: str | None = None
    ticker: str | None = None
    company_name: str | None = None
    market: str | None = None  # NSE | BSE | NASDAQ | NYSE
    period: str | None = None  # 1M | 3M | 6M | 1Y | 5Y
    focus: list[str] = []  # subset of ANALYSES; empty = full analysis
    full_analysis: bool = True
    peers: list[PeerRef] = []
    also_listed: list[Choice] = []  # the same company on other exchanges (the user can switch to one)
    experience_level: str = "beginner"
    understood: list[str] = []  # plain-language lines, e.g. "Company: Infosys Limited (INFY) on NSE"
    assumptions: list[str] = []  # defaults that were used
    not_understood: list[str] = []  # parts of the request that could not be used
    simulate: dict[str, str] = {}  # demo mode only: {"news": "fail"}


class ParseOutcome(BaseModel):
    status: Literal["ok", "ambiguous", "not_understood"]
    parsed: ParsedRequest
    choices: list[Choice] = []
    message: str | None = None


class PlanStep(BaseModel):
    step: str
    agent: str  # the agent (or component) that gets this task
    label: str
    depends_on: list[str]
    required: bool
    availability: Literal["planned", "unavailable"] = "planned"  # unavailable = known up front not to be possible
    reason: str  # one line: why this step is in the plan


class ResearchPlan(BaseModel):
    steps: list[PlanStep]
    data_source: str = ""
    note: str = ""
