from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import MarketDataAudit, PriceBar, User, get_db, iso
from ..security import get_current_user

router = APIRouter(prefix="/api/market-data", tags=["market-data"])


@router.get("/audit")
def audit(limit: int = Query(50, ge=1, le=200), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The caller's own data-retrieval log plus counts of stored bars per source."""
    rows = (db.query(MarketDataAudit).filter(MarketDataAudit.user_id == user.user_id)
            .order_by(MarketDataAudit.audit_id.desc()).limit(limit).all())
    stored = dict(db.query(PriceBar.source, func.count(PriceBar.bar_id)).group_by(PriceBar.source).all())
    return {
        "stored_bars": stored,
        "entries": [{"audit_id": r.audit_id, "symbol": r.symbol, "endpoint": r.endpoint, "source": r.source,
                     "status": r.status, "rows_received": r.rows_received, "rows_returned": r.rows_returned,
                     "warnings": r.warnings or [], "content_hash": r.content_hash, "error": r.error_message,
                     "retrieved_at": iso(r.retrieved_at)} for r in rows],
    }
