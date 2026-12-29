import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.config import settings
from app.database import SessionLocal
from app.main import app
from app.services.otp_service import normalize_phone_number
from app.services.otp_status import reset_otp_status_cache_for_tests
from app.services.email_service import EmailDeliveryError, send_otp_email
from app.services.sms_service import SmsDeliveryError, send_otp_sms

client = TestClient(app)


def _snapshot_otp_settings():
    keys = (
        "EMAIL_PROVIDER",
        "EMAIL_API_KEY",
        "EMAIL_FROM",
        "SMTP_HOST",
        "SMTP_PORT",
        "SMTP_USERNAME",
        "SMTP_PASSWORD",
        "SMTP_USE_TLS",
        "SMS_PROVIDER",
        "TWILIO_ACCOUNT_SID",
        "TWILIO_AUTH_TOKEN",
        "TWILIO_FROM_NUMBER",
        "MSG91_AUTH_KEY",
        "MSG91_TEMPLATE_ID",
    )
    return {k: getattr(settings, k) for k in keys}


def _restore_otp_settings(snap):
    for k, v in snap.items():
        setattr(settings, k, v)
    reset_otp_status_cache_for_tests()


def test_otp_status_disabled_returns_red_and_no_secrets():
    snap = _snapshot_otp_settings()
    try:
        reset_otp_status_cache_for_tests()
        settings.EMAIL_PROVIDER = "disabled"
        settings.SMS_PROVIDER = "disabled"

        res = client.get("/api/auth/otp-status")
        assert res.status_code == 200, res.text
        data = res.json()

        assert data["email"]["status"] == "not_configured"
        assert data["email"]["indicator"] == "red"
        assert data["email"]["configured"] is False
        assert data["email"]["operational"] is False
        assert len(data["email"]["missing_env_vars"]) > 0

        assert data["sms"]["status"] == "not_configured"
        assert data["sms"]["indicator"] == "red"
        assert data["sms"]["configured"] is False
        assert data["sms"]["operational"] is False
        assert len(data["sms"]["missing_env_vars"]) > 0
    finally:
        _restore_otp_settings(snap)


def test_otp_status_env_present_starts_yellow_then_tracks_live_probe_and_delivery():
    snap = _snapshot_otp_settings()
    run_id = uuid.uuid4().hex[:6]
    email = f"otp_stat_{run_id}@fincrew.com"
    pwd = "StrongPassword@2026"
    try:
        reset_otp_status_cache_for_tests()
        # Create temporary verified user via direct register for authenticated /otp-status/verify check
        r_reg = client.post(
            "/api/auth/register",
            json={"full_name": "OTP Status User", "email": email, "password": pwd, "confirm_password": pwd},
        )
        assert r_reg.status_code == 201
        tok = client.post("/api/auth/login", json={"email": email, "password": pwd}).json()["access_token"]
        hdr = {"Authorization": f"Bearer {tok}"}

        # 1. Configure credentials in memory -> MUST start YELLOW (configured_unverified), NOT GREEN!
        settings.EMAIL_PROVIDER = "resend"
        settings.EMAIL_API_KEY = "re_test_valid_looking_key_12345"
        settings.EMAIL_FROM = "FinCrew <noreply@fincrew.test>"
        settings.SMS_PROVIDER = "twilio"
        settings.TWILIO_ACCOUNT_SID = "AC00000000000000000000000000000000"
        settings.TWILIO_AUTH_TOKEN = "twilio_token_secret_12345"
        settings.TWILIO_FROM_NUMBER = "+15551234567"

        r_unverified = client.get("/api/auth/otp-status")
        assert r_unverified.status_code == 200
        d = r_unverified.json()
        assert d["email"]["status"] == "configured_unverified"
        assert d["email"]["indicator"] == "yellow"
        assert d["email"]["configured"] is True
        assert d["email"]["operational"] is False
        assert "re_test_valid_looking_key_12345" not in r_unverified.text

        assert d["sms"]["status"] == "configured_unverified"
        assert d["sms"]["indicator"] == "yellow"
        assert d["sms"]["configured"] is True
        assert d["sms"]["operational"] is False
        assert "twilio_token_secret_12345" not in r_unverified.text

        # Unauthenticated verify rejected
        assert client.post("/api/auth/otp-status/verify").status_code in (401, 403)

        # 2. Live probe fails -> transitions cleanly to RED (delivery_failed)
        with patch("app.services.otp_status.httpx.get", return_value=SimpleNamespace(status_code=401)):
            r_fail = client.post("/api/auth/otp-status/verify", headers=hdr)
            assert r_fail.status_code == 200
            df = r_fail.json()
            assert df["email"]["status"] == "delivery_failed"
            assert df["email"]["indicator"] == "red"
            assert df["email"]["operational"] is False
            assert df["sms"]["status"] == "delivery_failed"
            assert df["sms"]["indicator"] == "red"
            assert df["sms"]["operational"] is False

        # 3. Live probe succeeds -> transitions cleanly to GREEN (operational)
        with patch("app.services.otp_status.httpx.get", return_value=SimpleNamespace(status_code=200)):
            r_ok = client.post("/api/auth/otp-status/verify", headers=hdr)
            assert r_ok.status_code == 200
            dok = r_ok.json()
            assert dok["email"]["status"] == "operational"
            assert dok["email"]["indicator"] == "green"
            assert dok["email"]["verified"] is True
            assert dok["email"]["operational"] is True
            assert dok["sms"]["status"] == "operational"
            assert dok["sms"]["indicator"] == "green"
            assert dok["sms"]["verified"] is True
            assert dok["sms"]["operational"] is True

        # 4. Changing API key invalidates previous verification back to YELLOW!
        settings.EMAIL_API_KEY = "re_rotated_key_99999"
        r_rot = client.get("/api/auth/otp-status").json()
        assert r_rot["email"]["status"] == "configured_unverified"
        assert r_rot["email"]["indicator"] == "yellow"
        assert r_rot["sms"]["status"] == "operational"
    finally:
        _restore_otp_settings(snap)
        db = SessionLocal()
        try:
            db.execute(text("DELETE FROM users WHERE email = :e"), {"e": email})
            db.commit()
        finally:
            db.close()


def test_sms_and_email_delivery_status_hooks_and_msg91_json_error():
    snap = _snapshot_otp_settings()
    try:
        reset_otp_status_cache_for_tests()
        settings.EMAIL_PROVIDER = "resend"
        settings.EMAIL_API_KEY = "re_test_valid_key"
        settings.EMAIL_FROM = "FinCrew <noreply@fincrew.test>"
        settings.SMS_PROVIDER = "msg91"
        settings.MSG91_AUTH_KEY = "msg91_key_valid"
        settings.MSG91_TEMPLATE_ID = "tmpl_123"

        # MSG91 returns HTTP 200 with JSON error type -> must raise SmsDeliveryError and mark RED
        err_resp = MagicMock()
        err_resp.status_code = 200
        err_resp.json.return_value = {"type": "error", "message": "Invalid template"}
        with patch("app.services.sms_service.httpx.post", return_value=err_resp):
            try:
                send_otp_sms("+919876543210", "123456", "phone_verification", 5)
                assert False, "Expected SmsDeliveryError"
            except SmsDeliveryError:
                pass
        assert client.get("/api/auth/otp-status").json()["sms"]["status"] == "delivery_failed"

        # MSG91 success -> marks GREEN operational
        ok_resp = MagicMock()
        ok_resp.status_code = 200
        ok_resp.json.return_value = {"type": "success", "request_id": "abc"}
        with patch("app.services.sms_service.httpx.post", return_value=ok_resp):
            send_otp_sms("+919876543210", "123456", "phone_verification", 5)
        assert client.get("/api/auth/otp-status").json()["sms"]["status"] == "operational"

        # Resend HTTP 500 -> raises EmailDeliveryError and marks RED
        with patch("app.services.email_service.httpx.post", return_value=SimpleNamespace(status_code=500)):
            try:
                send_otp_email("user@fincrew.test", "123456", "email_login", 5)
                assert False, "Expected EmailDeliveryError"
            except EmailDeliveryError:
                pass
        assert client.get("/api/auth/otp-status").json()["email"]["status"] == "delivery_failed"

        # Resend HTTP 202 -> marks GREEN operational
        with patch("app.services.email_service.httpx.post", return_value=SimpleNamespace(status_code=202)):
            send_otp_email("user@fincrew.test", "123456", "email_login", 5)
        assert client.get("/api/auth/otp-status").json()["email"]["status"] == "operational"
    finally:
        _restore_otp_settings(snap)


def test_phone_normalization_handles_national_trunk_and_e164():
    assert normalize_phone_number("+91", "09876543210") == ("+91", "+919876543210")
    assert normalize_phone_number("+91", "+14155551234") == ("+1", "+14155551234")
    assert normalize_phone_number("+44", "7911123456") == ("+44", "+447911123456")


def test_zero_cost_mode_allows_email_password_auth_and_keeps_phone_unverified():
    snap = _snapshot_otp_settings()
    run_id = uuid.uuid4().hex[:6]
    email = f"zerocost_{run_id}@fincrew.com"
    pwd = "StrongPassword@2026"
    phone_digits = f"98{abs(hash(run_id)) % 100000000:08d}"
    try:
        reset_otp_status_cache_for_tests()
        settings.EMAIL_PROVIDER = "disabled"
        settings.SMS_PROVIDER = "disabled"

        st = client.get("/api/auth/otp-status").json()
        assert st["email"]["label"] == "Not Configured"
        assert st["sms"]["label"] == "Not Configured"

        # Standard Email + Password registration works without paid OTP providers
        r_reg = client.post(
            "/api/auth/register",
            json={
                "full_name": "Zero Cost Intern",
                "email": email,
                "password": pwd,
                "confirm_password": pwd,
            },
        )
        assert r_reg.status_code == 201, r_reg.text

        # Standard Email + Password login returns valid JWT
        r_login = client.post("/api/auth/login", json={"email": email, "password": pwd})
        assert r_login.status_code == 200, r_login.text
        tok = r_login.json()["access_token"]
        hdr = {"Authorization": f"Bearer {tok}"}

        # Saving phone in Profile preserves phone_verified=False (never fakes verification)
        r_prof = client.put(
            "/api/auth/profile",
            headers=hdr,
            json={"country_code": "+91", "phone_number": phone_digits},
        )
        assert r_prof.status_code == 200, r_prof.text
        assert r_prof.json()["phone_number"] == f"+91{phone_digits}"
        assert r_prof.json()["phone_verified"] is False

        # Requesting SMS OTP fails safely with HTTP 503 while SMS_PROVIDER=disabled
        r_sms = client.post(
            "/api/auth/phone/send-otp",
            headers=hdr,
            json={"country_code": "+91", "phone_number": phone_digits},
        )
        assert r_sms.status_code == 503
        assert client.get("/api/auth/me", headers=hdr).json()["phone_verified"] is False
    finally:
        _restore_otp_settings(snap)
        db = SessionLocal()
        try:
            db.execute(text("DELETE FROM users WHERE email = :e"), {"e": email})
            db.commit()
        finally:
            db.close()
