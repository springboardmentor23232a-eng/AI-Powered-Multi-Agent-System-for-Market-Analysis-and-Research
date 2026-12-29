"""Evaluation CLI (Milestone 4).

  python -m app.tools.evaluate                       # metrics of the tasks already in your database
  python -m app.tools.evaluate --benchmark           # runs real research tasks + failure-injection scenarios, prints a report
  python -m app.tools.evaluate --benchmark --markdown ../docs/EVALUATION.md

The benchmark uses whatever providers your .env selects (MARKET_DATA_PROVIDER=yahoo => REAL data, needs internet; demo => offline).
It creates a throw-away user and deletes it (and its tasks) afterwards.
"""
import argparse
import json
import sys
import time
import uuid
from datetime import datetime, timezone

from .. import evaluation as ev, supervisor as sup
from ..config import settings
from ..database import Base, SessionLocal, engine
from ..models import ResearchTask, User
from ..workflow import run_research_task

DEFAULT = "AAPL:NASDAQ,MSFT:NASDAQ,NVDA:NASDAQ,TCS:NSE,RELIANCE:NSE,INFY:NSE"


def _new_task(db, user, ticker, market, period="1Y"):
    from ..catalog import lookup
    stock = lookup(ticker, market)
    t = ResearchTask(user_id=user.user_id, ticker=stock.ticker, company_name=stock.name, market=stock.market, analysis_period=period, status="Pending")
    db.add(t); db.commit(); db.refresh(t)
    return t


def _flaky(real, name, times):
    state = {"left": times}

    def fake(n, ctx, prior=None):
        if n == name and state["left"] != 0:
            state["left"] -= 1
            from ..agents import _failed
            return _failed(n, ctx, RuntimeError(f"injected failure of {n}"))
        return real(n, ctx, prior)
    return fake


def run_scenarios(db, user, pairs):
    """Failure-recovery tests: returns rows {scenario, expected, observed, passed}."""
    rows, real = [], sup.run_agent
    sup_backoff = settings.agent_retry_backoff_seconds
    settings.agent_retry_backoff_seconds = 0.0
    t, m = pairs[0]
    try:
        for label, patch, expect in (
            ("News agent crashes once", _flaky(real, "news", 1), lambda e, task: e["performance"]["attempts"].get("news") == 2 and task.status == "Completed"),
            ("Technical agent crashes twice (the retry limit)", _flaky(real, "technical", 2), lambda e, task: e["performance"]["attempts"].get("technical") == 3 and task.status == "Completed"),
            ("News agent never works", _flaky(real, "news", -1), lambda e, task: task.status == "Completed" and "news section completed" in e["completeness"]["missing"]),
            ("Technical AND fundamental never work", None, None),
        ):
            if label.startswith("Technical AND"):
                def both(n, ctx, prior=None, _r=real):
                    if n in ("technical", "fundamental"):
                        from ..agents import _failed
                        return _failed(n, ctx, RuntimeError("injected"))
                    return _r(n, ctx, prior)
                patch = both
            sup.run_agent = patch
            task = _new_task(db, user, t, m)
            run_research_task(task.task_id)
            db.expire_all()
            task = db.get(ResearchTask, task.task_id)
            if label.startswith("Technical AND"):
                ok = task.status == "Failed" and task.report is None and bool(task.error_message)
                rows.append({"scenario": label, "expected": "Task is marked Failed with a clear message; no report is invented", "observed": f"status {task.status}: {task.error_message}", "passed": ok})
                continue
            e = ev.evaluate_task(db, task)
            ok = bool(task.status == "Completed" and e.get("available") and expect(e, task))
            att = e.get("performance", {}).get("attempts") if e.get("available") else None
            rows.append({"scenario": label, "expected": {"News agent crashes once": "Retried once, then Completed", "Technical agent crashes twice (the retry limit)": "Retried twice, then Completed",
                                                           "News agent never works": "Report is still written; the news section says it is unavailable"}[label],
                         "observed": f"status {task.status}; attempts {att}", "passed": ok})
    finally:
        sup.run_agent = real
        settings.agent_retry_backoff_seconds = sup_backoff
    return rows


def benchmark(pairs, period="1Y"):
    Base.metadata.create_all(engine)
    settings.workflow_delay_seconds = 0
    out = {"started": datetime.now(timezone.utc).isoformat(timespec="seconds"), "providers": {
        "market_data": settings.market_data_provider, "news": settings.news_provider, "announcements": settings.announcements_provider,
        "llm": settings.llm_provider}, "period": period, "tasks": []}
    with SessionLocal() as db:
        user = User(full_name="Benchmark", email=f"bench-{uuid.uuid4().hex[:8]}@example.invalid", password_hash=None)
        db.add(user); db.commit(); db.refresh(user)
        try:
            for t, m in pairs:
                task = _new_task(db, user, t, m, period)
                t0 = time.perf_counter()
                run_research_task(task.task_id)
                wall = time.perf_counter() - t0
                db.expire_all()
                task = db.get(ResearchTask, task.task_id)
                e = ev.evaluate_task(db, task)
                out["tasks"].append({"ticker": t, "market": m, "status": task.status, "wall_seconds": round(wall, 2), "evaluation": e,
                                     "error": task.error_message})
            out["summary"] = ev.summarize(db, user.user_id, 200)
            out["scenarios"] = run_scenarios(db, user, pairs)
            out["summary_after_scenarios"] = ev.summarize(db, user.user_id, 200)
        finally:
            db.delete(user); db.commit()
    return out


def _p(v):
    return "n/a" if v is None else f"{v * 100:.1f}%"


def to_markdown(r: dict) -> str:
    s, s2 = r["summary"], r["summary_after_scenarios"]
    L = [f"# Evaluation results", "",
         f"Run on {r['started']} UTC with providers: market data = **{r['providers']['market_data']}**, news = **{r['providers']['news']}**, "
         f"announcements = **{r['providers']['announcements']}**, LLM = **{r['providers']['llm']}**. Analysis period: {r['period']}.", "",
         "Reproduce with `python -m app.tools.evaluate --benchmark --markdown ../docs/EVALUATION.md` (all numbers below come from that command).", ""]
    if r["providers"]["market_data"] == "demo":
        L += ["> These numbers were produced with the OFFLINE DEMO data provider (synthetic prices). Calculation, citation and recovery results are valid, "
              "but response times exclude real network latency. Re-run with `MARKET_DATA_PROVIDER=yahoo` on your machine to evaluate real data.", ""]
    L += ["## Summary", "", "| Metric | Result | How it is measured |", "|---|---|---|",
          f"| Calculation accuracy | {_p(s['calculation_accuracy'])} | Report numbers vs an independent pandas/numpy recalculation (returns, volatility, drawdown, VaR, SMA/EMA/RSI/MACD, every financial ratio) |",
          f"| Citation coverage | {_p(s['citation_coverage'])} | Factual/calculated statements and news items that point to a recorded source |",
          f"| Citation correctness | {_p(s['citation_correctness'])} | Link format, retrieval time, synthetic flag, stored headline, link and SHA-256 hash all match |",
          f"| Agent completion rate | {_p(s['agent_completion_rate'])} | Agent runs that ended Completed ({s['agent_runs']} runs) |",
          f"| Error recovery (failure injection) | {_p(s2['error_recovery']['rate'])} | {s2['error_recovery']['recovered']} of {s2['error_recovery']['agents_that_needed_retries']} agents that failed were saved by retries. This count INCLUDES the scenarios where an agent was made to fail permanently (those can never recover), so only the two transient-failure scenarios below measure recovery itself |",
          f"| Response time | mean {s['response_time_seconds']['mean']} s, median {s['response_time_seconds']['median']} s, p95 {s['response_time_seconds']['p95']} s | Task started -> completed |",
          f"| Operational cost per task | ${s['cost_per_task_usd']} | LLM tokens x LLM_*_PRICE_PER_MTOK; market, news and filing sources are free |",
          f"| Report completeness | {_p(s['report_completeness'])} | 12 required parts (summary, overview, 4 sections, sources, limitations, disclaimer, conflicts, 2 charts) |", "",
          "## Per-stock results", "", "| Stock | Status | Time (s) | Calc. accuracy | Citation coverage | Citation correctness | Completeness |", "|---|---|---|---|---|---|---|"]
    for t in r["tasks"]:
        e = t["evaluation"]
        if e.get("available"):
            L.append(f"| {t['ticker']} ({t['market']}) | {t['status']} | {e['performance']['task_seconds']} | {_p(e['calculation_accuracy']['score'])} ({e['calculation_accuracy']['passed']}/{e['calculation_accuracy']['total']}) | "
                     f"{_p(e['citations']['coverage']['score'])} | {_p(e['citations']['correctness']['score'])} | {_p(e['completeness']['score'])} |")
        else:
            L.append(f"| {t['ticker']} ({t['market']}) | {t['status']} | {t['wall_seconds']} | - | - | - | - |  <!-- {t['error']} -->")
    L += ["", "## Failure-recovery tests", "", "| Scenario | Expected | Observed | Result |", "|---|---|---|---|"]
    L += [f"| {x['scenario']} | {x['expected']} | {x['observed']} | {'PASS' if x['passed'] else 'FAIL'} |" for x in r["scenarios"]]
    L += ["", "## Notes and honest limits", "",
          "- Accuracy compares the system with a second implementation of the same textbook formulas; it proves the arithmetic, not that the formulas suit every company.",
          "- Citation checks prove a statement points to a stored retrieval, not that the publisher's article says what the headline implies (news articles are scored from headline and summary only).",
          "- VaR is compared with a tolerance of 0.35 percentage points because percentile conventions differ; EMA/RSI/MACD allow a small tolerance because they depend on the whole history.",
          "- 5-year analysis windows are partly skipped for price statistics, because only the latest 300 daily bars are stored in the report.",
          "- Response time depends on network speed and on Yahoo's response time when real data is used."]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--benchmark", action="store_true")
    ap.add_argument("--tickers", default=DEFAULT, help="TICKER:MARKET,... for --benchmark")
    ap.add_argument("--period", default="1Y")
    ap.add_argument("--markdown", help="write the benchmark report to this file")
    a = ap.parse_args(argv)
    if a.benchmark:
        pairs = [tuple(x.split(":")) for x in a.tickers.split(",") if x]
        r = benchmark(pairs, a.period)
        md = to_markdown(r)
        if a.markdown:
            open(a.markdown, "w", encoding="utf-8").write(md)
            print(f"Wrote {a.markdown}")
        print(md)
        return 0 if all(x["passed"] for x in r["scenarios"]) else 1
    with SessionLocal() as db:
        print(json.dumps(ev.summarize(db, None, 200), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
