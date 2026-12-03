"""Saved stocks (watchlist) endpoints."""

import logging

from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import CurrentUser, DbSession, MarketData
from app.schemas import SavedStockCreate, SavedStockOut
from app.services import watchlist_service
from app.services.market_data import ProviderUnavailableError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/watchlist", tags=["watchlist"])


@router.get("", response_model=list[SavedStockOut])
def list_watchlist(current_user: CurrentUser, db: DbSession):
    return watchlist_service.list_saved_stocks(db, current_user)


@router.post("", response_model=SavedStockOut, status_code=status.HTTP_201_CREATED)
def add_to_watchlist(data: SavedStockCreate, current_user: CurrentUser, db: DbSession, market_data: MarketData):
    # Since Module 2 we also check that the stock really trades on the chosen market.
    # If the provider is down we still save it: the format was already checked and
    # the user should not be blocked by someone else's outage.
    try:
        exists = market_data.symbol_exists(data.ticker, data.market)
    except ProviderUnavailableError:
        logger.warning("Could not verify %s on %s; saving without the check", data.ticker, data.market)
        exists = True
    if not exists:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"{data.ticker} was not found on {data.market}",
        )

    try:
        return watchlist_service.add_saved_stock(db, current_user, data)
    except watchlist_service.StockAlreadySavedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
    except watchlist_service.WatchlistFullError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None


@router.delete("/{saved_stock_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_watchlist(saved_stock_id: int, current_user: CurrentUser, db: DbSession):
    # 404 both when the item does not exist and when it belongs to someone else,
    # so a user cannot discover other users' saved stock IDs.
    if not watchlist_service.remove_saved_stock(db, current_user, saved_stock_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved stock not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
