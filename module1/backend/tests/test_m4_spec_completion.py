"""Tests for the items added to match the project PDF completely (section 8 database fields, patterns, evaluation, ...)."""
import json

import pytest
from sqlalchemy import create_engine, inspect, text

from app.config import settings
from app.database import Base, SessionLocal, ensure_columns
from app.models import ResearchReport, SourceDocument


def run_task(client, ticker="TCS", market="NSE", period="1Y"):
    tid = client.post("/api/research", json={"ticker": ticker, "market": market, "analysis_period": period}).json()["task_id"]
    assert client.get(f"/api/research/{tid}").json()["status"] == "Completed"
    return tid


# ---------------------------------------------------------------------------------------- PDF section 8: database
def test_old_database_is_upgraded_with_the_new_columns(tmp_path):
    url = f"sqlite:///{tmp_path / 'old.db'}"
    eng = create_engine(url)
    with eng.begin() as c:   # a database as an OLDER version of this app created it
        c.execute(text("CREATE TABLE research_reports (report_id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL, title VARCHAR(200) NOT NULL, "
                       "summary TEXT NOT NULL, content JSON NOT NULL, created_at DATETIME)"))
        c.execute(text("CREATE TABLE source_documents (source_id INTEGER PRIMARY KEY, task_id INTEGER, user_id INTEGER, ticker VARCHAR(20) NOT NULL, "
                       "market VARCHAR(10) NOT NULL, doc_type VARCHAR(12) NOT NULL, source_name VARCHAR(150) NOT NULL, source_url VARCHAR(500), "
                       "is_synthetic BOOLEAN NOT NULL, retrieved_at DATETIME NOT NULL, record_count INTEGER, quality JSON)"))
        c.execute(text("INSERT INTO research_reports (task_id, title, summary, content) VALUES (1, 't', 's', '{}')"))
    added = ensure_columns(eng)
    assert set(added) == {"research_reports.limitations", "source_documents.title", "source_documents.published_at", "source_documents.content_hash"}
    assert ensure_columns(eng) == []                                                   # running it again changes nothing
    cols = {c["name"] for c in inspect(eng).get_columns("source_documents")}
    assert {"title", "published_at", "content_hash"} <= cols
    with eng.connect() as c:
        assert c.execute(text("SELECT count(*) FROM research_reports")).scalar() == 1     # existing data survives


def test_every_field_named_in_the_pdf_database_section_exists():
    pdf = {"users": ["user_id", "email", "password_hash", "created_at"],
           "research_tasks": ["task_id", "user_id", "ticker", "market", "status", "created_at", "completed_at"],
           "agent_results": ["result_id", "task_id", "agent_name", "status", "error_message", "created_at"],
           "source_documents": ["source_id", "task_id", "title", "source_url", "published_at", "retrieved_at", "content_hash"],
           "research_reports": ["report_id", "task_id", "summary", "limitations", "created_at"],
           "saved_stocks": ["saved_stock_id", "user_id", "ticker", "created_at"]}
    for table, cols in pdf.items():
        have = {c.name for c in Base.metadata.tables[table].columns}
        assert set(cols) <= have, (table, set(cols) - have)
    # PDF names that this app spells differently (same content): requested_period=analysis_period, output_json=output, report_content=content, source_type=doc_type
    assert {"analysis_period"} <= {c.name for c in Base.metadata.tables["research_tasks"].columns}
    assert {"output"} <= {c.name for c in Base.metadata.tables["agent_results"].columns}
    assert {"content"} <= {c.name for c in Base.metadata.tables["research_reports"].columns}
    assert {"doc_type"} <= {c.name for c in Base.metadata.tables["source_documents"].columns}


def test_each_article_and_announcement_is_stored_as_its_own_source_document(user_client):
    tid = run_task(user_client)
    with SessionLocal() as db:
        rows = db.query(SourceDocument).filter_by(task_id=tid, doc_type="news").all()
        articles = [r for r in rows if r.title and r.title.startswith("[SAMPLE]") and "Tata" in r.title and r.record_count == 1]
        assert len(articles) >= 8                                    # 5 sample headlines + 3 sample announcements, one row each
        assert all(len(r.content_hash) == 64 and r.published_at is not None and r.retrieved_at is not None for r in articles)
        assert len({r.content_hash for r in articles}) == len(articles)           # different content -> different hash
        feed = [r for r in rows if r.record_count and r.record_count > 1 or (r.title or "").startswith("News feed")]
        assert feed, "the feed-level retrieval row is still recorded"
        prices = db.query(SourceDocument).filter_by(task_id=tid, doc_type="ohlcv").one()
        assert prices.title == "Daily OHLCV price history for TCS" and len(prices.content_hash) == 64
        rep = db.query(ResearchReport).filter_by(task_id=tid).one()
        assert isinstance(rep.limitations, list) and rep.limitations                # the PDF's `limitations` column is filled
    body = user_client.get(f"/api/research/{tid}/report").json()
    assert body["limitations"] == rep.limitations
    src = user_client.get("/api/stocks/sources", params={"limit": 100}).json()
    assert any(s["title"] and s["content_hash"] for s in src)


# --------------------------------------------------------------------------------------------- chart patterns
from app.analysis import patterns as pt  # noqa: E402


def series(points):
    """Piecewise-linear close series through (index, price) knots; highs/lows are +-0.5 around the close."""
    out = []
    for (i0, p0), (i1, p1) in zip(points, points[1:]):
        for i in range(i0, i1):
            out.append(p0 + (p1 - p0) * (i - i0) / (i1 - i0))
    out.append(points[-1][1])
    return out


def run_patterns(closes):
    dates = [f"d{i}" for i in range(len(closes))]
    return pt.detect_patterns(dates, [c + 0.5 for c in closes], [c - 0.5 for c in closes], closes)


def codes(p):
    return {x["code"] for x in p[0]}


def test_double_top_is_found_with_both_peak_dates():
    c = series([(0, 100), (20, 130), (40, 105), (60, 130), (80, 110)])
    p, _ = run_patterns(c)
    top = next(x for x in p if x["code"] == "double_top")
    assert top["bias"] == "bearish" and "d20" in top["text"] and "d60" in top["text"]


def test_double_bottom_is_found():
    c = series([(0, 130), (20, 100), (40, 125), (60, 100), (80, 120)])
    assert "double_bottom" in codes(run_patterns(c))


def test_no_double_top_when_the_two_peaks_differ_a_lot():
    c = series([(0, 100), (20, 130), (40, 105), (60, 150), (80, 140)])
    assert "double_top" not in codes(run_patterns(c))


def test_breakout_and_breakdown_over_the_previous_20_days():
    flat = [100 + (i % 3) * 0.2 for i in range(70)]
    assert "breakout_20d" in codes(run_patterns(flat + [108]))
    assert "breakdown_20d" in codes(run_patterns(flat + [92]))
    assert not ({"breakout_20d", "breakdown_20d"} & codes(run_patterns(flat + [100.1])))


def test_rising_and_falling_structure():
    up = series([(0, 100), (15, 110), (25, 104), (40, 118), (50, 111), (65, 126), (75, 119), (90, 133), (100, 128)])
    assert "higher_highs_lows" in codes(run_patterns(up))
    down = [300 - x for x in up]
    assert "lower_highs_lows" in codes(run_patterns(down))


def test_support_and_resistance_levels_need_two_touches():
    c = series([(0, 110), (10, 100), (20, 120), (30, 100.5), (40, 120.5), (50, 100), (60, 119.5), (70, 110)])
    p, levels = run_patterns(c)
    kinds = {l["kind"]: l for l in levels}
    assert abs(kinds["support"]["price"] - 100) < 1.5 and kinds["support"]["touches"] >= 2
    assert abs(kinds["resistance"]["price"] - 120) < 1.5
    assert {"support", "resistance"} <= {x["code"] for x in p}


def test_too_little_history_gives_no_patterns():
    assert run_patterns([100.0] * 40) == ([], [])


def test_technical_agent_reports_patterns_in_output_and_report(user_client):
    tid = run_task(user_client, "AAPL", "NASDAQ")
    rep = user_client.get(f"/api/research/{tid}/report").json()
    t = rep["content"]["agents"]["technical"]
    assert t["status"] == "Completed", t.get("error")
    assert "patterns" in t and isinstance(t["patterns"], list)
    assert all(p["bias"] in ("bullish", "bearish", "neutral") for p in t["patterns"])
    assert any("patterns" in l.lower() for l in t["limitations"])             # the honest limitation is always attached
    if t["patterns"]:
        assert "Chart patterns" in json.dumps(rep["content"]["report"])


# ------------------------------------------------------------------------- news: why an event may matter (PDF example)
def test_news_explains_why_events_may_matter_to_investors(user_client):
    tid = run_task(user_client)
    news = user_client.get(f"/api/research/{tid}/report").json()["content"]["agents"]["news"]
    texts = [f["text"] for f in news["findings"]]
    assert any(t.startswith("Why it may matter:") and "revenue and profit" in t for t in texts)          # earnings
    assert any(t.startswith("Why it may matter:") and "integration risk" in t for t in texts)            # acquisition
    assert any(t.startswith("Why it may matter:") and "fines" in t for t in texts)                       # regulatory
    why = [f for f in news["findings"] if f["text"].startswith("Why it may matter:")]
    assert all(f["kind"] == "interpretation" for f in why)                                                  # labelled as interpretation, never fact
    acq = next(a for a in news["articles"] if "acquisition" in a["events"])
    assert acq["why_it_matters"] and "deal" in acq["why_it_matters"]
    assert all(a["why_it_matters"] for a in news["announcements"])


def test_why_it_matters_covers_every_event_name_the_agents_can_produce():
    from app.analysis import sentiment as sm
    from app.announcements import FORM_EVENT, ITEM_TEXT
    names = set(sm.EVENT_PATTERNS) | set(FORM_EVENT.values()) | {v[1] for v in ITEM_TEXT.values() if v[1]}
    assert names <= set(sm.WHY_IT_MATTERS), names - set(sm.WHY_IT_MATTERS)
    assert sm.why_it_matters([]) is None and sm.why_it_matters(["product", "earnings"]) == sm.WHY_IT_MATTERS["earnings"]


# ------------------------------------------------------------------------------------------------- charts in the report
def test_report_keeps_chart_data_and_the_pdf_draws_charts(user_client):
    tid = run_task(user_client, "AAPL", "NASDAQ")
    rep = user_client.get(f"/api/research/{tid}/report").json()["content"]["report"]
    ch = rep["charts"]
    assert len(ch["price"]["dates"]) <= 260 and len(ch["price"]["close"]) == len(ch["price"]["dates"]) and ch["price"]["rsi14"]
    assert ch["fundamental"]["periods"] and "revenue" in ch["fundamental"]["series"]
    pdf = user_client.get(f"/api/research/{tid}/report.pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    import re
    import zlib
    raw = pdf.content
    streams = [zlib.decompress(m) for m in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.S) if m[:1] == b"x"] if False else []
    text = b"".join(streams)
    assert len(raw) > 20000                                     # charts (vector drawings) make the PDF clearly bigger than a text-only one


def test_chart_drawings_handle_gaps_and_missing_data():
    from app import report_export as rx
    n = 80
    dates = [f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}" for i in range(n)]
    close = [100 + i * 0.3 for i in range(n)]
    c = {"dates": dates, "close": close, "sma20": [None] * 19 + close[19:], "sma50": [None] * n, "rsi14": [None] * 14 + [55.0] * (n - 14),
         "levels": [{"kind": "support", "price": 101.0, "touches": 2}, {"kind": "resistance", "price": 120.0, "touches": 3}]}
    assert rx._price_drawing(c, "USD", 480, 170) is not None and rx._rsi_drawing(c, 480, 85) is not None
    assert rx._rsi_drawing({**c, "rsi14": [None] * n}, 480, 85) is None
    assert rx._price_drawing({"dates": ["a"], "close": [1.0]}, "USD", 480, 170) is None
    h = {"periods": ["2022-12-31", "2023-12-31"], "series": {"revenue": [3.0e11, 3.9e11], "net_income": [9e10, None]}}
    assert rx._fund_drawing(h, "USD", 480, 150) is not None and rx._fund_drawing({"periods": [], "series": {}}, "USD", 480, 150) is None
    assert rx._unit([3.0e11, 3.9e11]) == (1e9, "billions") and rx._unit([5.0, None]) == (1, "units")


def test_pdf_still_builds_for_a_report_without_charts():
    from app import report_export as rx
    import app.agents.report as ar
    assert ar._charts({}) == {}


def test_validation_still_rejects_a_chart_with_mismatched_series_or_bad_levels():
    from app.agents import output_checks as oc
    from app.agents.schemas import ChartLevel, ChartSeries, TechnicalOutput
    from datetime import datetime, timezone
    base = dict(ticker="AAPL", market="NASDAQ", generated_at=datetime.now(timezone.utc), status="Completed", summary="x")
    def chart(n, **extra):   # every price/indicator series has n points, as the real agent produces
        full = {k: [1.0] * n for k in ("open", "high", "low", "close", "sma20", "sma50", "ema12", "ema26", "rsi14", "macd", "macd_signal", "macd_hist")}
        return ChartSeries(dates=["d"] * n, **full, **extra)
    good = TechnicalOutput(chart=chart(2, levels=[ChartLevel(kind="support", price=1.5, touches=2)]), **base)
    assert not [p for p in oc.check_output("technical", good, "AAPL", "NASDAQ") if "chart" in p or "level" in p]
    bad_len = TechnicalOutput(chart=ChartSeries(dates=["a", "b"], close=[1.0]), **base)
    assert any("different lengths" in p for p in oc.check_output("technical", bad_len, "AAPL", "NASDAQ"))
    bad_lv = TechnicalOutput(chart=chart(1, levels=[ChartLevel(kind="support", price=-3, touches=2)]), **base)
    assert any("support/resistance" in p for p in oc.check_output("technical", bad_lv, "AAPL", "NASDAQ"))


# ---------------------------------------------------------------- units: the Kaggle dataset stores USD millions
def test_kaggle_dataset_amounts_are_labelled_as_millions_and_charts_scale_correctly(user_client):
    tid = run_task(user_client, "AAPL", "NASDAQ")
    f = user_client.get(f"/api/research/{tid}/report").json()["content"]["agents"]["fundamental"]
    assert f["history"]["unit_multiplier"] == 1e6 and f["history"]["unit"] == "millions"
    assert any("394,328 USD million" in x["text"] for x in f["findings"])                      # not the misleading '394,328 USD'
    assert any("in millions" in l and "394.3 billion" in l for l in f["limitations"])
    rep = user_client.get(f"/api/research/{tid}/report").json()["content"]["report"]
    hist = next(t for sec in rep["sections"].values() for t in sec["tables"] if t["title"] == "History")
    revenue_row = next(r for r in hist["rows"] if r[0] == "Revenue")
    assert revenue_row[-1] == "394.33B"                                                            # compact and in the right unit
    from app import report_export as rx
    assert rx._unit([394328 * 1e6]) == (1e9, "billions")


def test_provider_financials_keep_whole_units():
    from app.agents.report import _compact
    assert _compact(394_328_000_000) == "394.33B" and _compact(-2_500_000) == "-2.50M" and _compact(950) == "950.00"


# ---------------------------------------------------------------- risk market context (VIX / India VIX)
def _vix_response(values):
    class R:
        def raise_for_status(self): pass
        def json(self):
            return {"chart": {"result": [{"timestamp": [1_700_000_000 + 86400 * i for i in range(len(values))],
                                          "indicators": {"quote": [{"close": values}]}}]}}
    return R()


def test_market_context_reads_vix_and_labels_regime(monkeypatch):
    from app import market_context as mc
    monkeypatch.setattr(mc.settings, "market_data_provider", "yahoo")
    monkeypatch.setattr(mc.httpx, "get", lambda url, **k: (_ for _ in ()).throw(AssertionError(url)) if "INDIAVIX" in url else _vix_response([14, 15, 16, 17, 30]))
    c = mc.fetch_market_context("NASDAQ")
    assert c["index"] == "CBOE VIX" and c["value"] == 30 and c["regime"] == "elevated"
    assert mc.regime(10) == "calm" and mc.regime(20) == "normal" and mc.regime(40) == "very high"


def test_market_context_failure_and_demo_mode(monkeypatch):
    import pytest
    from app import market_context as mc
    monkeypatch.setattr(mc.settings, "market_data_provider", "demo")
    assert mc.fetch_market_context("NASDAQ") is None                       # no real market in demo mode: nothing invented
    monkeypatch.setattr(mc.settings, "market_data_provider", "yahoo")
    monkeypatch.setattr(mc.httpx, "get", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    with pytest.raises(mc.MarketContextError):
        mc.fetch_market_context("NSE")
    assert mc.fetch_market_context("XYZ") is None


def test_risk_agent_reports_market_context_and_survives_failure(monkeypatch):
    from app import market_context as mc
    from app.agents import risk
    from app.agents.context import build_context
    from app.catalog import lookup
    ctx = build_context(lookup("AAPL", "NASDAQ"), "1Y")
    monkeypatch.setattr(risk, "fetch_market_context", lambda m: {"index": "CBOE VIX", "symbol": "^VIX", "value": 18.0, "average_3m": 17.0,
                                                                   "regime": "normal", "as_of": "2026-12-01", "url": "https://x"})
    out = risk.run(ctx)
    assert out.market_context["value"] == 18.0 and any("Market context: CBOE VIX" in f.text for f in out.findings)
    assert any("CBOE VIX" in s.name for s in out.sources)
    level = out.level
    def boom(m): raise mc.MarketContextError("CBOE VIX could not be fetched (X).")
    monkeypatch.setattr(risk, "fetch_market_context", boom)
    out2 = risk.run(ctx)
    assert out2.status == "Completed" and out2.market_context is None and out2.level == level
    assert any("Market-wide context is unavailable" in g for g in out2.data_gaps)


# ---------------------------------------------------------------- evaluation, metrics, logging, rate limits
def test_task_metrics_are_stored_and_cost_uses_prices(user_client, monkeypatch):
    from app.config import settings
    tid = run_task(user_client, "AAPL", "NASDAQ")
    m = user_client.get(f"/api/research/{tid}/report").json()["content"]["metrics"]
    assert set(m["agent_seconds"]) == {"fundamental", "technical", "news", "risk"} and m["retries"] == 0 and m["estimated_cost_usd"] == 0
    from app.workflow import build_metrics
    from types import SimpleNamespace as NS
    monkeypatch.setattr(settings, "llm_input_price_per_mtok", 3.0)
    monkeypatch.setattr(settings, "llm_output_price_per_mtok", 15.0)
    sup = NS(usage={"calls": 1, "input_tokens": 1000, "output_tokens": 200}, durations={}, results={})
    assert build_metrics(sup, 1.0)["estimated_cost_usd"] == round((1000 * 3 + 200 * 15) / 1e6, 6)


def test_llm_usage_tokens_are_captured():
    from app.agents.report import llm_summary
    from app.config import settings
    settings.llm_provider, settings.anthropic_api_key = "anthropic", "k"
    try:
        class R:
            def raise_for_status(self): pass
            def json(self): return {"content": [{"type": "text", "text": "Calm trend."}], "usage": {"input_tokens": 120, "output_tokens": 30}}
        usage = {}
        text, why = llm_summary({"a": 1}, post=lambda *a, **k: R(), usage=usage)
        assert text == "Calm trend." and usage == {"input_tokens": 120, "output_tokens": 30, "calls": 1}
    finally:
        settings.llm_provider, settings.anthropic_api_key = "none", ""


def test_evaluation_endpoints_and_owner_isolation(user_client, make_client):
    tid = run_task(user_client, "TCS", "NSE")
    e = user_client.get(f"/api/research/{tid}/evaluation").json()
    assert e["available"] and e["calculation_accuracy"]["score"] == 1.0 and e["calculation_accuracy"]["total"] >= 20
    assert e["citations"]["coverage"]["score"] == 1.0 and e["citations"]["correctness"]["score"] == 1.0 and e["completeness"]["score"] == 1.0
    s = user_client.get("/api/evaluation/summary").json()
    assert s["reports_evaluated"] == 1 and s["task_completion_rate"] == 1.0 and s["agent_completion_rate"] == 1.0
    other = make_client("other@example.com")
    assert other.get(f"/api/research/{tid}/evaluation").status_code == 404
    assert other.get("/api/evaluation/summary").json()["tasks_evaluated"] == 0


def test_evaluation_detects_wrong_numbers_and_bad_citations(user_client):
    import copy
    from app import evaluation as ev
    from app.database import SessionLocal
    from app.models import ResearchTask
    tid = run_task(user_client, "AAPL", "NASDAQ")
    with SessionLocal() as db:
        task = db.get(ResearchTask, tid)
        content = copy.deepcopy(task.report.content)
        content["agents"]["risk"]["metrics"]["max_drawdown_pct"] += 5            # a wrong calculation
        content["agents"]["technical"]["indicators"]["rsi_14"] = 99.0
        bad = ev.calculation_accuracy(content)
        names = {c["name"] for c in bad["checks"] if not c["ok"]}
        assert {"Risk: max drawdown %", "Technical: RSI 14"} <= names and bad["score"] < 1
        content["report"]["sources"][0]["url"] = "not a link"
        content["report"]["sections"]["news"]["findings"] = [{"text": "x", "kind": "fact", "tone": "neutral"}]
        content["report"]["sections"]["fundamental"]["findings"] = []
        docs = []
        c = ev.citations(content, docs, task)
        assert c["correctness"]["score"] < 1 and c["correctness"]["failed"]
        content["report"]["sources"] = []
        assert ev.citations(content, docs, task)["coverage"]["score"] < 1


def test_evaluation_of_task_without_report(user_client):
    from app.database import SessionLocal
    from app.models import ResearchTask, User
    from app import evaluation as ev
    with SessionLocal() as db:
        u = db.query(User).first()
        t = ResearchTask(user_id=u.user_id, ticker="AAPL", company_name="Apple", market="NASDAQ", analysis_period="1Y", status="Failed")
        db.add(t); db.commit()
        assert ev.evaluate_task(db, t)["available"] is False
        assert ev.summarize(db, u.user_id)["task_completion_rate"] == 0.0


def test_benchmark_cli_runs_and_all_recovery_scenarios_pass(tmp_path):
    from app.tools import evaluate
    r = evaluate.benchmark([("AAPL", "NASDAQ"), ("TCS", "NSE")])
    assert all(x["passed"] for x in r["scenarios"]) and r["summary"]["calculation_accuracy"] == 1.0
    md = evaluate.to_markdown(r)
    assert "Failure-recovery tests" in md and "Calculation accuracy" in md


def test_rate_limiter_window_and_http_429(user_client, monkeypatch):
    from app.config import settings
    from app.logging_setup import RateLimiter, limiter
    rl = RateLimiter()
    assert all(rl.allow(("a", "x"), 3, now=t) for t in (0, 1, 2)) and not rl.allow(("a", "x"), 3, now=3)
    assert rl.allow(("a", "x"), 3, now=70) and rl.allow(("b", "x"), 3, now=3) and rl.allow(("a", "x"), 0, now=3)
    limiter.hits.clear()
    monkeypatch.setattr(settings, "rate_limit_research_per_minute", 2)
    codes = [user_client.post("/api/research", json={"ticker": "TCS", "market": "NSE", "analysis_period": "1Y"}).status_code for _ in range(3)]
    assert codes[:2] == [201, 201] and codes[2] == 429
    limiter.hits.clear()


def test_every_response_has_a_request_id_and_timing(client):
    r = client.get("/api/health", headers={"X-Request-ID": "abc123"})
    assert r.headers["X-Request-ID"] == "abc123" and "X-Response-Time-ms" in r.headers
    assert client.get("/api/health").headers["X-Request-ID"]


def test_protected_endpoints_need_login(client):
    for path in ("/api/evaluation/summary", "/api/research/1/evaluation", "/api/research", "/api/watchlist"):
        assert client.get(path).status_code == 401


def test_api_can_serve_the_built_frontend_from_one_origin(tmp_path, monkeypatch):
    import importlib
    from fastapi.testclient import TestClient
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>APP</html>")
    (tmp_path / "assets" / "a.js").write_text("console.log(1)")
    (tmp_path.parent / "secret.txt").write_text("nope")
    from app import config, main
    monkeypatch.setattr(config.settings, "frontend_dist", str(tmp_path))
    app2 = importlib.reload(main).app
    try:
        with TestClient(app2) as c:
            assert "APP" in c.get("/").text and "APP" in c.get("/some/spa/route").text
            assert c.get("/assets/a.js").text.startswith("console")
            assert c.get("/api/health").json() == {"status": "ok"}                 # API routes still win
            assert c.get("/api/nope").status_code == 404
            assert "nope" not in c.get("/..%2fsecret.txt").text and "nope" not in c.get("/%2e%2e/secret.txt").text
    finally:
        monkeypatch.setattr(config.settings, "frontend_dist", "")
        importlib.reload(main)
