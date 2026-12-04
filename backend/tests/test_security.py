from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.security import create_access_token, decode_access_token, hash_password, verify_password


def test_password_hash_is_not_plaintext():
    hashed = hash_password("StrongPass123!")
    assert hashed != "StrongPass123!"
    assert verify_password("StrongPass123!", hashed)
    assert not verify_password("WrongPass123!", hashed)


def test_jwt_round_trip():
    token = create_access_token("user-123")
    assert decode_access_token(token) == "user-123"


def test_health_and_coop_headers():
    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
    assert res.headers.get("cross-origin-opener-policy") == "same-origin-allow-popups"


def test_cors_preflight_google_auth_both_origins():
    client = TestClient(app)
    for origin in ("http://127.0.0.1:5173", "http://localhost:5173"):
        res = client.options(
            "/api/auth/google",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-csrf-token",
            },
        )
        assert res.status_code == 200
        assert res.headers.get("access-control-allow-origin") == origin
        assert res.headers.get("access-control-allow-credentials") == "true"
        assert "POST" in res.headers.get("access-control-allow-methods", "")


def test_cors_headers_preserved_on_csrf_403_error():
    client = TestClient(app)
    client.cookies.set("access_token", create_access_token("some-user"))
    res = client.post(
        "/api/watchlist",
        json={"ticker": "AAPL", "market": "NASDAQ"},
        headers={"Origin": "http://127.0.0.1:5173"},
    )
    assert res.status_code == 403
    assert res.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    assert res.headers.get("access-control-allow-credentials") == "true"


def test_auth_me_and_email_password_flow():
    app.dependency_overrides.clear()
    client = TestClient(app)

    # Unauthenticated /api/auth/me -> 401
    assert client.get("/api/auth/me").status_code == 401

    email = "auth.regression.check@example.com"
    pw = "StrongAuth@2026"
    reg = client.post(
        "/api/auth/register",
        json={"full_name": "Auth Checker", "email": email, "password": pw, "confirm_password": pw},
    )
    if reg.status_code == 409:
        reg = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert reg.status_code in (200, 201)
    assert reg.cookies.get("access_token")
    assert reg.cookies.get("csrf_token")

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == email

    # Logout requires CSRF token
    csrf = reg.cookies.get("csrf_token")
    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
    assert client.get("/api/auth/me").status_code == 401


@patch("app.routers.auth.id_token.verify_oauth2_token")
def test_google_auth_endpoint_with_cors_origin(mock_verify, monkeypatch):
    app.dependency_overrides.clear()
    monkeypatch.setattr(settings, "google_client_id", "test-client-id.apps.googleusercontent.com")
    mock_verify.return_value = {
        "email": "google.oauth.tester@example.com",
        "email_verified": True,
        "sub": "google-sub-999111",
        "name": "Google OAuth Tester",
        "aud": "test-client-id.apps.googleusercontent.com",
    }

    client = TestClient(app)
    res = client.post(
        "/api/auth/google",
        json={"credential": "x" * 32},
        headers={"Origin": "http://127.0.0.1:5173"},
    )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    assert res.headers.get("access-control-allow-credentials") == "true"
    assert res.json()["email"] == "google.oauth.tester@example.com"
    assert res.cookies.get("access_token")
    assert res.cookies.get("csrf_token")

    # Invalid Google token returns 401 cleanly (still with CORS header!)
    mock_verify.side_effect = ValueError("Invalid token")
    bad = client.post(
        "/api/auth/google",
        json={"credential": "y" * 32},
        headers={"Origin": "http://127.0.0.1:5173"},
    )
    assert bad.status_code == 401
    assert bad.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
