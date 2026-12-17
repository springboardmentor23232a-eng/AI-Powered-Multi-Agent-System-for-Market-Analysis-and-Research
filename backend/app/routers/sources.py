"""The current user's stored sources (what each research task used) for the Data sources page."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import ResearchTask, SourceDocument, User
from app.schemas import StoredSourceOut

router = APIRouter(prefix="/api/sources", tags=["sources"])

# Page-friendly groups -> stored source_type values (a raw stored type is accepted too)
TYPE_GROUPS: dict[str, tuple[str, ...]] = {
    "prices": ("price_history",),
    "index": ("benchmark_history",),  # the market index the Risk Agent compares a stock with
    "profile": ("company_profile",),
    "financials": ("financial_statements",),
    "news": ("news", "press_release", "third_party_release"),
}
RAW_TYPES = {t for types in TYPE_GROUPS.values() for t in types}


@router.get("", response_model=list[StoredSourceOut])
def list_sources(
    type: str | None = Query(default=None, description="prices | index | profile | financials | news"),
    limit: int = Query(default=300, ge=1, le=1000),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Real stored sources only, newest first, each with its research task. Other users' sources never appear."""
    stmt = (
        select(SourceDocument, ResearchTask)
        .join(ResearchTask, SourceDocument.task_id == ResearchTask.task_id)
        .where(ResearchTask.user_id == user.user_id)
    )
    if type:
        wanted = TYPE_GROUPS.get(type) or ((type,) if type in RAW_TYPES else None)
        if wanted is None:
            raise HTTPException(status_code=422, detail=f"type must be one of: {', '.join(TYPE_GROUPS)}")
        stmt = stmt.where(SourceDocument.source_type.in_(wanted))
    stmt = stmt.order_by(SourceDocument.retrieved_at.desc(), SourceDocument.source_id.desc()).limit(limit)
    return [
        StoredSourceOut(
            source_id=s.source_id, source_type=s.source_type, title=s.title, source_url=s.source_url,
            published_at=s.published_at, retrieved_at=s.retrieved_at, content_hash=s.content_hash, data_as_of=s.data_as_of,
            task_id=t.task_id, ticker=t.ticker, market=t.market, company_name=t.company_name,
        )
        for s, t in db.execute(stmt)
    ]
