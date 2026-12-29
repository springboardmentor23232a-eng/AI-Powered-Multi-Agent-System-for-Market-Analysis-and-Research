import pytest
from app.config import Settings, normalize_database_url


def test_normalize_database_url_schemes():
    assert normalize_database_url("postgres://user:pass@host:5432/db") == (
        "postgresql+psycopg://user:pass@host:5432/db"
    )
    assert normalize_database_url("postgresql://user:pass@host:5432/db?sslmode=require") == (
        "postgresql+psycopg://user:pass@host:5432/db?sslmode=require"
    )
    assert normalize_database_url("postgresql+psycopg://user:pass@host:5432/db") == (
        "postgresql+psycopg://user:pass@host:5432/db"
    )


def test_cors_origins_parsing_variants():
    s1 = Settings(
        _env_file=None,
        CORS_ORIGINS="https://fincrew.vercel.app/, https://custom.example.com/",
    )
    assert s1.CORS_ORIGINS == ["https://fincrew.vercel.app", "https://custom.example.com"]

    s2 = Settings(
        _env_file=None,
        CORS_ORIGINS='["https://fincrew.vercel.app/", "http://localhost:5173"]',
    )
    assert s2.CORS_ORIGINS == ["https://fincrew.vercel.app", "http://localhost:5173"]


def _valid_prod_kwargs(**overrides):
    base = {
        "_env_file": None,
        "ENV": "production",
        "DEBUG": False,
        "DATABASE_URL": "postgres://fincrew_user:strongdbpass123@db.example.com:5432/fincrew_prod?sslmode=require",
        "CORS_ORIGINS": "https://fincrew.vercel.app",
        "SECRET_KEY": "a" * 40,
        "LLM_PROVIDER": "gemini",
        "LLM_MODEL": "gemini-3-flash-preview",
        "LLM_API_KEY": "test-server-side-key-value-not-placeholder",
    }
    base.update(overrides)
    return base


def test_production_validation_passes_with_secure_config():
    prod = Settings(**_valid_prod_kwargs())
    assert prod.is_production is True
    assert prod.normalized_database_url.startswith("postgresql+psycopg://")
    prod.validate_production_readiness()

    disabled_ai = Settings(**_valid_prod_kwargs(LLM_PROVIDER="disabled", LLM_API_KEY=None))
    disabled_ai.validate_production_readiness()


def test_production_validation_rejects_insecure_or_missing_settings():
    with pytest.raises(ValueError, match="DEBUG must be False"):
        Settings(**_valid_prod_kwargs(DEBUG=True)).validate_production_readiness()

    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(**_valid_prod_kwargs(SECRET_KEY="short-key")).validate_production_readiness()

    with pytest.raises(ValueError, match="wildcard '\\*'"):
        Settings(**_valid_prod_kwargs(CORS_ORIGINS="*")).validate_production_readiness()

    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(
            **_valid_prod_kwargs(DATABASE_URL="postgresql+psycopg://postgres:your_password@localhost:5432/fincrew")
        ).validate_production_readiness()

    secret_val = "should-not-leak-in-error-output-999"
    with pytest.raises(ValueError, match="LLM_API_KEY") as exc_info:
        Settings(
            **_valid_prod_kwargs(
                LLM_PROVIDER="gemini",
                LLM_API_KEY="replace_with_your_llm_api_key",
                SECRET_KEY=secret_val,
            )
        ).validate_production_readiness()
    assert secret_val not in str(exc_info.value)


def test_operational_error_handler_returns_503_json_without_leaking_secrets():
    from fastapi.testclient import TestClient
    from sqlalchemy.exc import OperationalError
    from app.database import get_db
    from app.main import app

    class BrokenSession:
        def query(self, *_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("postgresql://user:supersecret@localhost:5432/db refused"))

    def override_broken_db():
        yield BrokenSession()

    app.dependency_overrides[get_db] = override_broken_db
    try:
        client = TestClient(app, raise_server_exceptions=False)
        res = client.post("/api/auth/login", json={"email": "a@example.com", "password": "Password1!"})
        assert res.status_code == 503
        body = res.json()
        assert "Database connection unavailable" in body["detail"]
        assert "supersecret" not in res.text
    finally:
        app.dependency_overrides.clear()

