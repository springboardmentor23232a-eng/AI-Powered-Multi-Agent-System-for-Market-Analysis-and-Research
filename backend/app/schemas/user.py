from datetime import datetime
import re
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

ALLOWED_MARKETS = ("US", "IN")
ALLOWED_ANALYSIS_PERIODS = ("6mo", "1y", "2y")
ALLOWED_AVATAR_TYPES = ("initials", "preset", "uploaded")
ALLOWED_PRESET_AVATARS = {f"avatar-{i:02d}" for i in range(1, 11)}
AVATAR_FILE_PATTERN = re.compile(r"^/api/auth/profile/avatar/[a-f0-9]{32}\.(jpg|jpeg|png|webp)$")


class UserBase(BaseModel):
    """Base fields shared by User schemas."""
    email: EmailStr
    full_name: str


class UserResponse(BaseModel):
    """
    Public user profile response schema.
    Returns the real authenticated user's profile from PostgreSQL.
    Never exposes hashed_password or secrets.
    """
    user_id: int = Field(validation_alias="id")
    full_name: str
    email: Optional[EmailStr] = None
    is_active: bool
    email_verified: bool = True
    country_code: str = "+91"
    phone_number: Optional[str] = None
    phone_verified: bool = False
    avatar_type: str = "initials"
    avatar_url: Optional[str] = None
    profile_completion: int = 40
    default_market: str = "US"
    analysis_period: str = "1y"
    professional_title: Optional[str] = None
    organization: Optional[str] = None
    location: Optional[str] = None
    bio: Optional[str] = None
    interests: Optional[List[str]] = None
    created_at: datetime

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class UserProfileUpdateRequest(BaseModel):
    """Payload for updating the authenticated user's profile details."""
    full_name: Optional[str] = Field(None, min_length=2, max_length=100)
    email: Optional[EmailStr] = None
    current_password: Optional[str] = Field(
        None,
        description="Required when changing the account email address.",
    )
    country_code: Optional[str] = Field(None, max_length=10)
    phone_number: Optional[str] = Field(None, max_length=20)
    avatar_type: Optional[Literal["initials", "preset", "uploaded"]] = None
    avatar_url: Optional[str] = Field(None, max_length=500)
    professional_title: Optional[str] = Field(None, max_length=120)
    organization: Optional[str] = Field(None, max_length=120)
    location: Optional[str] = Field(None, max_length=120)
    bio: Optional[str] = Field(None, max_length=500)
    interests: Optional[List[str]] = Field(None, max_length=12)
    default_market: Optional[str] = Field(None, max_length=10)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned

    @field_validator("country_code")
    @classmethod
    def validate_country_code(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not re.match(r"^\+\d{1,4}$", cleaned):
            raise ValueError("Country code must start with '+' followed by 1 to 4 digits (e.g. +91).")
        return cleaned

    @field_validator("avatar_url")
    @classmethod
    def validate_avatar_url(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        cleaned = v.strip()
        if cleaned in ALLOWED_PRESET_AVATARS:
            return cleaned
        if AVATAR_FILE_PATTERN.match(cleaned):
            return cleaned
        raise ValueError("Invalid avatar reference.")

    @field_validator("professional_title", "organization", "location", "bio")
    @classmethod
    def normalize_optional_text(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned if cleaned else None

    @field_validator("interests")
    @classmethod
    def normalize_interests(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return None
        seen = []
        for item in v:
            if not isinstance(item, str):
                continue
            cleaned = item.strip()[:50]
            if cleaned and cleaned not in seen:
                seen.append(cleaned)
            if len(seen) >= 12:
                break
        return seen

    @field_validator("default_market")
    @classmethod
    def validate_profile_market(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip().upper()
        if cleaned == "INDIA":
            cleaned = "IN"
        if cleaned not in ALLOWED_MARKETS:
            raise ValueError("default_market must be 'US' or 'IN'.")
        return cleaned


class UserPreferencesResponse(BaseModel):
    """Persisted workspace preferences for default market and analysis timeframe."""
    default_market: Literal["US", "IN"] = "US"
    analysis_period: Literal["6mo", "1y", "2y"] = "1y"

    model_config = ConfigDict(from_attributes=True)


class UserPreferencesUpdateRequest(BaseModel):
    """Payload to update persisted user workspace preferences."""
    default_market: Optional[str] = Field(
        None,
        description="Preferred default market: 'US' or 'IN'",
    )
    analysis_period: Optional[str] = Field(
        None,
        description="Preferred historical analysis period: '6mo', '1y', or '2y'",
    )

    @field_validator("default_market")
    @classmethod
    def validate_market(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip().upper()
        if cleaned == "INDIA":
            cleaned = "IN"
        if cleaned not in ALLOWED_MARKETS:
            raise ValueError("default_market must be 'US' or 'IN'.")
        return cleaned

    @field_validator("analysis_period")
    @classmethod
    def validate_period(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip().lower()
        if cleaned not in ALLOWED_ANALYSIS_PERIODS:
            raise ValueError("analysis_period must be one of '6mo', '1y', or '2y'.")
        return cleaned
