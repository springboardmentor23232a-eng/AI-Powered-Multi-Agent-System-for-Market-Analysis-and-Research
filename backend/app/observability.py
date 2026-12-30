"""Production basics: logging, request IDs, security headers and start-up checks on the settings.

Logs contain the method, path (no query string), status and duration. They never contain request bodies, passwords, tokens or API keys."""
import logging
import os
import time
import uuid
from typing import Any

log = logging.getLogger("app.request")


def setup_logging() -> None:
    level = getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO)
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    root.setLevel(level)


def production_problems(environment: str, secret_key: str, cors_origins: list) -> list:
    """Why this configuration is not safe to run in production (empty list = acceptable)."""
    if (environment or "").lower() != "production":
        return []
    p = []
    if secret_key in ("", "dev-only-change-me", "change-me") or len(secret_key) < 32:
        p.append("SECRET_KEY must be set to a random value of at least 32 characters.")
    if "*" in cors_origins:
        p.append("CORS_ORIGINS must list the exact frontend address, not '*'.")
    if not cors_origins:
        p.append("CORS_ORIGINS must list the frontend address.")
    return p


def install(app: Any, environment: str) -> None:
    prod = (environment or "").lower() == "production"

    @app.middleware("http")
    async def request_log(request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        t0 = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception("%s %s failed rid=%s", request.method, request.url.path, rid)
            raise
        ms = (time.perf_counter() - t0) * 1000
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if prod:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.url.path != "/health":
            log.info("%s %s %s %.0fms rid=%s", request.method, request.url.path, response.status_code, ms, rid)
        return response
