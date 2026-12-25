"""MongoDB collection definitions and document builders for multi-agent research."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

TASKS_COLLECTION = "analysis_tasks"
AGENT_RESULTS_COLLECTION = "agent_results"
REPORTS_COLLECTION = "research_reports"


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def build_analysis_task_document(
    user_id: str,
    ticker: str,
    exchange: Optional[str] = None,
    analysis_period: str = "1y",
) -> Dict[str, Any]:
    """Create a MongoDB document for the 'analysis_tasks' collection."""
    return {
        "user_id": user_id,
        "ticker": ticker.upper(),
        "exchange": exchange,
        "analysis_period": analysis_period,
        "status": "pending",  # pending, running, completed, failed
        "error_message": None,
        "created_at": utc_now(),
        "completed_at": None,
    }


def build_agent_result_document(
    task_id: str,
    agent_name: str,
    input_payload: Optional[Dict[str, Any]] = None,
    output_payload: Optional[Dict[str, Any]] = None,
    source_links: Optional[List[str]] = None,
    status: str = "completed",
) -> Dict[str, Any]:
    """Create a MongoDB document for the 'agent_results' collection."""
    return {
        "task_id": task_id,
        "agent_name": agent_name,  # fundamental, technical, news_sentiment, risk, supervisor
        "input_payload": input_payload or {},
        "output_payload": output_payload or {},
        "source_links": source_links or [],
        "status": status,
        "created_at": utc_now(),
    }


def build_research_report_document(
    task_id: str,
    user_id: str,
    ticker: str,
    executive_summary: str,
    report_markdown: str,
    sources: Optional[List[Dict[str, Any]]] = None,
    company_name: Optional[str] = None,
    report_status: str = "Completed",
    structured_report: Optional[Dict[str, Any]] = None,
    pdf_path: Optional[str] = None,
    markdown_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a MongoDB document for the 'research_reports' collection."""
    return {
        "task_id": task_id,
        "user_id": user_id,
        "ticker": ticker.upper(),
        "company_name": company_name or ticker.upper(),
        "report_status": report_status,
        "executive_summary": executive_summary,
        "report_markdown": report_markdown,
        "structured_report": structured_report or {},
        "pdf_path": pdf_path,
        "markdown_path": markdown_path,
        "sources": sources or [],
        "generated_at": utc_now(),
    }
