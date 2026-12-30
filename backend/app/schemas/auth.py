"""Authentication and user schemas."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field


PreferredMarket = Literal["US", "NYSE", "NASDAQ", "NSE", "BSE"]
PreferredPeriod = Literal["1mo", "3mo", "6mo", "1y", "2y", "5y"]


class UserRegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=120)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserResponse(BaseModel):
    user_id: str
    email: EmailStr
    full_name: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserResponse


class UserPreferenceResponse(BaseModel):
    user_id: str
    preferred_market: PreferredMarket
    preferred_analysis_period: PreferredPeriod
    default_ticker: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UserPreferenceUpdateRequest(BaseModel):
    preferred_market: PreferredMarket = "US"
    preferred_analysis_period: PreferredPeriod = "1y"
    default_ticker: str | None = Field(default=None, min_length=1, max_length=32)
