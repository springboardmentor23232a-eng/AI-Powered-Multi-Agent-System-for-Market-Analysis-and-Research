import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.models.watchlist import WatchlistItem
from app.schemas.auth import MessageResponse
from app.schemas.watchlist import (
    WatchlistCreateRequest,
    WatchlistItemResponse,
    WatchlistListResponse,
)
from app.services.stock_search import get_curated_stock_metadata

logger = logging.getLogger("fincrew.watchlist_router")

router = APIRouter(
    prefix="/api/watchlist",
    tags=["Watchlist"],
)


@router.get(
    "",
    response_model=WatchlistListResponse,
    summary="List Saved Watchlist Stocks",
    description="Retrieves all saved watchlist stocks belonging exclusively to the authenticated user.",
)
def list_watchlist(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = (
        db.query(WatchlistItem)
        .filter(WatchlistItem.user_id == current_user.id)
        .order_by(WatchlistItem.created_at.desc())
        .all()
    )
    return WatchlistListResponse(total=len(items), items=items)


@router.post(
    "",
    response_model=WatchlistItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save Stock to Watchlist",
    description="Adds a US or Indian stock to the authenticated user's watchlist. Prevents duplicate entries.",
)
def add_to_watchlist(
    payload: WatchlistCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticker = payload.ticker

    # Prevent duplicate watchlist entry for this user
    existing = (
        db.query(WatchlistItem)
        .filter(
            WatchlistItem.user_id == current_user.id,
            WatchlistItem.ticker == ticker,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ticker '{ticker}' is already saved in your watchlist.",
        )

    curated = get_curated_stock_metadata(ticker)
    inferred_market = (
        payload.market
        or (curated.get("market") if curated else None)
        or ("IN" if ticker.endswith((".NS", ".BO")) else "US")
    )
    company_name = (
        payload.company_name.strip()
        if payload.company_name and payload.company_name.strip()
        else (curated.get("name") if curated else ticker)
    )

    item = WatchlistItem(
        user_id=current_user.id,
        ticker=ticker,
        company_name=company_name,
        market=inferred_market,
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    logger.info("User %d saved %s (%s) to watchlist", current_user.id, ticker, inferred_market)
    return item


@router.delete(
    "/{item_id}",
    response_model=MessageResponse,
    summary="Remove Stock from Watchlist",
    description="Deletes a saved stock from the authenticated user's watchlist after verifying ownership.",
)
def delete_from_watchlist(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(WatchlistItem).filter(WatchlistItem.id == item_id).first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Watchlist item with ID {item_id} not found.",
        )

    if item.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You do not own this watchlist entry.",
        )

    ticker = item.ticker
    db.delete(item)
    db.commit()

    logger.info("User %d removed %s (item %d) from watchlist", current_user.id, ticker, item_id)
    return MessageResponse(message=f"Removed {ticker} from watchlist.")
