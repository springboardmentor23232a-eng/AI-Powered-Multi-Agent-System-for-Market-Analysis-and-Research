from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ResearchReport, User
from ..security import current_user
from ..services.export import to_pdf
from .research import owned

router = APIRouter(prefix="/api/export", tags=["export"])


@router.get("/{task_id}")
def export(task_id: int, format: Literal["md", "pdf"] = "md", user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    task = owned(db, task_id, user)
    rep = db.scalar(select(ResearchReport).where(ResearchReport.task_id == task_id))
    if not rep:
        raise HTTPException(404, "Report not ready")
    body = to_pdf(rep.report_content) if format == "pdf" else rep.report_content.encode()
    return Response(body, media_type="application/pdf" if format == "pdf" else "text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{task.ticker}_report_{task_id}.{format}"'})
