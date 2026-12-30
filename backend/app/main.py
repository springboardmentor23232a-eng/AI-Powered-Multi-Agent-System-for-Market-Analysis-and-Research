"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from app import database
from app.config import APP_VERSION, get_settings
from app.request_logging import REQUEST_ID_HEADER, RequestLoggingMiddleware
from app.routers import auth, evaluation, history, market, preferences, research, sources, watchlist

_level = getattr(logging, get_settings().log_level.upper(), None)
logging.basicConfig(level=_level if isinstance(_level, int) else logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# Uvicorn's access log prints the full URL including the query string; the request log middleware replaces it with a
# line that leaves the query string out (see app/request_logging.py).
logging.getLogger("uvicorn.access").disabled = True


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.check_production_safety()
    database.init_engine()
    # Creates tables on first run. For schema changes later, add Alembic migrations.
    database.create_tables()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version=APP_VERSION, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,  # CORS_ORIGINS in the environment
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token", REQUEST_ID_HEADER],
        # the download file names (StockIT_TCS_2026-12-24_report.pdf) and the request id
        expose_headers=["Content-Disposition", REQUEST_ID_HEADER],
    )
    app.add_middleware(RequestLoggingMiddleware)  # outermost: also logs requests CORS answers itself
    for r in (auth.router, preferences.router, watchlist.router, market.router, research.router, history.router, sources.router,
              evaluation.router):
        app.include_router(r)

    @app.get("/api/health", tags=["health"])
    def health(response: Response) -> dict:
        """No sign-in needed. Says whether the API and its database answer; reveals no settings or secrets."""
        db_ok = database.ping()
        if not db_ok:
            response.status_code = 503
        settings = get_settings()
        return {"status": "ok" if db_ok else "degraded", "version": APP_VERSION, "db": "ok" if db_ok else "error",
                "llm_enabled": settings.llm_enabled, "market_data_provider": settings.market_data_provider,
                "run_mode": settings.run_mode}

    return app


app = create_app()
