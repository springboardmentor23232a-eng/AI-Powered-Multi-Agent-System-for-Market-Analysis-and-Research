from datetime import datetime
from typing import List, Optional
from sqlalchemy import Boolean, DateTime, Integer, JSON, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship, synonym
from app.database import Base


class User(Base):
    """
    SQLAlchemy ORM Model representing an application user.
    Uses 'users' table in PostgreSQL.
    """
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=True,
    )
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    email_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("true"),
        nullable=False,
    )
    country_code: Mapped[str] = mapped_column(
        String(10),
        default="+91",
        server_default="+91",
        nullable=False,
    )
    phone_number: Mapped[Optional[str]] = mapped_column(
        String(20),
        unique=True,
        index=True,
        nullable=True,
    )
    phone_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
    )
    avatar_type: Mapped[str] = mapped_column(
        String(20),
        default="initials",
        server_default="initials",
        nullable=False,
    )
    avatar_url: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )
    default_market: Mapped[str] = mapped_column(
        String(10),
        default="US",
        server_default="US",
        nullable=False,
    )
    analysis_period: Mapped[str] = mapped_column(
        String(10),
        default="1y",
        server_default="1y",
        nullable=False,
    )
    professional_title: Mapped[Optional[str]] = mapped_column(
        String(120),
        nullable=True,
    )
    organization: Mapped[Optional[str]] = mapped_column(
        String(120),
        nullable=True,
    )
    location: Mapped[Optional[str]] = mapped_column(
        String(120),
        nullable=True,
    )
    bio: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )
    interests: Mapped[Optional[List[str]]] = mapped_column(
        JSON,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Aliases/synonyms for clean API compatibility:
    user_id = synonym("id")
    password_hash = synonym("hashed_password")

    # Relationships
    research_sessions = relationship(
        "ResearchSession",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    watchlist_items = relationship(
        "WatchlistItem",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    otp_challenges = relationship(
        "PhoneOtpChallenge",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    @property
    def profile_completion(self) -> int:
        """Computes profile completion percentage from persisted verified user fields."""
        score = 0
        if self.full_name and self.full_name.strip():
            score += 20
        if self.email and self.email_verified:
            score += 20
        if self.phone_number:
            score += 20
        if self.phone_number and self.phone_verified:
            score += 20
        if self.avatar_type in ("preset", "uploaded") and self.avatar_url:
            score += 20
        return score

    def __repr__(self) -> str:
        return f"<User(id={self.id}, email='{self.email}', phone='{self.phone_number}', full_name='{self.full_name}')>"
