import ipaddress
import re
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, field_validator

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def _validate_email(v: str) -> str:
    """Validate basic email format. Accepts internal domains (e.g. .local)
    since this is an internal platform — uniqueness is enforced by the DB."""
    v = v.strip()
    if not _EMAIL_RE.match(v) or len(v) > 255:
        raise ValueError("Enter a valid email address")
    return v


EmailAddress = Annotated[str, BeforeValidator(_validate_email)]

# ---------- Auth ----------

class LoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=255)
    role: str | None = Field(default=None, pattern=r"^(administrator|security_analyst|team_lead)$")


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=150)
    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: EmailAddress
    password: str = Field(min_length=8, max_length=255)
    confirm_password: str = Field(min_length=8, max_length=255)
    role: str = Field(default="security_analyst", pattern=r"^(administrator|team_lead|security_analyst)$")


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=255)
    new_password: str = Field(min_length=8, max_length=255)


# ---------- Users ----------

class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: EmailAddress
    full_name: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=8, max_length=255)
    role_ids: list[int] = Field(default_factory=list)


class UserUpdate(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: EmailAddress | None = None
    full_name: str | None = Field(default=None, min_length=1, max_length=150)


class UserStatusUpdate(BaseModel):
    status: str = Field(pattern=r"^(active|inactive|locked)$")
    team_id: int | None = Field(default=None, gt=0)


class UserRolesUpdate(BaseModel):
    role_ids: list[int]


# ---------- Roles / Permissions ----------

class RolePermissionUpdate(BaseModel):
    permission_ids: list[int]


# ---------- Teams ----------

class TeamCreate(BaseModel):
    team_name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    lead_user_id: int | None = None


class TeamUpdate(BaseModel):
    team_name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    lead_user_id: int | None = None


class TeamMemberAdd(BaseModel):
    user_id: int


class SuspiciousActivityReportCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=10000)
    team_id: int = Field(gt=0)
    source_ip: str | None = Field(default=None, max_length=45)
    destination_ip: str | None = Field(default=None, max_length=45)
    related_anomaly_id: str | None = Field(default=None, max_length=160)
    related_alert_id: int | None = Field(default=None, gt=0)
    severity: Literal["Critical", "High", "Medium", "Low", "Benign"]

    @field_validator("title", "description", mode="before")
    @classmethod
    def trim_required_text(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("This field must not be blank")
        return value

    @field_validator("source_ip", "destination_ip")
    @classmethod
    def validate_ip_address(cls, value):
        if value is None:
            return None
        try:
            return str(ipaddress.ip_address(value.strip()))
        except ValueError as exc:
            raise ValueError("Enter a valid IP address") from exc

    @field_validator("related_anomaly_id")
    @classmethod
    def trim_anomaly_id(cls, value):
        if value is None:
            return None
        value = value.strip()
        return value or None


class ReportTakeAction(BaseModel):
    note: str | None = Field(default=None, max_length=4000)

    @field_validator("note")
    @classmethod
    def trim_note(cls, value):
        if value is None:
            return None
        value = value.strip()
        return value or None


class ReportDismiss(BaseModel):
    reason: str = Field(min_length=1, max_length=4000)

    @field_validator("reason", mode="before")
    @classmethod
    def trim_required_reason(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("A dismissal reason is required")
        return value
