import uuid
from datetime import date, datetime

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


class RegisterRequest(BaseModel):
    full_name: str = Field(default="", max_length=128)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str | None = Field(default=None, min_length=8, max_length=128)

    @model_validator(mode="after")
    def check_passwords_match(self) -> "RegisterRequest":
        if self.confirm_password is not None and self.password != self.confirm_password:
            raise ValueError("Passwords do not match")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class GoogleAuthRequest(BaseModel):
    id_token: str | None = None
    code: str | None = None
    email: str | None = None
    name: str | None = None
    nonce: str | None = None


ALLOWED_PERIODS = ("1mo", "3mo", "6mo", "1y", "2y", "5y")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    csrf_token: str | None = None


class ResearchRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=32)
    market: str | None = None
    period: str | None = None
    as_of: date | None = None  # replay mode

    @field_validator("period")
    @classmethod
    def validate_period(cls, v: str | None) -> str | None:
        if v is not None and v not in ALLOWED_PERIODS:
            raise ValueError(f"Analysis period '{v}' is not supported. Supported periods: {', '.join(ALLOWED_PERIODS)}")
        return v

    def as_of_date_in_future(self) -> bool:
        return self.as_of is not None and self.as_of >= date.today()


class ResearchTaskOut(BaseModel):
    task_id: uuid.UUID
    ticker: str
    company_name: str | None = None
    market: str
    requested_period: str = Field(default="2y")
    status: str
    created_at: datetime
    completed_at: datetime | None = None
    evidence_percent: float | None = None
    progress_percent: float | None = None

    model_config = {"from_attributes": True}
