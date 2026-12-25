import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import Base, get_db
from app.models import ResearchTask, ResearchReport
import app.routers.research as research_router


@pytest.fixture()
def env(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False)

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    # the background job uses the real database, so switch it off in tests
    monkeypatch.setattr(research_router, "run_supervised_research", lambda task_id: None)
    yield Session
    app.dependency_overrides.clear()


def _client():
    return TestClient(app, base_url="https://testserver")


def _register_login(c, email):
    body = {"full_name": "Test User", "email": email,
            "password": "Passw0rdTest", "confirm_password": "Passw0rdTest"}
    assert c.post("/auth/register", json=body).status_code == 201
    r = c.post("/auth/login", json={"email": email, "password": "Passw0rdTest"})
    assert r.status_code == 200
    return r.json()


def test_register_login_me(env):
    c = _client()
    user = _register_login(c, "a@example.com")
    assert user["email"] == "a@example.com"
    assert c.get("/auth/me").json()["email"] == "a@example.com"


def test_register_rejects_weak_or_mismatched_password(env):
    c = _client()
    bad = {"full_name": "Test User", "email": "b@example.com",
           "password": "onlyletters", "confirm_password": "onlyletters"}
    assert c.post("/auth/register", json=bad).status_code == 422
    bad = {"full_name": "Test User", "email": "b@example.com",
           "password": "Passw0rdTest", "confirm_password": "Different1"}
    assert c.post("/auth/register", json=bad).status_code == 422


def test_login_wrong_password(env):
    c = _client()
    _register_login(c, "c@example.com")
    r = c.post("/auth/login", json={"email": "c@example.com", "password": "WrongPass1"})
    assert r.status_code in (400, 401)


def test_start_research_and_history(env):
    c = _client()
    _register_login(c, "d@example.com")
    r = c.post("/research", json={"ticker": "TCS", "market": "NSE", "analysis_period": "1y"})
    assert r.status_code == 201
    assert r.json()["ticker"] == "TCS.NS"
    history = c.get("/research").json()
    assert len(history) == 1 and history[0]["ticker"] == "TCS.NS"


def _make_report(Session, user_id):
    db = Session()
    t = ResearchTask(user_id=user_id, ticker="TCS.NS", market="NSE",
                     requested_period="1y", status="completed")
    db.add(t)
    db.commit()
    db.add(ResearchReport(task_id=t.task_id, report_content="# Research Report: TCS.NS\n\n- test line",
                          summary="s", limitations="l"))
    db.commit()
    tid = t.task_id
    db.close()
    return tid


def test_export_md_and_pdf_for_owner(env):
    c = _client()
    user = _register_login(c, "e@example.com")
    tid = _make_report(env, user["user_id"])
    md = c.get(f"/research/{tid}/export?format=md")
    assert md.status_code == 200 and "Research Report" in md.text
    pdf = c.get(f"/research/{tid}/export?format=pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert c.get(f"/research/{tid}/export?format=xlsx").status_code == 400


def test_other_user_cannot_open_or_export(env):
    owner = _client()
    user = _register_login(owner, "f@example.com")
    tid = _make_report(env, user["user_id"])
    other = _client()
    _register_login(other, "g@example.com")
    assert other.get(f"/research/{tid}").status_code == 404
    assert other.get(f"/research/{tid}/export?format=md").status_code == 404
