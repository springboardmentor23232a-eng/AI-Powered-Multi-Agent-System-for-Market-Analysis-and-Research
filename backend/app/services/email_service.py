import logging
import smtplib
from email.message import EmailMessage
import httpx
from app.config import settings
from app.services.otp_status import (
    record_otp_delivery_failure,
    record_otp_delivery_success,
)

logger = logging.getLogger("fincrew.email")

_PLACEHOLDER_MARKERS = ("replace_with", "your_", "placeholder")


class EmailProviderNotConfiguredError(RuntimeError):
    """Raised when no valid server-side Email provider is configured."""


class EmailDeliveryError(RuntimeError):
    """Raised when the configured Email provider rejects or fails delivery."""


def _is_real_secret(val: str | None) -> bool:
    if not val or not isinstance(val, str):
        return False
    cleaned = val.strip()
    if not cleaned:
        return False
    return not any(marker in cleaned.lower() for marker in _PLACEHOLDER_MARKERS)


def _build_otp_copy(purpose: str, otp_code: str, expiry_minutes: int) -> tuple[str, str, str]:
    if purpose == "email_login":
        subject = "Your FinCrew Sign-In Verification Code"
        action_text = "sign in to your FinCrew account"
    elif purpose == "password_reset":
        subject = "Reset Your FinCrew Password"
        action_text = "reset your FinCrew account password"
    else:
        subject = "Verify Your FinCrew Email Address"
        action_text = "complete your FinCrew email verification"

    text_body = (
        f"Your FinCrew verification code to {action_text} is: {otp_code}\n\n"
        f"This code expires in {expiry_minutes} minutes and can only be used once.\n"
        "If you did not request this code, you can safely ignore this email."
    )
    html_body = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 480px; margin: 0 auto; padding: 24px; color: #111827;">
      <div style="font-size: 18px; font-weight: 800; letter-spacing: -0.02em; margin-bottom: 12px;">FinCrew</div>
      <p style="font-size: 14px; color: #4B5563; line-height: 1.5;">Use the verification code below to {action_text}:</p>
      <div style="margin: 20px 0; padding: 16px; background: #141918; color: #ffffff; border-radius: 14px; text-align: center; font-size: 28px; font-weight: 800; letter-spacing: 6px;">
        {otp_code}
      </div>
      <p style="font-size: 12px; color: #6B7280; line-height: 1.5;">
        This code expires in {expiry_minutes} minutes and can only be used once. Do not share it with anyone.
      </p>
    </div>
    """.strip()
    return subject, text_body, html_body


def send_otp_email(
    recipient_email: str,
    otp_code: str,
    purpose: str,
    expiry_minutes: int = 5,
) -> None:
    """
    Dispatches an OTP email strictly through a configured server-side Email provider.
    Supports: resend | sendgrid | smtp.
    Fails safely with EmailProviderNotConfiguredError when EMAIL_PROVIDER is disabled or unconfigured.
    Never returns or logs plaintext OTPs or credentials.
    """
    provider = (settings.EMAIL_PROVIDER or "disabled").strip().lower()
    if provider == "disabled":
        raise EmailProviderNotConfiguredError(
            "Email OTP provider is not configured on the server. Set EMAIL_PROVIDER and provider credentials in backend/.env to enable email verification and OTP sign-in."
        )

    subject, text_body, html_body = _build_otp_copy(purpose, otp_code, expiry_minutes)
    timeout = max(3.0, float(settings.EMAIL_TIMEOUT_SECONDS or 15.0))
    from_addr = (settings.EMAIL_FROM or "").strip()

    if provider == "resend":
        api_key = settings.EMAIL_API_KEY
        if not (_is_real_secret(api_key) and _is_real_secret(from_addr)):
            raise EmailProviderNotConfiguredError(
                "Resend credentials (EMAIL_API_KEY, EMAIL_FROM) are missing in server environment."
            )
        try:
            resp = httpx.post(
                "https://api.resend.com/emails",
                json={
                    "from": from_addr,
                    "to": [recipient_email],
                    "subject": subject,
                    "text": text_body,
                    "html": html_body,
                },
                headers={
                    "Authorization": f"Bearer {api_key.strip()}",
                    "Content-Type": "application/json",
                },
                timeout=timeout,
            )
            if resp.status_code >= 400:
                logger.warning("Resend email dispatch failed with status %d", resp.status_code)
                record_otp_delivery_failure("email", f"Resend rejected email dispatch (HTTP {resp.status_code}).")
                raise EmailDeliveryError("Failed to deliver email verification code via Resend.")
            record_otp_delivery_success("email")
            return
        except httpx.HTTPError as exc:
            logger.warning("Resend email transport error: %s", exc.__class__.__name__)
            record_otp_delivery_failure("email", f"Resend transport error ({exc.__class__.__name__}).")
            raise EmailDeliveryError("Email delivery service request timed out or failed.") from exc

    if provider == "sendgrid":
        api_key = settings.EMAIL_API_KEY
        if not (_is_real_secret(api_key) and _is_real_secret(from_addr)):
            raise EmailProviderNotConfiguredError(
                "SendGrid credentials (EMAIL_API_KEY, EMAIL_FROM) are missing in server environment."
            )
        try:
            resp = httpx.post(
                "https://api.sendgrid.com/v3/mail/send",
                json={
                    "personalizations": [{"to": [{"email": recipient_email}]}],
                    "from": {"email": from_addr},
                    "subject": subject,
                    "content": [
                        {"type": "text/plain", "value": text_body},
                        {"type": "text/html", "value": html_body},
                    ],
                },
                headers={
                    "Authorization": f"Bearer {api_key.strip()}",
                    "Content-Type": "application/json",
                },
                timeout=timeout,
            )
            if resp.status_code >= 400:
                logger.warning("SendGrid email dispatch failed with status %d", resp.status_code)
                record_otp_delivery_failure("email", f"SendGrid rejected email dispatch (HTTP {resp.status_code}).")
                raise EmailDeliveryError("Failed to deliver email verification code via SendGrid.")
            record_otp_delivery_success("email")
            return
        except httpx.HTTPError as exc:
            logger.warning("SendGrid email transport error: %s", exc.__class__.__name__)
            record_otp_delivery_failure("email", f"SendGrid transport error ({exc.__class__.__name__}).")
            raise EmailDeliveryError("Email delivery service request timed out or failed.") from exc

    if provider == "smtp":
        smtp_host = (settings.SMTP_HOST or "").strip()
        smtp_port = int(settings.SMTP_PORT or 587)
        smtp_user = (settings.SMTP_USERNAME or "").strip()
        smtp_pass = settings.SMTP_PASSWORD
        sender = from_addr or smtp_user
        if not (_is_real_secret(smtp_host) and _is_real_secret(sender)):
            raise EmailProviderNotConfiguredError(
                "SMTP credentials (SMTP_HOST, EMAIL_FROM or SMTP_USERNAME) are missing in server environment."
            )
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = recipient_email
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")
        try:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=timeout) as server:
                if settings.SMTP_USE_TLS:
                    server.starttls()
                if smtp_user and _is_real_secret(smtp_pass):
                    server.login(smtp_user, smtp_pass.strip())
                server.send_message(msg)
            record_otp_delivery_success("email")
            return
        except Exception as exc:
            logger.warning("SMTP email delivery failed: %s", exc.__class__.__name__)
            record_otp_delivery_failure("email", f"SMTP delivery error ({exc.__class__.__name__}).")
            raise EmailDeliveryError("Failed to deliver email verification code via SMTP.") from exc

    raise EmailProviderNotConfiguredError(
        f"Unsupported EMAIL_PROVIDER '{provider}'. Expected one of: disabled, resend, sendgrid, smtp."
    )
