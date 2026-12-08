def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_register_login_and_protected_route(client):
    r = client.post("/auth/register", json={"email": "a@b.com", "password": "password123"})
    assert r.status_code == 201
    assert client.post("/auth/register", json={"email": "A@b.com", "password": "password123"}).status_code == 409

    token = client.post("/auth/login", json={"email": "a@b.com", "password": "password123"}).json()["access_token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == "a@b.com"


def test_bad_credentials_and_missing_token(client):
    client.post("/auth/register", json={"email": "a@b.com", "password": "password123"})
    assert client.post("/auth/login", json={"email": "a@b.com", "password": "wrong-password"}).status_code == 401
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_registration_full_name_and_password_confirmation(client):
    # Password mismatch
    mismatch = client.post("/auth/register", json={
        "full_name": "Test Analyst",
        "email": "analyst@veritas.com",
        "password": "Password123!",
        "confirm_password": "DifferentPassword!"
    })
    assert mismatch.status_code == 422

    # Successful registration with full name and matching password
    success = client.post("/auth/register", json={
        "full_name": "Test Analyst",
        "email": "analyst@veritas.com",
        "password": "Password123!",
        "confirm_password": "Password123!"
    })
    assert success.status_code == 201
    token = success.json()["access_token"]

    # Verify full name returned in /auth/me
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["full_name"] == "Test Analyst"
    assert me.json()["email"] == "analyst@veritas.com"


def test_password_hashing_argon2id():
    """Verify that password hashing uses Argon2id with compliant parameters."""
    from app.core.security import hash_password, verify_password

    h = hash_password("SecurePassword123!")
    assert h.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
    assert verify_password("SecurePassword123!", h) is True
    assert verify_password("WrongPassword!", h) is False


def test_jwt_payload_cleanliness():
    """Verify that JWT tokens contain only sub and exp claims, with no secrets or passwords."""
    import jwt
    from app.core.security import create_access_token

    test_sub = "123e4567-e89b-12d3-a456-426614174000"
    token = create_access_token(test_sub)
    payload = jwt.decode(token, options={"verify_signature": False})

    assert set(payload.keys()) == {"sub", "exp"}
    assert payload["sub"] == test_sub
    assert isinstance(payload["exp"], int)


def test_google_auth_endpoint_config_guard_and_flow(client, monkeypatch):
    from app.core.config import settings

    # 1. When google_client_id is empty, returns HTTP 501 Not Implemented with clear explanation
    monkeypatch.setattr(settings, "google_client_id", "")
    r = client.post("/auth/google", json={"id_token": "dummy_token"})
    assert r.status_code == 501
    assert "Google Sign-In is not configured" in r.json()["detail"]

    # 2. When configured but credential missing, returns HTTP 400 Bad Request
    monkeypatch.setattr(settings, "google_client_id", "test-client-id-123.apps.googleusercontent.com")
    r_empty = client.post("/auth/google", json={})
    assert r_empty.status_code == 400

    # 3. Forged token is rejected with 401; verified token + server nonce authenticates user
    nonce_resp = client.post("/auth/google/nonce")
    assert nonce_resp.status_code == 200
    nonce = nonce_resp.json()["nonce"]

    r_forged = client.post("/auth/google", json={"id_token": "forged_token", "nonce": nonce})
    assert r_forged.status_code == 401

    monkeypatch.setattr(
        "google.oauth2.id_token.verify_oauth2_token",
        lambda token, req, audience=None: {
            "iss": "https://accounts.google.com",
            "aud": audience,
            "email": "verified.analyst@example.com",
            "email_verified": True,
            "name": "Verified Analyst",
            "nonce": nonce2,
        },
    )
    nonce2 = client.post("/auth/google/nonce").json()["nonce"]
    r_success = client.post("/auth/google", json={"id_token": "valid_google_token", "nonce": nonce2})
    assert r_success.status_code == 200
    assert "access_token" in r_success.cookies or "access_token" in r_success.json()
