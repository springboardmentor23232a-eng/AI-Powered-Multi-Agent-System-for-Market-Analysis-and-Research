from datetime import datetime
from typing import Optional
from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class PhoneOtpChallenge(Base):
    """
    Stores hashed, salted, time-limited OTP verification challenges for SMS and Email verification
    and OTP-based login. Never stores plaintext OTP values.
    """
    __tablename__ = "phone_otp_challenges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    channel: Mapped[str] = mapped_column(String(20), default="sms", server_default="sms", index=True, nullable=False)
    target: Mapped[Optional[str]] = mapped_column(String(255), index=True, nullable=True)
    phone_number: Mapped[Optional[str]] = mapped_column(String(20), index=True, nullable=True)
    purpose: Mapped[str] = mapped_column(String(30), index=True, nullable=False)
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    otp_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    otp_salt: Mapped[str] = mapped_column(String(32), nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5, server_default="5", nullable=False)
    resend_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    user = relationship("User", back_populates="otp_challenges")
