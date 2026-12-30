"""User watchlist management endpoints."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import SavedStock, User
from app.schemas.watchlist import (
    WatchlistCreateRequest,
    WatchlistItemResponse,
    WatchlistListResponse,
)
from app.services.stock_service import get_stock_quote, normalize_ticker
from app.utils.security import get_current_user, redact_sensitive_text

router = APIRouter(prefix="/api/watchlist", tags=["Watchlist"])
logger = logging.getLogger(__name__)


@router.post("", response_model=WatchlistItemResponse, status_code=status.HTTP_201_CREATED)
def add_to_watchlist(
    payload: WatchlistCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Save a stock ticker to the authenticated user's watchlist."""
    symbol = normalize_ticker(payload.ticker, payload.market)
    existing = (
        db.query(SavedStock)
        .filter(
            SavedStock.user_id == current_user.user_id,
            SavedStock.ticker == symbol,
        )
        .first()
    )
    if existing is not None:
        return WatchlistItemResponse.model_validate(existing)

    company_name = payload.company_name
    market = payload.market
    latest_price = None
    pct_change = None
    currency = None
    quote_status = "ok"
    quote_error = None
    try:
        quote = get_stock_quote(symbol, market=payload.market)
        company_name = company_name or quote.company_name
        market = market or quote.market
        latest_price = quote.current_price
        pct_change = quote.price_change_percent
        currency = quote.currency
    except Exception as exc:
        logger.warning(
            "Watchlist quote enrichment failed for %s: %s",
            symbol,
            type(exc).__name__,
        )
        quote_status = "unavailable"
        quote_error = redact_sensitive_text(str(exc) or type(exc).__name__)

    saved = SavedStock(
        user_id=current_user.user_id,
        ticker=symbol,
        market=market,
        company_name=company_name,
    )
    db.add(saved)
    try:
        db.commit()
        db.refresh(saved)
    except IntegrityError:
        # A concurrent add for the same user+ticker won the unique constraint race;
        # stay idempotent and return the already-saved row instead of a 500.
        db.rollback()
        existing = (
            db.query(SavedStock)
            .filter(
                SavedStock.user_id == current_user.user_id,
                SavedStock.ticker == symbol,
            )
            .first()
        )
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to save the ticker to your watchlist.",
            ) from None
        return WatchlistItemResponse.model_validate(existing)

    return WatchlistItemResponse(
        saved_stock_id=saved.saved_stock_id,
        ticker=saved.ticker,
        market=saved.market,
        company_name=saved.company_name,
        created_at=saved.created_at,
        latest_price=latest_price,
        price_change_percent=pct_change,
        currency=currency,
        quote_status=quote_status,
        quote_error=quote_error,
    )


@router.get("", response_model=WatchlistListResponse)
def list_watchlist(
    include_quotes: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List saved stocks for the authenticated user with optional latest quote snapshot."""
    rows = (
        db.query(SavedStock)
        .filter(SavedStock.user_id == current_user.user_id)
        .order_by(SavedStock.created_at.desc())
        .all()
    )

    items: list[WatchlistItemResponse] = []
    for row in rows:
        latest_price = None
        pct_change = None
        currency = None
        quote_error = None
        if include_quotes:
            quote_status = "ok"
            try:
                quote = get_stock_quote(row.ticker, market=row.market)
                latest_price = quote.current_price
                pct_change = quote.price_change_percent
                currency = quote.currency
            except Exception as exc:
                logger.warning(
                    "Watchlist quote enrichment failed for %s: %s",
                    row.ticker,
                    type(exc).__name__,
                )
                quote_status = "unavailable"
                quote_error = redact_sensitive_text(str(exc) or type(exc).__name__)
        else:
            quote_status = "skipped"
        items.append(
            WatchlistItemResponse(
                saved_stock_id=row.saved_stock_id,
                ticker=row.ticker,
                market=row.market,
                company_name=row.company_name,
                created_at=row.created_at,
                latest_price=latest_price,
                price_change_percent=pct_change,
                currency=currency,
                quote_status=quote_status,
                quote_error=quote_error,
            )
        )

    return WatchlistListResponse(items=items, total=len(items))


@router.delete("/{ticker}", status_code=status.HTTP_200_OK)
def remove_from_watchlist(
    ticker: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Remove a ticker from the authenticated user's watchlist."""
    cleaned = ticker.strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="A ticker must be provided.",
        )
    upper = cleaned.upper()

    # Stored tickers are normalized (e.g. "RELIANCE.NS" for NSE requests), while
    # callers may pass either the raw symbol or the normalized form. Match both.
    row = None
    for candidate in (
        db.query(SavedStock)
        .filter(SavedStock.user_id == current_user.user_id)
        .all()
    ):
        stored = (candidate.ticker or "").upper()
        if stored == upper:
            row = candidate
            break
        try:
            if normalize_ticker(upper, candidate.market).upper() == stored:
                row = candidate
                break
        except Exception:
            continue
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ticker '{upper}' is not in your watchlist.",
        )

    db.delete(row)
    db.commit()
    return {"message": f"Removed {row.ticker} from watchlist.", "ticker": row.ticker}
