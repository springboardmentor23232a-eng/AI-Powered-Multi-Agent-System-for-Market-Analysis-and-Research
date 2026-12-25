"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import database
from app.config import get_settings
from app.routers import auth, history, market, preferences, research, sources, watchlist

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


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
    app = FastAPI(title=settings.app_name, version="0.3.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
        expose_headers=["Content-Disposition"],  # the download file names (StockIT_TCS_2026-12-24_report.pdf)
    )
    for r in (auth.router, preferences.router, watchlist.router, market.router, research.router, history.router, sources.router):
        app.include_router(r)

    @app.get("/api/health", tags=["health"])
    def health() -> dict:
        return {"status": "ok", "llm_enabled": settings.llm_enabled, "market_data_provider": settings.market_data_provider}

    return app


app = create_app()
