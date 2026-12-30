"""Consolidated report retrieval and Markdown/PDF export endpoints."""

from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.report import ResearchReport
from app.models.research import ResearchTask
from app.models.user import User
from app.schemas.research import ResearchReportSummary
from app.services.export_service import render_report_markdown, render_report_pdf
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/reports", tags=["Reports"])


def _load_user_report(db: Session, report_id: str, user_id: str) -> ResearchReport:
    report = (
        db.query(ResearchReport)
        .join(ResearchTask, ResearchReport.task_id == ResearchTask.task_id)
        .options(joinedload(ResearchReport.task))
        .filter(
            ResearchReport.report_id == report_id,
            ResearchTask.user_id == user_id,
        )
        .first()
    )
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research report not found.",
        )
    return report


@router.get("/{report_id}", response_model=ResearchReportSummary)
def get_report_by_id(
    report_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve a saved research report by report_id with user ownership enforcement."""
    report = _load_user_report(db, report_id, current_user.user_id)
    return ResearchReportSummary.model_validate(report)


@router.get("/{report_id}/export")
def export_report(
    report_id: str,
    format: Literal["markdown", "pdf"] = Query(default="markdown"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Export a saved research report as a downloadable Markdown (.md) or PDF (.pdf) file."""
    report = _load_user_report(db, report_id, current_user.user_id)
    content_dict = dict(report.report_content or {})
    ticker = str(content_dict.get("ticker") or (report.task.ticker if report.task else "stock"))
    safe_ticker = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in ticker)

    if format == "pdf":
        pdf_bytes = render_report_pdf(content_dict)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{safe_ticker}_research_report.pdf"'
            },
        )

    md_text = render_report_markdown(content_dict)
    return Response(
        content=md_text.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_ticker}_research_report.md"'
        },
    )
