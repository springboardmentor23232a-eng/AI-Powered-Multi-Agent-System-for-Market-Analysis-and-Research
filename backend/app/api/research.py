"""Multi-Agent Research Orchestration, Live SSE Status, Export & History API endpoints."""

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import threading
import time
from typing import Any, Dict, List, Optional

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse, Response, StreamingResponse
from pymongo import DESCENDING
from pymongo.database import Database

from app.agents.supervisor_agent import run_supervisor_workflow
from app.api.deps import get_current_user, get_current_user_sse_or_header
from app.database import get_db
from app.models.research import (
    AGENT_RESULTS_COLLECTION,
    REPORTS_COLLECTION,
    TASKS_COLLECTION,
    build_agent_result_document,
    build_analysis_task_document,
    build_research_report_document,
    utc_now,
)
from app.models.user import serialize_doc
from app.schemas.research import (
    FullResearchResponse,
    ResearchHistoryItem,
    ResearchHistoryResponse,
    ResearchRunRequest,
    ResearchStartResponse,
)
from app.services.export_service import export_markdown_file, export_pdf_file

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/research", tags=["Multi-Agent Research"])

# Thread-safe in-memory live status registry for SSE streaming
_TASK_STREAMS: Dict[str, Dict[str, Any]] = {}
_STREAM_LOCK = threading.Lock()


def _update_stream_state(task_id: str, update: Dict[str, Any]) -> None:
    with _STREAM_LOCK:
        entry = _TASK_STREAMS.setdefault(
            task_id,
            {
                "task_id": task_id,
                "status": "Pending",
                "active_agent": None,
                "agent_statuses": {},
                "messages": [],
                "error": None,
                "done": False,
                "seq": 0,
            },
        )
        for k, v in update.items():
            if k == "message" and v:
                entry["messages"] = [*entry["messages"][-25:], v]
            else:
                entry[k] = v
        entry["seq"] += 1


def _persist_research_outcome(
    db: Database,
    task_obj_id: ObjectId,
    task_id: str,
    user_id: str,
    ticker: str,
    final_state: Dict[str, Any],
) -> Dict[str, Any]:
    """Save agent results, structured report, and PDF/Markdown files for a completed workflow."""
    saved_agent_results: List[Dict[str, Any]] = []
    for state_key in (
        "fundamental_result",
        "technical_result",
        "news_result",
        "risk_result",
        "supervisor_result",
    ):
        agent_envelope = final_state.get(state_key)
        if not agent_envelope:
            continue
        out_payload = agent_envelope.get("output", {})
        doc_status = "unavailable" if out_payload.get("unavailable") else "completed"
        res_doc = build_agent_result_document(
            task_id=task_id,
            agent_name=agent_envelope["agent_name"],
            input_payload=agent_envelope.get("input", {}),
            output_payload=out_payload,
            source_links=agent_envelope.get("sources", []),
            status=doc_status,
        )
        res_insert = db[AGENT_RESULTS_COLLECTION].insert_one(res_doc)
        saved_agent_results.append(
            serialize_doc(db[AGENT_RESULTS_COLLECTION].find_one({"_id": res_insert.inserted_id}))
        )

    sup_out = (final_state.get("supervisor_result") or {}).get("output", {})
    sup_sources = (final_state.get("supervisor_result") or {}).get("sources", [])
    structured_report = sup_out.get("structured_report") or {}
    report_markdown = sup_out.get("report_markdown", "")
    company_name = sup_out.get("company_name") or ticker
    report_status = sup_out.get("final_report_status") or "Completed"

    # Generate Markdown & PDF files safely (PDF error does not discard Markdown/report)
    md_path: Optional[str] = None
    pdf_path: Optional[str] = None
    try:
        md_path = export_markdown_file(task_id, ticker, report_markdown)
    except Exception as exc:
        logger.warning("Markdown export failed for task %s: %s", task_id, exc)

    try:
        pdf_path = export_pdf_file(task_id, ticker, structured_report, report_markdown)
    except Exception as exc:
        logger.warning("PDF export failed for task %s: %s", task_id, exc)

    if structured_report.get("report"):
        structured_report["report"]["markdown_path"] = md_path
        structured_report["report"]["pdf_path"] = pdf_path

    report_doc = build_research_report_document(
        task_id=task_id,
        user_id=user_id,
        ticker=ticker,
        company_name=company_name,
        report_status=report_status,
        executive_summary=sup_out.get("executive_summary", ""),
        report_markdown=report_markdown,
        structured_report=structured_report,
        pdf_path=pdf_path,
        markdown_path=md_path,
        sources=sup_sources,
    )
    rep_insert = db[REPORTS_COLLECTION].insert_one(report_doc)
    saved_report = serialize_doc(db[REPORTS_COLLECTION].find_one({"_id": rep_insert.inserted_id}))

    task_final_status = (
        "Partially Completed" if report_status == "Completed with Warnings" else "Completed"
    )
    db[TASKS_COLLECTION].update_one(
        {"_id": task_obj_id},
        {"$set": {"status": task_final_status, "completed_at": utc_now()}},
    )
    saved_task = serialize_doc(db[TASKS_COLLECTION].find_one({"_id": task_obj_id}))

    return {
        "task": saved_task,
        "report": saved_report,
        "agent_results": saved_agent_results,
    }


def _run_background_research(
    db: Database,
    task_obj_id: ObjectId,
    task_id: str,
    user_id: str,
    ticker: str,
    payload: ResearchRunRequest,
) -> None:
    """Execute LangGraph orchestration in background thread and emit live SSE updates."""
    try:
        db[TASKS_COLLECTION].update_one({"_id": task_obj_id}, {"$set": {"status": "Running"}})
        _update_stream_state(
            task_id,
            {"status": "Running", "message": f"Starting Supervisor orchestration for {ticker}..."},
        )

        def _on_progress(evt: Dict[str, Any]) -> None:
            _update_stream_state(
                task_id,
                {
                    "status": "Running",
                    "active_agent": evt.get("active_agent"),
                    "agent_statuses": evt.get("agent_statuses") or {},
                    "error": evt.get("error"),
                    "message": evt.get("message"),
                },
            )

        final_state = run_supervisor_workflow(
            {
                "ticker": ticker,
                "period": payload.period,
                "peers": payload.peers,
                "research_query": payload.research_query,
                "selected_agents": payload.selected_agents or [],
                "max_retries": payload.max_retries,
                "progress_callback": _on_progress,
            }
        )

        persisted = _persist_research_outcome(
            db=db,
            task_obj_id=task_obj_id,
            task_id=task_id,
            user_id=user_id,
            ticker=ticker,
            final_state=final_state,
        )
        _update_stream_state(
            task_id,
            {
                "status": persisted["task"]["status"],
                "active_agent": None,
                "agent_statuses": final_state.get("agent_statuses") or {},
                "message": f"Research finished with status: {persisted['task']['status']}.",
                "done": True,
            },
        )
    except Exception as exc:
        logger.exception("Background research failed for task %s", task_id)
        db[TASKS_COLLECTION].update_one(
            {"_id": task_obj_id},
            {
                "$set": {
                    "status": "Failed",
                    "error_message": str(exc),
                    "completed_at": utc_now(),
                }
            },
        )
        _update_stream_state(
            task_id,
            {
                "status": "Failed",
                "active_agent": None,
                "error": str(exc),
                "message": f"Research workflow failed: {exc}",
                "done": True,
            },
        )


@router.post("/start", response_model=ResearchStartResponse, status_code=status.HTTP_202_ACCEPTED)
def start_research_background(
    payload: ResearchRunRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Start multi-agent research asynchronously and return task_id + SSE stream URL."""
    ticker = payload.ticker.strip().upper()
    user_id = current_user["id"]

    task_doc = build_analysis_task_document(
        user_id=user_id,
        ticker=ticker,
        analysis_period=payload.period,
    )
    task_doc["status"] = "Pending"
    task_insert = db[TASKS_COLLECTION].insert_one(task_doc)
    task_id = str(task_insert.inserted_id)

    _update_stream_state(
        task_id,
        {
            "status": "Pending",
            "active_agent": None,
            "agent_statuses": {},
            "message": f"Queued multi-agent research for {ticker}.",
            "done": False,
        },
    )

    worker = threading.Thread(
        target=_run_background_research,
        args=(db, task_insert.inserted_id, task_id, user_id, ticker, payload),
        daemon=True,
    )
    worker.start()

    return ResearchStartResponse(
        task_id=task_id,
        ticker=ticker,
        status="Pending",
        stream_url=f"/api/research/{task_id}/stream",
    )


@router.post("/analyze", response_model=FullResearchResponse, status_code=status.HTTP_201_CREATED)
def run_full_research(
    payload: ResearchRunRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Run the LangGraph Supervisor workflow synchronously and persist task, agents, and report."""
    ticker = payload.ticker.strip().upper()
    user_id = current_user["id"]

    task_doc = build_analysis_task_document(
        user_id=user_id,
        ticker=ticker,
        analysis_period=payload.period,
    )
    task_doc["status"] = "Running"
    task_insert = db[TASKS_COLLECTION].insert_one(task_doc)
    task_id = str(task_insert.inserted_id)

    try:
        final_state = run_supervisor_workflow(
            {
                "ticker": ticker,
                "period": payload.period,
                "peers": payload.peers,
                "research_query": payload.research_query,
                "selected_agents": payload.selected_agents or [],
                "max_retries": payload.max_retries,
            }
        )
        persisted = _persist_research_outcome(
            db=db,
            task_obj_id=task_insert.inserted_id,
            task_id=task_id,
            user_id=user_id,
            ticker=ticker,
            final_state=final_state,
        )
        return FullResearchResponse(**persisted)
    except Exception as exc:
        db[TASKS_COLLECTION].update_one(
            {"_id": task_insert.inserted_id},
            {
                "$set": {
                    "status": "Failed",
                    "error_message": str(exc),
                    "completed_at": utc_now(),
                }
            },
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Multi-agent research workflow failed: {exc}",
        )


@router.get("/history", response_model=ResearchHistoryResponse)
def get_research_history(
    q: Optional[str] = Query(default=None, description="Filter by ticker or company name"),
    start_date: Optional[str] = Query(default=None, description="Filter start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(default=None, description="Filter end date (YYYY-MM-DD)"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Return the authenticated user's research history from MongoDB with search & date filters."""
    user_id = current_user["id"]
    query_filter: Dict[str, Any] = {"user_id": user_id}

    if start_date or end_date:
        date_range: Dict[str, Any] = {}
        try:
            if start_date:
                date_range["$gte"] = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
            if end_date:
                dt_end = datetime.fromisoformat(end_date).replace(
                    hour=23, minute=59, second=59, tzinfo=timezone.utc
                )
                date_range["$lte"] = dt_end
            if date_range:
                query_filter["created_at"] = date_range
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid date filter format; expected YYYY-MM-DD.",
            )

    tasks_cursor = db[TASKS_COLLECTION].find(query_filter).sort("created_at", DESCENDING).limit(50)
    tasks = [serialize_doc(doc) for doc in tasks_cursor]

    task_ids = [t["id"] for t in tasks]
    reports_by_task: Dict[str, Dict[str, Any]] = {}
    if task_ids:
        for rep in db[REPORTS_COLLECTION].find({"task_id": {"$in": task_ids}}):
            ser = serialize_doc(rep)
            reports_by_task[ser["task_id"]] = ser

    search_needle = (q or "").strip().lower()
    items: List[ResearchHistoryItem] = []
    for t in tasks:
        rep = reports_by_task.get(t["id"])
        company_name = (rep or {}).get("company_name") or t["ticker"]
        if search_needle and (
            search_needle not in t["ticker"].lower()
            and search_needle not in company_name.lower()
        ):
            continue

        formats: List[str] = []
        if rep:
            if rep.get("report_markdown"):
                formats.append("markdown")
            if rep.get("pdf_path"):
                formats.append("pdf")
            elif rep.get("structured_report"):
                formats.append("pdf")

        items.append(
            ResearchHistoryItem(
                task_id=t["id"],
                report_id=rep["id"] if rep else None,
                ticker=t["ticker"],
                company_name=company_name,
                analysis_period=t["analysis_period"],
                status=t["status"],
                report_status=(rep or {}).get("report_status"),
                export_formats=formats,
                executive_summary=rep["executive_summary"] if rep else None,
                created_at=t["created_at"],
                completed_at=t.get("completed_at"),
            )
        )

    return ResearchHistoryResponse(count=len(items), items=items)


@router.get("/compare")
def compare_research_reports(
    task_a: str = Query(..., description="First research task ID"),
    task_b: str = Query(..., description="Second research task ID"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Compare two saved research reports belonging to the authenticated user."""
    user_id = current_user["id"]

    def _load(tid: str) -> Dict[str, Any]:
        try:
            obj_id = ObjectId(tid)
        except InvalidId:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid task_id: {tid}")
        task_doc = db[TASKS_COLLECTION].find_one({"_id": obj_id, "user_id": user_id})
        rep_doc = db[REPORTS_COLLECTION].find_one({"task_id": tid, "user_id": user_id})
        if not task_doc or not rep_doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Report not found for {tid}")
        return {"task": serialize_doc(task_doc), "report": serialize_doc(rep_doc)}

    a = _load(task_a)
    b = _load(task_b)

    def _snapshot(entry: Dict[str, Any]) -> Dict[str, Any]:
        rep = entry["report"]
        sr = rep.get("structured_report") or {}
        fund = sr.get("fundamental_analysis") or {}
        tech = sr.get("technical_analysis") or {}
        news = sr.get("news_sentiment") or {}
        risk = sr.get("risk_assessment") or {}
        ov = sr.get("company_overview") or {}
        return {
            "task_id": entry["task"]["id"],
            "ticker": rep["ticker"],
            "company_name": rep.get("company_name") or rep["ticker"],
            "generated_at": rep["generated_at"],
            "period": entry["task"]["analysis_period"],
            "price": ov.get("current_price"),
            "currency": ov.get("currency"),
            "fundamental_health": fund.get("health_rating"),
            "technical_trend": tech.get("trend"),
            "rsi_14": (tech.get("indicators") or {}).get("rsi_14"),
            "news_sentiment": news.get("overall_sentiment"),
            "sentiment_score": news.get("average_sentiment_score"),
            "risk_level": risk.get("risk_level"),
            "risk_score": risk.get("risk_score"),
            "volatility_pct": risk.get("historical_volatility_pct"),
            "max_drawdown_pct": risk.get("max_drawdown_pct"),
            "conflicts_count": len(sr.get("conflicting_findings") or []),
            "executive_summary": rep.get("executive_summary"),
        }

    snap_a = _snapshot(a)
    snap_b = _snapshot(b)
    return {
        "report_a": snap_a,
        "report_b": snap_b,
        "differences": {
            "risk_score_delta": (
                round(snap_b["risk_score"] - snap_a["risk_score"], 2)
                if snap_a["risk_score"] is not None and snap_b["risk_score"] is not None
                else None
            ),
            "sentiment_changed": snap_a["news_sentiment"] != snap_b["news_sentiment"],
            "trend_changed": snap_a["technical_trend"] != snap_b["technical_trend"],
            "fundamental_changed": snap_a["fundamental_health"] != snap_b["fundamental_health"],
        },
    }


def _find_owned_task_and_report(
    task_id: str,
    user_id: str,
    db: Database,
) -> Dict[str, Any]:
    try:
        obj_id = ObjectId(task_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid task_id format.")

    task_doc = db[TASKS_COLLECTION].find_one({"_id": obj_id, "user_id": user_id})
    if not task_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research task not found.")

    report_doc = db[REPORTS_COLLECTION].find_one({"task_id": task_id, "user_id": user_id})
    return {"task": serialize_doc(task_doc), "report": serialize_doc(report_doc) if report_doc else None}


@router.get("/{task_id}/stream")
def stream_research_status(
    task_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_sse_or_header),
    db: Database = Depends(get_db),
):
    """Server-Sent Events stream providing live LangGraph task and agent status updates."""
    owned = _find_owned_task_and_report(task_id, current_user["id"], db)

    def _event_generator():
        last_seq = -1
        started_at = time.time()
        while True:
            with _STREAM_LOCK:
                snapshot = dict(_TASK_STREAMS.get(task_id) or {})

            if not snapshot:
                # Task already completed before stream opened (e.g. from DB)
                task_status = owned["task"]["status"]
                payload = {
                    "task_id": task_id,
                    "status": task_status,
                    "active_agent": None,
                    "agent_statuses": {},
                    "done": task_status in ("Completed", "Partially Completed", "Failed", "completed", "failed"),
                }
                yield f"data: {json.dumps(payload)}\n\n"
                if payload["done"]:
                    break
            elif snapshot.get("seq", 0) != last_seq:
                last_seq = snapshot.get("seq", 0)
                yield f"data: {json.dumps(snapshot)}\n\n"
                if snapshot.get("done"):
                    break

            if time.time() - started_at > 180:
                break
            time.sleep(0.35)

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{task_id}/agents")
def get_research_agents(
    task_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Fetch stored agent execution outputs for a research task."""
    _find_owned_task_and_report(task_id, current_user["id"], db)
    agent_docs = [
        serialize_doc(doc)
        for doc in db[AGENT_RESULTS_COLLECTION].find({"task_id": task_id})
    ]
    return {"task_id": task_id, "count": len(agent_docs), "agents": agent_docs}


@router.get("/{task_id}/report")
def get_research_report_only(
    task_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Fetch only the synthesized research report for a task."""
    owned = _find_owned_task_and_report(task_id, current_user["id"], db)
    if not owned["report"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research report not found.")
    return owned["report"]


@router.get("/{task_id}/export/markdown")
def export_research_markdown(
    task_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_sse_or_header),
    db: Database = Depends(get_db),
):
    """Download the generated research report as a clean Markdown (.md) file."""
    owned = _find_owned_task_and_report(task_id, current_user["id"], db)
    rep = owned["report"]
    if not rep:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research report not found.")

    ticker = rep["ticker"]
    md_text = rep.get("report_markdown") or ""
    filename = f"{ticker}_{task_id}_research_report.md"
    return Response(
        content=md_text.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{task_id}/export/pdf")
def export_research_pdf(
    task_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_sse_or_header),
    db: Database = Depends(get_db),
):
    """Download the generated research report as a formatted PDF file."""
    owned = _find_owned_task_and_report(task_id, current_user["id"], db)
    rep = owned["report"]
    if not rep:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research report not found.")

    pdf_path = rep.get("pdf_path")
    if not pdf_path or not Path(pdf_path).exists():
        try:
            pdf_path = export_pdf_file(
                task_id=task_id,
                ticker=rep["ticker"],
                structured_report=rep.get("structured_report") or {},
                markdown_fallback=rep.get("report_markdown") or "",
            )
            db[REPORTS_COLLECTION].update_one(
                {"task_id": task_id},
                {"$set": {"pdf_path": pdf_path}},
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"PDF generation failed: {exc}",
            )

    filename = f"{rep['ticker']}_{task_id}_research_report.pdf"
    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        filename=filename,
    )


@router.get("/{task_id}", response_model=FullResearchResponse)
def get_research_detail(
    task_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Fetch a saved research report and all agent results by task_id."""
    owned = _find_owned_task_and_report(task_id, current_user["id"], db)
    if not owned["report"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research report not found.")

    agent_docs = [
        serialize_doc(doc)
        for doc in db[AGENT_RESULTS_COLLECTION].find({"task_id": task_id})
    ]

    return FullResearchResponse(
        task=owned["task"],
        report=owned["report"],
        agent_results=agent_docs,
    )


@router.delete("/{task_id}", status_code=status.HTTP_200_OK)
def delete_research_task(
    task_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Delete a saved research task, its agent outputs, report, and exported files."""
    owned = _find_owned_task_and_report(task_id, current_user["id"], db)
    rep = owned.get("report") or {}

    for path_key in ("pdf_path", "markdown_path"):
        p = rep.get(path_key)
        if p:
            try:
                Path(p).unlink(missing_ok=True)
            except Exception:
                pass

    db[TASKS_COLLECTION].delete_one({"_id": ObjectId(task_id), "user_id": current_user["id"]})
    db[AGENT_RESULTS_COLLECTION].delete_many({"task_id": task_id})
    db[REPORTS_COLLECTION].delete_many({"task_id": task_id, "user_id": current_user["id"]})

    return {"message": "Deleted research task and report.", "task_id": task_id}
