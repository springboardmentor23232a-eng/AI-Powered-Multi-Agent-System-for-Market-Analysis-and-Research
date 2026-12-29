import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.config import settings
from app.database import SessionLocal
from app.main import app
from app.models.phone_otp import PhoneOtpChallenge
from app.models.user import User
from app.services.email_service import (
    EmailProviderNotConfiguredError,
    send_otp_email,
)

client = TestClient(app)


def _cleanup_test_users(emails=None, phones=None):
    db = SessionLocal()
    try:
        for email in (emails or []):
            u = db.query(User).filter(User.email == email).first()
            if u:
                db.delete(u)
            else:
                db.query(PhoneOtpChallenge).filter(PhoneOtpChallenge.target == email).delete(synchronize_session=False)
        for phone in (phones or []):
            u = db.query(User).filter(User.phone_number == phone).first()
            if u:
                db.delete(u)
            else:
                db.query(PhoneOtpChallenge).filter(
                    (PhoneOtpChallenge.phone_number == phone) | (PhoneOtpChallenge.target == phone)
                ).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def test_registration_requires_contact_and_strong_password():
    r_missing = client.post(
        "/api/auth/register/initiate",
        json={
            "full_name": "No Contact User",
            "password": "StrongPassword@2026",
            "confirm_password": "StrongPassword@2026",
        },
    )
    assert r_missing.status_code == 422

    r_weak = client.post(
        "/api/auth/register/initiate",
        json={
            "full_name": "Weak Pass User",
            "email": "weak@fincrew.com",
            "password": "short",
            "confirm_password": "short",
        },
    )
    assert r_weak.status_code == 422


def test_unconfigured_providers_fail_safely_without_creating_user():
    run_id = uuid.uuid4().hex[:6]
    email = f"unconf_{run_id}@fincrew.com"
    phone = f"+9195{int(run_id, 16) % 100000000:08d}"

    orig_email = settings.EMAIL_PROVIDER
    orig_sms = settings.SMS_PROVIDER
    try:
        settings.EMAIL_PROVIDER = "disabled"
        r_email = client.post(
            "/api/auth/register/initiate",
            json={
                "full_name": "Disabled Email",
                "email": email,
                "password": "StrongPassword@2026",
                "confirm_password": "StrongPassword@2026",
            },
        )
        assert r_email.status_code == 503

        settings.SMS_PROVIDER = "disabled"
        r_sms = client.post(
            "/api/auth/register/initiate",
            json={
                "full_name": "Disabled SMS",
                "country_code": "+91",
                "phone_number": phone,
                "password": "StrongPassword@2026",
                "confirm_password": "StrongPassword@2026",
            },
        )
        assert r_sms.status_code == 503

        db = SessionLocal()
        try:
            assert db.query(User).filter(User.email == email).first() is None
            assert db.query(User).filter(User.phone_number == phone).first() is None
        finally:
            db.close()
    finally:
        settings.EMAIL_PROVIDER = orig_email
        settings.SMS_PROVIDER = orig_sms
        _cleanup_test_users(emails=[email], phones=[phone])


def test_email_only_registration_otp_activation_and_email_otp_login():
    run_id = uuid.uuid4().hex[:6]
    email = f"reg_email_{run_id}@fincrew.com"
    password = "StrongPassword@2026"
    sent_emails = []

    def fake_send_email(target_email, otp_code, purpose, expiry_minutes):
        sent_emails.append((target_email, otp_code, purpose, expiry_minutes))

    try:
        with patch("app.services.otp_service.send_otp_email", side_effect=fake_send_email):
            # 1. Initiate registration
            r_init = client.post(
                "/api/auth/register/initiate",
                json={
                    "full_name": "Email OTP User",
                    "email": email,
                    "password": password,
                    "confirm_password": password,
                },
            )
            assert r_init.status_code == 200, r_init.text
            init_data = r_init.json()
            assert init_data["verification_channels"] == ["email"]
            assert init_data["masked_email"]
            assert len(sent_emails) == 1
            first_otp = sent_emails[0][1]
            assert first_otp not in r_init.text

            # Ensure unverified account cannot log in via password or Email OTP
            r_unverified_pw = client.post("/api/auth/login", json={"email": email, "password": password})
            assert r_unverified_pw.status_code == 403

            r_unverified_otp = client.post("/api/auth/login/email/send-otp", json={"email": email})
            assert r_unverified_otp.status_code == 404

            # Check OTP stored hashed, never plaintext
            db = SessionLocal()
            try:
                ch = (
                    db.query(PhoneOtpChallenge)
                    .filter(PhoneOtpChallenge.channel == "email", PhoneOtpChallenge.target == email)
                    .first()
                )
                assert ch is not None
                assert ch.otp_hash != first_otp
            finally:
                db.close()

            # Resend cooldown enforced
            r_cool = client.post("/api/auth/register/resend-otp", json={"email": email})
            assert r_cool.status_code == 429

            # Wrong OTP increments attempts
            wrong_otp = "000000" if first_otp != "000000" else "999999"
            r_bad = client.post(
                "/api/auth/register/verify-otp",
                json={"email": email, "email_otp": wrong_otp},
            )
            assert r_bad.status_code == 400
            assert "remaining" in r_bad.json()["detail"].lower()

            # Simulate cooldown passed, resend OTP, old OTP invalidated
            db = SessionLocal()
            try:
                db.query(PhoneOtpChallenge).filter(
                    PhoneOtpChallenge.channel == "email",
                    PhoneOtpChallenge.target == email,
                    PhoneOtpChallenge.consumed_at.is_(None),
                ).update({"last_sent_at": datetime.now(timezone.utc) - timedelta(seconds=90)})
                db.commit()
            finally:
                db.close()

            r_resend = client.post("/api/auth/register/resend-otp", json={"email": email})
            assert r_resend.status_code == 200
            assert len(sent_emails) == 2
            second_otp = sent_emails[1][1]

            r_old = client.post(
                "/api/auth/register/verify-otp",
                json={"email": email, "email_otp": first_otp},
            )
            if first_otp != second_otp:
                assert r_old.status_code == 400

            # Verify with fresh OTP -> activates account & issues JWT
            r_ok = client.post(
                "/api/auth/register/verify-otp",
                json={"email": email, "email_otp": second_otp},
            )
            assert r_ok.status_code == 200, r_ok.text
            auth_data = r_ok.json()
            assert auth_data["user"]["email"] == email
            assert auth_data["user"]["email_verified"] is True
            assert auth_data["user"]["is_active"] is True

            # Reuse same OTP fails
            r_reuse = client.post(
                "/api/auth/register/verify-otp",
                json={"email": email, "email_otp": second_otp},
            )
            assert r_reuse.status_code == 400

            # Duplicate email registration rejected
            r_dup = client.post(
                "/api/auth/register/initiate",
                json={
                    "full_name": "Duplicate",
                    "email": email,
                    "password": password,
                    "confirm_password": password,
                },
            )
            assert r_dup.status_code == 409

            # Email + Password login succeeds
            r_pw_login = client.post("/api/auth/login", json={"email": email, "password": password})
            assert r_pw_login.status_code == 200

            # Email + OTP login succeeds
            r_login_send = client.post("/api/auth/login/email/send-otp", json={"email": email})
            assert r_login_send.status_code == 200, r_login_send.text
            login_otp = sent_emails[-1][1]
            r_login_ver = client.post(
                "/api/auth/login/email/verify-otp",
                json={"email": email, "otp": login_otp},
            )
            assert r_login_ver.status_code == 200, r_login_ver.text
            tok = r_login_ver.json()["access_token"]

            # Expired OTP check (for another resend test before logout)
            r_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"})
            assert r_me.status_code == 200
            assert r_me.json()["email"] == email

            r_out = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {tok}"})
            assert r_out.status_code == 200
            assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401
    finally:
        _cleanup_test_users(emails=[email])


def test_phone_only_registration_otp_activation_and_phone_login():
    run_id = uuid.uuid4().hex[:6]
    local_num = f"96{int(run_id, 16) % 100000000:08d}"
    e164_phone = f"+91{local_num}"
    password = "StrongPassword@2026"
    sent_sms = []

    def fake_send_sms(phone, otp_code, purpose, expiry_minutes):
        sent_sms.append((phone, otp_code, purpose, expiry_minutes))

    try:
        with patch("app.services.otp_service.send_otp_sms", side_effect=fake_send_sms):
            r_init = client.post(
                "/api/auth/register/initiate",
                json={
                    "full_name": "Phone Only User",
                    "country_code": "+91",
                    "phone_number": local_num,
                    "password": password,
                    "confirm_password": password,
                },
            )
            assert r_init.status_code == 200, r_init.text
            assert r_init.json()["verification_channels"] == ["sms"]
            assert len(sent_sms) == 1
            reg_otp = sent_sms[0][1]

            # Expired OTP rejected cleanly
            db = SessionLocal()
            try:
                ch = (
                    db.query(PhoneOtpChallenge)
                    .filter(PhoneOtpChallenge.target == e164_phone, PhoneOtpChallenge.purpose == "phone_registration")
                    .first()
                )
                assert ch is not None
                ch.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
                ch.last_sent_at = datetime.now(timezone.utc) - timedelta(seconds=90)
                db.commit()
            finally:
                db.close()

            r_exp = client.post(
                "/api/auth/register/verify-otp",
                json={"country_code": "+91", "phone_number": local_num, "phone_otp": reg_otp},
            )
            assert r_exp.status_code == 400
            assert "expired" in r_exp.json()["detail"].lower()

            # Resend and verify valid SMS OTP
            r_resend = client.post(
                "/api/auth/register/resend-otp",
                json={"country_code": "+91", "phone_number": local_num},
            )
            assert r_resend.status_code == 200
            fresh_otp = sent_sms[-1][1]

            r_ver = client.post(
                "/api/auth/register/verify-otp",
                json={"country_code": "+91", "phone_number": local_num, "phone_otp": fresh_otp},
            )
            assert r_ver.status_code == 200, r_ver.text
            data = r_ver.json()
            assert data["user"]["email"] is None
            assert data["user"]["phone_number"] == e164_phone
            assert data["user"]["phone_verified"] is True
            assert data["user"]["is_active"] is True

            # Verify /me + profile update work cleanly without email
            tok = data["access_token"]
            hdr = {"Authorization": f"Bearer {tok}"}
            r_prof = client.put("/api/auth/profile", headers=hdr, json={"full_name": "Updated Phone User"})
            assert r_prof.status_code == 200
            assert r_prof.json()["full_name"] == "Updated Phone User"

            # Verify duplicate active phone rejected
            r_dup = client.post(
                "/api/auth/register/initiate",
                json={
                    "full_name": "Another User",
                    "country_code": "+91",
                    "phone_number": local_num,
                    "password": password,
                    "confirm_password": password,
                },
            )
            assert r_dup.status_code == 409

            # Verified Phone + OTP Login succeeds
            r_login_send = client.post(
                "/api/auth/login/phone/send-otp",
                json={"country_code": "+91", "phone_number": local_num},
            )
            assert r_login_send.status_code == 200
            login_otp = sent_sms[-1][1]
            r_login_ver = client.post(
                "/api/auth/login/phone/verify-otp",
                json={"country_code": "+91", "phone_number": local_num, "otp": login_otp},
            )
            assert r_login_ver.status_code == 200
            assert r_login_ver.json()["user"]["phone_number"] == e164_phone
    finally:
        _cleanup_test_users(phones=[e164_phone])


def test_dual_email_and_phone_registration_and_all_login_methods():
    run_id = uuid.uuid4().hex[:6]
    email = f"both_{run_id}@fincrew.com"
    local_num = f"94{int(run_id, 16) % 100000000:08d}"
    e164_phone = f"+91{local_num}"
    password = "StrongPassword@2026"
    sent_emails = []
    sent_sms = []

    try:
        with patch(
            "app.services.otp_service.send_otp_email",
            side_effect=lambda *args: sent_emails.append(args),
        ), patch(
            "app.services.otp_service.send_otp_sms",
            side_effect=lambda *args: sent_sms.append(args),
        ):
            r_init = client.post(
                "/api/auth/register/initiate",
                json={
                    "full_name": "Dual Verified User",
                    "email": email,
                    "country_code": "+91",
                    "phone_number": local_num,
                    "password": password,
                    "confirm_password": password,
                },
            )
            assert r_init.status_code == 200, r_init.text
            assert set(r_init.json()["verification_channels"]) == {"email", "sms"}
            email_otp = sent_emails[-1][1]
            sms_otp = sent_sms[-1][1]

            # Must provide both codes
            r_partial = client.post(
                "/api/auth/register/verify-otp",
                json={
                    "email": email,
                    "country_code": "+91",
                    "phone_number": local_num,
                    "email_otp": email_otp,
                    "phone_otp": "000000" if sms_otp != "000000" else "999999",
                },
            )
            assert r_partial.status_code == 400

            # Account still inactive until phone is also verified
            db = SessionLocal()
            try:
                u = db.query(User).filter(User.email == email).first()
                assert u is not None
                assert u.email_verified is True
                assert u.phone_verified is False
                assert u.is_active is False
            finally:
                db.close()

            # Complete remaining phone verification -> activates account
            r_complete = client.post(
                "/api/auth/register/verify-otp",
                json={
                    "email": email,
                    "country_code": "+91",
                    "phone_number": local_num,
                    "phone_otp": sms_otp,
                },
            )
            assert r_complete.status_code == 200, r_complete.text
            user_data = r_complete.json()["user"]
            assert user_data["email_verified"] is True
            assert user_data["phone_verified"] is True
            assert user_data["is_active"] is True

            # Login via Password, Email OTP, and Phone OTP all work
            assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200

            assert client.post("/api/auth/login/email/send-otp", json={"email": email}).status_code == 200
            assert client.post(
                "/api/auth/login/email/verify-otp",
                json={"email": email, "otp": sent_emails[-1][1]},
            ).status_code == 200

            assert client.post(
                "/api/auth/login/phone/send-otp",
                json={"country_code": "+91", "phone_number": local_num},
            ).status_code == 200
            assert client.post(
                "/api/auth/login/phone/verify-otp",
                json={"country_code": "+91", "phone_number": local_num, "otp": sent_sms[-1][1]},
            ).status_code == 200
    finally:
        _cleanup_test_users(emails=[email], phones=[e164_phone])


def test_email_service_provider_guards():
    orig_provider = settings.EMAIL_PROVIDER
    orig_key = settings.EMAIL_API_KEY
    orig_from = settings.EMAIL_FROM
    try:
        settings.EMAIL_PROVIDER = "disabled"
        try:
            send_otp_email("u@example.com", "123456", "email_registration", 5)
            assert False, "Expected EmailProviderNotConfiguredError"
        except EmailProviderNotConfiguredError:
            pass

        settings.EMAIL_PROVIDER = "resend"
        settings.EMAIL_API_KEY = None
        settings.EMAIL_FROM = None
        try:
            send_otp_email("u@example.com", "123456", "email_registration", 5)
            assert False, "Expected EmailProviderNotConfiguredError"
        except EmailProviderNotConfiguredError:
            pass

        with patch("app.services.email_service.httpx.post") as mock_post:
            mock_post.return_value.status_code = 200
            settings.EMAIL_API_KEY = "re_unit_test_mock_token_987654"
            settings.EMAIL_FROM = "FinCrew <noreply@fincrew.app>"
            send_otp_email("u@example.com", "654321", "email_login", 5)
            assert mock_post.called
    finally:
        settings.EMAIL_PROVIDER = orig_provider
        settings.EMAIL_API_KEY = orig_key
        settings.EMAIL_FROM = orig_from


def test_password_reset_email_otp_flow():
    run_id = uuid.uuid4().hex[:6]
    email = f"pwdreset_{run_id}@fincrew.com"
    old_password = "OldPassword@2026"
    new_password = "NewPassword@2026"
    sent_emails = []

    def fake_send_email(recipient, otp_code, purpose, expiry_minutes=5):
        sent_emails.append((recipient, otp_code, purpose))

    _cleanup_test_users(emails=[email])
    try:
        with patch("app.services.otp_service.send_otp_email", side_effect=fake_send_email):
            # Register and activate an email-verified user
            r_init = client.post(
                "/api/auth/register/initiate",
                json={
                    "full_name": "Reset Tester",
                    "email": email,
                    "password": old_password,
                    "confirm_password": old_password,
                },
            )
            assert r_init.status_code == 200, r_init.text
            reg_otp = sent_emails[-1][1]
            r_verify = client.post(
                "/api/auth/register/verify-otp",
                json={"email": email, "email_otp": reg_otp},
            )
            assert r_verify.status_code == 200, r_verify.text

            # Nonexistent account is rejected cleanly
            r_missing = client.post(
                "/api/auth/password/forgot/send-otp",
                json={"email": f"missing_{run_id}@fincrew.com"},
            )
            assert r_missing.status_code == 404

            # Send password reset OTP
            r_send = client.post(
                "/api/auth/password/forgot/send-otp",
                json={"email": email},
            )
            assert r_send.status_code == 200, r_send.text
            reset_email, reset_otp, reset_purpose = sent_emails[-1]
            assert reset_email == email
            assert reset_purpose == "password_reset"

            # Mismatched passwords rejected
            r_mismatch = client.post(
                "/api/auth/password/forgot/reset",
                json={
                    "email": email,
                    "otp": reset_otp,
                    "new_password": new_password,
                    "confirm_password": "Different@2026",
                },
            )
            assert r_mismatch.status_code == 422

            # Wrong OTP rejected
            r_bad_otp = client.post(
                "/api/auth/password/forgot/reset",
                json={
                    "email": email,
                    "otp": "000000" if reset_otp != "000000" else "999999",
                    "new_password": new_password,
                    "confirm_password": new_password,
                },
            )
            assert r_bad_otp.status_code == 400

            # Valid OTP resets password
            r_reset = client.post(
                "/api/auth/password/forgot/reset",
                json={
                    "email": email,
                    "otp": reset_otp,
                    "new_password": new_password,
                    "confirm_password": new_password,
                },
            )
            assert r_reset.status_code == 200, r_reset.text

            # Old password fails, new password succeeds
            assert client.post("/api/auth/login", json={"email": email, "password": old_password}).status_code == 401
            assert client.post("/api/auth/login", json={"email": email, "password": new_password}).status_code == 200

            # Reused OTP rejected
            r_reuse = client.post(
                "/api/auth/password/forgot/reset",
                json={
                    "email": email,
                    "otp": reset_otp,
                    "new_password": "AnotherPassword@2026",
                    "confirm_password": "AnotherPassword@2026",
                },
            )
            assert r_reuse.status_code == 400
    finally:
        _cleanup_test_users(emails=[email])
