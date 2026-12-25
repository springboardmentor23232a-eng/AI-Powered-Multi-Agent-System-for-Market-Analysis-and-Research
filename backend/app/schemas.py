import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

Market = Literal["NSE", "BSE", "NASDAQ", "NYSE"]
Period = Literal["1mo", "3mo", "6mo", "1y", "5y"]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=80)
    email: str
    password: str = Field(min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def valid_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not _EMAIL_RE.match(v):
            raise ValueError("Enter a valid email address.")
        return v

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        return v.strip()


class PreferencesIn(BaseModel):
    preferred_market: Market
    analysis_period: Period


class WatchlistIn(BaseModel):
    symbol: str = Field(min_length=1, max_length=30)
    market: Market
    name: Optional[str] = Field(default=None, max_length=200)


class ResearchIn(BaseModel):
    symbol: str = Field(min_length=1, max_length=30)
    market: Market
    period: Period
    name: Optional[str] = Field(default=None, max_length=200)
