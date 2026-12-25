"""Pydantic schemas for user registration, login, JWT tokens, and preferences."""

from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    """Payload to register a new user."""

    full_name: str = Field(..., min_length=2, max_length=120, examples=["Aarav Sharma"])
    email: EmailStr = Field(..., examples=["aarav@example.com"])
    password: str = Field(..., min_length=6, max_length=128, examples=["StrongPass123"])


class UserLogin(BaseModel):
    """Payload to authenticate an existing user."""

    email: EmailStr = Field(..., examples=["aarav@example.com"])
    password: str = Field(..., examples=["StrongPass123"])


class PreferenceResponse(BaseModel):
    """User workspace preferences."""

    preferred_market: str
    default_period: str
    updated_at: datetime


class PreferenceUpdate(BaseModel):
    """Payload to update user workspace preferences."""

    preferred_market: Optional[Literal["ALL", "INDIA", "US"]] = None
    default_period: Optional[Literal["3mo", "6mo", "1y", "3y", "5y"]] = None


class UserResponse(BaseModel):
    """Safe user representation (MongoDB ObjectId serialized as string 'id')."""

    id: str
    full_name: str
    email: EmailStr
    is_active: bool
    created_at: datetime
    preferences: Optional[PreferenceResponse] = None


class TokenResponse(BaseModel):
    """JWT access token returned after successful login."""

    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserResponse
