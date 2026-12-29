from contextlib import asynccontextmanager
import logging
import uvicorn
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from app.config import settings
from app.routers.auth import router as auth_router
from app.routers.health import router as health_router
from app.routers.research import router as research_router
from app.routers.stocks import router as stocks_router
from app.routers.watchlist import router as watchlist_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Validate runtime production environment configuration before accepting traffic."""
    settings.validate_production_readiness()
    yield


# Validate immediately when imported in production mode so misconfigured workers fail fast
settings.validate_production_readiness()

# Initialize FastAPI application with Swagger metadata
app = FastAPI(
    title=settings.APP_NAME,
    description="Multi-Agent Stock Research Analyst API – Module 1: User Authentication & Workspace | Module 2: Multi-Agent Stock Research",
    version="1.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    swagger_ui_parameters={"persistAuthorization": True},
    lifespan=lifespan,
)

logger = logging.getLogger("fincrew.app")


@app.exception_handler(OperationalError)
async def sqlalchemy_operational_error_handler(_request: Request, exc: OperationalError):
    """Return structured 503 JSON when PostgreSQL is unreachable instead of plain-text 500."""
    logger.error("Database operational error: %s", exc.__class__.__name__)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "detail": "Database connection unavailable. Please verify PostgreSQL is running."
        },
    )

# CORS Configuration for Frontend (React / Vite)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount Routers
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(research_router)
app.include_router(watchlist_router)
app.include_router(stocks_router)


@app.get("/", summary="Root Endpoint")
def root():
    """
    Root endpoint providing basic API info and navigation links.
    """
    return {
        "message": f"Welcome to {settings.APP_NAME} API",
        "docs": "/docs",
        "health": "/api/health",
        "db_health": "/api/db-health",
        "auth_endpoints": {
            "register": "POST /api/auth/register",
            "login": "POST /api/auth/login",
            "me": "GET /api/auth/me",
            "preferences": "GET|PUT /api/auth/preferences",
            "logout": "POST /api/auth/logout",
        },
        "research_endpoints": {
            "analyze": "POST /api/research/analyze",
            "create_session": "POST /api/research/sessions",
            "start_session": "POST /api/research/sessions/{session_id}/start",
            "list_sessions": "GET /api/research/sessions",
            "get_session": "GET /api/research/sessions/{session_id}",
            "get_report": "GET /api/research/sessions/{session_id}/report",
            "generate_ai_report": "POST /api/research/sessions/{session_id}/report/generate",
            "export_report": "GET /api/research/sessions/{session_id}/export",
            "compare": "POST /api/research/compare",
            "workspace_analytics": "GET /api/research/analytics/summary",
            "delete_session": "DELETE /api/research/sessions/{session_id}",
        },
        "watchlist_endpoints": {
            "list": "GET /api/watchlist",
            "add": "POST /api/watchlist",
            "delete": "DELETE /api/watchlist/{item_id}",
        },
        "stock_endpoints": {
            "search": "GET /api/stocks/search?q=company_name",
        },
    }


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=settings.PORT,
        reload=settings.DEBUG and not settings.is_production,
    )
