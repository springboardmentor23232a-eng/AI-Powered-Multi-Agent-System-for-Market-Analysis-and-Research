import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional, Tuple, Type
from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.config import settings
from app.models.phone_otp import PhoneOtpChallenge
from app.schemas.auth import OtpSendResponse
from app.services.email_service import (
    EmailDeliveryError,
    EmailProviderNotConfiguredError,
    send_otp_email,
)
from app.services.sms_service import (
    SmsDeliveryError,
    SmsProviderNotConfiguredError,
    send_otp_sms,
)


def normalize_phone_number(country_code: Optional[str], raw_phone: str) -> Tuple[str, str]:
    """
    Validates and normalizes a phone number into (country_code, E.164 phone_number).
    Supports default India (+91) and international country codes (+1, +44, +971, etc.).
    """
    cc = (country_code or "+91").strip()
    if not re.match(r"^\+\d{1,4}$", cc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid country code. Format must be '+' followed by 1 to 4 digits (e.g. +91).",
        )

    cleaned = re.sub(r"[\s\-()]", "", (raw_phone or "").strip())
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Phone number cannot be empty.",
        )

    if cleaned.startswith("+"):
        if not re.match(r"^\+[1-9]\d{6,14}$", cleaned):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid international phone number format.",
            )
        if not cleaned.startswith(cc):
            for known_cc in ("+971", "+91", "+44", "+61", "+65", "+81", "+49", "+33", "+86", "+1"):
                if cleaned.startswith(known_cc):
                    return known_cc, cleaned
        return cc, cleaned

    if not cleaned.isdigit():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Phone number must contain digits only.",
        )

    # Strip single leading national trunk 0 (common in Indian 09876543210 input)
    if cleaned.startswith("0") and len(cleaned) > 7:
        cleaned = cleaned.lstrip("0")

    if len(cleaned) < 6 or len(cleaned) > 14:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Phone number length must be between 6 and 14 digits.",
        )

    e164 = f"{cc}{cleaned}"
    if not re.match(r"^\+[1-9]\d{6,14}$", e164):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Phone number does not match a valid international format.",
        )

    return cc, e164


def normalize_email(raw_email: str) -> str:
    """Normalizes and validates a lowercase email address."""
    cleaned = (raw_email or "").strip().lower()
    if not cleaned or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", cleaned):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter a valid email address.",
        )
    return cleaned


def mask_phone_number(e164_phone: str) -> str:
    """Returns a masked display phone number keeping country prefix and last 4 digits."""
    if len(e164_phone) <= 6:
        return "****"
    return f"{e164_phone[:3]}{'*' * max(2, len(e164_phone) - 7)}{e164_phone[-4:]}"


def mask_email(email: str) -> str:
    """Returns a masked display email keeping initial characters and domain."""
    if "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked_local = f"{local[0]}*" if local else "*"
    else:
        masked_local = f"{local[:2]}{'*' * min(6, len(local) - 2)}"
    return f"{masked_local}@{domain}"


def _hash_otp(otp_code: str, salt: str) -> str:
    """Computes keyed HMAC-SHA256 hash of OTP with per-challenge random salt."""
    key = (settings.SECRET_KEY or "fallback").encode("utf-8")
    msg = f"{salt}:{otp_code}".encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def _target_filter(channel: str, target: str):
    """Matches OTP challenges by unified (channel, target), keeping legacy phone_number fallback."""
    if channel == "sms":
        return or_(
            (PhoneOtpChallenge.channel == "sms") & (PhoneOtpChallenge.target == target),
            (PhoneOtpChallenge.phone_number == target),
        )
    return (PhoneOtpChallenge.channel == channel) & (PhoneOtpChallenge.target == target)


def _create_and_send_challenge(
    db: Session,
    *,
    channel: str,
    target: str,
    phone_number: Optional[str],
    purpose: str,
    user_id: Optional[int],
    dispatcher: Callable[[str, str, str, int], None],
    not_configured_exc: Type[Exception],
    delivery_exc: Type[Exception],
    target_label: str,
    commit: bool = True,
) -> Tuple[int, int]:
    """
    Shared OTP issuance engine for SMS and Email:
    - Enforces rolling 1-hour request limit and 60s resend cooldown
    - Invalidates prior active challenges for the same target & purpose
    - Stores only a salted HMAC-SHA256 OTP hash
    - Dispatches OTP via real configured provider and rolls back cleanly on delivery failure
    """
    now = datetime.now(timezone.utc)
    target_clause = _target_filter(channel, target)

    # 1. Rolling 1-hour request rate limit per target & purpose
    window_start = now - timedelta(hours=1)
    recent_requests = (
        db.query(PhoneOtpChallenge)
        .filter(
            target_clause,
            PhoneOtpChallenge.purpose == purpose,
            PhoneOtpChallenge.created_at >= window_start,
        )
        .count()
    )
    max_per_hour = max(1, int(settings.OTP_RATE_LIMIT_PER_HOUR or 5))
    if recent_requests >= max_per_hour:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many OTP requests for this {target_label}. Please try again later.",
            headers={"Retry-After": "3600"},
        )

    # 2. Enforce resend cooldown on active unconsumed challenge
    cooldown_sec = max(10, int(settings.OTP_RESEND_COOLDOWN_SECONDS or 60))
    latest_active = (
        db.query(PhoneOtpChallenge)
        .filter(
            target_clause,
            PhoneOtpChallenge.purpose == purpose,
            PhoneOtpChallenge.consumed_at.is_(None),
        )
        .order_by(PhoneOtpChallenge.created_at.desc())
        .first()
    )
    resend_count = 0
    if latest_active is not None:
        last_sent = latest_active.last_sent_at
        if last_sent.tzinfo is None:
            last_sent = last_sent.replace(tzinfo=timezone.utc)
        elapsed = (now - last_sent).total_seconds()
        if elapsed < cooldown_sec:
            remaining = max(1, int(cooldown_sec - elapsed))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Please wait {remaining} seconds before requesting another OTP.",
                headers={"Retry-After": str(remaining)},
            )
        resend_count = latest_active.resend_count + 1

    # 3. Invalidate earlier unconsumed challenges for same channel + target + purpose
    db.query(PhoneOtpChallenge).filter(
        target_clause,
        PhoneOtpChallenge.purpose == purpose,
        PhoneOtpChallenge.consumed_at.is_(None),
    ).update({"consumed_at": now}, synchronize_session=False)

    # 4. Generate cryptographic 6-digit OTP and salted HMAC hash
    otp_code = f"{secrets.randbelow(900000) + 100000:06d}"
    salt = secrets.token_hex(16)
    otp_hash = _hash_otp(otp_code, salt)
    expiry_sec = max(60, int(settings.OTP_EXPIRY_SECONDS or 300))
    max_attempts = max(1, int(settings.OTP_MAX_ATTEMPTS or 5))

    challenge = PhoneOtpChallenge(
        channel=channel,
        target=target,
        phone_number=phone_number,
        purpose=purpose,
        user_id=user_id,
        otp_hash=otp_hash,
        otp_salt=salt,
        attempt_count=0,
        max_attempts=max_attempts,
        resend_count=resend_count,
        expires_at=now + timedelta(seconds=expiry_sec),
        last_sent_at=now,
    )
    db.add(challenge)
    db.flush()

    # 5. Dispatch OTP before committing challenge so unconfigured/failed sends don't lock cooldown
    try:
        dispatcher(target, otp_code, purpose, max(1, expiry_sec // 60))
    except not_configured_exc as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except delivery_exc as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    if commit:
        db.commit()
    return expiry_sec, cooldown_sec


def _verify_challenge(
    db: Session,
    *,
    channel: str,
    target: str,
    otp_code: str,
    purpose: str,
    user_id: Optional[int] = None,
    commit: bool = True,
) -> None:
    """
    Verifies a submitted 6-digit OTP against the latest active challenge for (channel, target, purpose).
    Enforces expiration, max verification attempts, and constant-time HMAC comparison.
    """
    cleaned_otp = (otp_code or "").strip()
    if not re.match(r"^\d{6}$", cleaned_otp):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP must be a 6-digit numeric code.",
        )

    query = db.query(PhoneOtpChallenge).filter(
        _target_filter(channel, target),
        PhoneOtpChallenge.purpose == purpose,
        PhoneOtpChallenge.consumed_at.is_(None),
    )
    if user_id is not None:
        query = query.filter(PhoneOtpChallenge.user_id == user_id)

    challenge = query.order_by(PhoneOtpChallenge.created_at.desc()).first()
    if not challenge:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active OTP challenge found. Please request a new verification code.",
        )

    now = datetime.now(timezone.utc)
    expires_at = challenge.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if now > expires_at:
        challenge.consumed_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification code has expired. Please request a new OTP.",
        )

    if challenge.attempt_count >= challenge.max_attempts:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum OTP verification attempts exceeded. Please request a new verification code.",
        )

    expected_hash = _hash_otp(cleaned_otp, challenge.otp_salt)
    if not hmac.compare_digest(expected_hash, challenge.otp_hash):
        challenge.attempt_count += 1
        db.commit()
        remaining = max(0, challenge.max_attempts - challenge.attempt_count)
        if remaining == 0:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Maximum OTP verification attempts exceeded. Please request a new verification code.",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid verification code. {remaining} attempt(s) remaining.",
        )

    challenge.consumed_at = now
    if commit:
        db.commit()


def create_and_send_otp(
    db: Session,
    *,
    country_code: Optional[str],
    raw_phone: str,
    purpose: str,
    user_id: Optional[int] = None,
    sms_sender: Optional[Callable[[str, str, str, int], None]] = None,
    commit: bool = True,
) -> OtpSendResponse:
    """Issues and sends an SMS OTP challenge via configured SMS provider."""
    _, e164_phone = normalize_phone_number(country_code, raw_phone)
    expiry_sec, cooldown_sec = _create_and_send_challenge(
        db,
        channel="sms",
        target=e164_phone,
        phone_number=e164_phone,
        purpose=purpose,
        user_id=user_id,
        dispatcher=sms_sender or send_otp_sms,
        not_configured_exc=SmsProviderNotConfiguredError,
        delivery_exc=SmsDeliveryError,
        target_label="phone number",
        commit=commit,
    )
    return OtpSendResponse(
        message="Verification OTP sent successfully.",
        masked_phone=mask_phone_number(e164_phone),
        expires_in_seconds=expiry_sec,
        resend_cooldown_seconds=cooldown_sec,
    )


def verify_otp_challenge(
    db: Session,
    *,
    country_code: Optional[str],
    raw_phone: str,
    otp_code: str,
    purpose: str,
    user_id: Optional[int] = None,
    commit: bool = True,
) -> Tuple[str, str]:
    """Verifies an SMS OTP challenge and returns normalized (country_code, e164_phone)."""
    norm_cc, e164_phone = normalize_phone_number(country_code, raw_phone)
    _verify_challenge(
        db,
        channel="sms",
        target=e164_phone,
        otp_code=otp_code,
        purpose=purpose,
        user_id=user_id,
        commit=commit,
    )
    return norm_cc, e164_phone


def create_and_send_email_otp(
    db: Session,
    *,
    email: str,
    purpose: str,
    user_id: Optional[int] = None,
    email_sender: Optional[Callable[[str, str, str, int], None]] = None,
    commit: bool = True,
) -> Tuple[str, int, int]:
    """Issues and sends an Email OTP challenge via configured Email provider."""
    norm_email = normalize_email(email)
    expiry_sec, cooldown_sec = _create_and_send_challenge(
        db,
        channel="email",
        target=norm_email,
        phone_number=None,
        purpose=purpose,
        user_id=user_id,
        dispatcher=email_sender or send_otp_email,
        not_configured_exc=EmailProviderNotConfiguredError,
        delivery_exc=EmailDeliveryError,
        target_label="email address",
        commit=commit,
    )
    return mask_email(norm_email), expiry_sec, cooldown_sec


def verify_email_otp_challenge(
    db: Session,
    *,
    email: str,
    otp_code: str,
    purpose: str,
    user_id: Optional[int] = None,
    commit: bool = True,
) -> str:
    """Verifies an Email OTP challenge and returns normalized email."""
    norm_email = normalize_email(email)
    _verify_challenge(
        db,
        channel="email",
        target=norm_email,
        otp_code=otp_code,
        purpose=purpose,
        user_id=user_id,
        commit=commit,
    )
    return norm_email
