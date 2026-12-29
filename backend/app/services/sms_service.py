import logging
import httpx
from app.config import settings
from app.services.otp_status import (
    record_otp_delivery_failure,
    record_otp_delivery_success,
)

logger = logging.getLogger("fincrew.sms")

_PLACEHOLDER_MARKERS = ("replace_with", "your_", "placeholder")


class SmsProviderNotConfiguredError(RuntimeError):
    """Raised when no valid server-side SMS provider is configured."""


class SmsDeliveryError(RuntimeError):
    """Raised when the configured SMS provider rejects or fails delivery."""


def _is_real_secret(val: str | None) -> bool:
    if not val or not isinstance(val, str):
        return False
    cleaned = val.strip()
    if not cleaned:
        return False
    return not any(marker in cleaned.lower() for marker in _PLACEHOLDER_MARKERS)


def send_otp_sms(
    phone_number: str,
    otp_code: str,
    purpose: str,
    expiry_minutes: int = 5,
) -> None:
    """
    Dispatches an OTP SMS strictly through a configured server-side SMS provider.
    Supports: twilio | msg91.
    Fails safely with SmsProviderNotConfiguredError when SMS_PROVIDER is disabled or unconfigured.
    Never returns or logs plaintext OTPs in responses.
    """
    provider = (settings.SMS_PROVIDER or "disabled").strip().lower()
    if provider == "disabled":
        raise SmsProviderNotConfiguredError(
            "SMS OTP provider is not configured on the server. Set SMS_PROVIDER and provider credentials in backend/.env to enable phone verification and login."
        )

    purpose_label = "login" if purpose == "phone_login" else "phone verification"
    message_body = (
        f"Your FinCrew {purpose_label} code is {otp_code}. "
        f"It expires in {expiry_minutes} minutes. Do not share this code."
    )
    timeout = max(3.0, float(settings.SMS_TIMEOUT_SECONDS or 15.0))

    if provider == "twilio":
        sid = settings.TWILIO_ACCOUNT_SID
        token = settings.TWILIO_AUTH_TOKEN
        from_num = settings.TWILIO_FROM_NUMBER
        if not (_is_real_secret(sid) and _is_real_secret(token) and _is_real_secret(from_num)):
            raise SmsProviderNotConfiguredError(
                "Twilio SMS credentials (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER) are missing in server environment."
            )
        url = f"https://api.twilio.com/2010-04-01/Accounts/{sid.strip()}/Messages.json"
        try:
            resp = httpx.post(
                url,
                data={"To": phone_number, "From": from_num.strip(), "Body": message_body},
                auth=(sid.strip(), token.strip()),
                timeout=timeout,
            )
            if resp.status_code >= 400:
                logger.warning("Twilio SMS dispatch failed with status %d", resp.status_code)
                record_otp_delivery_failure("sms", f"Twilio rejected SMS dispatch (HTTP {resp.status_code}).")
                raise SmsDeliveryError("Failed to deliver SMS verification code via Twilio.")
            record_otp_delivery_success("sms")
            return
        except httpx.HTTPError as exc:
            logger.warning("Twilio SMS transport error: %s", exc.__class__.__name__)
            record_otp_delivery_failure("sms", f"Twilio transport error ({exc.__class__.__name__}).")
            raise SmsDeliveryError("SMS delivery service request timed out or failed.") from exc

    if provider == "msg91":
        auth_key = settings.MSG91_AUTH_KEY
        template_id = settings.MSG91_TEMPLATE_ID
        if not (_is_real_secret(auth_key) and _is_real_secret(template_id)):
            raise SmsProviderNotConfiguredError(
                "MSG91 SMS credentials (MSG91_AUTH_KEY, MSG91_TEMPLATE_ID) are missing in server environment."
            )
        clean_mobile = phone_number.lstrip("+")
        try:
            resp = httpx.post(
                "https://control.msg91.com/api/v5/otp",
                params={
                    "template_id": template_id.strip(),
                    "mobile": clean_mobile,
                    "otp": otp_code,
                    "otp_expiry": expiry_minutes,
                },
                headers={"authkey": auth_key.strip(), "Content-Type": "application/json"},
                timeout=timeout,
            )
            if resp.status_code >= 400:
                logger.warning("MSG91 SMS dispatch failed with status %d", resp.status_code)
                record_otp_delivery_failure("sms", f"MSG91 rejected SMS dispatch (HTTP {resp.status_code}).")
                raise SmsDeliveryError("Failed to deliver SMS verification code via MSG91.")
            try:
                resp_json = resp.json()
                if isinstance(resp_json, dict) and str(resp_json.get("type", "")).lower() == "error":
                    msg = str(resp_json.get("message") or "MSG91 rejected SMS OTP request.")[:200]
                    logger.warning("MSG91 logical error during OTP dispatch")
                    record_otp_delivery_failure("sms", msg)
                    raise SmsDeliveryError("Failed to deliver SMS verification code via MSG91.")
            except ValueError:
                pass
            record_otp_delivery_success("sms")
            return
        except httpx.HTTPError as exc:
            logger.warning("MSG91 SMS transport error: %s", exc.__class__.__name__)
            record_otp_delivery_failure("sms", f"MSG91 transport error ({exc.__class__.__name__}).")
            raise SmsDeliveryError("SMS delivery service request timed out or failed.") from exc

    raise SmsProviderNotConfiguredError(
        f"Unsupported SMS_PROVIDER '{provider}'. Configure 'twilio' or 'msg91' server-side."
    )
