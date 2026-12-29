"""Turns a finished supervisor state into rows for agent_results, source_documents and research_reports.
Pure functions (no database), so they can be tested without one."""
import hashlib
import json
from datetime import datetime, timezone

STATUS_NAME = {"done": "completed", "done_with_warnings": "completed_with_warnings", "unavailable": "unavailable", "skipped": "skipped"}
TASK_STATUS = {"completed": "Completed", "partial": "Partial", "failed": "Failed"}


def _hash(*parts) -> str:
    return hashlib.sha256("|".join("" if p is None else str(p) for p in parts).encode("utf-8")).hexdigest()


def _dt(s):
    if not s:
        return None
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def agent_result_rows(state: dict, col=None) -> list[dict]:
    rows = []
    for name, t in state["tasks"].items():
        out = state["results"].get(name)
        if name == "Market data" and col is not None:
            out = {"collection_id": getattr(col, "collection_id", None), "ticker": getattr(col, "ticker", None), "market": getattr(col, "market", None),
                   "company_name": getattr(col, "company_name", None), "source": getattr(col, "source", None)}
        err = state["errors"].get(name) or ("; ".join(t["errors"]) if t["status"] in ("unavailable", "skipped") else None)
        rows.append({"agent_name": name, "status": STATUS_NAME.get(t["status"], t["status"]), "attempts": t["attempts"], "output_json": out, "error_message": err})
    return rows


def source_document_rows(state: dict, now: datetime) -> list[dict]:
    res, rows = state["results"], []
    tech, fund, news = res.get("Technical"), res.get("Fundamental"), res.get("News")
    if tech:
        c = tech["chart"]
        rows.append({"source_type": "price_history", "title": f"{tech['ticker']} daily prices, {tech['bars_total']} bars to {tech['as_of']}", "source_url": None,
                     "published_at": _dt(tech["as_of"]), "retrieved_at": now, "content_hash": _hash(tech["ticker"], tech["bars_total"], tech["as_of"], json.dumps(c["close"]))})
    if fund:
        rows.append({"source_type": "financial_statements", "title": f"Annual financial statements, fiscal year ending {fund['latest_year']}", "source_url": None,
                     "published_at": _dt(fund["latest_year"]), "retrieved_at": now, "content_hash": _hash(json.dumps(fund.get("series"), sort_keys=True, default=str))})
    for a in (news or {}).get("articles", []):
        kind = {"official": "official_filing", "press release": "press_release"}.get(a["kind"], "news")
        rows.append({"source_type": kind, "title": a["title"][:500], "source_url": a["url"] or None, "published_at": _dt(a["published"]), "retrieved_at": now,
                     "content_hash": _hash(a["title"], a["url"], a.get("summary"))})
    return rows


def final_fields(state: dict, col) -> dict:
    """Values for the research_tasks row once the run is finished."""
    status = TASK_STATUS[state["status"]]
    unavailable = [f"{k}: {v}" for k, v in state["errors"].items() if k in state["tasks"]]
    return {"status": status, "company_name": getattr(col, "company_name", None), "ticker": getattr(col, "ticker", None),
            "error_message": "\n".join(unavailable) or None, "report": (state.get("report") or {}).get("markdown"),
            "completed_tasks": sum(1 for t in state["tasks"].values() if t["status"] in ("done", "done_with_warnings")), "total_tasks": len(state["tasks"])}


def result_json(state: dict, max_retries: int) -> dict:
    return {"understanding": state["understanding"], "plan": state["plan"], "tasks": state["tasks"], "links": state["links"], "errors": state["errors"],
            "conflicts": state.get("conflicts"), "log": state["log"], "engine": state["engine"], "max_retries": max_retries}
