from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_docs_available():
    assert client.get("/docs").status_code == 200


def test_history_requires_login():
    assert client.get("/research").status_code in (401, 403)


def test_export_requires_login():
    assert client.get("/research/1/export?format=md").status_code in (401, 403)
    assert client.get("/research/1/export?format=pdf").status_code in (401, 403)


def test_start_research_requires_login():
    r = client.post("/research", json={"ticker": "TCS"})
    assert r.status_code in (401, 403)
