"""Shared pytest fixtures and synthetic market datasets."""

from datetime import datetime, timedelta, timezone
import math
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agents import llm_client
from app.database import Base, get_db
from app.main import app
from app.services import news_service


@pytest.fixture(autouse=True)
def _reset_shared_runtime_caches():
    """Ensure cached SEC CIK mappings and local Ollama gate state never leak across tests."""
    news_service.reset_sec_cik_cache()
    llm_client.reset_local_ollama_gate()
    yield
    news_service.reset_sec_cik_cache()
    llm_client.reset_local_ollama_gate()


@pytest.fixture()
def test_db_session(tmp_path):
    db_file = tmp_path / "test_stock_analyst.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        app.dependency_overrides.clear()
        engine.dispose()


@pytest.fixture()
def client(test_db_session):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def auth_headers(client):
    resp = client.post(
        "/api/auth/register",
        json={
            "email": "analyst@example.com",
            "password": "StrongPassword123!",
            "full_name": "Equity Analyst",
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def make_synthetic_ohlcv_df(days: int = 240, start_price: float = 100.0) -> pd.DataFrame:
    """Create a deterministic synthetic OHLCV dataset for numerical testing."""
    base_date = datetime(2025, 1, 1, tzinfo=timezone.utc)
    dates = [base_date + timedelta(days=i) for i in range(days)]
    closes = [
        round(start_price * (1.0 + 0.0012 * i) + 3.0 * math.sin(i / 6.0), 4)
        for i in range(days)
    ]
    rows = []
    for idx, (dt, close) in enumerate(zip(dates, closes)):
        rows.append(
            {
                "date": dt,
                "open": round(close * 0.995, 4),
                "high": round(close * 1.012, 4),
                "low": round(close * 0.988, 4),
                "close": close,
                "volume": 1_000_000 + (idx % 10) * 50_000,
            }
        )
    return pd.DataFrame(rows)
