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


def test_google_oauth_rejects_forged_and_invalid_tokens(client, monkeypatch):
    priv, pub = _rsa_keypair()
    other_priv, _ = _rsa_keypair()
    _mock_google_certs(monkeypatch, pub)
    monkeypatch.setattr(settings, "google_client_id", CLIENT_ID)
    monkeypatch.setattr(settings, "auth_attempts_per_minute", 100)

    now = int(time.time())

    def _mint_nonce():
        r = client.post("/auth/google/nonce")
        assert r.status_code == 200
        return r.json()["nonce"]

    def _payload(nonce_val: str, **overrides):
        p = {
            "iss": "https://accounts.google.com",
            "aud": CLIENT_ID,
            "sub": "12345",
            "email": "user@example.com",
            "email_verified": True,
            "name": "Test User",
            "iat": now - 60,
            "exp": now + 3600,
            "nonce": nonce_val,
        }
        p.update(overrides)
        return p

    # 1. Arbitrary / forged non-JWT string
    n1 = _mint_nonce()
    assert client.post("/auth/google", json={"id_token": "not-a-jwt", "nonce": n1}).status_code == 401

    # 2. Invalid signature (signed with wrong private key)
    n2 = _mint_nonce()
    wrong_sig = _sign(other_priv, _payload(n2))
    assert client.post("/auth/google", json={"id_token": wrong_sig, "nonce": n2}).status_code == 401

    # 3. Expired token
    n3 = _mint_nonce()
    expired = _sign(priv, _payload(n3, exp=now - 60))
    assert client.post("/auth/google", json={"id_token": expired, "nonce": n3}).status_code == 401

    # 4. Incorrect issuer
    n4 = _mint_nonce()
    bad_iss = _sign(priv, _payload(n4, iss="https://evil.example.com"))
    assert client.post("/auth/google", json={"id_token": bad_iss, "nonce": n4}).status_code == 401

    # 5. Incorrect audience
    n5 = _mint_nonce()
    bad_aud = _sign(priv, _payload(n5, aud="other-client.apps.googleusercontent.com"))
    assert client.post("/auth/google", json={"id_token": bad_aud, "nonce": n5}).status_code == 401

    # 6. Unverified email
    n6 = _mint_nonce()
    unverified = _sign(priv, _payload(n6, email_verified=False))
    assert client.post("/auth/google", json={"id_token": unverified, "nonce": n6}).status_code == 401

    # 7. Missing nonce
    n7 = _mint_nonce()
    tok7 = _sign(priv, _payload(n7))
    assert client.post("/auth/google", json={"id_token": tok7}).status_code == 401

    # 8. Mismatched nonce
    assert client.post("/auth/google", json={"id_token": tok7, "nonce": "wrong-nonce"}).status_code == 401

    # 9. Cross-attempt nonce substitution (attempt A's nonce with attempt B's token)
    nonce_a = _mint_nonce()
    nonce_b = _mint_nonce()
    tok_b = _sign(priv, _payload(nonce_b))
    assert client.post("/auth/google", json={"id_token": tok_b, "nonce": nonce_a}).status_code == 401

    # 10. Valid RS256-signed token with matching server-issued nonce succeeds once
    nonce_ok = _mint_nonce()
    valid_tok = _sign(priv, _payload(nonce_ok))
    ok = client.post("/auth/google", json={"id_token": valid_tok, "nonce": nonce_ok})
    assert ok.status_code == 200
    assert "access_token" in ok.cookies

    # 11. Replayed nonce + token is rejected
    replay = client.post("/auth/google", json={"id_token": valid_tok, "nonce": nonce_ok})
    assert replay.status_code == 401

    # 12. Placeholder client ID remains disabled (501)
    monkeypatch.setattr(settings, "google_client_id", "dev-placeholder-id")
    assert client.post("/auth/google/nonce").status_code == 501
    assert client.post("/auth/google", json={"id_token": valid_tok, "nonce": nonce_ok}).status_code == 501
