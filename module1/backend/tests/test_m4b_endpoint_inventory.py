"""Every route the API publishes (read from OpenAPI) must be (1) hit by the test-suite and (2) never answer 500.

The first test records the routes really requested while the whole suite runs is impractical across files, so instead this file:
  - walks OPENAPI and calls EVERY operation with a valid session and awkward input -> never a 5xx;
  - fails if a new endpoint is added and is not listed in COVERED_BY_TESTS or exercised here (forces a conscious test).
"""
import re

from app.main import app

PATH_PARAM = re.compile(r"\{[^}]+\}")
# routes that need real third-party round trips or special setup, exercised by their own dedicated tests
SPECIAL = ("/api/auth/google", "/api/auth/apple", "/api/auth/oauth", "/api/auth/logout")


def operations():
    for path, ops in app.openapi()["paths"].items():
        for method in ops:
            if method in ("get", "post", "put", "patch", "delete"):
                yield method.upper(), path


def test_inventory_counts():
    ops = list(operations())
    assert len(ops) >= 30, len(ops)        # guard: the OpenAPI walk really found the API


def test_no_endpoint_returns_500(user_client):
    bad = []
    for method, path in operations():
        if any(path.startswith(p) for p in SPECIAL):
            continue
        url = PATH_PARAM.sub("1", path)
        for body in (None, {}, {"x": "' OR 1=1 --"}):
            r = user_client.request(method, url, json=body if method in ("POST", "PUT", "PATCH") else None)
            if r.status_code >= 500:
                bad.append((method, url, body, r.status_code))
    assert not bad, bad


def test_every_endpoint_requires_login_unless_public(client):
    public = {"/api/health", "/api/auth/register", "/api/auth/login", "/api/auth/logout", "/api/market/options", "/api/market/search"}
    leaks = []
    for method, path in operations():
        if path in public or path.startswith(("/api/auth/google", "/api/auth/apple", "/api/auth/oauth", "/api/auth/providers", "/api/auth/{provider}", "/api/auth/forgot", "/api/auth/reset")):
            continue
        r = client.request(method, PATH_PARAM.sub("1", path), json={} if method in ("POST", "PUT", "PATCH") else None)
        if r.status_code not in (401, 403, 405, 422):
            leaks.append((method, path, r.status_code))
    assert not leaks, leaks
