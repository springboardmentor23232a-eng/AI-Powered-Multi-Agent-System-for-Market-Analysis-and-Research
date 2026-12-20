from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from .config import settings
from .logging_setup import access_log, setup_logging
from .database import Base, ensure_columns, engine
from .routers import analysis, auth, evaluation as evaluation_router, market, preferences, research, watchlist


setup_logging()


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)  # creates missing tables
    ensure_columns(engine)            # adds new columns to a database created by an older version (use Alembic for bigger changes)
    yield


app = FastAPI(title="Multi-Agent Stock Research Analyst", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
)


app.middleware("http")(access_log)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("Cache-Control", "no-store")
    if settings.cookie_secure:  # only meaningful (and only sent) when running behind HTTPS
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return resp


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    """Flatten Pydantic errors to readable messages: {"detail": "...", "errors": {"field": "msg"}}"""
    errors = {}
    for e in exc.errors():
        field = ".".join(str(p) for p in e["loc"] if p not in ("body", "query", "path")) or "request"
        msg = e["msg"].removeprefix("Value error, ")
        errors.setdefault(field, msg)
    return JSONResponse(status_code=422, content={"detail": next(iter(errors.values())), "errors": errors})


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok"}


for r in (auth.router, preferences.router, research.router, watchlist.router, market.router, analysis.router, evaluation_router.router):
    app.include_router(r)


# Optional single-origin deployment: serve the built React app (FRONTEND_DIST=/path/to/frontend/dist). API routes always win.
if settings.frontend_dist and Path(settings.frontend_dist).is_dir():
    _dist = Path(settings.frontend_dist).resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not found."})
        f = (_dist / path).resolve()
        if path and f.is_file() and _dist in f.parents:      # never serve anything outside the dist folder
            return FileResponse(f)
        return FileResponse(_dist / "index.html")
