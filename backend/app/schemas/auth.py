from typing import List, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator
from app.schemas.user import UserResponse
from app.security import validate_password_strength


class UserRegisterRequest(BaseModel):
    """Payload for registering a new user account."""
    full_name: str = Field(..., min_length=2, max_length=100, description="Full name of user")
    email: EmailStr = Field(..., description="Valid unique email address")
    password: str = Field(..., min_length=8, max_length=72, description="Password meeting complexity requirements")
    confirm_password: str = Field(..., min_length=8, max_length=72, description="Must match password")

    @model_validator(mode="after")
    def validate_registration(self):
        # 1. Verify passwords match
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")

        # 2. Verify password complexity
        validate_password_strength(self.password)

        return self

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "full_name": "New User",
                "email": "user@example.com",
                "password": "StrongPassword@2026",
                "confirm_password": "StrongPassword@2026",
            }
        }
    )


class UserLoginRequest(BaseModel):
    """Payload for logging into an existing account."""
    email: EmailStr = Field(..., description="Registered user email")
    password: str = Field(..., description="User plaintext password")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "email": "user@example.com",
                "password": "StrongPassword@2026",
            }
        }
    )


class TokenResponse(BaseModel):
    """Authentication response containing JWT token and user profile."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Token lifespan in seconds")
    user: UserResponse


class MessageResponse(BaseModel):
    """Generic message response."""
    message: str


class PhoneOtpSendRequest(BaseModel):
    """Request to send a verification OTP to a phone number."""
    country_code: str = Field("+91", min_length=2, max_length=10, description="Country dialing code (e.g. +91, +1)")
    phone_number: str = Field(..., min_length=5, max_length=20, description="Local phone digits or full E.164 number")


class PhoneOtpVerifyRequest(BaseModel):
    """Request to verify a 6-digit SMS OTP."""
    country_code: str = Field("+91", min_length=2, max_length=10)
    phone_number: str = Field(..., min_length=5, max_length=20)
    otp: str = Field(..., min_length=4, max_length=10, description="Verification code sent via SMS")


class OtpSendResponse(BaseModel):
    """Safe response returned after sending an OTP (never leaks plaintext OTP)."""
    message: str
    masked_phone: str
    expires_in_seconds: int
    resend_cooldown_seconds: int


class EmailOtpSendRequest(BaseModel):
    """Request to send a verification OTP to an email address."""
    email: EmailStr


class EmailOtpVerifyRequest(BaseModel):
    """Request to verify a 6-digit Email OTP."""
    email: EmailStr
    otp: str = Field(..., min_length=4, max_length=10, description="Verification code sent via Email")


class EmailOtpSendResponse(BaseModel):
    """Safe response returned after dispatching an Email OTP."""
    message: str
    masked_email: str
    expires_in_seconds: int
    resend_cooldown_seconds: int


class PasswordResetSendRequest(BaseModel):
    """Request to dispatch a password reset OTP to a verified email address."""
    email: EmailStr


class PasswordResetConfirmRequest(BaseModel):
    """Verify Email OTP and set a new account password."""
    email: EmailStr
    otp: str = Field(..., min_length=4, max_length=10, description="Verification code sent via Email")
    new_password: str = Field(..., min_length=8, max_length=72, description="New password meeting complexity requirements")
    confirm_password: str = Field(..., min_length=8, max_length=72, description="Must match new_password")

    @model_validator(mode="after")
    def validate_password_reset(self):
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        validate_password_strength(self.new_password)
        return self


class RegisterInitiateRequest(BaseModel):
    """
    Registration initiation payload supporting Email only, Phone only, or both Email + Phone.
    At least one verified contact channel is required before account activation.
    """
    full_name: str = Field(..., min_length=2, max_length=100, description="Full name of user")
    email: Optional[EmailStr] = Field(None, description="Optional email address (required if phone omitted)")
    country_code: str = Field("+91", min_length=2, max_length=10, description="Country dialing code (e.g. +91)")
    phone_number: Optional[str] = Field(None, max_length=20, description="Optional mobile number (required if email omitted)")
    password: str = Field(..., min_length=8, max_length=72, description="Password meeting complexity requirements")
    confirm_password: str = Field(..., min_length=8, max_length=72, description="Must match password")

    @model_validator(mode="before")
    @classmethod
    def normalize_blank_contacts(cls, data):
        if isinstance(data, dict):
            updated = dict(data)
            if isinstance(updated.get("email"), str) and not updated["email"].strip():
                updated["email"] = None
            if isinstance(updated.get("phone_number"), str) and not updated["phone_number"].strip():
                updated["phone_number"] = None
            return updated
        return data

    @model_validator(mode="after")
    def validate_registration(self):
        if not self.email and not self.phone_number:
            raise ValueError("Please provide an email address, a mobile phone number, or both.")
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        validate_password_strength(self.password)
        return self


class RegisterInitiateResponse(BaseModel):
    """Response returned after initiating OTP-verified registration."""
    message: str
    verification_channels: List[str]
    masked_email: Optional[str] = None
    masked_phone: Optional[str] = None
    expires_in_seconds: int
    resend_cooldown_seconds: int


class RegisterVerifyOtpRequest(BaseModel):
    """Verify pending registration OTP(s) and activate account."""
    email: Optional[EmailStr] = None
    country_code: str = Field("+91", min_length=2, max_length=10)
    phone_number: Optional[str] = Field(None, max_length=20)
    email_otp: Optional[str] = Field(None, min_length=4, max_length=10)
    phone_otp: Optional[str] = Field(None, min_length=4, max_length=10)

    @model_validator(mode="before")
    @classmethod
    def normalize_blanks(cls, data):
        if isinstance(data, dict):
            updated = dict(data)
            for key in ("email", "phone_number", "email_otp", "phone_otp"):
                if isinstance(updated.get(key), str) and not updated[key].strip():
                    updated[key] = None
            return updated
        return data


class RegisterResendOtpRequest(BaseModel):
    """Resend OTP(s) for a pending unverified registration."""
    email: Optional[EmailStr] = None
    country_code: str = Field("+91", min_length=2, max_length=10)
    phone_number: Optional[str] = Field(None, max_length=20)
    channel: Optional[str] = Field(None, description="'email', 'sms', or omit to resend active pending channel(s)")

    @model_validator(mode="before")
    @classmethod
    def normalize_blanks(cls, data):
        if isinstance(data, dict):
            updated = dict(data)
            for key in ("email", "phone_number", "channel"):
                if isinstance(updated.get(key), str) and not updated[key].strip():
                    updated[key] = None
            return updated
        return data


class OtpChannelStatusResponse(BaseModel):
    """Safe non-secret status for an individual OTP delivery channel."""
    channel: str
    provider: str
    status: str  # operational | configured_unverified | delivery_failed | not_configured
    indicator: str  # green | yellow | red
    label: str
    configured: bool
    verified: bool
    operational: bool
    missing_env_vars: List[str] = []
    last_error: Optional[str] = None
    last_checked_at: Optional[str] = None


class OtpProvidersStatusResponse(BaseModel):
    """Combined status for both Email OTP and SMS OTP providers."""
    email: OtpChannelStatusResponse
    sms: OtpChannelStatusResponse
