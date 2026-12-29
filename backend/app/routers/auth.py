import re
import secrets
from pathlib import Path
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.dependencies import get_current_token_payload, get_current_user
from app.models.revoked_token import RevokedToken
from app.models.user import User
from app.schemas.auth import (
    EmailOtpSendRequest,
    EmailOtpSendResponse,
    EmailOtpVerifyRequest,
    MessageResponse,
    OtpProvidersStatusResponse,
    OtpSendResponse,
    PasswordResetConfirmRequest,
    PasswordResetSendRequest,
    PhoneOtpSendRequest,
    PhoneOtpVerifyRequest,
    RegisterInitiateRequest,
    RegisterInitiateResponse,
    RegisterResendOtpRequest,
    RegisterVerifyOtpRequest,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
)
from app.schemas.user import (
    UserPreferencesResponse,
    UserPreferencesUpdateRequest,
    UserProfileUpdateRequest,
    UserResponse,
)
from app.security import create_access_token, hash_password, hash_token, verify_password
from app.services.otp_service import (
    create_and_send_email_otp,
    create_and_send_otp,
    mask_email,
    mask_phone_number,
    normalize_email,
    normalize_phone_number,
    verify_email_otp_challenge,
    verify_otp_challenge,
)
from app.services.otp_status import (
    get_all_otp_status,
    verify_email_provider_connectivity,
    verify_sms_provider_connectivity,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

_ALLOWED_IMAGE_CONTENT_TYPES = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}
_ALLOWED_IMAGE_EXTS = {"jpg", "jpeg", "png", "webp"}
_AVATAR_FILENAME_RE = re.compile(r"^[a-f0-9]{32}\.(jpg|jpeg|png|webp)$")


def _detect_image_extension(content: bytes) -> Optional[str]:
    """Validates actual image file header magic bytes (JPEG, PNG, WebP)."""
    if len(content) < 12:
        return None
    if content.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp"
    return None


def _remove_user_avatar_file(avatar_url: Optional[str]) -> None:
    """Safely removes a previously uploaded avatar file belonging to this user."""
    if not avatar_url or not avatar_url.startswith("/api/auth/profile/avatar/"):
        return
    fname = avatar_url.rsplit("/", 1)[-1]
    if not _AVATAR_FILENAME_RE.match(fname):
        return
    target = Path(settings.AVATAR_UPLOAD_DIR).resolve() / fname
    try:
        if target.is_file():
            target.unlink()
    except OSError:
        pass


def _issue_token_response(user: User) -> TokenResponse:
    """Issues a signed JWT Bearer access token response for a verified active user."""
    access_token = create_access_token(user_id=user.id)
    expires_in_seconds = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in_seconds,
        user=user,
    )


def _find_pending_registration_user(
    db: Session,
    *,
    normalized_email: Optional[str],
    e164_phone: Optional[str],
) -> Optional[User]:
    """Resolves a pending unverified registration user from email and/or phone."""
    user = None
    if normalized_email:
        user = db.query(User).filter(User.email == normalized_email).first()
    if e164_phone:
        phone_user = db.query(User).filter(User.phone_number == e164_phone).first()
        if user and phone_user and user.id != phone_user.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The provided email and phone number belong to separate accounts.",
            )
        user = user or phone_user
    return user


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
    description="Validates user registration details, verifies password complexity, hashes the password securely using bcrypt, and creates a new user profile.",
)
def register(
    payload: UserRegisterRequest,
    db: Session = Depends(get_db),
):
    normalized_email = payload.email.lower().strip()

    # Check for existing user with this email
    existing_user = db.query(User).filter(User.email == normalized_email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists.",
        )

    # Securely hash password
    password_hash = hash_password(payload.password)

    # Create new User instance
    new_user = User(
        full_name=payload.full_name.strip(),
        email=normalized_email,
        hashed_password=password_hash,
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return new_user


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="User login",
    description="Authenticates user credentials and returns a signed JWT Bearer access token with user details.",
)
def login(
    payload: UserLoginRequest,
    db: Session = Depends(get_db),
):
    normalized_email = payload.email.lower().strip()

    # Query user by email
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive or pending OTP verification.",
        )

    return _issue_token_response(user)


@router.post(
    "/register/initiate",
    response_model=RegisterInitiateResponse,
    summary="Initiate OTP-verified user registration",
    description="Validates registration details (Email, Phone, or both), creates an inactive pending account, and dispatches real verification OTP(s).",
)
def initiate_registration(
    payload: RegisterInitiateRequest,
    db: Session = Depends(get_db),
):
    normalized_email = normalize_email(str(payload.email)) if payload.email else None
    norm_cc = "+91"
    e164_phone = None
    if payload.phone_number:
        norm_cc, e164_phone = normalize_phone_number(payload.country_code, payload.phone_number)

    email_match = db.query(User).filter(User.email == normalized_email).first() if normalized_email else None
    phone_match = db.query(User).filter(User.phone_number == e164_phone).first() if e164_phone else None

    if email_match and (email_match.is_active or email_match.email_verified):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )
    if phone_match and (phone_match.is_active or phone_match.phone_verified):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this phone number already exists.",
        )
    if email_match and phone_match and email_match.id != phone_match.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email and phone number are already associated with separate pending accounts.",
        )

    pending_user = email_match or phone_match
    password_hash = hash_password(payload.password)

    if pending_user is not None:
        pending_user.full_name = payload.full_name.strip()
        pending_user.email = normalized_email
        pending_user.country_code = norm_cc
        pending_user.phone_number = e164_phone
        pending_user.hashed_password = password_hash
        pending_user.is_active = False
        pending_user.email_verified = False
        pending_user.phone_verified = False
    else:
        pending_user = User(
            full_name=payload.full_name.strip(),
            email=normalized_email,
            country_code=norm_cc,
            phone_number=e164_phone,
            hashed_password=password_hash,
            is_active=False,
            email_verified=False,
            phone_verified=False,
        )
        db.add(pending_user)

    db.flush()

    channels = []
    masked_email_val = None
    masked_phone_val = None
    expires_in = max(60, int(settings.OTP_EXPIRY_SECONDS or 300))
    cooldown_sec = max(10, int(settings.OTP_RESEND_COOLDOWN_SECONDS or 60))

    if normalized_email:
        masked_email_val, expires_in, cooldown_sec = create_and_send_email_otp(
            db,
            email=normalized_email,
            purpose="email_registration",
            user_id=pending_user.id,
            commit=False,
        )
        channels.append("email")

    if e164_phone:
        sms_resp = create_and_send_otp(
            db,
            country_code=norm_cc,
            raw_phone=e164_phone,
            purpose="phone_registration",
            user_id=pending_user.id,
            commit=False,
        )
        masked_phone_val = sms_resp.masked_phone
        expires_in = sms_resp.expires_in_seconds
        cooldown_sec = sms_resp.resend_cooldown_seconds
        channels.append("sms")

    db.commit()

    return RegisterInitiateResponse(
        message="Verification code sent. Complete OTP verification to activate your account.",
        verification_channels=channels,
        masked_email=masked_email_val,
        masked_phone=masked_phone_val,
        expires_in_seconds=expires_in,
        resend_cooldown_seconds=cooldown_sec,
    )


@router.post(
    "/register/verify-otp",
    response_model=TokenResponse,
    summary="Verify registration OTP(s) and activate account",
)
def verify_registration_otp(
    payload: RegisterVerifyOtpRequest,
    db: Session = Depends(get_db),
):
    normalized_email = normalize_email(str(payload.email)) if payload.email else None
    e164_phone = None
    if payload.phone_number:
        _, e164_phone = normalize_phone_number(payload.country_code, payload.phone_number)

    if not normalized_email and not e164_phone:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email address or phone number is required to verify registration.",
        )

    user = _find_pending_registration_user(
        db,
        normalized_email=normalized_email,
        e164_phone=e164_phone,
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No pending registration found for the provided contact details.",
        )
    if user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This account is already verified and active. Please sign in.",
        )

    needs_email = bool(user.email) and not user.email_verified
    needs_phone = bool(user.phone_number) and not user.phone_verified

    if needs_email:
        if not payload.email_otp:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please enter the 6-digit email verification code.",
            )
        verify_email_otp_challenge(
            db,
            email=user.email,
            otp_code=payload.email_otp,
            purpose="email_registration",
            user_id=user.id,
            commit=False,
        )
        user.email_verified = True
        db.commit()

    if needs_phone:
        if not payload.phone_otp:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please enter the 6-digit SMS verification code.",
            )
        verify_otp_challenge(
            db,
            country_code=user.country_code or "+91",
            raw_phone=user.phone_number,
            otp_code=payload.phone_otp,
            purpose="phone_registration",
            user_id=user.id,
            commit=False,
        )
        user.phone_verified = True
        db.commit()

    email_ok = (user.email is None) or user.email_verified
    phone_ok = (user.phone_number is None) or user.phone_verified
    if not (email_ok and phone_ok):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="All provided contact methods must be verified before activating your account.",
        )

    user.is_active = True
    db.add(user)
    db.commit()
    db.refresh(user)
    return _issue_token_response(user)


@router.post(
    "/register/resend-otp",
    response_model=RegisterInitiateResponse,
    summary="Resend verification OTP(s) for a pending registration",
)
def resend_registration_otp(
    payload: RegisterResendOtpRequest,
    db: Session = Depends(get_db),
):
    normalized_email = normalize_email(str(payload.email)) if payload.email else None
    e164_phone = None
    if payload.phone_number:
        _, e164_phone = normalize_phone_number(payload.country_code, payload.phone_number)

    if not normalized_email and not e164_phone:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email address or phone number is required.",
        )

    user = _find_pending_registration_user(
        db,
        normalized_email=normalized_email,
        e164_phone=e164_phone,
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No pending registration found for the provided contact details.",
        )
    if user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This account is already active. Please sign in.",
        )

    target_channel = (payload.channel or "").strip().lower() or None
    if target_channel and target_channel not in ("email", "sms"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid channel. Expected 'email' or 'sms'.",
        )

    channels = []
    masked_email_val = mask_email(user.email) if user.email else None
    masked_phone_val = mask_phone_number(user.phone_number) if user.phone_number else None
    expires_in = max(60, int(settings.OTP_EXPIRY_SECONDS or 300))
    cooldown_sec = max(10, int(settings.OTP_RESEND_COOLDOWN_SECONDS or 60))

    if user.email and not user.email_verified and target_channel in (None, "email"):
        masked_email_val, expires_in, cooldown_sec = create_and_send_email_otp(
            db,
            email=user.email,
            purpose="email_registration",
            user_id=user.id,
        )
        channels.append("email")

    if user.phone_number and not user.phone_verified and target_channel in (None, "sms"):
        sms_resp = create_and_send_otp(
            db,
            country_code=user.country_code or "+91",
            raw_phone=user.phone_number,
            purpose="phone_registration",
            user_id=user.id,
        )
        masked_phone_val = sms_resp.masked_phone
        expires_in = sms_resp.expires_in_seconds
        cooldown_sec = sms_resp.resend_cooldown_seconds
        channels.append("sms")

    if not channels:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No pending unverified channel matches this request.",
        )

    return RegisterInitiateResponse(
        message="Verification code resent.",
        verification_channels=channels,
        masked_email=masked_email_val,
        masked_phone=masked_phone_val,
        expires_in_seconds=expires_in,
        resend_cooldown_seconds=cooldown_sec,
    )


@router.post(
    "/login/email/send-otp",
    response_model=EmailOtpSendResponse,
    summary="Send OTP for verified email login",
)
def send_email_login_otp(
    payload: EmailOtpSendRequest,
    db: Session = Depends(get_db),
):
    norm_email = normalize_email(str(payload.email))
    user = (
        db.query(User)
        .filter(User.email == norm_email, User.email_verified.is_(True))
        .first()
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No verified account is registered with this email address. Create an account or verify your email first.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account verification is pending or deactivated.",
        )

    masked_email_val, expires_in, cooldown_sec = create_and_send_email_otp(
        db,
        email=norm_email,
        purpose="email_login",
        user_id=user.id,
    )
    return EmailOtpSendResponse(
        message="Verification OTP sent to your registered email address.",
        masked_email=masked_email_val,
        expires_in_seconds=expires_in,
        resend_cooldown_seconds=cooldown_sec,
    )


@router.post(
    "/login/email/verify-otp",
    response_model=TokenResponse,
    summary="Verify OTP and log in using verified email address",
)
def verify_email_login_otp(
    payload: EmailOtpVerifyRequest,
    db: Session = Depends(get_db),
):
    norm_email = verify_email_otp_challenge(
        db,
        email=str(payload.email),
        otp_code=payload.otp,
        purpose="email_login",
    )

    user = (
        db.query(User)
        .filter(User.email == norm_email, User.email_verified.is_(True))
        .first()
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email address is not verified for any active account.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account verification is pending or deactivated.",
        )

    return _issue_token_response(user)


@router.post(
    "/password/forgot/send-otp",
    response_model=EmailOtpSendResponse,
    summary="Send Email OTP for password recovery",
)
def send_password_reset_otp(
    payload: PasswordResetSendRequest,
    db: Session = Depends(get_db),
):
    norm_email = normalize_email(str(payload.email))
    user = (
        db.query(User)
        .filter(User.email == norm_email, User.email_verified.is_(True))
        .first()
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No verified account is registered with this email address.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account verification is pending or deactivated.",
        )

    masked_email_val, expires_in, cooldown_sec = create_and_send_email_otp(
        db,
        email=norm_email,
        purpose="password_reset",
        user_id=user.id,
    )
    return EmailOtpSendResponse(
        message="Password reset OTP sent to your registered email address.",
        masked_email=masked_email_val,
        expires_in_seconds=expires_in,
        resend_cooldown_seconds=cooldown_sec,
    )


@router.post(
    "/password/forgot/reset",
    response_model=MessageResponse,
    summary="Verify Email OTP and reset account password",
)
def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    db: Session = Depends(get_db),
):
    norm_email = verify_email_otp_challenge(
        db,
        email=str(payload.email),
        otp_code=payload.otp,
        purpose="password_reset",
    )

    user = (
        db.query(User)
        .filter(User.email == norm_email, User.email_verified.is_(True))
        .first()
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No verified account is registered with this email address.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account verification is pending or deactivated.",
        )

    user.hashed_password = hash_password(payload.new_password)
    db.add(user)
    db.commit()

    return MessageResponse(
        message="Your password has been updated. Please log in with your new password."
    )


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user profile",
    description="Retrieves the profile of the currently authenticated user using a valid, non-revoked Authorization Bearer access token.",
)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.put(
    "/profile",
    response_model=UserResponse,
    summary="Update authenticated user profile",
    description="Updates full name, optional phone number, avatar choice, and password-verified email changes strictly for the current user.",
)
def update_profile(
    payload: UserProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name

    # Email change requires current password verification and uniqueness check
    if payload.email is not None:
        normalized_email = str(payload.email).lower().strip()
        if normalized_email != current_user.email:
            if not payload.current_password or not verify_password(
                payload.current_password, current_user.hashed_password
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Current password is required to change your account email address.",
                )
            existing_email = (
                db.query(User)
                .filter(User.email == normalized_email, User.id != current_user.id)
                .first()
            )
            if existing_email:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An account with this email address already exists.",
                )
            current_user.email = normalized_email

    # Country code / Phone number update (resets verification if number changed)
    if payload.phone_number is not None:
        raw_phone = payload.phone_number.strip()
        if raw_phone == "":
            if payload.country_code is not None:
                current_user.country_code = payload.country_code
            current_user.phone_number = None
            current_user.phone_verified = False
        else:
            norm_cc, e164_phone = normalize_phone_number(
                payload.country_code or current_user.country_code, raw_phone
            )
            existing_phone = (
                db.query(User)
                .filter(User.phone_number == e164_phone, User.id != current_user.id)
                .first()
            )
            if existing_phone:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This phone number is already associated with another FinCrew account.",
                )
            if e164_phone != current_user.phone_number:
                current_user.phone_number = e164_phone
                current_user.phone_verified = False
            current_user.country_code = norm_cc
    elif payload.country_code is not None:
        current_user.country_code = payload.country_code

    # Avatar selection update (preset or reset to initials)
    if payload.avatar_type is not None:
        if payload.avatar_type == "initials":
            _remove_user_avatar_file(current_user.avatar_url)
            current_user.avatar_type = "initials"
            current_user.avatar_url = None
        elif payload.avatar_type == "preset":
            if not payload.avatar_url or not payload.avatar_url.startswith("avatar-"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="A valid preset avatar identifier is required.",
                )
            _remove_user_avatar_file(current_user.avatar_url)
            current_user.avatar_type = "preset"
            current_user.avatar_url = payload.avatar_url
        elif payload.avatar_type == "uploaded":
            if current_user.avatar_type != "uploaded" or not current_user.avatar_url:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Use the avatar upload endpoint to upload a custom photo.",
                )

    # Optional professional profile fields
    if "professional_title" in payload.model_fields_set:
        current_user.professional_title = payload.professional_title
    if "organization" in payload.model_fields_set:
        current_user.organization = payload.organization
    if "location" in payload.model_fields_set:
        current_user.location = payload.location
    if "bio" in payload.model_fields_set:
        current_user.bio = payload.bio
    if "interests" in payload.model_fields_set:
        current_user.interests = payload.interests
    if payload.default_market is not None:
        current_user.default_market = payload.default_market

    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post(
    "/profile/avatar",
    response_model=UserResponse,
    summary="Upload custom profile picture",
    description="Validates JPG, JPEG, PNG, or WebP upload, stores it in server-side upload storage, and links its reference to the authenticated user.",
)
async def upload_profile_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    content_type = (file.content_type or "").lower()
    orig_ext = Path(file.filename or "").suffix.lower().lstrip(".")
    if content_type and content_type not in _ALLOWED_IMAGE_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image format. Allowed formats: JPG, JPEG, PNG, WebP.",
        )
    if orig_ext and orig_ext not in _ALLOWED_IMAGE_EXTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file extension. Allowed formats: .jpg, .jpeg, .png, .webp.",
        )

    data = await file.read()
    max_bytes = int(settings.AVATAR_MAX_BYTES or 2 * 1024 * 1024)
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded image file is empty.",
        )
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Image file size exceeds the {max_bytes // (1024 * 1024)} MB limit.",
        )

    detected_ext = _detect_image_extension(data)
    if not detected_ext:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content is not a valid JPG, PNG, or WebP image.",
        )

    upload_dir = Path(settings.AVATAR_UPLOAD_DIR).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)
    new_filename = f"{secrets.token_hex(16)}.{detected_ext}"
    dest_path = upload_dir / new_filename
    dest_path.write_bytes(data)

    previous_url = current_user.avatar_url
    current_user.avatar_type = "uploaded"
    current_user.avatar_url = f"/api/auth/profile/avatar/{new_filename}"
    db.add(current_user)
    db.commit()
    db.refresh(current_user)

    if previous_url != current_user.avatar_url:
        _remove_user_avatar_file(previous_url)

    return current_user


@router.get(
    "/profile/avatar/{filename}",
    summary="Fetch authenticated user's uploaded profile picture",
    description="Enforces strict user ownership so another account cannot access private profile images.",
)
def get_profile_avatar(
    filename: str,
    current_user: User = Depends(get_current_user),
):
    if not _AVATAR_FILENAME_RE.match(filename):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid avatar file identifier.",
        )

    expected_url = f"/api/auth/profile/avatar/{filename}"
    if current_user.avatar_url != expected_url:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You do not own this profile image.",
        )

    file_path = Path(settings.AVATAR_UPLOAD_DIR).resolve() / filename
    if not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile image file not found.",
        )

    return FileResponse(
        path=file_path,
        headers={"Cache-Control": "private, max-age=300"},
    )


@router.delete(
    "/profile/avatar",
    response_model=UserResponse,
    summary="Remove profile picture",
    description="Removes custom/selected avatar and restores default initials avatar.",
)
def delete_profile_avatar(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _remove_user_avatar_file(current_user.avatar_url)
    current_user.avatar_type = "initials"
    current_user.avatar_url = None
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post(
    "/phone/send-otp",
    response_model=OtpSendResponse,
    summary="Send OTP to verify phone number on Profile",
)
def send_phone_verification_otp(
    payload: PhoneOtpSendRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, e164_phone = normalize_phone_number(payload.country_code, payload.phone_number)
    existing_phone = (
        db.query(User)
        .filter(User.phone_number == e164_phone, User.id != current_user.id)
        .first()
    )
    if existing_phone:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This phone number is already linked to another FinCrew account.",
        )

    return create_and_send_otp(
        db,
        country_code=payload.country_code,
        raw_phone=payload.phone_number,
        purpose="phone_verification",
        user_id=current_user.id,
    )


@router.post(
    "/phone/verify-otp",
    response_model=UserResponse,
    summary="Verify OTP and link phone number to Profile",
)
def verify_profile_phone_otp(
    payload: PhoneOtpVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    norm_cc, e164_phone = verify_otp_challenge(
        db,
        country_code=payload.country_code,
        raw_phone=payload.phone_number,
        otp_code=payload.otp,
        purpose="phone_verification",
        user_id=current_user.id,
    )

    existing_phone = (
        db.query(User)
        .filter(User.phone_number == e164_phone, User.id != current_user.id)
        .first()
    )
    if existing_phone:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This phone number is already linked to another FinCrew account.",
        )

    current_user.country_code = norm_cc
    current_user.phone_number = e164_phone
    current_user.phone_verified = True
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post(
    "/login/phone/send-otp",
    response_model=OtpSendResponse,
    summary="Send OTP for verified phone-number login",
)
def send_phone_login_otp(
    payload: PhoneOtpSendRequest,
    db: Session = Depends(get_db),
):
    _, e164_phone = normalize_phone_number(payload.country_code, payload.phone_number)
    user = (
        db.query(User)
        .filter(User.phone_number == e164_phone, User.phone_verified.is_(True))
        .first()
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No verified account is registered with this phone number. Create an account or verify your phone in Profile first.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )

    return create_and_send_otp(
        db,
        country_code=payload.country_code,
        raw_phone=payload.phone_number,
        purpose="phone_login",
        user_id=user.id,
    )


@router.post(
    "/login/phone/verify-otp",
    response_model=TokenResponse,
    summary="Verify OTP and log in using verified phone number",
)
def verify_phone_login_otp(
    payload: PhoneOtpVerifyRequest,
    db: Session = Depends(get_db),
):
    _, e164_phone = verify_otp_challenge(
        db,
        country_code=payload.country_code,
        raw_phone=payload.phone_number,
        otp_code=payload.otp,
        purpose="phone_login",
    )

    user = (
        db.query(User)
        .filter(User.phone_number == e164_phone, User.phone_verified.is_(True))
        .first()
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phone number is not verified for any active account.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )

    access_token = create_access_token(user_id=user.id)
    expires_in_seconds = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in_seconds,
        user=user,
    )


@router.get(
    "/preferences",
    response_model=UserPreferencesResponse,
    summary="Get user workspace preferences",
    description="Retrieves the authenticated user's persisted default market (US/IN) and analysis period (6mo/1y/2y).",
)
def get_preferences(current_user: User = Depends(get_current_user)):
    return UserPreferencesResponse(
        default_market=current_user.default_market or "US",
        analysis_period=current_user.analysis_period or "1y",
    )


@router.put(
    "/preferences",
    response_model=UserPreferencesResponse,
    summary="Update user workspace preferences",
    description="Persists default market and analysis timeframe preferences to the user's PostgreSQL profile.",
)
@router.patch(
    "/preferences",
    response_model=UserPreferencesResponse,
    include_in_schema=False,
)
def update_preferences(
    payload: UserPreferencesUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.default_market is not None:
        current_user.default_market = payload.default_market
    if payload.analysis_period is not None:
        current_user.analysis_period = payload.analysis_period

    db.add(current_user)
    db.commit()
    db.refresh(current_user)

    return UserPreferencesResponse(
        default_market=current_user.default_market,
        analysis_period=current_user.analysis_period,
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Logout and revoke access token",
    description="Revokes the submitted Authorization Bearer token by adding it to the database denylist until its expiration. Any subsequent attempt to use this token will be rejected with HTTP 401 Unauthorized.",
)
def logout(
    token_and_payload: Tuple[str, dict] = Depends(get_current_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_token, payload = token_and_payload
    jti = payload.get("jti") or uuid.uuid4().hex
    exp_timestamp = payload.get("exp")

    if exp_timestamp:
        expires_at = datetime.fromtimestamp(exp_timestamp, tz=timezone.utc)
    else:
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    token_hash_val = hash_token(raw_token)

    # Verify if already revoked
    existing = (
        db.query(RevokedToken)
        .filter(
            (RevokedToken.jti == jti) | (RevokedToken.token_hash == token_hash_val)
        )
        .first()
    )

    if not existing:
        revoked_token_entry = RevokedToken(
            jti=jti,
            token_hash=token_hash_val,
            user_id=current_user.id,
            expires_at=expires_at,
        )
        db.add(revoked_token_entry)
        db.commit()

    return MessageResponse(
        message="Successfully logged out. Token has been revoked."
    )


@router.get(
    "/otp-status",
    response_model=OtpProvidersStatusResponse,
    summary="Inspect Email and SMS OTP provider configuration and verification status",
    description="Returns safe, non-secret configuration and runtime verification status for Email OTP and SMS OTP providers.",
)
def get_otp_providers_status():
    return OtpProvidersStatusResponse(**get_all_otp_status())


@router.post(
    "/otp-status/verify",
    response_model=OtpProvidersStatusResponse,
    summary="Run live connectivity verification against configured OTP provider(s)",
    description="Performs a real non-sending credential/connectivity check against configured Email and/or SMS OTP providers.",
)
def verify_otp_providers_status(
    channel: str = "all",
    current_user: User = Depends(get_current_user),
):
    target = (channel or "all").strip().lower()
    if target not in ("all", "email", "sms"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid channel. Expected 'all', 'email', or 'sms'.",
        )
    if target in ("all", "email"):
        verify_email_provider_connectivity()
    if target in ("all", "sms"):
        verify_sms_provider_connectivity()
    return OtpProvidersStatusResponse(**get_all_otp_status())
