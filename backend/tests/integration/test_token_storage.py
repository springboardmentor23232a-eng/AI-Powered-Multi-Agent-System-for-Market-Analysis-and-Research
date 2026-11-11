import pytest
from app.core.config import settings
from starlette.testclient import TestClient


def register_user(client, email="cookie_user@example.com", password="Password123!"):
    return client.post("/auth/register", json={
        "full_name": "Cookie User",
        "email": email,
        "password": password,
        "confirm_password": password,
    })


def test_auth_cookie_flags_development(file_client):
    """Test 1: Cookie flags in development (HttpOnly on access_token, not on csrf_token, SameSite=Lax, Secure=False)."""
    settings.environment = "development"
    register_user(file_client, "cookie_dev@example.com")
    res = file_client.post("/auth/login", json={"email": "cookie_dev@example.com", "password": "Password123!"})
    assert res.status_code == 200

    # Check cookies
    cookies = res.cookies
    assert "access_token" in cookies
    assert "csrf_token" in cookies

    # Inspect Set-Cookie headers for exact flags
    set_cookie_headers = res.headers.get_list("set-cookie")
    access_cookie_header = next(h for h in set_cookie_headers if h.startswith("access_token="))
    csrf_cookie_header = next(h for h in set_cookie_headers if h.startswith("csrf_token="))

    # access_token must be HttpOnly
    assert "httponly" in access_cookie_header.lower()
    assert "samesite=lax" in access_cookie_header.lower()
    # In development, Secure must NOT be set
    assert "secure" not in access_cookie_header.lower()

    # csrf_token must NOT be HttpOnly (frontend needs to read it)
    assert "httponly" not in csrf_cookie_header.lower()
    assert "samesite=lax" in csrf_cookie_header.lower()
    assert "secure" not in csrf_cookie_header.lower()


def test_auth_cookie_flags_secure_only_in_production(file_client):
    """Test 2: In production environment, Secure flag MUST be enabled on both cookies."""
    register_user(file_client, "cookie_prod@example.com")
    orig_env = settings.environment
    try:
        settings.environment = "production"
        assert settings.is_production is True

        res = file_client.post("/auth/login", json={
            "email": "cookie_prod@example.com",
            "password": "Password123!",
        })
        assert res.status_code == 200

        set_cookie_headers = res.headers.get_list("set-cookie")
        access_header = next(h for h in set_cookie_headers if h.startswith("access_token="))
        csrf_header = next(h for h in set_cookie_headers if h.startswith("csrf_token="))

        assert "secure" in access_header.lower()
        assert "secure" in csrf_header.lower()
    finally:
        settings.environment = orig_env


def test_csrf_rejection_and_success_on_cookie_authentication(file_client):
    """Test 3: Cookie-authenticated mutating requests require double-submit X-CSRF-Token header."""
    settings.environment = "development"
    register_user(file_client, "cookie_csrf@example.com")
    login_res = file_client.post("/auth/login", json={
        "email": "cookie_csrf@example.com",
        "password": "Password123!",
    })
    assert login_res.status_code == 200
    access_token = login_res.cookies["access_token"]
    csrf_token = login_res.cookies["csrf_token"]

    # Safe GET method works without CSRF header using cookie
    file_client.cookies.set("access_token", access_token)
    file_client.cookies.set("csrf_token", csrf_token)
    me_res = file_client.get("/auth/me")
    assert me_res.status_code == 200

    # Mutating POST request without X-CSRF-Token header is rejected (403 Forbidden)
    post_no_csrf = file_client.post("/watchlist", json={"ticker": "TCS"})
    assert post_no_csrf.status_code == 403
    assert "CSRF" in post_no_csrf.json()["detail"]

    # Mutating POST request with mismatched X-CSRF-Token header is rejected (403 Forbidden)
    post_bad_csrf = file_client.post("/watchlist", json={"ticker": "TCS"}, headers={"X-CSRF-Token": "wrong-token"})
    assert post_bad_csrf.status_code == 403

    # Mutating POST request with matching X-CSRF-Token header succeeds (201 Created)
    post_good_csrf = file_client.post("/watchlist", json={"ticker": "TCS"}, headers={"X-CSRF-Token": csrf_token})
    assert post_good_csrf.status_code == 201
    assert post_good_csrf.json()["ticker"] == "TCS"


def test_logout_clears_cookies(file_client):
    """Test 4: Logout endpoint deletes access_token and csrf_token cookies."""
    logout_res = file_client.post("/auth/logout")
    assert logout_res.status_code == 200

    set_cookies = logout_res.headers.get_list("set-cookie")
    access_deleted = any("access_token=" in h and ('max-age=0' in h.lower() or 'expires=' in h.lower()) for h in set_cookies)
    csrf_deleted = any("csrf_token=" in h and ('max-age=0' in h.lower() or 'expires=' in h.lower()) for h in set_cookies)
    assert access_deleted, f"access_token cookie not cleared: {set_cookies}"
    assert csrf_deleted, f"csrf_token cookie not cleared: {set_cookies}"


def test_bearer_fallback_works_without_cookies_or_csrf(file_client):
    """Test 5: Bearer token in Authorization header continues working for tests and Postman without CSRF."""
    file_client.cookies.clear()
    reg = register_user(file_client, "bearer_user@example.com")
    token = reg.json()["access_token"]
    file_client.cookies.clear()  # Ensure no cookies sent

    # Mutating POST with Bearer token succeeds without CSRF header
    bearer_post = file_client.post(
        "/watchlist",
        json={"ticker": "INFY"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert bearer_post.status_code == 201
    assert bearer_post.json()["ticker"] == "INFY"
