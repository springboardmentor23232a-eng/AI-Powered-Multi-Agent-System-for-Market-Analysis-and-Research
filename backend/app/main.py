from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from . import models  # Import models before create_all so SQLAlchemy knows every table.
from .config import settings
from .database import Base, engine, ensure_schema_columns
from .routers.auth import router as auth_router
from .routers.market_data import router as market_data_router
from .routers.trading import router as trading_router
from .routers.workspace import router as workspace_router
from .services.fundamentals import load_pipeline

import logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Convenient for this learning project. Use Alembic migrations for production.
    try:
        Base.metadata.create_all(bind=engine)
        ensure_schema_columns(engine)
    except Exception as exc:
        logger.warning("Database initialization failed (%s). Check the configured database connection.", type(exc).__name__)
    load_pipeline()
    yield



app = FastAPI(
    title=settings.app_name,
    version="3.0.0",
    description="Authentication, market data, and fundamental analysis APIs.",
    lifespan=lifespan,
)

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret_key,
    same_site=settings.cookie_samesite,
    https_only=settings.cookie_secure,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
    expose_headers=["X-CSRF-Token"],
)

app.include_router(auth_router)
app.include_router(workspace_router)
app.include_router(market_data_router)
app.include_router(trading_router)



@app.get("/api/health")
def health():
    return {"status": "ok", "service": settings.app_name}


@app.exception_handler(OperationalError)
async def database_unavailable(_request: Request, error: OperationalError):
    logger.warning("Database operation failed (%s).", type(error.orig).__name__)
    return JSONResponse(status_code=503, content={
        "detail": "The account database is unavailable. Try again once its connection is restored."
    })


@app.get("/api/ready")
def readiness():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ready"}
