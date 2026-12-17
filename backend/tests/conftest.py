import os

# Must be set before the app (and its cached settings) are imported
os.environ["ENVIRONMENT"] = "test"
os.environ["GEMINI_API_KEY"] = ""
os.environ["RETRY_BACKOFF_SECONDS"] = "0"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-that-is-long-enough-123456"

import pytest
from fastapi.testclient import TestClient

from app import database
from app.deps import get_provider
from app.main import app
from app.security import CSRF_COOKIE, CSRF_HEADER
from tests.fakes import FakeProvider


@pytest.fixture
def provider() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def client(tmp_path, monkeypatch, provider):
    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    from app.config import get_settings

    get_settings.cache_clear()
    app.dependency_overrides[get_provider] = lambda: provider
    with TestClient(app) as c:  # runs lifespan: init_engine + create_tables on the SQLite file
        yield c
    app.dependency_overrides.clear()
    get_settings.cache_clear()


def register(client, email="alice@example.com", password="Password123", name="Alice Smith"):
    return client.post(
        "/api/auth/register",
        json={"full_name": name, "email": email, "password": password, "confirm_password": password},
    )


def login(client, email="alice@example.com", password="Password123"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def csrf(client) -> dict:
    return {CSRF_HEADER: client.cookies.get(CSRF_COOKIE)}


@pytest.fixture
def auth_client(client):
    assert register(client).status_code == 201
    assert login(client).status_code == 200
    return client


@pytest.fixture
def db_session(client):
    s = database.new_session()
    yield s
    s.close()
