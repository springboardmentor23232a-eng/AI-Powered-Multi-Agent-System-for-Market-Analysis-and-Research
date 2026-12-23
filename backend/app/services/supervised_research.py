import logging
import math
from datetime import datetime

from ..agents.supervisor import run_supervisor
from ..database import SessionLocal
from ..models import AgentResult, ResearchReport, ResearchTask, SourceDocument, utcnow
from .market_data import MarketDataError, get_history
from .report_builder import build_markdown

log = logging.getLogger(__name__)

AGENT_TITLES = {
    "fundamental": "Fundamental analysis",
    "technical": "Technical analysis",
    "news": "News and sentiment",
    "risk": "Risk analysis",
}


def _clean(x):
    """Make agent output safe for the JSON column (no NaN, numpy or datetime objects)."""
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if x is None or isinstance(x, (str, int, bool)):
        return x
    if hasattr(x, "item"):
        try:
            return _clean(x.item())
        except Exception:
            pass
    return str(x)


def _headline(result):
    # every agent keeps its readable text inside result["assessment"]
    if not isinstance(result, dict):
        return None
    a = result.get("assessment")
    if isinstance(a, dict):
        for key in ("summary", "overall", "headline"):
            v = a.get(key)
            if isinstance(v, str) and v.strip():
                return v.strip()
    for key in ("summary", "headline"):
        v = result.get(key)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None

def _section(title, info):
    lines = [f"## {title}"]
    if info["status"] == "done":
        lines.append(_headline(info["result"])
                     or "Analysis completed. Full figures are stored with this research task.")
    else:
        lines.append(f"**Unavailable.** {info.get('error') or 'No data was retrieved.'}")
        lines.append("Nothing was estimated or filled in for this analysis.")
    return "\n".join(lines)


def _fail(db, task):
    task.status = "failed"
    task.completed_at = utcnow()
    db.commit()


def run_supervised_research(task_id: int):
    db = SessionLocal()
    try:
        task = db.get(ResearchTask, task_id)
        if task is None:
            return
        task.status = "processing"
        db.commit()

        final = run_supervisor({
            "ticker": task.ticker,
            "market": task.market,
            "period": task.requested_period,
            "peers": [],
        })
        report = final.get("report")
        sup_status = final.get("status")
        if not report or sup_status == "rejected":
            db.add(AgentResult(task_id=task_id, agent_name="supervisor", status="failed",
                               error_message="Supervisor rejected the request."))
            _fail(db, task)
            return

        # price data block (same as the old stub)
        price_block, change, extra_limits = "", None, []
        try:
            res = get_history(task.ticker, task.requested_period)
            first = float(res.df["Close"].iloc[0])
            last = float(res.df["Close"].iloc[-1])
            change = (last / first - 1) * 100
            price_block = (
                "## Price data (calculated)\n"
                f"- Trading days: {res.validation['rows_clean']}\n"
                f"- First close ({res.df.index[0].date()}): {first:.2f} | "
                f"Latest close ({res.df.index[-1].date()}): {last:.2f}\n"
                f"- Change since first close in window: {change:+.2f}%\n"
                f"- Source: {res.meta['provider']}, retrieved {res.meta['retrieved_at']}\n"
            )
            extra_limits = [i["message"] for i in res.validation["issues"]]
            db.add(SourceDocument(
                task_id=task_id, source_type="market_data",
                title=f"{task.ticker} OHLCV ({task.requested_period})",
                source_url=res.meta["source_url"],
                retrieved_at=datetime.fromisoformat(res.meta["retrieved_at"]),
                content_hash=res.meta["content_hash"],
            ))
        except MarketDataError as e:
            extra_limits.append(f"Price data unavailable: {e}")

        # news links -> source_documents (title, link, published date)
        news_res = (report["agents"].get("news") or {}).get("result")
        if isinstance(news_res, dict):
            seen = set()
            for it in (news_res.get("items") or [])[:15]:
                if not isinstance(it, dict):
                    continue
                url = it.get("url")
                if not url or url in seen:
                    continue
                seen.add(url)
                pub = None
                try:
                    if it.get("published_at"):
                        pub = datetime.fromisoformat(str(it["published_at"]).replace("Z", "+00:00"))
                except ValueError:
                    pub = None
                title = str(it.get("title") or "")
                if it.get("publisher"):
                    title += " (" + str(it["publisher"]) + ")"
                db.add(SourceDocument(
                    task_id=task_id, source_type="news",
                    title=title[:500],
                    source_url=str(url)[:1000],
                    published_at=pub,
                    content_hash=(str(it.get("id") or "")[:64] or None),
                ))

        # one AgentResult row per agent + one for the supervisor
        for name, info in report["agents"].items():
            ok = info["status"] == "done"
            db.add(AgentResult(
                task_id=task_id, agent_name=name,
                status="completed" if ok else "failed",
                output_json=_clean(info["result"]) if ok else None,
                error_message=None if ok else str(info.get("error") or "unavailable")[:2000],
            ))
        db.add(AgentResult(
            task_id=task_id, agent_name="supervisor",
            status="failed" if sup_status == "failed" else "completed",
            output_json=_clean({
                "status": sup_status,
                "events": final.get("events", []),
                "conflicts": report["conflicts"],
                "unavailable": report["unavailable"],
            }),
        ))

        total = len(report["agents"])
        done = sum(1 for i in report["agents"].values() if i["status"] == "done")

        report_md = build_markdown(task.ticker, task.market, task.requested_period,
                                   report, price_block, done, total)
        parts = [report_md]

        limits = [f"{u['agent'].capitalize()} analysis unavailable: {u['reason']}"
                  for u in report["unavailable"]]
        limits += [c["message"] for c in report["conflicts"]]
        limits += extra_limits

        summary = f"{task.ticker}: {done}/{total} analyses completed"
        if change is not None:
            summary += f", {change:+.2f}% over {task.requested_period}"

        db.add(ResearchReport(
            task_id=task_id,
            report_content="\n\n".join(parts),
            summary=summary,
            limitations="; ".join(limits) or "No data-quality issues detected.",
        ))
        task.status = "failed" if sup_status == "failed" else "completed"
        task.completed_at = utcnow()
        db.commit()
    except Exception:
        log.exception("Research task %s failed", task_id)
        db.rollback()
        task = db.get(ResearchTask, task_id)
        if task:
            _fail(db, task)
    finally:
        db.close()
