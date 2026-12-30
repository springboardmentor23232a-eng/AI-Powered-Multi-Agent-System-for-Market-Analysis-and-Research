"""Pydantic request/response models for the API."""

from datetime import datetime
from typing import Any

from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.market_data.markets import AnalysisPeriod, Market

# ---------- Auth ----------


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8)
    confirm_password: str

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Full name is too short")
        return v

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.lower()

    @field_validator("password")
    @classmethod
    def strong_password(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 bytes")
        if not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one letter and one number")
        return v

    @model_validator(mode="after")
    def passwords_match(self) -> "RegisterRequest":
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.lower()


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    full_name: str
    email: str
    created_at: datetime


class RegisterResponse(BaseModel):
    message: str
    user: UserOut


class LoginResponse(BaseModel):
    message: str
    user: UserOut
    expires_at: datetime


# ---------- Preferences ----------


ExperienceLevel = Literal["beginner", "professional"]


class PreferencesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    market: Market
    analysis_period: AnalysisPeriod
    experience_level: ExperienceLevel = "beginner"
    updated_at: datetime | None = None


class PreferencesUpdate(BaseModel):
    market: Market
    analysis_period: AnalysisPeriod
    experience_level: ExperienceLevel = "beginner"


class OptionOut(BaseModel):
    value: str
    label: str


class PreferenceOptions(BaseModel):
    markets: list[OptionOut]
    periods: list[OptionOut]
    experience_levels: list[OptionOut]


# ---------- Watchlist ----------


class SavedStockCreate(BaseModel):
    ticker: str = Field(min_length=1, max_length=32)
    market: Market
    company_name: str | None = Field(default=None, max_length=255)


class SavedStockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    saved_stock_id: int
    ticker: str
    market: Market
    company_name: str | None
    created_at: datetime


# ---------- Research ----------


class ResearchCreate(BaseModel):
    """Either the structured form (ticker, market, period, peers) or free text (request_text)."""

    ticker: str | None = Field(default=None, min_length=1, max_length=32)
    market: Market | None = None  # defaults to the user's saved preference
    period: AnalysisPeriod | None = None  # defaults to the user's saved preference
    peers: list[str] | None = Field(default=None, max_length=5)
    request_text: str | None = Field(default=None, max_length=500)
    focus: list[str] | None = Field(default=None, max_length=4)
    simulate: dict[str, str] | None = None  # demo mode only, ignored otherwise
    choice_ticker: str | None = Field(default=None, max_length=32)  # picked from an ambiguous-company list
    choice_market: Market | None = None

    @model_validator(mode="after")
    def _need_something(self):
        if not self.ticker and not (self.request_text and self.request_text.strip()):
            raise ValueError("Give a ticker or describe the research in request_text")
        return self


class ParseBody(BaseModel):
    request_text: str = Field(min_length=1, max_length=500)
    choice_ticker: str | None = Field(default=None, max_length=32)
    choice_market: Market | None = None


class ResearchTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    task_id: int
    ticker: str
    company_name: str | None
    market: Market
    requested_period: AnalysisPeriod
    status: str
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    has_report: bool = False
    stalled: bool = False  # Processing, but its run stopped (no heartbeat for a while): POST .../execute starts it again


class AgentResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    result_id: int
    agent_name: str
    status: str
    output_json: dict[str, Any] | None
    error_message: str | None
    created_at: datetime


class SourceDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_id: int
    source_type: str
    title: str
    source_url: str | None
    published_at: datetime | None
    retrieved_at: datetime
    content_hash: str
    data_as_of: str | None = None


class StoredSourceOut(SourceDocumentOut):
    """A stored source plus the research task it was collected for."""

    task_id: int
    ticker: str
    market: str
    company_name: str | None = None


class ResearchReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    report_id: int
    report_content: str
    summary: str
    limitations: str
    created_at: datetime


class ResearchTaskDetail(ResearchTaskOut):
    agent_results: list[AgentResultOut] = []
    source_documents: list[SourceDocumentOut] = []
    report: ResearchReportOut | None = None


# ---------- History (viewed stocks and comparisons) ----------


class SearchHistoryCreate(BaseModel):
    ticker: str = Field(min_length=1, max_length=32)
    market: Market
    company_name: str | None = Field(default=None, max_length=255)


class SearchHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    search_id: int
    ticker: str
    market: Market
    company_name: str | None
    view_count: int
    last_viewed_at: datetime


class ComparisonResult(BaseModel):
    ticker: str = Field(min_length=1, max_length=32)
    name: str | None = Field(default=None, max_length=255)
    label: Literal["rising", "stable", "dropping"] | None = None
    period_return: float | None = None


class ComparisonHistoryCreate(BaseModel):
    tickers: list[str] = Field(min_length=1, max_length=6)
    market: Market
    period: AnalysisPeriod
    results: list[ComparisonResult] = Field(default=[], max_length=6)


class ComparisonHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    comparison_id: int
    market: Market
    period: AnalysisPeriod
    tickers: list[str]
    results: list[ComparisonResult] | None
    view_count: int
    created_at: datetime
    last_viewed_at: datetime
