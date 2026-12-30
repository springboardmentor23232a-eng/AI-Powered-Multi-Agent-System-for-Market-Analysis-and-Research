"""Running on Vercel: request-mode research (RUN_MODE=request), DATABASE_URL forms, the api/index.py entrypoint, the caches
in the temp folder, vercel.json routing and the files the function bundle must keep."""

import json
import os
import re
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import select

from app import database
from app.config import STALE_RUN_SECONDS, Settings, get_settings, normalize_database_url
from app.main import app
from app.models import AgentResult, ResearchTask, TaskStatus, TaskStep
from app.supervisor import store
from tests.conftest import csrf, login, register

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def request_mode(monkeypatch):
    monkeypatch.setenv("RUN_MODE", "request")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def start(client, body=None):
    r = client.post("/api/research", json=body or {"ticker": "ACME", "market": "NASDAQ"}, headers=csrf(client))
    assert r.status_code == 202, r.text
    return r.json()


def execute(client, task_id):
    return client.post(f"/api/research/{task_id}/execute", headers=csrf(client))


def task_row(task_id) -> ResearchTask:
    with database.new_session() as s:
        return s.get(ResearchTask, task_id)


def set_task(task_id, **fields):
    with database.new_session() as s:
        t = s.get(ResearchTask, task_id)
        for k, v in fields.items():
            setattr(t, k, v)
        s.commit()


def results_of(task_id) -> list[str]:
    with database.new_session() as s:
        return [r.agent_name for r in s.scalars(select(AgentResult).where(AgentResult.task_id == task_id))]


# ---------------------------------------------------------------- request mode
def test_request_mode_start_does_not_run_the_supervisor(auth_client, request_mode):
    t = start(auth_client)
    assert t["status"] == TaskStatus.PENDING
    assert auth_client.get(f"/api/research/{t['task_id']}").json()["status"] == TaskStatus.PENDING
    steps = auth_client.get(f"/api/research/{t['task_id']}/steps").json()["steps"]
    assert steps and all(s["status"] in ("pending", "not_needed") and s["attempts"] == 0 for s in steps)
    assert results_of(t["task_id"]) == []
    assert auth_client.get("/api/research/capabilities").json()["run_mode"] == "request"
    assert auth_client.get("/api/health").json()["run_mode"] == "request"


def test_execute_runs_the_task_and_a_second_call_returns_the_finished_status(auth_client, request_mode):
    t = start(auth_client)
    r = execute(auth_client, t["task_id"])
    assert r.status_code == 200, r.text
    assert r.json()["status"] == TaskStatus.COMPLETED and r.json()["has_report"]
    first = sorted(results_of(t["task_id"]))
    assert "market_data" in first and "report_agent" in first
    again = execute(auth_client, t["task_id"])
    assert again.status_code == 200 and again.json()["status"] == TaskStatus.COMPLETED
    assert sorted(results_of(t["task_id"])) == first  # nothing ran twice
    assert task_row(t["task_id"]).heartbeat_at is not None


def test_execute_while_running_elsewhere_gives_409(auth_client, request_mode):
    t = start(auth_client)
    set_task(t["task_id"], status=TaskStatus.PROCESSING, heartbeat_at=datetime.now(timezone.utc))
    r = execute(auth_client, t["task_id"])
    assert r.status_code == 409 and "already running" in r.json()["detail"]
    assert auth_client.get(f"/api/research/{t['task_id']}").json()["stalled"] is False
    assert results_of(t["task_id"]) == []


def test_a_run_that_died_is_claimed_again_from_a_clean_state(auth_client, request_mode):
    t = start(auth_client)
    old = datetime.now(timezone.utc) - timedelta(seconds=STALE_RUN_SECONDS + 60)
    set_task(t["task_id"], status=TaskStatus.PROCESSING, heartbeat_at=old, started_at=old)
    with database.new_session() as s:  # what the dead run had written half-way
        s.add(AgentResult(task_id=t["task_id"], agent_name="half_written", status="completed", output_json={}))
        row = s.scalars(select(TaskStep).where(TaskStep.task_id == t["task_id"], TaskStep.step == "market_data")).one()
        row.status, row.attempts = "running", 1
        s.commit()
    assert auth_client.get(f"/api/research/{t['task_id']}").json()["stalled"] is True
    r = execute(auth_client, t["task_id"])
    assert r.status_code == 200 and r.json()["status"] == TaskStatus.COMPLETED
    names = results_of(t["task_id"])
    assert "half_written" not in names and names.count("market_data") == 1
    steps = {s["step"]: s for s in auth_client.get(f"/api/research/{t['task_id']}/steps").json()["steps"]}
    assert steps["market_data"]["attempts"] == 1 and steps["market_data"]["status"] == "completed"
    assert auth_client.get(f"/api/research/{t['task_id']}").json()["stalled"] is False


def test_execute_of_another_users_task_is_404_and_needs_csrf(client, request_mode):
    assert register(client).status_code == 201 and login(client).status_code == 200
    t = start(client)
    assert client.post(f"/api/research/{t['task_id']}/execute").status_code == 403  # cookie auth without the CSRF header
    client.post("/api/auth/logout", headers=csrf(client))
    assert register(client, email="bob@example.com").status_code == 201
    assert login(client, email="bob@example.com").status_code == 200
    assert execute(client, t["task_id"]).status_code == 404
    assert execute(client, 999_999).status_code == 404


def test_step_retry_in_request_mode_waits_for_execute(auth_client, request_mode, monkeypatch):
    monkeypatch.setenv("DEMO_FAULTS_ENABLED", "true")
    get_settings.cache_clear()
    t = start(auth_client, {"ticker": "ACME", "market": "NASDAQ", "simulate": {"news": "fail_always"}})
    assert execute(auth_client, t["task_id"]).json()["status"] == TaskStatus.COMPLETED
    news = lambda: next(s for s in auth_client.get(f"/api/research/{t['task_id']}/steps").json()["steps"] if s["step"] == "news")  # noqa: E731
    assert news()["status"] == "unavailable"
    attempts = news()["attempts"]
    r = auth_client.post(f"/api/research/{t['task_id']}/steps/news/retry", headers=csrf(auth_client))
    assert r.status_code == 202 and r.json()["status"] == "retry queued"
    assert task_row(t["task_id"]).status == TaskStatus.PENDING and task_row(t["task_id"]).pending_rerun_step == "news"
    assert news()["attempts"] == attempts  # nothing ran yet
    done = execute(auth_client, t["task_id"])
    assert done.status_code == 200 and done.json()["status"] in (TaskStatus.COMPLETED, TaskStatus.FAILED)
    assert news()["attempts"] == attempts + 1  # the one manual attempt (the simulated fault fails it again)
    assert task_row(t["task_id"]).pending_rerun_step is None


def test_background_mode_is_unchanged(auth_client):
    assert get_settings().run_mode == "background"
    t = start(auth_client)  # TestClient runs background tasks before returning
    assert auth_client.get(f"/api/research/{t['task_id']}").json()["status"] == TaskStatus.COMPLETED
    assert auth_client.get("/api/research/capabilities").json()["run_mode"] == "background"


def test_claim_is_atomic(auth_client, request_mode):
    t = start(auth_client)
    outcomes, barrier = [], threading.Barrier(4)

    def claim():
        with database.new_session() as s:
            barrier.wait()
            outcomes.append(store.claim_task(s, t["task_id"]))

    threads = [threading.Thread(target=claim) for _ in range(4)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert outcomes.count("new") == 1 and outcomes.count(None) == 3


# ---------------------------------------------------------------- DATABASE_URL
@pytest.mark.parametrize("raw, expected", [
    ("postgres://u:p@ep-1-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require",
     "postgresql+psycopg2://u:p@ep-1-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require"),
    ("postgresql://u:p@ep-1.ap-southeast-1.aws.neon.tech/neondb",
     "postgresql+psycopg2://u:p@ep-1.ap-southeast-1.aws.neon.tech/neondb?sslmode=require"),
    ("postgresql+psycopg2://stock:stock@localhost:5432/stock_research", "postgresql+psycopg2://stock:stock@localhost:5432/stock_research"),
    ("sqlite:///./dev.db", "sqlite:///./dev.db"),
])
def test_database_url_forms(raw, expected):
    assert normalize_database_url(raw) == expected


def test_channel_binding_is_dropped_only_when_libpq_cannot_use_it():
    url = "postgresql://u:p@ep-1-pooler.neon.tech/neondb?sslmode=require&channel_binding=require"
    assert normalize_database_url(url, channel_binding_supported=False) == "postgresql+psycopg2://u:p@ep-1-pooler.neon.tech/neondb?sslmode=require"
    assert normalize_database_url(url, channel_binding_supported=True) == (
        "postgresql+psycopg2://u:p@ep-1-pooler.neon.tech/neondb?sslmode=require&channel_binding=require")


def test_database_url_fallbacks(monkeypatch):
    for var in ("DATABASE_URL", "POSTGRES_URL", "DATABASE_URL_UNPOOLED"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("DATABASE_URL_UNPOOLED", "postgres://u:p@direct.neon.tech/db")
    assert Settings(_env_file=None).database_url == "postgresql+psycopg2://u:p@direct.neon.tech/db?sslmode=require"
    monkeypatch.setenv("POSTGRES_URL", "postgres://u:p@pooled-pooler.neon.tech/db?sslmode=require")
    assert Settings(_env_file=None).database_url == "postgresql+psycopg2://u:p@pooled-pooler.neon.tech/db?sslmode=require"
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@main-pooler.neon.tech/db?sslmode=require")
    assert Settings(_env_file=None).database_url == "postgresql+psycopg2://u:p@main-pooler.neon.tech/db?sslmode=require"


def test_small_pool_on_vercel(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    opts = database._engine_options("postgresql+psycopg2://u:p@h/db")
    assert opts["pool_size"] == 1 and opts["max_overflow"] == 2 and opts["connect_args"]["connect_timeout"] == 10
    monkeypatch.delenv("VERCEL")
    assert "pool_size" not in database._engine_options("postgresql+psycopg2://u:p@h/db")
    assert database._engine_options("sqlite:///x.db") == {"connect_args": {"check_same_thread": False}}


def test_create_tables_twice_and_lazy_init(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'lazy.db'}")
    get_settings.cache_clear()
    database.engine = None
    database.ensure_initialized()  # what a request does when the platform skipped the startup hook
    database.create_tables()
    assert database.ping()
    get_settings.cache_clear()


# ---------------------------------------------------------------- api/index.py, caches in the temp folder
ENTRY_CHECK = r"""
import json, os, sys, tempfile
from pathlib import Path
sys.path.insert(0, os.getcwd())
import api.index as entry
from fastapi.testclient import TestClient
import matplotlib, yfinance.cache as yc
from app.evaluation import validation
from app.workflow import pdf_charts

with TestClient(entry.app) as c:
    health = c.get("/api/health").json()
    caps = c.get("/api/research/capabilities").status_code
import matplotlib.pyplot as plt
fig = plt.figure(); fig.savefig(Path(tempfile.gettempdir()) / "probe.png"); plt.close(fig)
yc.get_tz_cache().store("ACME", "America/New_York")  # writes yfinance's timezone cache
print(json.dumps({
    "health": health, "caps": caps, "home": os.environ["HOME"], "tmp": tempfile.gettempdir(),
    "mpl": matplotlib.get_cachedir(),
    "yf": [yc._TzDBManager.get_location(), yc._CookieDBManager.get_location(), yc._ISINDBManager.get_location()],
    "data_dir": str(validation.DATA_DIR.resolve()), "root": str(entry.ROOT.resolve()),
}))
"""


def test_entrypoint_imports_the_app_with_a_read_only_home(tmp_path):
    tmp, home = tmp_path / "tmp", tmp_path / "home-not-writable"  # the home does not exist, so it cannot be written
    tmp.mkdir()
    env = {k: v for k, v in os.environ.items() if k not in ("MPLCONFIGDIR", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "JOBLIB_TEMP_FOLDER")}
    env.update({"HOME": str(home), "TMPDIR": str(tmp), "TEMP": str(tmp), "TMP": str(tmp), "ENVIRONMENT": "test",
                "DATABASE_URL": f"sqlite:///{tmp / 'entry.db'}", "RUN_MODE": "request", "PYTHONDONTWRITEBYTECODE": "1"})
    out = subprocess.run([sys.executable, "-c", ENTRY_CHECK], cwd=REPO, env=env, capture_output=True, text=True, timeout=180)
    assert out.returncode == 0, out.stderr[-3000:]
    info = json.loads(out.stdout.strip().splitlines()[-1])
    assert info["health"]["db"] == "ok" and info["health"]["run_mode"] == "request" and info["caps"] == 401
    t = Path(info["tmp"]).resolve()
    assert Path(info["home"]).resolve() == t  # the unwritable home was replaced by the temp folder
    assert not home.exists()  # nothing was written to (or created at) the old home
    for p in [info["mpl"], *info["yf"]]:
        assert Path(p).resolve().is_relative_to(t), p
    assert (t / "py-yfinance" / "tkr-tz.db").exists()
    # the Evaluation page's files, found from the entrypoint the way the function will find them
    assert Path(info["data_dir"]) == Path(info["root"]) / "data" / "processed"


def test_evaluation_files_are_in_the_bundle_and_found_from_data_dir():
    from app.evaluation import validation

    cfg = json.loads((REPO / "vercel.json").read_text())["functions"]["api/index.py"]
    include = cfg["includeFiles"].strip("{}").split(",")
    for name in (validation.RISK_FILE, validation.MODEL_FILE):
        rel = f"data/processed/{name}"
        assert rel in include
        assert (validation.DATA_DIR / name).exists() and (REPO / rel).resolve() == (validation.DATA_DIR / name).resolve()
    assert "backend/app/**" in include
    exclude = cfg["excludeFiles"]
    assert "backend/tests/**" in exclude and "notebooks/**" in exclude and "data/raw/**" in exclude
    assert cfg["maxDuration"] == 300


# ---------------------------------------------------------------- vercel.json routing
def _vercel_route(path: str) -> str:
    """Where Vercel sends a request that matched no static file: the first rewrite whose source matches."""
    for rw in json.loads((REPO / "vercel.json").read_text())["rewrites"]:
        if re.fullmatch(rw["source"], path):
            return rw["destination"]
    return path


@pytest.mark.parametrize("path", ["/api/health", "/api/research/capabilities", "/api/auth/me", "/api/research/7/steps",
                                  "/api/market/indices", "/api/evaluation/summary"])
def test_api_rewrites_reach_fastapi_with_the_original_path(path, client):
    assert _vercel_route(path) == "/api/index.py"
    # the function is called with the original path: FastAPI must have a route for it (401 = route exists, not signed in)
    r = client.get(path)
    assert not (r.status_code == 404 and r.json().get("detail") == "Not Found"), (path, r.status_code)


@pytest.mark.parametrize("path", ["/", "/research/12", "/stock/NSE/TCS", "/compare", "/evaluation"])
def test_other_paths_go_to_the_react_app(path):
    assert _vercel_route(path) == "/index.html"


def test_vercel_requirements_match_the_local_pins():
    def pins(p):
        out = {}
        for line in (REPO / p).read_text().splitlines():
            line = line.split("#")[0].strip()
            if "==" in line:
                name, ver = line.split("==")
                out[re.sub(r"\[.*\]", "", name).lower()] = ver.strip()
        return out

    root, local = pins("requirements.txt"), pins("backend/requirements.txt")
    assert local and all(root[k] == v for k, v in local.items())
    for dev_only in ("pytest", "uvicorn", "pytest-cov", "jupyter", "notebook", "ipykernel"):
        assert dev_only not in root
    assert (REPO / ".python-version").read_text().strip() == f"{sys.version_info.major}.{sys.version_info.minor}"
    assert app is not None
