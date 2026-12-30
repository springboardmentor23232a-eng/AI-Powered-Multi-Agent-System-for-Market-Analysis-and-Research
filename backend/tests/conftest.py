import os
import sys
import tempfile
from pathlib import Path

# must be set before the app is imported
os.environ.update(DATABASE_URL=f"sqlite:///{tempfile.mkdtemp()}/test.db", DATA_PROVIDER="sample",
                  LLM_BASE_URL="", SENTIMENT_MODEL="lexicon", SEC_USER_AGENT="", JWT_SECRET="t" * 40)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def auth(client):
    r = client.post("/api/auth/register", json={"email": "a@example.com", "password": "password123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
