"""History of stocks a user has opened and comparisons they have run."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.market_data.markets import InvalidTickerError, normalize_ticker
from app.models import ComparisonHistory, SearchHistory, User, utcnow
from app.schemas import ComparisonHistoryCreate, ComparisonHistoryOut, SearchHistoryCreate, SearchHistoryOut

router = APIRouter(prefix="/api/history", tags=["history"])


def _normalize(ticker: str, market) -> str:
    try:
        return normalize_ticker(ticker, market)
    except InvalidTickerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# ----- viewed stocks -----


@router.get("/searches", response_model=list[SearchHistoryOut])
def recent_searches(
    limit: int = Query(default=10, ge=1, le=50), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return list(
        db.scalars(
            select(SearchHistory)
            .where(SearchHistory.user_id == user.user_id)
            .order_by(SearchHistory.last_viewed_at.desc(), SearchHistory.search_id.desc())
            .limit(limit)
        )
    )


@router.post("/searches", response_model=SearchHistoryOut)
def record_search(body: SearchHistoryCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ticker = _normalize(body.ticker, body.market)
    row = db.scalar(
        select(SearchHistory).where(
            SearchHistory.user_id == user.user_id, SearchHistory.ticker == ticker, SearchHistory.market == body.market.value
        )
    )
    if row is None:
        row = SearchHistory(user_id=user.user_id, ticker=ticker, market=body.market.value, company_name=body.company_name)
        db.add(row)
    else:
        row.view_count += 1
        row.last_viewed_at = utcnow()
        row.company_name = body.company_name or row.company_name
    try:
        db.commit()
    except IntegrityError:  # two tabs recording the same stock at once
        db.rollback()
        return record_search(body, user, db)
    db.refresh(row)
    return row


@router.delete("/searches", status_code=status.HTTP_204_NO_CONTENT)
def clear_searches(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    db.execute(delete(SearchHistory).where(SearchHistory.user_id == user.user_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ----- comparisons -----


@router.get("/comparisons", response_model=list[ComparisonHistoryOut])
def recent_comparisons(
    limit: int = Query(default=10, ge=1, le=50), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return list(
        db.scalars(
            select(ComparisonHistory)
            .where(ComparisonHistory.user_id == user.user_id)
            .order_by(ComparisonHistory.last_viewed_at.desc(), ComparisonHistory.comparison_id.desc())
            .limit(limit)
        )
    )


@router.post("/comparisons", response_model=ComparisonHistoryOut)
def record_comparison(
    body: ComparisonHistoryCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    tickers = list(dict.fromkeys(_normalize(t, body.market) for t in body.tickers))
    key = ",".join(sorted(tickers))
    results = [r.model_dump() for r in body.results] or None
    row = db.scalar(
        select(ComparisonHistory).where(
            ComparisonHistory.user_id == user.user_id,
            ComparisonHistory.market == body.market.value,
            ComparisonHistory.period == body.period.value,
            ComparisonHistory.tickers_key == key,
        )
    )
    if row is None:
        row = ComparisonHistory(
            user_id=user.user_id, market=body.market.value, period=body.period.value,
            tickers=tickers, tickers_key=key, results=results,
        )
        db.add(row)
    else:
        row.tickers = tickers
        row.results = results or row.results
        row.view_count += 1
        row.last_viewed_at = utcnow()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return record_comparison(body, user, db)
    db.refresh(row)
    return row


@router.delete("/comparisons/{comparison_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comparison(comparison_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.scalar(
        select(ComparisonHistory).where(
            ComparisonHistory.comparison_id == comparison_id, ComparisonHistory.user_id == user.user_id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Comparison not found")
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
