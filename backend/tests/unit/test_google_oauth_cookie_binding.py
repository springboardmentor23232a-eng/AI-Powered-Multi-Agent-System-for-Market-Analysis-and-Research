"""Isolated tests for Google OAuth browser nonce-cookie binding.

These complement the comprehensive test_google_oauth_rejects_forged_and_invalid_tokens
by testing cookie presence/mismatch/match scenarios in isolation, each with a fresh nonce.
"""
import time

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from google.auth.transport import Response as GoogleTransportResponse

from app.core.config import settings

CLIENT_ID = "real-client-id-123.apps.googleusercontent.com"


def _rsa_keypair():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _sign(priv, payload: dict, kid: str = "k1") -> str:
    return jwt.encode(payload, priv, algorithm="RS256", headers={"kid": kid})


def _mock_google_certs(monkeypatch, pub_key, kid: str = "k1"):
    import json
    from jwt.algorithms import RSAAlgorithm

    jwk_dict = json.loads(RSAAlgorithm.to_jwk(pub_key))
    jwk_dict["kid"] = kid
    jwk_dict["alg"] = "RS256"
    jwk_dict["use"] = "sig"
    body = json.dumps({"keys": [jwk_dict]}).encode("utf-8")

    class _Resp(GoogleTransportResponse):
        def __init__(self):
            self._status = 200
            self._headers = {"content-type": "application/json", "cache-control": "max-age=60"}
            self._data = body

        @property
        def status(self):
            return self._status

        @property
        def headers(self):
            return self._headers

        @property
        def data(self):
            return self._data

    def fake_request(self, url, method="GET", body=None, headers=None, timeout=None, **kwargs):
        return _Resp()

    monkeypatch.setattr("google.auth.transport.requests.Request.__call__", fake_request)


def _setup(monkeypatch):
    priv, pub = _rsa_keypair()
    _mock_google_certs(monkeypatch, pub)
    monkeypatch.setattr(settings, "google_client_id", CLIENT_ID)
    monkeypatch.setattr(settings, "auth_attempts_per_minute", 100)
    return priv


def _valid_payload(nonce_val: str):
    now = int(time.time())
    return {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "99999",
        "email": "cookie-test@example.com",
        "email_verified": True,
        "name": "Cookie Tester",
        "iat": now - 60,
        "exp": now + 3600,
        "nonce": nonce_val,
    }


def test_google_oauth_rejects_missing_cookie(client, monkeypatch):
    """POST /auth/google returns 401 when google_oauth_nonce cookie is absent."""
    priv = _setup(monkeypatch)
    # Mint a nonce (sets cookie on client), then clear the cookie before login
    r = client.post("/auth/google/nonce")
    nonce = r.json()["nonce"]
    client.cookies.delete("google_oauth_nonce")

    tok = _sign(priv, _valid_payload(nonce))
    resp = client.post("/auth/google", json={"id_token": tok, "nonce": nonce})
    assert resp.status_code == 401
    assert "cookie" in resp.json()["detail"].lower()


def test_google_oauth_rejects_mismatched_cookie(client, monkeypatch):
    """POST /auth/google returns 401 when cookie value differs from body nonce."""
    priv = _setup(monkeypatch)
    # Mint a nonce (sets cookie), then clear and replace the cookie with a wrong value
    r = client.post("/auth/google/nonce")
    nonce = r.json()["nonce"]
    client.cookies.clear()
    client.cookies.set("google_oauth_nonce", "tampered-cookie-value")

    tok = _sign(priv, _valid_payload(nonce))
    resp = client.post("/auth/google", json={"id_token": tok, "nonce": nonce})
    assert resp.status_code == 401
    assert "binding" in resp.json()["detail"].lower()


def test_google_oauth_accepts_correct_cookie(client, monkeypatch):
    """POST /auth/google succeeds when cookie matches body nonce and token is valid."""
    priv = _setup(monkeypatch)
    r = client.post("/auth/google/nonce")
    nonce = r.json()["nonce"]
    # Cookie is set automatically by _mint_nonce response

    tok = _sign(priv, _valid_payload(nonce))
    resp = client.post("/auth/google", json={"id_token": tok, "nonce": nonce})
    assert resp.status_code == 200
    assert "access_token" in resp.cookies


def test_google_oauth_replay_after_success_rejected(client, monkeypatch):
    """Replaying the same nonce and token after a successful login returns 401."""
    priv = _setup(monkeypatch)
    r = client.post("/auth/google/nonce")
    nonce = r.json()["nonce"]

    tok = _sign(priv, _valid_payload(nonce))
    first = client.post("/auth/google", json={"id_token": tok, "nonce": nonce})
    assert first.status_code == 200

    # Cookie was deleted by the first successful request; replay must fail
    replay = client.post("/auth/google", json={"id_token": tok, "nonce": nonce})
    assert replay.status_code == 401


def test_google_oauth_cross_attempt_cookie_substitution(client, monkeypatch):
    """Using attempt A's nonce with attempt B's cookie is rejected."""
    priv = _setup(monkeypatch)

    # Mint nonce A
    r_a = client.post("/auth/google/nonce")
    nonce_a = r_a.json()["nonce"]

    # Mint nonce B (overwrites cookie with nonce_b)
    r_b = client.post("/auth/google/nonce")
    nonce_b = r_b.json()["nonce"]

    # Try to use nonce_a (body) with cookie=nonce_b
    tok_a = _sign(priv, _valid_payload(nonce_a))
    resp = client.post("/auth/google", json={"id_token": tok_a, "nonce": nonce_a})
    assert resp.status_code == 401
