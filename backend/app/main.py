from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import init_db
from .observability import install as install_observability, production_problems, setup_logging
from .market_data import MARKETS, PERIODS
from .routers import auth, evaluation, fundamentals, market, news, preferences, reports, research, risk, stocks, supervisor, technical, watchlist


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    problems = production_problems(settings.ENVIRONMENT, settings.SECRET_KEY, settings.CORS_ORIGINS)
    if problems:
        raise RuntimeError("Unsafe production configuration: " + " ".join(problems))
    init_db()
    yield


app = FastAPI(title="Multi-Agent Stock Research Analyst", version="0.2.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])

install_observability(app, settings.ENVIRONMENT)

for r in (auth, preferences, watchlist, research, stocks, market, fundamentals, technical, news, risk, supervisor, reports, evaluation):
    app.include_router(r.router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/ready")
def ready():
    """Deployment readiness: the database answers."""
    from sqlalchemy import text
    from .database import SessionLocal
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(503, "The database is not reachable.")
    return {"status": "ready"}


@app.get("/api/config")
def config():
    return {"markets": list(MARKETS), "periods": list(PERIODS)}


# Colab / single-process mode: if the React app was built into frontend/dist, serve it from here.
# (With Docker Compose, nginx serves the frontend instead and this folder does not exist.)
DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if (DIST / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith(("api/", "docs", "openapi")):
            raise HTTPException(404)
        f = (DIST / path).resolve()
        if path and f.is_file() and DIST in f.parents:
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
