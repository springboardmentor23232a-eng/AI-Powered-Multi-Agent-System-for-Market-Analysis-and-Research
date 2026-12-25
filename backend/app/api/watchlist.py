"""User watchlists and saved stocks API endpoints stored in MongoDB."""

from typing import Any, Dict

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, status
from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.api.deps import get_current_user
from app.database import get_db
from app.models.user import (
    WATCHLIST_COLLECTION,
    WATCHLISTS_COLLECTION,
    build_named_watchlist_document,
    build_watchlist_document,
    serialize_doc,
    utc_now,
)
from app.schemas.watchlist import (
    NamedWatchlistCreate,
    NamedWatchlistListResponse,
    NamedWatchlistResponse,
    WatchlistCreate,
    WatchlistItemResponse,
    WatchlistResponse,
    WatchlistStockAdd,
)

router = APIRouter(prefix="/api/watchlist", tags=["Watchlist"])
multi_router = APIRouter(prefix="/api/watchlists", tags=["Watchlists"])


@router.get("", response_model=WatchlistResponse)
def list_watchlist(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Return all watchlisted/saved stocks belonging to the current user."""
    cursor = db[WATCHLIST_COLLECTION].find({"user_id": current_user["id"]}).sort(
        "created_at", DESCENDING
    )
    items = [serialize_doc(doc) for doc in cursor]
    return WatchlistResponse(count=len(items), items=items)


@router.post("", response_model=WatchlistItemResponse, status_code=status.HTTP_201_CREATED)
def add_to_watchlist(
    payload: WatchlistCreate,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Add a stock to the user's MongoDB watchlist (rejects duplicates per user)."""
    doc = build_watchlist_document(
        user_id=current_user["id"],
        ticker=payload.ticker,
        exchange=payload.exchange,
        company_name=payload.company_name,
        is_saved=payload.is_saved,
        notes=payload.notes,
    )

    try:
        result = db[WATCHLIST_COLLECTION].insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"{payload.ticker.upper()} is already in your watchlist.",
        )

    created = db[WATCHLIST_COLLECTION].find_one({"_id": result.inserted_id})
    return serialize_doc(created)


@router.delete("/{ticker}", status_code=status.HTTP_200_OK)
def remove_from_watchlist(
    ticker: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Remove a stock ticker from the current user's watchlist."""
    normalized = ticker.strip().upper()
    result = db[WATCHLIST_COLLECTION].delete_one(
        {"user_id": current_user["id"], "ticker": normalized}
    )
    if result.deleted_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{normalized} was not found in your watchlist.",
        )
    return {"message": f"Removed {normalized} from watchlist.", "ticker": normalized}


# --- Multi-Watchlist Endpoints (Feature 9) ---


@multi_router.get("", response_model=NamedWatchlistListResponse)
def list_named_watchlists(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Return all named watchlists created by the authenticated user."""
    cursor = db[WATCHLISTS_COLLECTION].find({"user_id": current_user["id"]}).sort(
        "created_at", DESCENDING
    )
    items = [serialize_doc(doc) for doc in cursor]
    return NamedWatchlistListResponse(count=len(items), items=items)


@multi_router.post("", response_model=NamedWatchlistResponse, status_code=status.HTTP_201_CREATED)
def create_named_watchlist(
    payload: NamedWatchlistCreate,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Create a new named watchlist for the authenticated user."""
    doc = build_named_watchlist_document(
        user_id=current_user["id"],
        name=payload.name,
        description=payload.description,
    )
    try:
        res = db[WATCHLISTS_COLLECTION].insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Watchlist '{payload.name.strip()}' already exists.",
        )
    created = db[WATCHLISTS_COLLECTION].find_one({"_id": res.inserted_id})
    return serialize_doc(created)


@multi_router.post("/{watchlist_id}/stocks", response_model=NamedWatchlistResponse)
def add_stock_to_named_watchlist(
    watchlist_id: str,
    payload: WatchlistStockAdd,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Add a stock into a specific named watchlist belonging to the current user."""
    try:
        obj_id = ObjectId(watchlist_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid watchlist ID.")

    wl = db[WATCHLISTS_COLLECTION].find_one({"_id": obj_id, "user_id": current_user["id"]})
    if not wl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist not found.")

    ticker_upper = payload.ticker.strip().upper()
    existing_stocks = wl.get("stocks") or []
    if any(s.get("ticker") == ticker_upper for s in existing_stocks):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"{ticker_upper} is already in '{wl.get('name')}'.",
        )

    stock_entry = {
        "ticker": ticker_upper,
        "exchange": payload.exchange,
        "company_name": payload.company_name,
        "notes": payload.notes,
        "added_at": utc_now(),
    }
    db[WATCHLISTS_COLLECTION].update_one(
        {"_id": obj_id},
        {"$push": {"stocks": stock_entry}, "$set": {"updated_at": utc_now()}},
    )
    updated = db[WATCHLISTS_COLLECTION].find_one({"_id": obj_id})
    return serialize_doc(updated)


@multi_router.delete("/{watchlist_id}/stocks/{symbol}", response_model=NamedWatchlistResponse)
def remove_stock_from_named_watchlist(
    watchlist_id: str,
    symbol: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Remove a stock symbol from a named watchlist belonging to the current user."""
    try:
        obj_id = ObjectId(watchlist_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid watchlist ID.")

    ticker_upper = symbol.strip().upper()
    wl = db[WATCHLISTS_COLLECTION].find_one({"_id": obj_id, "user_id": current_user["id"]})
    if not wl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist not found.")

    db[WATCHLISTS_COLLECTION].update_one(
        {"_id": obj_id},
        {"$pull": {"stocks": {"ticker": ticker_upper}}, "$set": {"updated_at": utc_now()}},
    )
    updated = db[WATCHLISTS_COLLECTION].find_one({"_id": obj_id})
    return serialize_doc(updated)


@multi_router.delete("/{watchlist_id}", status_code=status.HTTP_200_OK)
def delete_named_watchlist(
    watchlist_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Delete a named watchlist belonging to the authenticated user."""
    try:
        obj_id = ObjectId(watchlist_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid watchlist ID.")

    res = db[WATCHLISTS_COLLECTION].delete_one({"_id": obj_id, "user_id": current_user["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist not found.")
    return {"message": "Watchlist deleted.", "id": watchlist_id}
