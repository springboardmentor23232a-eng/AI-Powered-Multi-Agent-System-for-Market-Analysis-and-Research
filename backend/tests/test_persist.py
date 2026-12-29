import sys
from datetime import datetime, timezone
from types import SimpleNamespace

sys.path.insert(0, "tests")
import test_supervisor as ts  # noqa: E402
from app.supervisor import persist  # noqa: E402
from app.supervisor.graph import Ctx, execute  # noqa: E402

NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)
COL = SimpleNamespace(collection_id=7, ticker="AAPL", market="NASDAQ", company_name="Apple Inc.", source="Yahoo Finance")


def state(**kw):
    seen = []
    ctx = Ctx(db=None, provider=None, user_id=1, agents=ts.agents(**kw), max_retries=2, backoff=0, sleep=lambda s: None, progress=seen.append)
    st = execute(ctx, "Full research report on AAPL", force_builtin=True)
    return st, seen


def test_progress_is_reported_after_every_node_and_shows_running_tasks():
    st, seen = state()
    assert len(seen) >= 15 and seen[0]["log"] and seen[-1]["tasks"]
    assert any(any(t["status"] == "running" for t in s.get("tasks", {}).values()) for s in seen)   # live status was visible mid-run
    assert [s for s in seen if s.get("plan")][0]["plan"][0]["name"] == "Market data"


def test_agent_results_one_row_per_task_with_error_for_unavailable():
    st, _ = state(news=ts.flaky(99, ts.ProviderError("no news")))
    rows = {r["agent_name"]: r for r in persist.agent_result_rows(st, COL)}
    assert set(rows) == {"Market data", "Fundamental", "Technical", "News", "Risk"}
    assert rows["News"]["status"] == "unavailable" and rows["News"]["output_json"] is None and "no news" in rows["News"]["error_message"] and rows["News"]["attempts"] == 3
    assert rows["Technical"]["status"] == "completed" and rows["Technical"]["output_json"]["verdict"] and rows["Market data"]["output_json"]["collection_id"] == 7


def test_source_documents_cover_news_filings_prices_and_statements_with_hashes():
    st, _ = state()
    docs = persist.source_document_rows(st, NOW)
    types = {d["source_type"] for d in docs}
    assert {"price_history", "financial_statements", "news", "official_filing"} <= types
    assert all(len(d["content_hash"]) == 64 and d["retrieved_at"] == NOW for d in docs)
    news = [d for d in docs if d["source_type"] in ("news", "official_filing", "press_release")]
    assert len(news) == st["results"]["News"]["articles_used"] and all(d["published_at"] and d["title"] for d in news)
    assert len({d["content_hash"] for d in news}) == len(news)       # distinct stories hash differently


def test_final_fields_and_report_summary():
    st, _ = state(news=ts.flaky(99, ts.ProviderError("offline")))
    f = persist.final_fields(st, COL)
    assert f["status"] == "Partial" and f["completed_tasks"] == 4 and f["total_tasks"] == 5 and "News:" in f["error_message"] and f["report"].startswith("# Research report")
    rep = st["report"]
    assert "unavailable: News" in rep["summary"] and rep["limitations"] and all(isinstance(x, str) for x in rep["limitations"])
    full, _ = state()
    assert persist.final_fields(full, COL)["status"] == "Completed"
    assert persist.result_json(full, 2)["engine"] and "tasks" in persist.result_json(full, 2)
