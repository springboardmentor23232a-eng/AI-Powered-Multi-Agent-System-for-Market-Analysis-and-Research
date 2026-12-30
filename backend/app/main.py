"""FastAPI application entry point with TrustedHost, CORS, HTTPS/security headers, logging, and Swagger docs."""

from contextlib import asynccontextmanager
import logging
import time
from typing import Any
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings, get_settings
from app.database import engine, init_db
from app.routers import auth, reports, research, stocks, watchlist
from app.utils.security import redact_sensitive_text

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def _sanitize_validation_errors(errors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Strip raw submitted input values from 422 responses so passwords/tokens are never echoed."""
    sanitized: list[dict[str, Any]] = []
    for err in errors:
        sanitized.append(
            {
                "loc": list(err.get("loc", ())),
                "msg": redact_sensitive_text(str(err.get("msg", "Invalid input"))),
                "type": str(err.get("type", "value_error")),
            }
        )
    return sanitized


def create_app(app_settings: Settings | None = None, *, initialize_db: bool = True) -> FastAPI:
    """Build and configure the FastAPI application with security middleware and safe handlers."""
    cfg = app_settings or get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # Fail fast in production if required security configuration is missing or weak
        cfg.validate_production_security()
        if not cfg.is_production and cfg.uses_default_jwt_secret:
            logger.warning(
                "Using development JWT secret configuration. Set a strong 32+ char JWT_SECRET_KEY before production deployment."
            )
        if initialize_db:
            init_db()
        yield

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "AI-powered multi-agent equity research platform powered by FastAPI, "
            "LangGraph, yfinance, pandas, and PostgreSQL/SQLite."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    if cfg.enforce_https:
        application.add_middleware(HTTPSRedirectMiddleware)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
    )

    # Outer Host header validation (runs before CORS and route dispatch)
    application.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=cfg.allowed_hosts,
    )

    @application.middleware("http")
    async def request_logging_and_security_headers(request: Request, call_next):
        """Log HTTP method/path/status/latency and attach baseline security headers."""
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        logger.info(
            "%s %s -> %d (%.1f ms)",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if cfg.enforce_https or request.headers.get("x-forwarded-proto") == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "detail": "Input validation error",
                "errors": _sanitize_validation_errors(list(exc.errors())),
            },
        )

    @application.exception_handler(SQLAlchemyError)
    async def sqlalchemy_exception_handler(_request: Request, exc: SQLAlchemyError):
        logger.error("Database error encountered (%s): %s", type(exc).__name__, redact_sensitive_text(str(exc)))
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "A database error occurred while processing the request."},
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.error("Unhandled server error (%s): %s", type(exc).__name__, redact_sensitive_text(str(exc)))
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An internal server error occurred."},
        )

    @application.get("/health", tags=["Health"])
    def health_check():
        """Service and database connectivity health check."""
        db_ok = True
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            db_ok = False
        return {
            "status": "healthy" if db_ok else "degraded",
            "database_connected": db_ok,
            "database_backend": cfg.database_backend,
            "llm_configured": cfg.has_llm_config,
            "llm_provider": (
                "ollama"
                if cfg.is_local_ollama
                else ("groq" if cfg.is_groq else ("openai-compatible" if cfg.resolved_llm_base_url else "openai"))
            ),
            "llm_model": cfg.llm_model,
            "is_free_local_llm": cfg.is_local_ollama,
            "news_api_configured": cfg.has_news_api_key,
            "provider": cfg.market_data_provider,
            "enforce_https": cfg.enforce_https,
        }

    application.include_router(auth.router)
    application.include_router(stocks.router)
    application.include_router(research.router)
    application.include_router(reports.router)
    application.include_router(watchlist.router)
    return application


app = create_app()
