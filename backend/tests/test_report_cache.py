"""The in-memory cache of built PDF and Excel files: a repeat download of the same report reuses the bytes, a regenerated
report (new id or creation time) is built again, and the cache stays bounded."""

from app.routers import research as research_router
from app.workflow import report_cache
from tests.test_report_agent import run


def test_get_or_build_builds_once_per_key_and_is_bounded():
    report_cache.clear()
    calls = []

    def build(tag):
        return lambda: (calls.append(tag), tag.encode())[1]

    assert report_cache.get_or_build(("a",), build("a")) == b"a"
    assert report_cache.get_or_build(("a",), build("a")) == b"a"
    assert calls == ["a"]
    assert report_cache.get_or_build(("a2",), build("a2")) == b"a2"
    assert calls == ["a", "a2"]
    for i in range(report_cache.MAX_ENTRIES + 5):
        report_cache.get_or_build(("bulk", i), lambda i=i: b"x")
    assert len(report_cache._entries) == report_cache.MAX_ENTRIES
    assert ("a",) not in report_cache._entries  # oldest entries were dropped
    report_cache.clear()


def test_repeat_pdf_download_is_served_from_cache(auth_client, monkeypatch):
    report_cache.clear()
    tid, _detail, _rep = run(auth_client, {"request_text": "Full analysis of ACME"})
    built = []
    real = research_router.full_pdf

    def counting(task):
        built.append(task.task_id)
        return real(task)

    monkeypatch.setattr(research_router, "full_pdf", counting)
    first = auth_client.get(f"/api/research/{tid}/report.pdf")
    second = auth_client.get(f"/api/research/{tid}/report.pdf")
    assert first.status_code == second.status_code == 200
    assert first.content == second.content and first.content.startswith(b"%PDF")
    assert built == [tid]  # built once, the second download came from the cache
    report_cache.clear()
