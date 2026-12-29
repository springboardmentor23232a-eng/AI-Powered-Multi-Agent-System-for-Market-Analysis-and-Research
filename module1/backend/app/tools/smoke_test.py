"""Post-deployment smoke test (run it AFTER you deploy; it tests the live URL, not your laptop).

  python -m app.tools.smoke_test https://your-app.onrender.com
  python -m app.tools.smoke_test http://localhost:8000 --allow-http     # local check (HTTPS checks are reported as skipped)

Checks: health, HTTPS + HSTS, security headers, cookie flags (HttpOnly / Secure / SameSite), CSRF protection,
register -> login -> start research -> report -> PDF/Markdown/ZIP downloads, and that another request without login is refused.
It creates one throw-away user named smoke-<random>@example.com (it cannot delete it - remove it from the database if you care).
Exit code 0 = all checks passed, 1 = something failed. Needs internet only to reach the URL you give it.
"""
import argparse
import secrets
import sys
import time

import httpx


class Smoke:
    def __init__(self, base: str, allow_http: bool, client: httpx.Client | None = None, timeout: float = 30.0):
        self.base = base.rstrip("/")
        self.allow_http = allow_http
        self.c = client or httpx.Client(timeout=timeout, follow_redirects=False)
        self.results: list[tuple[str, str, str]] = []

    def rec(self, name, ok, detail="", skip=False):
        self.results.append((name, "SKIP" if skip else "PASS" if ok else "FAIL", detail))
        return ok

    def url(self, p):
        return self.base + p

    def run(self) -> bool:
        https = self.base.startswith("https://")
        self.rec("URL uses HTTPS", https, self.base, skip=(not https and self.allow_http))
        try:
            h = self.c.get(self.url("/api/health"))
        except httpx.HTTPError as e:
            self.rec("Server reachable", False, f"{type(e).__name__}: {e}")
            return False
        self.rec("Health endpoint answers 200", h.status_code == 200, h.text[:80])
        hd = h.headers
        for k, v in (("x-content-type-options", "nosniff"), ("x-frame-options", "DENY"), ("referrer-policy", None)):
            self.rec(f"Header {k}", hd.get(k) is not None and (v is None or hd.get(k) == v), hd.get(k, "missing"))
        self.rec("HSTS header (HTTPS only)", "strict-transport-security" in hd, hd.get("strict-transport-security", "missing"), skip=not https)
        if self.base.startswith("https://"):
            try:
                r = httpx.get("http://" + self.base[8:] + "/api/health", timeout=15, follow_redirects=False)
                self.rec("Plain HTTP redirects to HTTPS", r.status_code in (301, 302, 307, 308) and str(r.headers.get("location", "")).startswith("https://"), f"HTTP {r.status_code}")
            except httpx.HTTPError as e:
                self.rec("Plain HTTP redirects to HTTPS", True, f"port 80 closed ({type(e).__name__}) - acceptable", skip=True)
        self.rec("Protected API refuses anonymous requests", self.c.get(self.url("/api/research")).status_code == 401)

        email, pw = f"smoke-{secrets.token_hex(4)}@example.com", "Sm0ke-Test-" + secrets.token_hex(4)
        r = self.c.post(self.url("/api/auth/register"), json={"full_name": "Smoke Test", "email": email, "password": pw, "confirm_password": pw})
        if not self.rec("Register", r.status_code == 201, f"HTTP {r.status_code} {r.text[:80]}"):
            return self.done()
        r = self.c.post(self.url("/api/auth/login"), json={"email": email, "password": pw})
        if not self.rec("Login", r.status_code == 200, f"HTTP {r.status_code}"):
            return self.done()
        setc = " ".join(r.headers.get_list("set-cookie")).lower()
        self.rec("Auth cookie is HttpOnly", "httponly" in setc, setc[:60])
        self.rec("Auth cookie is Secure (HTTPS only)", "secure" in setc, "", skip=not https)
        self.rec("Auth cookie has SameSite", "samesite" in setc)
        csrf = r.json().get("csrf_token", "")
        body = {"ticker": "AAPL", "market": "NASDAQ", "analysis_period": "3M"}
        self.rec("POST without CSRF token is refused", self.c.post(self.url("/api/research"), json=body).status_code in (401, 403))
        hdr = {"X-CSRF-Token": csrf}
        r = self.c.post(self.url("/api/research"), json=body, headers=hdr)
        if not self.rec("Start research", r.status_code == 201, f"HTTP {r.status_code} {r.text[:80]}"):
            return self.done()
        tid = r.json()["task_id"]
        status, t0 = "Pending", time.time()
        while time.time() - t0 < 180 and status not in ("Completed", "Failed", "Partial"):
            time.sleep(2)
            status = self.c.get(self.url(f"/api/research/{tid}")).json().get("status", "?")
        self.rec("Research finishes", status in ("Completed", "Partial"), f"status {status} after {time.time() - t0:.0f}s")
        for ext, magic in (("pdf", b"%PDF-"), ("md", b"# "), ("zip", b"PK")):
            d = self.c.get(self.url(f"/api/research/{tid}/report.{ext}"))
            self.rec(f"Download report.{ext}", d.status_code == 200 and d.content.startswith(magic), f"HTTP {d.status_code}, {len(d.content)} bytes")
        ev = self.c.get(self.url(f"/api/research/{tid}/evaluation"))
        self.rec("Evaluation endpoint works", ev.status_code == 200 and ev.json().get("available") is True)
        return self.done()

    def done(self) -> bool:
        return not any(s == "FAIL" for _, s, _ in self.results)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("--allow-http", action="store_true", help="local testing: do not fail because the URL is not HTTPS")
    a = ap.parse_args(argv)
    sm = Smoke(a.url, a.allow_http)
    ok = sm.run()
    for name, st, detail in sm.results:
        print(f"[{st}] {name}" + (f"  - {detail}" if detail else ""))
    fails = sum(s == "FAIL" for _, s, _ in sm.results)
    print(f"\n{len(sm.results)} checks, {fails} failed -> {'ALL GOOD' if ok else 'FIX THE FAILED ITEMS'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
