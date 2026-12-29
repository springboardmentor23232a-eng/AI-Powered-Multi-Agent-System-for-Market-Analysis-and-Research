"""
OTP Provider Configuration & Runtime Verification Status Tracker.

Guarantees:
- Never exposes secret values, API keys, passwords, or PII.
- Never reports a provider as 'operational' (green) merely because env vars exist;
  requires a real successful OTP delivery or live upstream provider verification test.
- Tracks 4 states across both Email OTP and SMS OTP channels:
  1. not_configured       (indicator: red)    - Provider disabled or required credentials missing
  2. configured_unverified(indicator: yellow) - Credentials present in env, not yet tested/verified
  3. operational          (indicator: green)  - Configured AND live delivery/probe succeeded
  4. delivery_failed      (indicator: red)    - Configured, but latest delivery or test failed
"""

import hashlib
import logging
import smtplib
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import httpx
from app.config import settings

logger = logging.getLogger("fincrew.otp_status")

_PLACEHOLDER_MARKERS = ("replace_with", "your_", "placeholder")
_LOCK = threading.Lock()

# Runtime verification cache keyed by channel ("email" | "sms")
_RUNTIME_STATE: Dict[str, Dict[str, Any]] = {
    "email": {
        "fingerprint": None,
        "verified": False,
        "failed": False,
        "last_error": None,
        "last_checked_at": None,
    },
    "sms": {
        "fingerprint": None,
        "verified": False,
        "failed": False,
        "last_error": None,
        "last_checked_at": None,
    },
}


def _is_real_secret(val: Optional[str]) -> bool:
    if not val or not isinstance(val, str):
        return False
    cleaned = val.strip()
    if not cleaned:
        return False
    return not any(marker in cleaned.lower() for marker in _PLACEHOLDER_MARKERS)


def _hash_fingerprint(parts: List[Any]) -> str:
    raw = "|".join(str(p or "").strip() for p in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _inspect_email_config() -> Dict[str, Any]:
    provider = (settings.EMAIL_PROVIDER or "disabled").strip().lower()
    missing: List[str] = []

    if provider == "disabled":
        missing = [
            "EMAIL_PROVIDER (set to resend, sendgrid, or smtp)",
            "EMAIL_API_KEY + EMAIL_FROM (or SMTP_HOST + SMTP_USERNAME + SMTP_PASSWORD)",
        ]
        configured = False
        supported = True
    elif provider in ("resend", "sendgrid"):
        supported = True
        if not _is_real_secret(settings.EMAIL_API_KEY):
            missing.append("EMAIL_API_KEY")
        if not _is_real_secret(settings.EMAIL_FROM):
            missing.append("EMAIL_FROM")
        configured = len(missing) == 0
    elif provider == "smtp":
        supported = True
        if not _is_real_secret(settings.SMTP_HOST):
            missing.append("SMTP_HOST")
        sender = (settings.EMAIL_FROM or "").strip() or (settings.SMTP_USERNAME or "").strip()
        if not _is_real_secret(sender):
            missing.append("EMAIL_FROM (or SMTP_USERNAME)")
        # Authenticated SMTP (ports 465/587/etc.) generally expects username & password when not local relay
        smtp_user = (settings.SMTP_USERNAME or "").strip()
        if smtp_user and not _is_real_secret(settings.SMTP_PASSWORD):
            missing.append("SMTP_PASSWORD")
        configured = len(missing) == 0
    else:
        supported = False
        configured = False
        missing = [f"EMAIL_PROVIDER (unsupported value '{provider}')"]

    fp = _hash_fingerprint([
        provider,
        settings.EMAIL_API_KEY,
        settings.EMAIL_FROM,
        settings.SMTP_HOST,
        settings.SMTP_PORT,
        settings.SMTP_USERNAME,
        settings.SMTP_PASSWORD,
        settings.SMTP_USE_TLS,
    ])
    return {
        "channel": "email",
        "provider": provider,
        "supported": supported,
        "configured": configured,
        "missing_env_vars": missing,
        "fingerprint": fp,
    }


def _inspect_sms_config() -> Dict[str, Any]:
    provider = (settings.SMS_PROVIDER or "disabled").strip().lower()
    missing: List[str] = []

    if provider == "disabled":
        missing = [
            "SMS_PROVIDER (set to twilio or msg91)",
            "TWILIO_ACCOUNT_SID + TWILIO_AUTH_TOKEN + TWILIO_FROM_NUMBER (or MSG91_AUTH_KEY + MSG91_TEMPLATE_ID)",
        ]
        configured = False
        supported = True
    elif provider == "twilio":
        supported = True
        if not _is_real_secret(settings.TWILIO_ACCOUNT_SID):
            missing.append("TWILIO_ACCOUNT_SID")
        if not _is_real_secret(settings.TWILIO_AUTH_TOKEN):
            missing.append("TWILIO_AUTH_TOKEN")
        if not _is_real_secret(settings.TWILIO_FROM_NUMBER):
            missing.append("TWILIO_FROM_NUMBER")
        configured = len(missing) == 0
    elif provider == "msg91":
        supported = True
        if not _is_real_secret(settings.MSG91_AUTH_KEY):
            missing.append("MSG91_AUTH_KEY")
        if not _is_real_secret(settings.MSG91_TEMPLATE_ID):
            missing.append("MSG91_TEMPLATE_ID")
        configured = len(missing) == 0
    else:
        supported = False
        configured = False
        missing = [f"SMS_PROVIDER (unsupported value '{provider}')"]

    fp = _hash_fingerprint([
        provider,
        settings.TWILIO_ACCOUNT_SID,
        settings.TWILIO_AUTH_TOKEN,
        settings.TWILIO_FROM_NUMBER,
        settings.MSG91_AUTH_KEY,
        settings.MSG91_TEMPLATE_ID,
    ])
    return {
        "channel": "sms",
        "provider": provider,
        "supported": supported,
        "configured": configured,
        "missing_env_vars": missing,
        "fingerprint": fp,
    }


def _sync_fingerprint_locked(channel: str, fingerprint: str) -> Dict[str, Any]:
    state = _RUNTIME_STATE[channel]
    if state["fingerprint"] != fingerprint:
        state["fingerprint"] = fingerprint
        state["verified"] = False
        state["failed"] = False
        state["last_error"] = None
        state["last_checked_at"] = None
    return state


def record_otp_delivery_success(channel: str) -> None:
    """Marks a channel operational ONLY if real server config exists for it."""
    if channel not in ("email", "sms"):
        return
    meta = _inspect_email_config() if channel == "email" else _inspect_sms_config()
    if not meta["configured"]:
        return
    with _LOCK:
        state = _sync_fingerprint_locked(channel, meta["fingerprint"])
        state["verified"] = True
        state["failed"] = False
        state["last_error"] = None
        state["last_checked_at"] = datetime.now(timezone.utc).isoformat()


def record_otp_delivery_failure(channel: str, reason: str) -> None:
    """Marks a configured channel as failed when live OTP delivery fails."""
    if channel not in ("email", "sms"):
        return
    meta = _inspect_email_config() if channel == "email" else _inspect_sms_config()
    safe_reason = (reason or "Provider delivery failed.").strip()[:240]
    with _LOCK:
        state = _sync_fingerprint_locked(channel, meta["fingerprint"])
        state["verified"] = False
        state["failed"] = True
        state["last_error"] = safe_reason
        state["last_checked_at"] = datetime.now(timezone.utc).isoformat()


def get_channel_status(channel: str) -> Dict[str, Any]:
    """Returns safe non-secret configuration & runtime verification status."""
    meta = _inspect_email_config() if channel == "email" else _inspect_sms_config()
    with _LOCK:
        state = dict(_sync_fingerprint_locked(channel, meta["fingerprint"]))

    if not meta["configured"]:
        return {
            "channel": channel,
            "provider": meta["provider"],
            "status": "not_configured",
            "indicator": "red",
            "label": "Not Configured",
            "configured": False,
            "verified": False,
            "operational": False,
            "missing_env_vars": meta["missing_env_vars"],
            "last_error": None,
            "last_checked_at": state["last_checked_at"],
        }

    if state["failed"]:
        return {
            "channel": channel,
            "provider": meta["provider"],
            "status": "delivery_failed",
            "indicator": "red",
            "label": "Delivery Failed",
            "configured": True,
            "verified": False,
            "operational": False,
            "missing_env_vars": [],
            "last_error": state["last_error"],
            "last_checked_at": state["last_checked_at"],
        }

    if state["verified"]:
        return {
            "channel": channel,
            "provider": meta["provider"],
            "status": "operational",
            "indicator": "green",
            "label": "Configured & Verified",
            "configured": True,
            "verified": True,
            "operational": True,
            "missing_env_vars": [],
            "last_error": None,
            "last_checked_at": state["last_checked_at"],
        }

    return {
        "channel": channel,
        "provider": meta["provider"],
        "status": "configured_unverified",
        "indicator": "yellow",
        "label": "Configured (Unverified)",
        "configured": True,
        "verified": False,
        "operational": False,
        "missing_env_vars": [],
        "last_error": None,
        "last_checked_at": state["last_checked_at"],
    }


def get_all_otp_status() -> Dict[str, Any]:
    return {
        "email": get_channel_status("email"),
        "sms": get_channel_status("sms"),
    }


def verify_email_provider_connectivity() -> Dict[str, Any]:
    """
    Tests Email provider credentials and connectivity against the real upstream API/SMTP server
    without sending an email or fabricating success.
    """
    meta = _inspect_email_config()
    if not meta["configured"]:
        return get_channel_status("email")

    provider = meta["provider"]
    timeout = max(3.0, float(settings.EMAIL_TIMEOUT_SECONDS or 15.0))

    try:
        if provider == "resend":
            resp = httpx.get(
                "https://api.resend.com/domains",
                headers={"Authorization": f"Bearer {(settings.EMAIL_API_KEY or '').strip()}"},
                timeout=timeout,
            )
            if resp.status_code >= 400:
                record_otp_delivery_failure("email", f"Resend API rejected credentials (HTTP {resp.status_code}).")
            else:
                record_otp_delivery_success("email")
        elif provider == "sendgrid":
            resp = httpx.get(
                "https://api.sendgrid.com/v3/user/profile",
                headers={"Authorization": f"Bearer {(settings.EMAIL_API_KEY or '').strip()}"},
                timeout=timeout,
            )
            if resp.status_code >= 400:
                record_otp_delivery_failure("email", f"SendGrid API rejected credentials (HTTP {resp.status_code}).")
            else:
                record_otp_delivery_success("email")
        elif provider == "smtp":
            smtp_host = (settings.SMTP_HOST or "").strip()
            smtp_port = int(settings.SMTP_PORT or 587)
            smtp_user = (settings.SMTP_USERNAME or "").strip()
            smtp_pass = settings.SMTP_PASSWORD
            with smtplib.SMTP(smtp_host, smtp_port, timeout=timeout) as server:
                server.ehlo()
                if settings.SMTP_USE_TLS:
                    server.starttls()
                    server.ehlo()
                if smtp_user and _is_real_secret(smtp_pass):
                    server.login(smtp_user, smtp_pass.strip())
                code, _ = server.noop()
                if code >= 400:
                    record_otp_delivery_failure("email", f"SMTP server returned error code {code}.")
                else:
                    record_otp_delivery_success("email")
    except Exception as exc:
        logger.warning("Email provider live connectivity check failed: %s", exc.__class__.__name__)
        record_otp_delivery_failure("email", f"Email provider verification failed ({exc.__class__.__name__}).")

    return get_channel_status("email")


def verify_sms_provider_connectivity() -> Dict[str, Any]:
    """
    Tests SMS provider credentials and connectivity against Twilio or MSG91
    without sending an SMS or fabricating success.
    """
    meta = _inspect_sms_config()
    if not meta["configured"]:
        return get_channel_status("sms")

    provider = meta["provider"]
    timeout = max(3.0, float(settings.SMS_TIMEOUT_SECONDS or 15.0))

    try:
        if provider == "twilio":
            sid = (settings.TWILIO_ACCOUNT_SID or "").strip()
            token = (settings.TWILIO_AUTH_TOKEN or "").strip()
            url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}.json"
            resp = httpx.get(url, auth=(sid, token), timeout=timeout)
            if resp.status_code >= 400:
                record_otp_delivery_failure("sms", f"Twilio API rejected credentials (HTTP {resp.status_code}).")
            else:
                record_otp_delivery_success("sms")
        elif provider == "msg91":
            auth_key = (settings.MSG91_AUTH_KEY or "").strip()
            resp = httpx.get(
                "https://control.msg91.com/api/v5/user/getDetails",
                headers={"authkey": auth_key, "Content-Type": "application/json"},
                timeout=timeout,
            )
            if resp.status_code >= 400:
                record_otp_delivery_failure("sms", f"MSG91 API rejected credentials (HTTP {resp.status_code}).")
            else:
                try:
                    data = resp.json()
                    if isinstance(data, dict) and str(data.get("type", "")).lower() == "error":
                        record_otp_delivery_failure("sms", str(data.get("message") or "MSG91 verification error."))
                    else:
                        record_otp_delivery_success("sms")
                except Exception:
                    record_otp_delivery_success("sms")
    except Exception as exc:
        logger.warning("SMS provider live connectivity check failed: %s", exc.__class__.__name__)
        record_otp_delivery_failure("sms", f"SMS provider verification failed ({exc.__class__.__name__}).")

    return get_channel_status("sms")


def reset_otp_status_cache_for_tests() -> None:
    """Clears runtime verification flags (for deterministic unit tests only)."""
    with _LOCK:
        for ch in ("email", "sms"):
            _RUNTIME_STATE[ch] = {
                "fingerprint": None,
                "verified": False,
                "failed": False,
                "last_error": None,
                "last_checked_at": None,
            }
