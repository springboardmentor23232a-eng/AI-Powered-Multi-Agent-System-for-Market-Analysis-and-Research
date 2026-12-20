"""Research workflow.

Pending -> Processing -> Completed | Failed.  `_analyse` hands the request to the Supervisor Agent (supervisor.py, LangGraph);
this module keeps the task bookkeeping (status updates, saving agent results + the report, recording failures).
"""
import logging
import math
import time
from datetime import datetime, timezone

from .catalog import MARKET_INFO, lookup
from .config import settings
from .database import SessionLocal
from .supervisor import run_supervisor
from .models import AgentResult, ResearchReport, ResearchTask

log = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _sma(values: list[float], n: int):
    return round(sum(values[-n:]) / n, 2) if len(values) >= n else None


def build_metrics(sup, analysis_seconds: float) -> dict:
    """Operational metrics of one research task: time, attempts per agent, and the estimated cost of the optional LLM summary.
    Market-data, news and filing sources used here are free, so they add no cost; only LLM tokens are priced (see config)."""
    u = sup.usage or {}
    cost = (u.get("input_tokens", 0) * settings.llm_input_price_per_mtok + u.get("output_tokens", 0) * settings.llm_output_price_per_mtok) / 1_000_000
    return {"analysis_seconds": round(analysis_seconds, 3), "agent_seconds": dict(sup.durations),
            "attempts": {k: v.attempts for k, v in sup.results.items()},
            "retries": sum(max(v.attempts - 1, 0) for v in sup.results.values()),
            "llm": {"calls": u.get("calls", 0), "input_tokens": u.get("input_tokens", 0), "output_tokens": u.get("output_tokens", 0)},
            "estimated_cost_usd": round(cost, 6),
            "cost_note": "Only LLM tokens are priced (LLM_INPUT/OUTPUT_PRICE_PER_MTOK); the data sources are free."}


def _analyse(task: ResearchTask, db) -> dict:
    """Runs the Supervisor (LangGraph) which plans, runs/validates/retries the four agents and writes the report."""
    stock = lookup(task.ticker, task.market)
    if stock is None:
        raise ValueError(f"{task.ticker} could not be resolved on {task.market}. If it is not in the built-in list, check the internet "
                         "connection (live search is used for other companies) and try again.")
    t0 = time.perf_counter()
    sup = run_supervisor(stock, task.analysis_period, db=db, user_id=task.user_id, task_id=task.task_id)
    metrics = build_metrics(sup, time.perf_counter() - t0)

    # Persist every agent result (retries are counted in `attempts`) and the supervisor's own plan/trace - even if no report follows.
    for name, out in sup.results.items():
        db.add(AgentResult(task_id=task.task_id, agent_name=name, status=out.status, output=out.model_dump(mode="json"),
                           error_message=out.error))
    db.add(AgentResult(task_id=task.task_id, agent_name="supervisor", status="Completed" if sup.outcome == "ready" else "Failed",
                       output={"plan": sup.plan, "outcome": sup.outcome, "trace": sup.trace,
                               "conflicts": [c.model_dump(mode="json") for c in sup.conflicts], "metrics": metrics}, error_message=sup.error))
    db.commit()
    if sup.outcome != "ready" or sup.report is None:
        raise RuntimeError(sup.error or "The supervisor could not complete the research workflow.")

    ctx, rep = sup.ctx, sup.report
    bars = ctx.window
    closes = [b.close for b in bars]
    rets = [math.log(b / a) for a, b in zip(closes, closes[1:])]
    mean = sum(rets) / len(rets)
    vol = math.sqrt(sum((r - mean) ** 2 for r in rets) / max(len(rets) - 1, 1)) * math.sqrt(252)
    cur = MARKET_INFO[task.market]["currency"]
    stats = {
        "start_date": bars[0].date.isoformat(), "end_date": bars[-1].date.isoformat(),
        "start_price": closes[0], "latest_price": closes[-1], "currency": cur,
        "period_return_pct": round((closes[-1] / closes[0] - 1) * 100, 2), "period_high": max(closes), "period_low": min(closes),
        "annualised_volatility_pct": round(vol * 100, 2), "sma_20": _sma(closes, 20), "sma_50": _sma(closes, 50), "data_points": len(closes),
    }
    return {
        "title": rep["title"],
        "summary": rep["executive_summary"]["text"],
        "limitations": rep.get("limitations"),
        "content": {
            "market": task.market, "analysis_period": task.analysis_period, "data_source": ctx.ohlcv.source,
            "data_retrieved_at": ctx.ohlcv.retrieved_at.isoformat(), "data_quality": ctx.quality, "statistics": stats,
            "price_history": [{"date": b.date.isoformat(), "open": b.open, "high": b.high, "low": b.low,
                               "close": b.close, "volume": b.volume} for b in bars[-300:]],
            "metrics": metrics,
            "report": rep,                                   # the consolidated report (Milestone 3)
            "agents": {k: v.model_dump(mode="json", exclude={"chart"} if k == "technical" else None) for k, v in sup.results.items()},
            "note": rep["disclaimer"],
        },
    }


def run_research_task(task_id: int) -> None:
    """Runs in a background task with its OWN database session."""
    with SessionLocal() as db:
        task = db.get(ResearchTask, task_id)
        if task is None:
            return
        try:
            task.status, task.started_at = "Processing", _now()
            db.commit()
            if settings.workflow_delay_seconds:
                time.sleep(settings.workflow_delay_seconds)
            result = _analyse(task, db)
            db.add(ResearchReport(task_id=task.task_id, **result))
            task.status, task.completed_at, task.error_message = "Completed", _now(), None
            db.commit()
        except Exception as exc:  # record failures clearly
            log.exception("Research task %s failed", task_id)
            db.rollback()
            task = db.get(ResearchTask, task_id)
            task.status, task.completed_at, task.error_message = "Failed", _now(), str(exc)[:500]
            db.commit()
