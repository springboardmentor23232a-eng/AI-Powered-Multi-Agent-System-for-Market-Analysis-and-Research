"""Drop-in FastAPI production hardening: HTTPS, CORS, structured logging, and security headers.

Usage in backend/app/main.py:
    from app.production_config import configure_production_app
    app = FastAPI(title="Multi-Agent Stock Research Platform")
    configure_production_app(app)
"""
from __future__ import annotations

import logging
import os
import time
from typing import Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware


def get_allowed_origins() -> list[str]:
    raw = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    app_env = os.getenv("APP_ENV", "development").lower()
    if app_env == "production" and "*" in origins:
        raise ValueError("Wildcard CORS ('*') is not permitted when APP_ENV=production.")
    return origins


def configure_logging() -> logging.Logger:
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    return logging.getLogger("stock_research.api")


def configure_production_app(app: FastAPI) -> None:
    logger = configure_logging()
    app_env = os.getenv("APP_ENV", "development").lower()
    enable_https_redirect = os.getenv("ENABLE_HTTPS_REDIRECT", "false").lower() == "true"

    # 1. HTTPS enforcement (enable behind a TLS-terminating proxy or direct HTTPS)
    if app_env == "production" and enable_https_redirect:
        app.add_middleware(HTTPSRedirectMiddleware)

    # 2. Structured request logging + security headers (added BEFORE CORS so CORS wraps all responses)
    @app.middleware("http")
    async def observability_and_security_headers(request: Request, call_next: Callable) -> Response:
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.exception("UNHANDLED %s %s | %.1f ms", request.method, request.url.path, elapsed_ms)
            raise

        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "%s %s | status=%d | %.1f ms",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )

        # Security headers
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if app_env == "production":
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

    # 3. CORS configuration (added LAST so it is outermost and handles OPTIONS preflights cleanly)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_allowed_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
