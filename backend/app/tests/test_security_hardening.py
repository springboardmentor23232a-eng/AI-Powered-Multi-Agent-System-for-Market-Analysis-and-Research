"""Regression tests for backend security hardening: TrustedHost, JWT secrets,
production startup fail-closed checks, sanitized 422s, and credential redaction."""

from fastapi.testclient import TestClient
import pytest

from app.config import Settings
from app.main import create_app
from app.routers import watchlist as watchlist_router
from app.utils.security import redact_sensitive_text


def test_trusted_host_middleware_allows_configured_and_blocks_untrusted():
    cfg = Settings(
        _env_file=None,
        environment="development",
        trusted_hosts="api.example.com,localhost",
    )
    app = create_app(cfg, initialize_db=False)
    with TestClient(app, base_url="http://localhost") as local_client:
        resp = local_client.get("/health")
        assert resp.status_code == 200

    with TestClient(app, base_url="http://evil-host.attacker") as bad_client:
        blocked = bad_client.get("/health")
        assert blocked.status_code == 400
        assert "Invalid host header" in blocked.text


def test_jwt_secret_has_no_insecure_static_fallback_and_enforces_production_strength(monkeypatch):
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)

    dev_cfg = Settings(_env_file=None, environment="development")
    assert dev_cfg.jwt_secret_key
    assert dev_cfg.jwt_secret_key not in {
        "change-me-in-production-use-strong-random-secret",
        "replace-with-a-secure-random-256-bit-secret",
    }
    assert dev_cfg.uses_default_jwt_secret is True
    dev_cfg.validate_production_security()  # Allowed in non-production

    # Production must reject missing, placeholder, default, or short (<32 char) secrets
    for bad_secret in (
        "",
        "change-me-in-production-use-strong-random-secret",
        "replace-with-a-secure-random-256-bit-secret",
        "short-secret-123",
    ):
        bad_prod = Settings(
            _env_file=None,
            environment="production",
            jwt_secret_key=bad_secret,
            trusted_hosts="api.example.com",
            frontend_origin="https://app.example.com",
        )
        with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
            bad_prod.validate_production_security()


def test_production_startup_fails_safely_on_missing_security_config(monkeypatch):
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)

    weak_prod_cfg = Settings(
        _env_file=None,
        environment="production",
        jwt_secret_key="",
        trusted_hosts="*",
        frontend_origin="*",
    )
    app = create_app(weak_prod_cfg, initialize_db=False)
    with pytest.raises(RuntimeError, match="Production security configuration invalid"):
        with TestClient(app):
            pass

    # Properly hardened production config passes startup validation cleanly
    strong_prod_cfg = Settings(
        _env_file=None,
        environment="production",
        jwt_secret_key="0123456789abcdef0123456789abcdef_strong_key",
        trusted_hosts="api.example.com,testserver",
        frontend_origin="https://app.example.com",
    )
    ok_app = create_app(strong_prod_cfg, initialize_db=False)
    with TestClient(ok_app) as prod_client:
        health = prod_client.get("/health")
        assert health.status_code == 200


def test_http_422_validation_errors_never_expose_submitted_sensitive_values(client, auth_headers):
    secret_password = "MyUltraSecretPassword!"
    reg_422 = client.post(
        "/api/auth/register",
        json={"email": "not-an-email", "password": secret_password[:5]},
    )
    assert reg_422.status_code == 422
    body = reg_422.json()
    assert body["detail"] == "Input validation error"
    assert body["errors"]
    assert all("input" not in err for err in body["errors"])
    assert secret_password[:5] not in reg_422.text
    assert "not-an-email" not in reg_422.text

    token_probe = "sk-shouldneverappear123456"
    research_422 = client.post(
        "/api/research",
        json={"ticker": "AAPL", "market": token_probe, "period": "1y"},
        headers=auth_headers,
    )
    assert research_422.status_code == 422
    assert all("input" not in err for err in research_422.json()["errors"])
    assert token_probe not in research_422.text


def test_error_responses_and_redaction_never_leak_secrets_or_credentials(client, auth_headers, monkeypatch):
    raw_msg = (
        "Failed connecting with Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.sig12345 "
        "and api_key=sk-liveSecretKey987654 on postgresql+psycopg://admin:DbPass99!@db:5432/prod"
    )
    scrubbed = redact_sensitive_text(raw_msg)
    assert "sk-liveSecretKey" not in scrubbed
    assert "eyJhbGciOi" not in scrubbed
    assert "DbPass99!" not in scrubbed

    def _leaky_quote(_ticker, market=None):
        raise RuntimeError(
            "Upstream failure: key=sk-secret9988776655 postgres://user:TopSecretPass@host:5432/db"
        )

    monkeypatch.setattr(watchlist_router, "get_stock_quote", _leaky_quote)
    resp = client.post("/api/watchlist", json={"ticker": "AAPL"}, headers=auth_headers)
    assert resp.status_code == 201
    assert "sk-secret" not in resp.text
    assert "TopSecretPass" not in resp.text

    # 401 auth failure reveals no token or secret details
    bad_auth = client.get("/api/auth/me", headers={"Authorization": "Bearer forged.jwt.value"})
    assert bad_auth.status_code == 401
    assert "forged.jwt.value" not in bad_auth.text
