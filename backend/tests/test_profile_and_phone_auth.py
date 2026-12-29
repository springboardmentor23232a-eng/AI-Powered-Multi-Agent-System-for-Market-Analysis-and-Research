import io
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.config import settings
from app.database import SessionLocal
from app.models.phone_otp import PhoneOtpChallenge
from app.models.user import User
from app.main import app

client = TestClient(app)


def _create_verified_test_user(suffix: str, password: str = "StrongTest@2026"):
    email = f"prof_test_{suffix}@fincrew.com"
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": f"Profile Tester {suffix}",
            "email": email,
            "password": password,
            "confirm_password": password,
        },
    )
    assert res.status_code == 201, res.text
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    data = login.json()
    return data["user"], data["access_token"], email


def test_profile_update_avatars_upload_and_isolation(tmp_path):
    run_id = uuid.uuid4().hex[:6]
    orig_upload_dir = settings.AVATAR_UPLOAD_DIR
    settings.AVATAR_UPLOAD_DIR = str(tmp_path)
    created_emails = []

    try:
        user_a, tok_a, email_a = _create_verified_test_user(f"a_{run_id}")
        user_b, tok_b, email_b = _create_verified_test_user(f"b_{run_id}")
        created_emails.extend([email_a, email_b])
        hdr_a = {"Authorization": f"Bearer {tok_a}"}
        hdr_b = {"Authorization": f"Bearer {tok_b}"}

        assert user_a["country_code"] == "+91"
        assert user_a["phone_verified"] is False
        assert user_a["email_verified"] is True
        assert user_a["avatar_type"] == "initials"

        # 1. Update full name & default preset avatar, verify persistence via /me
        r_upd = client.put(
            "/api/auth/profile",
            headers=hdr_a,
            json={"full_name": "Ananya Sharma", "avatar_type": "preset", "avatar_url": "avatar-04"},
        )
        assert r_upd.status_code == 200, r_upd.text
        assert r_upd.json()["full_name"] == "Ananya Sharma"
        assert r_upd.json()["avatar_type"] == "preset"
        assert r_upd.json()["avatar_url"] == "avatar-04"
        assert r_upd.json()["profile_completion"] == 60  # name + verified email + avatar

        r_me = client.get("/api/auth/me", headers=hdr_a)
        assert r_me.status_code == 200
        assert r_me.json()["full_name"] == "Ananya Sharma"
        assert r_me.json()["avatar_url"] == "avatar-04"

        # Email change rejected without current password
        r_bad_email = client.put(
            "/api/auth/profile",
            headers=hdr_a,
            json={"email": f"changed_{run_id}@fincrew.com"},
        )
        assert r_bad_email.status_code == 400

        # 2. Upload invalid file (spoofed PNG header) rejected
        r_bad_img = client.post(
            "/api/auth/profile/avatar",
            headers=hdr_a,
            files={"file": ("hack.png", b"not-a-real-png-binary", "image/png")},
        )
        assert r_bad_img.status_code == 400

        # Upload oversized file (> 2MB) rejected
        big_png = b"\x89PNG\r\n\x1a\n" + b"0" * (2 * 1024 * 1024 + 32)
        r_big = client.post(
            "/api/auth/profile/avatar",
            headers=hdr_a,
            files={"file": ("huge.png", big_png, "image/png")},
        )
        assert r_big.status_code == 400

        # 3. Valid PNG upload persists on disk (not DB blob) and enforces user isolation
        valid_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
        r_up = client.post(
            "/api/auth/profile/avatar",
            headers=hdr_a,
            files={"file": ("photo.png", valid_png, "image/png")},
        )
        assert r_up.status_code == 200, r_up.text
        avatar_url = r_up.json()["avatar_url"]
        assert avatar_url.startswith("/api/auth/profile/avatar/")
        assert r_up.json()["avatar_type"] == "uploaded"

        # Owner can fetch private avatar
        assert client.get(avatar_url, headers=hdr_a).status_code == 200
        # Unauthenticated or another user is blocked
        assert client.get(avatar_url).status_code in (401, 403)
        assert client.get(avatar_url, headers=hdr_b).status_code == 403

        # 4. Delete uploaded avatar cleans disk file and resets to initials
        r_del = client.delete("/api/auth/profile/avatar", headers=hdr_a)
        assert r_del.status_code == 200
        assert r_del.json()["avatar_type"] == "initials"
        assert r_del.json()["avatar_url"] is None
        assert list(Path(tmp_path).glob("*")) == []

        # 5. Optional professional profile fields save, clear, isolate across users, and persist after login
        r_prof = client.put(
            "/api/auth/profile",
            headers=hdr_a,
            json={
                "professional_title": "Lead Equity Analyst",
                "organization": "Crestline Advisory",
                "location": "Bengaluru, India",
                "bio": "Focusing on Indian financials and AI infrastructure.",
                "interests": ["Equity Research", "Banking & Finance", "AI / ML"],
                "default_market": "IN",
            },
        )
        assert r_prof.status_code == 200, r_prof.text
        prof_data = r_prof.json()
        assert prof_data["professional_title"] == "Lead Equity Analyst"
        assert prof_data["organization"] == "Crestline Advisory"
        assert prof_data["location"] == "Bengaluru, India"
        assert prof_data["bio"] == "Focusing on Indian financials and AI infrastructure."
        assert prof_data["interests"] == ["Equity Research", "Banking & Finance", "AI / ML"]
        assert prof_data["default_market"] == "IN"

        # Confirm persisted after fresh login and isolated from user_b
        r_relogin = client.post("/api/auth/login", json={"email": email_a, "password": "StrongTest@2026"})
        assert r_relogin.status_code == 200
        relogin_user = r_relogin.json()["user"]
        assert relogin_user["professional_title"] == "Lead Equity Analyst"
        assert relogin_user["interests"] == ["Equity Research", "Banking & Finance", "AI / ML"]
        assert relogin_user["default_market"] == "IN"

        me_b = client.get("/api/auth/me", headers=hdr_b).json()
        assert me_b["professional_title"] is None
        assert me_b["organization"] is None

        # Clearing optional fields persists cleanly
        r_clear = client.put(
            "/api/auth/profile",
            headers=hdr_a,
            json={"bio": "", "interests": []},
        )
        assert r_clear.status_code == 200
        assert r_clear.json()["bio"] is None
        assert r_clear.json()["interests"] == []
    finally:
        settings.AVATAR_UPLOAD_DIR = orig_upload_dir
        db = SessionLocal()
        try:
            for em in created_emails:
                db.execute(text("DELETE FROM users WHERE email = :e"), {"e": em})
            db.commit()
        finally:
            db.close()


def test_phone_otp_verification_login_and_security_controls():
    run_id = uuid.uuid4().hex[:6]
    digits_1 = f"98{abs(hash(run_id)) % 100000000:08d}"
    digits_unreg = f"97{abs(hash('u' + run_id)) % 100000000:08d}"
    created_emails = []

    try:
        user_a, tok_a, email_a = _create_verified_test_user(f"p1_{run_id}")
        user_b, tok_b, email_b = _create_verified_test_user(f"p2_{run_id}")
        created_emails.extend([email_a, email_b])
        hdr_a = {"Authorization": f"Bearer {tok_a}"}
        hdr_b = {"Authorization": f"Bearer {tok_b}"}

        # 1. Fail safely when SMS_PROVIDER=disabled (no fake OTP returned)
        orig_provider = settings.SMS_PROVIDER
        settings.SMS_PROVIDER = "disabled"
        try:
            r_unconf = client.post(
                "/api/auth/phone/send-otp",
                headers=hdr_a,
                json={"country_code": "+91", "phone_number": digits_1},
            )
            assert r_unconf.status_code == 503
        finally:
            settings.SMS_PROVIDER = orig_provider

        # 2. Cannot log in with unregistered or unverified phone number
        assert (
            client.post(
                "/api/auth/login/phone/send-otp",
                json={"country_code": "+91", "phone_number": digits_unreg},
            ).status_code
            == 404
        )
        # Save phone without verifying -> still cannot log in!
        r_save_unverified = client.put(
            "/api/auth/profile",
            headers=hdr_a,
            json={"country_code": "+91", "phone_number": digits_1},
        )
        assert r_save_unverified.status_code == 200
        assert r_save_unverified.json()["phone_verified"] is False
        assert (
            client.post(
                "/api/auth/login/phone/send-otp",
                json={"country_code": "+91", "phone_number": digits_1},
            ).status_code
            == 404
        )

        # Duplicate phone rejected for User B
        r_dup = client.put(
            "/api/auth/profile",
            headers=hdr_b,
            json={"country_code": "+91", "phone_number": digits_1},
        )
        assert r_dup.status_code == 409

        # 3. Verify phone via injected test SMS dispatcher (checking hashed OTP storage)
        captured = []

        def fake_sms_sender(phone, otp, purpose, expiry_min):
            captured.append((phone, otp, purpose))

        with patch("app.services.otp_service.send_otp_sms", side_effect=fake_sms_sender):
            r_send = client.post(
                "/api/auth/phone/send-otp",
                headers=hdr_a,
                json={"country_code": "+91", "phone_number": digits_1},
            )
            assert r_send.status_code == 200, r_send.text
            assert len(captured) == 1
            sent_phone, sent_otp, _ = captured[0]

            # Plaintext OTP must NEVER appear in response or database!
            assert sent_otp not in r_send.text
            db = SessionLocal()
            try:
                ch = (
                    db.query(PhoneOtpChallenge)
                    .filter(PhoneOtpChallenge.phone_number == sent_phone)
                    .order_by(PhoneOtpChallenge.created_at.desc())
                    .first()
                )
                assert ch is not None
                assert ch.otp_hash != sent_otp
                assert len(ch.otp_hash) == 64
            finally:
                db.close()

            # Resend cooldown enforced immediately
            r_cool = client.post(
                "/api/auth/phone/send-otp",
                headers=hdr_a,
                json={"country_code": "+91", "phone_number": digits_1},
            )
            assert r_cool.status_code == 429

            # Wrong OTP rejected cleanly without verifying
            r_wrong = client.post(
                "/api/auth/phone/verify-otp",
                headers=hdr_a,
                json={"country_code": "+91", "phone_number": digits_1, "otp": "000000" if sent_otp != "000000" else "999999"},
            )
            assert r_wrong.status_code == 400

            # Correct OTP verifies phone
            r_ok = client.post(
                "/api/auth/phone/verify-otp",
                headers=hdr_a,
                json={"country_code": "+91", "phone_number": digits_1, "otp": sent_otp},
            )
            assert r_ok.status_code == 200, r_ok.text
            assert r_ok.json()["phone_verified"] is True
            assert r_ok.json()["phone_number"] == f"+91{digits_1}"

            # 4. Phone Number Login flow with verified phone
            captured.clear()
            r_lsend = client.post(
                "/api/auth/login/phone/send-otp",
                json={"country_code": "+91", "phone_number": digits_1},
            )
            assert r_lsend.status_code == 200, r_lsend.text
            _, login_otp, _ = captured[0]

            r_lver = client.post(
                "/api/auth/login/phone/verify-otp",
                json={"country_code": "+91", "phone_number": digits_1, "otp": login_otp},
            )
            assert r_lver.status_code == 200, r_lver.text
            jwt_tok = r_lver.json()["access_token"]
            assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {jwt_tok}"}).status_code == 200

            # 5. Expired OTP rejected & attempt limit / hourly rate limit enforced
            orig_cooldown = settings.OTP_RESEND_COOLDOWN_SECONDS
            settings.OTP_RESEND_COOLDOWN_SECONDS = 10
            try:
                db = SessionLocal()
                try:
                    # Backdate previous challenge past cooldown & test expired OTP
                    db.query(PhoneOtpChallenge).filter(
                        PhoneOtpChallenge.phone_number == f"+91{digits_1}"
                    ).update(
                        {
                            "last_sent_at": datetime.now(timezone.utc) - timedelta(seconds=120),
                            "consumed_at": datetime.now(timezone.utc),
                        }
                    )
                    db.commit()
                finally:
                    db.close()

                captured.clear()
                r_exp_send = client.post(
                    "/api/auth/login/phone/send-otp",
                    json={"country_code": "+91", "phone_number": digits_1},
                )
                assert r_exp_send.status_code == 200
                _, exp_otp, _ = captured[0]

                db = SessionLocal()
                try:
                    latest = (
                        db.query(PhoneOtpChallenge)
                        .filter(
                            PhoneOtpChallenge.phone_number == f"+91{digits_1}",
                            PhoneOtpChallenge.consumed_at.is_(None),
                        )
                        .first()
                    )
                    latest.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
                    db.commit()
                finally:
                    db.close()

                r_exp_ver = client.post(
                    "/api/auth/login/phone/verify-otp",
                    json={"country_code": "+91", "phone_number": digits_1, "otp": exp_otp},
                )
                assert r_exp_ver.status_code == 400
                assert "expired" in r_exp_ver.json()["detail"].lower()

                # 6. Attempt limit & hourly rate limit checks
                orig_max_att = settings.OTP_MAX_ATTEMPTS
                orig_rate = settings.OTP_RATE_LIMIT_PER_HOUR
                settings.OTP_MAX_ATTEMPTS = 2
                settings.OTP_RATE_LIMIT_PER_HOUR = 3
                try:
                    db = SessionLocal()
                    try:
                        db.query(PhoneOtpChallenge).filter(
                            PhoneOtpChallenge.phone_number == f"+91{digits_1}"
                        ).update({"last_sent_at": datetime.now(timezone.utc) - timedelta(seconds=120)})
                        db.commit()
                    finally:
                        db.close()

                    captured.clear()
                    r_att_send = client.post(
                        "/api/auth/login/phone/send-otp",
                        json={"country_code": "+91", "phone_number": digits_1},
                    )
                    assert r_att_send.status_code == 200
                    _, valid_code, _ = captured[0]
                    wrong_code = "111111" if valid_code != "111111" else "222222"

                    assert client.post(
                        "/api/auth/login/phone/verify-otp",
                        json={"country_code": "+91", "phone_number": digits_1, "otp": wrong_code},
                    ).status_code == 400
                    # Second wrong attempt hits OTP_MAX_ATTEMPTS=2 -> 429 lockout
                    assert client.post(
                        "/api/auth/login/phone/verify-otp",
                        json={"country_code": "+91", "phone_number": digits_1, "otp": wrong_code},
                    ).status_code == 429

                    # Hourly rate limit reached -> 429
                    r_rl = client.post(
                        "/api/auth/login/phone/send-otp",
                        json={"country_code": "+91", "phone_number": digits_1},
                    )
                    assert r_rl.status_code == 429
                finally:
                    settings.OTP_MAX_ATTEMPTS = orig_max_att
                    settings.OTP_RATE_LIMIT_PER_HOUR = orig_rate
            finally:
                settings.OTP_RESEND_COOLDOWN_SECONDS = orig_cooldown

    finally:
        db = SessionLocal()
        try:
            for em in created_emails:
                db.execute(text("DELETE FROM users WHERE email = :e"), {"e": em})
            db.commit()
        finally:
            db.close()
