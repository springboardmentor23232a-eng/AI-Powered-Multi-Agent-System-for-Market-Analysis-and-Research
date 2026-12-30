"""Database persistence helpers for research tasks, agent results, sources, and reports."""

from datetime import datetime, timezone
import math
from typing import Any
from sqlalchemy.orm import Session

from app.models.agent_result import AgentResult
from app.models.report import ResearchReport
from app.models.research import ResearchTask, SourceDocument
from app.utils.calculations import compute_content_hash


DISCLAIMER_TEXT = (
    "This report is generated for informational and educational purposes only. "
    "It is not financial advice. Market data may be delayed or incomplete. "
    "Historical performance and technical indicators do not guarantee future results."
)


def sanitize_json_value(value: Any) -> Any:
    """Recursively replace NaN/Infinity floats with None so PostgreSQL JSON accepts payloads cleanly."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(k): sanitize_json_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitize_json_value(v) for v in value]
    if isinstance(value, tuple):
        return [sanitize_json_value(v) for v in value]
    return value


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        cleaned = value.replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def persist_research_execution(
    db: Session,
    task: ResearchTask,
    final_state: dict[str, Any],
) -> ResearchTask:
    """Persist agent results, source documents, consolidated report, and task status atomically."""
    try:
        # Clear existing child records if re-running a task
        db.query(AgentResult).filter(AgentResult.task_id == task.task_id).delete()
        db.query(SourceDocument).filter(SourceDocument.task_id == task.task_id).delete()
        db.query(ResearchReport).filter(ResearchReport.task_id == task.task_id).delete()

        agent_outputs: dict[str, dict[str, Any]] = final_state.get("agent_outputs", {})
        for agent_key, output in agent_outputs.items():
            status_val = output.get("status", "failed")
            err_msg = final_state.get("agent_errors", {}).get(agent_key)
            db.add(
                AgentResult(
                    task_id=task.task_id,
                    agent_name=output.get("agent_name", agent_key),
                    status=status_val,
                    output_json=sanitize_json_value(output),
                    error_message=err_msg,
                )
            )

        sources: list[dict[str, Any]] = final_state.get("sources", [])
        seen_hashes: set[str] = set()
        for src in sources:
            content_hash = src.get("content_hash") or compute_content_hash(src)
            if content_hash in seen_hashes:
                continue
            seen_hashes.add(content_hash)
            db.add(
                SourceDocument(
                    task_id=task.task_id,
                    source_type=src.get("source_type", "market_data"),
                    title=str(src.get("title", "Data source"))[:512],
                    source_url=src.get("source_url"),
                    published_at=_parse_iso_datetime(src.get("published_at")),
                    retrieved_at=_parse_iso_datetime(src.get("retrieved_at"))
                    or datetime.now(timezone.utc),
                    content_hash=content_hash,
                )
            )

        report_content: dict[str, Any] | None = final_state.get("report")
        if report_content:
            limitations = list(
                dict.fromkeys(
                    report_content.get("missing_information", [])
                    + final_state.get("workflow_warnings", [])
                )
            )
            db.add(
                ResearchReport(
                    task_id=task.task_id,
                    report_content=sanitize_json_value(report_content),
                    summary=report_content.get("executive_summary", ""),
                    limitations=sanitize_json_value(limitations),
                )
            )

        task.status = final_state.get("workflow_status", "completed")
        task.error_message = final_state.get("fatal_error")
        task.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(task)
        return task
    except Exception:
        db.rollback()
        raise
