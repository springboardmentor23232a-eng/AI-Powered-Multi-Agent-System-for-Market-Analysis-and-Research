"""Logging, request timing and simple rate limiting (spec: "logging and access controls")."""
import logging
import time
import uuid
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse

from .config import settings

log = logging.getLogger("app.access")


def setup_logging() -> None:
    logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")


class RateLimiter:
    """Sliding one-minute window per (client, bucket). In memory: fine for one server process; use Redis/Caddy limits when scaling out."""

    def __init__(self):
        self.hits: dict[tuple, deque] = defaultdict(deque)

    def allow(self, key: tuple, limit: int, now: float | None = None) -> bool:
        if limit <= 0:
            return True
        now = time.monotonic() if now is None else now
        q = self.hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


limiter = RateLimiter()


def bucket(request: Request) -> tuple[str, int] | None:
    p, m = request.url.path, request.method
    if m == "POST" and p in ("/api/auth/login", "/api/auth/register"):
        return "auth", settings.rate_limit_auth_per_minute
    if m == "POST" and p == "/api/research":
        return "research", settings.rate_limit_research_per_minute
    return None


async def access_log(request: Request, call_next):
    rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    b = bucket(request)
    client = request.client.host if request.client else "unknown"
    if b and not limiter.allow((client, b[0]), b[1]):
        log.warning("rate limited %s %s client=%s rid=%s", request.method, request.url.path, client, rid)
        return JSONResponse(status_code=429, content={"detail": "Too many requests. Please wait a minute and try again."},
                            headers={"Retry-After": "60", "X-Request-ID": rid})
    t0 = time.perf_counter()
    try:
        resp = await call_next(request)
    except Exception:
        log.exception("unhandled error %s %s rid=%s", request.method, request.url.path, rid)
        raise
    ms = (time.perf_counter() - t0) * 1000
    resp.headers["X-Request-ID"] = rid
    resp.headers["X-Response-Time-ms"] = f"{ms:.0f}"
    log.info("%s %s -> %s in %.0f ms rid=%s", request.method, request.url.path, resp.status_code, ms, rid)   # never logs bodies, cookies or tokens
    return resp
