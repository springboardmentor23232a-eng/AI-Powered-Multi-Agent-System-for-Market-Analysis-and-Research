import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import TypedDict

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import PlainTextResponse
from langgraph.graph import END, START, StateGraph
from sqlalchemy import ForeignKey, JSON, Text, select, text
from sqlalchemy.orm import Mapped, Session, mapped_column

from auth import get_current_user
from database import Base, SessionLocal, engine, get_db
from fundamental import fundamental_analysis
from historical_analysis import consecutive_years
from models import ResearchTask, User
from news_agent.router import news_analysis
from risk_analysis import risk_analysis
from technical import technical_analysis

router = APIRouter(tags=["research supervisor"])
logger = logging.getLogger(__name__)
workers = ThreadPoolExecutor(max_workers=3, thread_name_prefix="research")
MAX_ATTEMPTS = max(1, min(5, int(os.getenv("RESEARCH_MAX_ATTEMPTS", "2"))))
TERMINAL = {"completed", "partial", "unavailable"}
TOPICS = {
    "fundamental": r"fundamental\w*|financ\w*|earnings|profit\w*|balance sheet|valuation",
    "technical": r"technical\w*|trend\w*|momentum|prices?|forecast\w*",
    "news": r"news|sentiment|announcements?|headlines?|media",
    "risk": r"risks?|drawdown|volatility|scenarios?|reliability|conflict\w*",
}


class ResearchRun(Base):
    __tablename__ = "research_runs"

    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.task_id", ondelete="CASCADE"), primary_key=True)
    request: Mapped[str] = mapped_column(Text)
    steps: Mapped[dict] = mapped_column(JSON)
    report: Mapped[str | None] = mapped_column(Text)


def plan_request(request):
    selected = [name for name, pattern in TOPICS.items() if re.search(r"\b(?:" + pattern + r")\b", request.lower())]
    if not selected or "risk" in selected or re.search(r"\b(full|all|complete|comprehensive|overall)\b", request.lower()):
        selected = list(TOPICS)
    return {name: {"status": "pending", "attempts": 0} for name in selected}


def validate_result(name, result):
    if not isinstance(result, dict):
        raise ValueError("Expected a structured agent result.")
    fields = {
        "fundamental": {"status": str, "historical": dict, "data_quality": dict},
        "technical": {"history": list, "conditions": dict, "historical_returns": dict, "forecast": dict},
        "news": {"articles": list, "official_announcements": list, "sources": dict},
        "risk": {"financial_risk": dict, "reliability": dict, "evidence": dict},
    }
    if any(not isinstance(result.get(key), kind) for key, kind in fields[name].items()):
        raise ValueError("The agent returned missing or invalid fields.")
    if name == "news":
        items = result["articles"] + result["official_announcements"]
        if any(not isinstance(item, dict) or not all(isinstance(item.get(key), str) and item[key]
                   for key in ("title", "url", "source")) for item in items):
            raise ValueError("A news item is missing source attribution.")
        if not result["sources"] or any(
            not isinstance(source, dict) or source.get("status") not in {"success", "partial", "failed"}
            for source in result["sources"].values()
        ):
            raise ValueError("News source statuses are missing or invalid.")
    if name == "risk" and result["reliability"].get("status") not in {"available", "limited", "unavailable"}:
        raise ValueError("The risk evidence coverage status is invalid.")
    return json.loads(json.dumps(jsonable_encoder(result), allow_nan=False))


def assess_result(name, result):
    if name == "news":
        has_items = result["articles"] or result["official_announcements"]
        failed = any(source["status"] == "failed" for source in result["sources"].values())
        if not has_items:
            return "unavailable", "No relevant articles or official announcements were retrieved.", failed
        if failed or result.get("official_availability") != "available" or not result["articles"]:
            return "partial", "Some news coverage or official announcements were unavailable.", False
    elif name == "fundamental" and result["status"] != "ok":
        if not result["historical"].get("records"):
            return "unavailable", "Financial statements were unavailable.", True
        return "partial", "Financial statements were available, but the model could not classify them.", False
    elif name == "fundamental" and result["data_quality"].get("status") != "complete":
        return "partial", "Some financial data checks raised issues.", False
    elif name == "technical":
        if not result["history"]:
            return "unavailable", "No usable trading history was returned.", True
        if result["forecast"].get("status") != "ok":
            return "partial", result["forecast"].get("reason") or "The forecast was unavailable.", False
    elif name == "risk" and result["reliability"].get("status") != "available":
        if result["reliability"].get("status") == "unavailable":
            return "unavailable", "Risk evidence was unavailable.", True
        return "partial", "Risk analysis reported limited evidence coverage.", False
    return "completed", None, False


def run_agent(name, task_id):
    with SessionLocal() as db:
        task = db.get(ResearchTask, task_id)
        user = db.get(User, task.user_id)
        if name == "technical":
            return technical_analysis(task.ticker, user)
        agent = {"fundamental": fundamental_analysis, "news": news_analysis, "risk": risk_analysis}[name]
        return agent(task.ticker, db=db, current_user=user)


def save_step(task_id, name, step):
    with SessionLocal.begin() as db:
        run = db.get(ResearchRun, task_id)
        run.steps = {**run.steps, name: step}


class GraphState(TypedDict):
    task_id: int
    steps: dict


def execute_step(state, name):
    task_id = state["task_id"]
    attempts = state["steps"][name]["attempts"]
    if attempts >= MAX_ATTEMPTS:
        step = {"status": "unavailable", "attempts": attempts, "message": "The last attempt was interrupted."}
    else:
        if state["steps"][name]["status"] == "retrying":
            time.sleep(min(2 ** (attempts - 1), 8))
        attempts += 1
        save_step(task_id, name, {"status": "running", "attempts": attempts})
        result = None
        try:
            result = validate_result(name, run_agent(name, task_id))
            outcome, message, retryable = assess_result(name, result)
        except HTTPException as exc:
            outcome, message, retryable = "unavailable", str(exc.detail), exc.status_code >= 500
        except Exception:
            logger.exception("Research step %s failed for task %s", name, task_id)
            outcome, message, retryable = "unavailable", "The agent failed or returned an invalid result.", True
            result = None
        if retryable and attempts < MAX_ATTEMPTS:
            outcome = "retrying"
        step = {"status": outcome, "attempts": attempts, "message": message, "result": result}
    save_step(task_id, name, step)
    return {"steps": {**state["steps"], name: step}}


def next_step(state):
    return next((name for name in TOPICS if name in state["steps"]
                 and state["steps"][name]["status"] not in TERMINAL), "report")


def summarize_output(name, result):
    if name == "fundamental":
        return [f"- Financial health classification: {result.get('classification') or 'Unavailable'}",
                f"- Statement data quality: {result['data_quality'].get('status', 'Unavailable')}"]
    if name == "technical":
        trend = result["conditions"].get("Overall_Trend", "Unavailable")
        return [f"- Trading trend through {result.get('as_of', 'date unavailable')}: {trend}"]
    if name == "news":
        rows = [
            f"- {len(result['articles'])} media reports and {len(result['official_announcements'])} official announcements.",
            f"- Overall media sentiment: {result.get('overall_sentiment') or 'Unavailable'}",
        ]
        for article in result["articles"] + result["official_announcements"]:
            rows.extend(["", f"- **{article['title']}** ({article.get('source')}, {article.get('published_at') or 'date unavailable'})",
                         f"  {article.get('summary') or ''}", f"  Source: {article['url']}"])
        return rows
    market = result.get("market_risk") or {}
    rows = [f"- Evidence coverage: {result['reliability']['status']}"]
    for key, label in (("annualized_volatility_pct", "Annualized volatility"), ("max_drawdown_pct", "Maximum drawdown")):
        if market.get(key) is not None:
            rows.append(f"- {label}: {market[key]}%")
    rows.extend(f"- {item['name']}: {item['explanation']}" for item in result["financial_risk"].get("checks", [])
                if item["status"] == "flagged")
    rows.extend(f"- {item['kind']} · {item['source']}: {item['message']}" for item in result["evidence"].get("issues", []))
    return rows


def step_highlight(name, step):
    result = step.get("result")
    if not result:
        return None
    if name == "news":
        return f"{len(result['articles'])} media reports · {len(result['official_announcements'])} official announcements"
    if name == "technical":
        return result["conditions"].get("Overall_Trend")
    if name == "fundamental":
        return result.get("classification")
    return f"Evidence coverage · {result['reliability']['status']}"


def review_outputs(steps):
    fundamental = steps.get("fundamental", {}).get("result") or {}
    technical = steps.get("technical", {}).get("result") or {}
    news = steps.get("news", {}).get("result") or {}
    risk = (steps.get("risk", {}).get("result") or {}).get("evidence", {})
    divergences = [" | ".join(f"{agent}: {finding}" for agent, finding in zip(row["agents"], row["findings"]))
                   for row in risk.get("comparisons", []) if row["status"] == "divergent"]
    classification = fundamental.get("classification")
    trend = technical.get("conditions", {}).get("Overall_Trend")
    if (classification, trend) in {("Weak", "Upward Trend"), ("Strong", "Downward Trend")}:
        divergences.append(f"Fundamental rating: {classification} | Technical trend: {trend}")
    sentiment = news.get("overall_sentiment") if len(news.get("articles", [])) >= 3 else None
    if (trend, sentiment) in {("Upward Trend", "negative"), ("Downward Trend", "positive")}:
        divergences.append(f"Technical trend: {trend} | Retrieved media sentiment: {sentiment}")
    annual = fundamental.get("historical", {}).get("records", [])
    if trend == "Upward Trend" and len(annual) >= 2:
        previous, current = annual[-2:]
        old_margin, new_margin = previous.get("net_margin"), current.get("net_margin")
        if old_margin is not None and new_margin is not None and new_margin < old_margin and consecutive_years(previous["period"], current["period"]):
            divergences.append(f"Technical trend: {trend} | Annual net margin fell from {old_margin}% ({previous['period']}) to {new_margin}% ({current['period']}).")
    return divergences, bool(risk or (trend and (classification or sentiment)))


def build_report(task, run):
    lines = [f"# Research report for {task.company_name} ({task.ticker})", "",
             f"Request: {run.request or 'Full stock research'}", "",
             "Each agent uses its own reporting or trading window. Dates and coverage appear in the saved outputs.", ""]
    divergences, reviewed = review_outputs(run.steps)
    lines.append("## Cross-agent review")
    for finding in divergences:
        lines.append("- " + finding)
    if not divergences:
        lines.append("No disagreement was flagged in the available cross-agent review." if reviewed else "Cross-agent review was unavailable.")
    lines.append("The checks flag opposing signals across different measures and time horizons.")
    for name, step in run.steps.items():
        lines.extend(["", f"## {name.title()}", f"Status: {step['status']} · Attempts: {step['attempts']}"])
        if step.get("message"):
            lines.append(step["message"])
        if step.get("result") is not None:
            lines.extend(summarize_output(name, step["result"]))
    lines.extend(["", "## Validated agent outputs", ""])
    for name, step in run.steps.items():
        if step.get("result") is not None:
            lines.extend([f"### {name.title()}", "", "````json", json.dumps(step["result"], ensure_ascii=False, indent=2), "````", ""])
    return "\n".join(lines) + "\n"


def finish_report(state):
    with SessionLocal.begin() as db:
        task = db.get(ResearchTask, state["task_id"])
        run = db.get(ResearchRun, task.task_id)
        run.report = build_report(task, run)
        task.status = "Completed" if all(step["status"] == "completed" for step in run.steps.values()) else "Completed with gaps"
    return {}


builder = StateGraph(GraphState)
for step_name in TOPICS:
    builder.add_node(step_name, partial(execute_step, name=step_name))
builder.add_node("report", finish_report)
for node in (START, *TOPICS):
    builder.add_conditional_edges(node, next_step, {name: name for name in (*TOPICS, "report")})
builder.add_edge("report", END)
graph = builder.compile()


def process_run(task_id):
    try:
        # A session-level PostgreSQL lock spans graph checkpoints and prevents duplicate workers.
        with engine.connect() as connection:
            if not connection.scalar(text("SELECT pg_try_advisory_lock(17007, :id)"), {"id": task_id}):
                return
            connection.commit()
            try:
                with SessionLocal.begin() as db:
                    task = db.get(ResearchTask, task_id)
                    run = db.get(ResearchRun, task_id)
                    if run is None or run.report is not None or task.status not in {"Pending", "Processing"}:
                        return
                    task.status = "Processing"
                    state = {"task_id": task_id, "steps": run.steps}
                try:
                    graph.invoke(state, {"recursion_limit": 4 * MAX_ATTEMPTS + 5})
                except Exception:
                    logger.exception("Research orchestration interrupted for task %s", task_id)
                    with SessionLocal.begin() as db:
                        db.get(ResearchTask, task_id).status = "Interrupted"
            finally:
                connection.execute(text("SELECT pg_advisory_unlock(17007, :id)"), {"id": task_id})
                connection.commit()
    except Exception:
        logger.exception("Could not process research task %s", task_id)


def resume_pending_runs():
    with SessionLocal() as db:
        pending = list(db.scalars(select(ResearchRun.task_id).join(ResearchTask).where(
            ResearchTask.status.in_(("Pending", "Processing")), ResearchRun.report.is_(None)
        )))
    for task_id in pending:
        workers.submit(process_run, task_id)


def owned_run(task_id, db, user):
    row = db.execute(select(ResearchTask, ResearchRun).join(ResearchRun).where(
        ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id
    )).one_or_none()
    if row is None:
        raise HTTPException(404, "Research run not found")
    return row


@router.post("/research/{task_id}/resume", status_code=202)
def resume_run(task_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    task, run = owned_run(task_id, db, user)
    if run.report is not None:
        raise HTTPException(409, "This research run is complete")
    if task.status == "Interrupted":
        task.status = "Pending"
        db.commit()
    workers.submit(process_run, task_id)
    return {"task_id": task_id}


@router.get("/research/{task_id}/report")
def download_report(task_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _, run = owned_run(task_id, db, user)
    if run.report is None:
        raise HTTPException(409, "The report is still being prepared")
    return PlainTextResponse(run.report, headers={"Content-Disposition": f'attachment; filename="research-{task_id}.md"'})
