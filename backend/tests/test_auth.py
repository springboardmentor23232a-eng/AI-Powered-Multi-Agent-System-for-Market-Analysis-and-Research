from datetime import datetime, timedelta, timezone

import jwt
from sqlalchemy import select

from app.config import get_settings
from app.models import User
from app.security import ACCESS_COOKIE, CSRF_COOKIE
from tests.conftest import csrf, login, register


def test_register_success_hashes_password(client, db_session):
    r = register(client)
    assert r.status_code == 201
    assert r.json()["message"].startswith("Registration successful")
    user = db_session.scalar(select(User).where(User.email == "alice@example.com"))
    assert user.password_hash != "Password123"
    assert user.password_hash.startswith("$2")  # bcrypt


def test_register_normalises_email_and_rejects_duplicate(client):
    assert register(client, email="Bob@Example.com").status_code == 201
    r = register(client, email="bob@example.com")
    assert r.status_code == 409


def test_register_validation(client):
    assert register(client, password="short1").status_code == 422
    assert register(client, password="onlyletters").status_code == 422
    r = client.post(
        "/api/auth/register",
        json={"full_name": "A B", "email": "x@example.com", "password": "Password123", "confirm_password": "Password124"},
    )
    assert r.status_code == 422
    assert register(client, email="not-an-email").status_code == 422


def test_login_sets_secure_cookies(client):
    register(client)
    r = login(client)
    assert r.status_code == 200
    set_cookie = r.headers.get_list("set-cookie")
    access = next(c for c in set_cookie if c.startswith(f"{ACCESS_COOKIE}="))
    assert "HttpOnly" in access
    assert "access_token" not in r.json()  # token never exposed to JavaScript
    assert client.cookies.get(CSRF_COOKIE)


def test_login_wrong_password_and_unknown_email(client):
    register(client)
    assert login(client, password="Wrong12345").status_code == 401
    r = login(client, email="nobody@example.com")
    assert r.status_code == 401
    assert r.json()["detail"] == "Incorrect email or password"


def test_me_requires_auth(client):
    assert client.get("/api/auth/me").status_code == 401
    register(client)
    login(client)
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"
    assert "password_hash" not in me.json()


def test_token_contains_only_id_and_timing(client):
    register(client)
    login(client)
    payload = jwt.decode(client.cookies.get(ACCESS_COOKIE), options={"verify_signature": False})
    assert set(payload) == {"sub", "iat", "exp", "type"}


def test_expired_and_tampered_tokens_rejected(client):
    register(client)
    login(client)
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expired = jwt.encode(
        {"sub": "1", "iat": now - timedelta(hours=2), "exp": now - timedelta(hours=1), "type": "access"},
        settings.jwt_secret_key,
        algorithm="HS256",
    )
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401
    forged = jwt.encode({"sub": "1", "iat": now, "exp": now + timedelta(hours=1), "type": "access"}, "wrong-key-wrong-key-wrong-key-123", algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_bearer_header_works(client):
    register(client)
    login(client)
    token = client.cookies.get(ACCESS_COOKIE)
    client.cookies.clear()
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_csrf_required_for_cookie_writes(auth_client):
    body = {"market": "NSE", "analysis_period": "5Y"}
    assert auth_client.put("/api/preferences", json=body).status_code == 403
    assert auth_client.put("/api/preferences", json=body, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert auth_client.put("/api/preferences", json=body, headers=csrf(auth_client)).status_code == 200


def test_logout_clears_session(auth_client):
    assert auth_client.post("/api/auth/logout").status_code == 204
    assert auth_client.get("/api/auth/me").status_code == 401
