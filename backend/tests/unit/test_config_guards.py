"""Tests for production configuration guards and provider safety."""
import pytest
from app.core.config import Settings, validate_production


def test_production_refuses_synthetic_data_provider():
    cfg = Settings(
        environment="production",
        jwt_secret="a" * 32,
        database_url="postgresql+psycopg2://user:pass@localhost:5432/veritas",
        cors_origins="https://veritas.example.com",
        data_provider="synthetic",
        news_provider="google",
    )
    with pytest.raises(RuntimeError, match="DATA_PROVIDER cannot be 'synthetic' in production"):
        validate_production(cfg)


def test_production_refuses_synthetic_news_provider():
    cfg = Settings(
        environment="production",
        jwt_secret="a" * 32,
        database_url="postgresql+psycopg2://user:pass@localhost:5432/veritas",
        cors_origins="https://veritas.example.com",
        data_provider="yahoo",
        news_provider="synthetic",
    )
    with pytest.raises(RuntimeError, match="NEWS_PROVIDER cannot be 'synthetic' in production"):
        validate_production(cfg)


def test_production_accepts_valid_config():
    cfg = Settings(
        environment="production",
        jwt_secret="a" * 32,
        database_url="postgresql+psycopg2://user:pass@localhost:5432/veritas",
        cors_origins="https://veritas.example.com",
        data_provider="yahoo",
        news_provider="google",
    )
    # Should not raise
    validate_production(cfg)


def test_production_refuses_sqlite_and_weak_secret():
    cfg = Settings(
        environment="production",
        jwt_secret="dev-only-secret",
        database_url="sqlite:///./test.db",
        cors_origins="https://veritas.example.com",
        data_provider="yahoo",
        news_provider="google",
    )
    with pytest.raises(RuntimeError) as exc_info:
        validate_production(cfg)
    msg = str(exc_info.value)
    assert "JWT_SECRET" in msg
    assert "DATABASE_URL" in msg
