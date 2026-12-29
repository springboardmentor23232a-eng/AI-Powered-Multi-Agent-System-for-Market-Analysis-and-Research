import httpx

from app.tools.smoke_test import Smoke


def test_smoke_passes_against_the_app(client):
    # TestClient is an httpx.Client subclass, so the real script runs against the in-process app
    sm = Smoke("http://testserver", allow_http=True, client=client)
    ok = sm.run()
    failed = [r for r in sm.results if r[1] == "FAIL"]
    assert ok and not failed, failed
    names = {r[0] for r in sm.results}
    assert {"Register", "Login", "Start research", "Download report.zip", "POST without CSRF token is refused"} <= names


def test_smoke_reports_unreachable():
    def boom(request):
        raise httpx.ConnectError("down")
    sm = Smoke("https://nowhere.invalid", allow_http=False, client=httpx.Client(transport=httpx.MockTransport(boom)))
    assert sm.run() is False and any(n == "Server reachable" and s == "FAIL" for n, s, _ in sm.results)
