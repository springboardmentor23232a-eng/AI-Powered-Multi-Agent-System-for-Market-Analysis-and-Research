from types import SimpleNamespace as R

from app import evaluation
from tests.test_m3_supervisor import start

CONTENT = {"report": {"sources": [{"name": "A", "url": "https://a.example.com/x"}, {"name": "B", "url": "https://b.example.com/"},
                                   {"name": "C", "url": "https://c.example.com/"}, {"name": "D", "url": "https://d.example.com/"},
                                   {"name": "Local", "url": "http://127.0.0.1/admin"}, {"name": "Demo", "url": "https://x.example.com", "synthetic": True}]},
           "agents": {"news": {"articles": [{"title": "Headline", "url": "https://n.example.com/1"}], "announcements": []}}}


def fake(method, url, **kw):
    if "a.example" in url:
        return R(status_code=200)
    if "b.example" in url:
        return R(status_code=405) if method == "HEAD" else R(status_code=200)   # HEAD refused -> falls back to GET
    if "c.example" in url:
        return R(status_code=404)
    if "d.example" in url:
        return R(status_code=403)
    if "n.example" in url:
        raise TimeoutError()
    raise AssertionError("must not open " + url)


def test_verify_links_classifies(monkeypatch):
    out = evaluation.verify_links(CONTENT, fetch=fake)
    res = {l["label"]: l["result"] for l in out["links"]}
    assert res == {"A": "ok", "B": "ok", "C": "broken", "D": "blocked", "Local": "skipped", "Headline": "unreachable"}
    assert (out["checked"], out["ok"], out["blocked"], out["broken"]) == (5, 2, 1, 2) and out["score"] == 0.6   # synthetic links are never opened


def test_limit():
    big = {"report": {"sources": [{"name": f"s{i}", "url": f"https://a.example.com/{i}"} for i in range(30)]}}
    out = evaluation.verify_links(big, fetch=lambda m, u, **k: R(status_code=200), limit=10)
    assert out["checked"] == 10 and out["not_checked_limit"] == 20


def test_endpoint(user_client, monkeypatch):
    tid = start(user_client)
    monkeypatch.setattr(evaluation, "verify_links", lambda content, **kw: {"checked": 0, "links": []})
    assert user_client.post(f"/api/research/{tid}/verify-links").json()["checked"] == 0
    assert user_client.post("/api/research/99999/verify-links").status_code == 404
