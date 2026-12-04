from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.exc import IntegrityError
from app.database import get_db
from app.dependencies import get_current_user
from app.models import ResearchTask, SavedStock, SavedStockMetadata, User, Watchlist, utcnow
from app.routers.stocks import profile as get_stock_profile, quote as get_stock_quote
from app.schemas import (
    Market,
    WatchlistCreate,
    WatchlistOut,
    WatchlistGroupCreate,
    WatchlistGroupUpdate,
    WatchlistGroupOut,
)
from app.services.technical_analysis import get_technical_service

router = APIRouter(prefix="/watchlist", tags=["Watchlist"])
watchlists_router = APIRouter(prefix="/watchlists", tags=["Watchlists"])


def _serialize_stock(stock: SavedStock, watchlist_name: str | None = None) -> WatchlistOut:
    return WatchlistOut(
        id=stock.id,
        watchlist_id=stock.watchlist_id,
        watchlist_name=watchlist_name or (stock.watchlist.name if stock.watchlist else None),
        ticker=stock.ticker,
        company_name=stock.company_name,
        market=stock.market,
        provider_symbol=(stock.stock_metadata.provider_symbol if stock.stock_metadata else None),
        created_at=stock.created_at,
    )


def _get_or_create_default_watchlist(db: Session, user: User) -> Watchlist:
    wl = (
        db.query(Watchlist)
        .filter(Watchlist.user_id == user.id, Watchlist.is_default.is_(True))
        .first()
    )
    if wl:
        return wl
    wl = (
        db.query(Watchlist)
        .filter(Watchlist.user_id == user.id)
        .order_by(Watchlist.created_at.asc())
        .first()
    )
    if wl:
        wl.is_default = True
        db.commit()
        db.refresh(wl)
        return wl

    wl = Watchlist(user_id=user.id, name="Default Watchlist", is_default=True)
    db.add(wl)
    db.commit()
    db.refresh(wl)
    return wl


def _get_owned_watchlist(db: Session, user: User, watchlist_id: str) -> Watchlist:
    wl = (
        db.query(Watchlist)
        .filter(Watchlist.id == watchlist_id, Watchlist.user_id == user.id)
        .first()
    )
    if not wl:
        raise HTTPException(404, "Watchlist not found.")
    return wl


def _add_stock_to_watchlist(
    db: Session,
    user: User,
    wl: Watchlist,
    payload: WatchlistCreate,
) -> WatchlistOut:
    ticker = payload.ticker.strip().upper()
    market = (payload.market or "NASDAQ").strip().upper()
    exists = (
        db.query(SavedStock)
        .filter(
            SavedStock.watchlist_id == wl.id,
            SavedStock.ticker == ticker,
            SavedStock.market == market,
        )
        .first()
    )
    if exists:
        raise HTTPException(409, f"{ticker} ({market}) is already in watchlist '{wl.name}'.")

    stock = SavedStock(
        user_id=user.id,
        watchlist_id=wl.id,
        company_name=(payload.company_name or ticker).strip(),
        ticker=ticker,
        market=market,
    )
    db.add(stock)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"{ticker} ({market}) is already in watchlist '{wl.name}'.")
    db.refresh(stock)

    if payload.company_name or payload.market or payload.provider_symbol:
        db.add(
            SavedStockMetadata(
                saved_stock_id=stock.id,
                company_name=payload.company_name,
                market=market,
                provider_symbol=payload.provider_symbol,
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "This stock metadata already exists.")
        db.refresh(stock)

    return _serialize_stock(stock, watchlist_name=wl.name)


# ---------------------------------------------------------------------------
# Backward-compatible /api/watchlist endpoints (Module 1 & 2 preserved)
# ---------------------------------------------------------------------------
@router.get("", response_model=list[WatchlistOut])
def list_stocks(
    watchlist_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = (
        db.query(SavedStock)
        .options(joinedload(SavedStock.stock_metadata), joinedload(SavedStock.watchlist))
        .filter(SavedStock.user_id == user.id)
    )
    if watchlist_id:
        _get_owned_watchlist(db, user, watchlist_id)
        query = query.filter(SavedStock.watchlist_id == watchlist_id)

    stocks = query.order_by(SavedStock.created_at.desc()).all()
    return [_serialize_stock(stock) for stock in stocks]


@router.post("", response_model=WatchlistOut, status_code=201)
def add_stock(
    payload: WatchlistCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if payload.watchlist_id:
        wl = _get_owned_watchlist(db, user, payload.watchlist_id)
    else:
        wl = _get_or_create_default_watchlist(db, user)
    return _add_stock_to_watchlist(db, user, wl, payload)


@router.delete("/{stock_id}")
def remove_stock(
    stock_id: str,
    watchlist_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = db.query(SavedStock).filter(SavedStock.user_id == user.id)
    if watchlist_id:
        _get_owned_watchlist(db, user, watchlist_id)
        query = query.filter(SavedStock.watchlist_id == watchlist_id)

    stock = query.filter(SavedStock.id == stock_id).first()
    if stock is None:
        stock = query.filter(SavedStock.ticker == stock_id.strip().upper()).first()
    if not stock:
        raise HTTPException(404, "Saved stock not found.")
    db.delete(stock)
    db.commit()
    return {"message": "Stock removed from watchlist."}


# ---------------------------------------------------------------------------
# Multi-watchlist management endpoints (/api/watchlists)
# ---------------------------------------------------------------------------
@watchlists_router.get("", response_model=list[WatchlistGroupOut])
def list_watchlists(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    watchlists = (
        db.query(Watchlist)
        .options(joinedload(Watchlist.items).joinedload(SavedStock.stock_metadata))
        .filter(Watchlist.user_id == user.id)
        .order_by(Watchlist.is_default.desc(), Watchlist.created_at.asc())
        .all()
    )
    output: list[WatchlistGroupOut] = []
    for wl in watchlists:
        sorted_items = sorted(wl.items, key=lambda s: s.created_at, reverse=True)
        serialized_items = [_serialize_stock(item, watchlist_name=wl.name) for item in sorted_items]
        output.append(
            WatchlistGroupOut(
                id=wl.id,
                name=wl.name,
                is_default=wl.is_default,
                stock_count=len(serialized_items),
                created_at=wl.created_at,
                updated_at=wl.updated_at,
                items=serialized_items,
            )
        )
    return output


@watchlists_router.post("", response_model=WatchlistGroupOut, status_code=201)
def create_watchlist(
    payload: WatchlistGroupCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    clean_name = payload.name.strip()
    if not clean_name:
        raise HTTPException(422, "Watchlist name cannot be empty.")

    existing = (
        db.query(Watchlist)
        .filter(Watchlist.user_id == user.id, func.lower(Watchlist.name) == clean_name.lower())
        .first()
    )
    if existing:
        raise HTTPException(409, f"A watchlist named '{clean_name}' already exists.")

    has_any = db.query(Watchlist).filter(Watchlist.user_id == user.id).first() is not None
    wl = Watchlist(user_id=user.id, name=clean_name, is_default=not has_any)
    db.add(wl)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"A watchlist named '{clean_name}' already exists.")
    db.refresh(wl)
    return WatchlistGroupOut(
        id=wl.id,
        name=wl.name,
        is_default=wl.is_default,
        stock_count=0,
        created_at=wl.created_at,
        updated_at=wl.updated_at,
        items=[],
    )


@watchlists_router.put("/{watchlist_id}", response_model=WatchlistGroupOut)
@watchlists_router.patch("/{watchlist_id}", response_model=WatchlistGroupOut)
def rename_watchlist(
    watchlist_id: str,
    payload: WatchlistGroupUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    wl = _get_owned_watchlist(db, user, watchlist_id)
    clean_name = payload.name.strip()
    if not clean_name:
        raise HTTPException(422, "Watchlist name cannot be empty.")

    conflict = (
        db.query(Watchlist)
        .filter(
            Watchlist.user_id == user.id,
            Watchlist.id != wl.id,
            func.lower(Watchlist.name) == clean_name.lower(),
        )
        .first()
    )
    if conflict:
        raise HTTPException(409, f"Another watchlist named '{clean_name}' already exists.")

    wl.name = clean_name
    wl.updated_at = utcnow()
    db.commit()
    db.refresh(wl)
    sorted_items = sorted(wl.items, key=lambda s: s.created_at, reverse=True)
    serialized_items = [_serialize_stock(item, watchlist_name=wl.name) for item in sorted_items]
    return WatchlistGroupOut(
        id=wl.id,
        name=wl.name,
        is_default=wl.is_default,
        stock_count=len(serialized_items),
        created_at=wl.created_at,
        updated_at=wl.updated_at,
        items=serialized_items,
    )


@watchlists_router.delete("/{watchlist_id}")
def delete_watchlist(
    watchlist_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    wl = _get_owned_watchlist(db, user, watchlist_id)
    was_default = wl.is_default
    db.delete(wl)
    db.commit()

    if was_default:
        replacement = (
            db.query(Watchlist)
            .filter(Watchlist.user_id == user.id)
            .order_by(Watchlist.created_at.asc())
            .first()
        )
        if replacement:
            replacement.is_default = True
            db.commit()
    return {"message": "Watchlist deleted."}


@watchlists_router.get("/{watchlist_id}/stocks", response_model=list[WatchlistOut])
def list_watchlist_stocks(
    watchlist_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    wl = _get_owned_watchlist(db, user, watchlist_id)
    stocks = (
        db.query(SavedStock)
        .options(joinedload(SavedStock.stock_metadata))
        .filter(SavedStock.watchlist_id == wl.id, SavedStock.user_id == user.id)
        .order_by(SavedStock.created_at.desc())
        .all()
    )
    return [_serialize_stock(stock, watchlist_name=wl.name) for stock in stocks]


@watchlists_router.post("/{watchlist_id}/stocks", response_model=WatchlistOut, status_code=201)
def add_stock_to_named_watchlist(
    watchlist_id: str,
    payload: WatchlistCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    wl = _get_owned_watchlist(db, user, watchlist_id)
    return _add_stock_to_watchlist(db, user, wl, payload)


@watchlists_router.delete("/{watchlist_id}/stocks/{stock_id}")
def remove_stock_from_named_watchlist(
    watchlist_id: str,
    stock_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    wl = _get_owned_watchlist(db, user, watchlist_id)
    stock = (
        db.query(SavedStock)
        .filter(
            SavedStock.watchlist_id == wl.id,
            SavedStock.user_id == user.id,
            SavedStock.id == stock_id,
        )
        .first()
    )
    if stock is None:
        stock = (
            db.query(SavedStock)
            .filter(
                SavedStock.watchlist_id == wl.id,
                SavedStock.user_id == user.id,
                SavedStock.ticker == stock_id.strip().upper(),
            )
            .first()
        )
    if not stock:
        raise HTTPException(404, "Stock not found in this watchlist.")
    db.delete(stock)
    db.commit()
    return {"message": f"Stock removed from watchlist '{wl.name}'."}


class WatchlistDetailSelectionItem(BaseModel):
    ticker: str = Field(min_length=1, max_length=32)
    market: Market
    company_name: str | None = Field(default=None, max_length=200)


class WatchlistCompanyDetailsRequest(BaseModel):
    companies: list[WatchlistDetailSelectionItem] = Field(min_length=1, max_length=10)
    period: str = Field(default="6 Months")


@watchlists_router.post("/company-details")
def get_selected_watchlist_company_details(
    payload: WatchlistCompanyDetailsRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Return real quote, profile, fundamental valuation, technical indicators, and existing research per selected stock."""
    tech_service = get_technical_service()
    results = []

    for item in payload.companies:
        clean_ticker = item.ticker.strip().upper()
        clean_market = item.market.strip().upper()

        quote_data = None
        quote_err = None
        try:
            quote_data = get_stock_quote(ticker=clean_ticker, market=clean_market, user=user)
        except HTTPException as exc:
            quote_err = str(exc.detail)
        except Exception as exc:
            quote_err = f"Quote unavailable ({type(exc).__name__})"

        profile_data = None
        try:
            profile_data = get_stock_profile(ticker=clean_ticker, market=clean_market, user=user)
        except Exception:
            profile_data = None

        tech_data = None
        try:
            tech_full = tech_service.analyze_stock(ticker=clean_ticker, market=clean_market, period=payload.period)
            sig = tech_full.get("technical_signals", {})
            ind = tech_full.get("latest_indicators", {})
            tech_data = {
                "trend_direction": sig.get("trend_direction") or sig.get("overall_trend"),
                "rsi_14": ind.get("rsi_14"),
                "rsi_condition": ind.get("rsi_condition"),
                "sma_20": ind.get("sma_20"),
                "sma_50": ind.get("sma_50"),
                "macd_line": ind.get("macd_line"),
                "macd_signal": ind.get("macd_signal"),
                "latest_trading_date": tech_full.get("meta", {}).get("latest_trading_date_formatted"),
            }
        except Exception:
            tech_data = None

        latest_task = (
            db.query(ResearchTask)
            .options(joinedload(ResearchTask.agent_executions))
            .filter(
                ResearchTask.user_id == user.id,
                ResearchTask.ticker == clean_ticker,
                ResearchTask.market == clean_market,
            )
            .order_by(ResearchTask.created_at.desc())
            .first()
        )
        latest_research = None
        if latest_task is not None:
            by_type = {ex.agent_type: ex for ex in (latest_task.agent_executions or [])}
            latest_research = {
                "task_id": latest_task.id,
                "status": latest_task.status,
                "created_at": latest_task.created_at.isoformat(),
                "fundamental_available": bool(by_type.get("fundamental") and by_type["fundamental"].report_available),
                "technical_available": bool(by_type.get("technical") and by_type["technical"].report_available),
                "news_available": bool(by_type.get("news") and by_type["news"].report_available),
            }

        cur_price = quote_data.price if quote_data else None
        prev_close = quote_data.previous_close if quote_data else None
        price_change = (
            round(float(cur_price) - float(prev_close), 4)
            if (cur_price is not None and prev_close is not None)
            else None
        )

        results.append({
            "ticker": clean_ticker,
            "market": clean_market,
            "company_name": (profile_data.company_name if profile_data and profile_data.company_name else item.company_name or clean_ticker),
            "exchange": (profile_data.exchange if profile_data and profile_data.exchange else clean_market),
            "currency": (quote_data.currency if quote_data else None) or (profile_data.currency if profile_data else None),
            "current_price": cur_price,
            "previous_close": prev_close,
            "price_change": price_change,
            "change_percent": quote_data.change_percent if quote_data else None,
            "as_of": quote_data.as_of if quote_data else None,
            "sector": profile_data.sector if profile_data else None,
            "industry": profile_data.industry if profile_data else None,
            "description": profile_data.description if profile_data else None,
            "fundamental_metrics": {
                "market_cap": profile_data.market_cap if profile_data else None,
                "pe_ratio": profile_data.pe_ratio if profile_data else None,
                "pb_ratio": profile_data.pb_ratio if profile_data else None,
                "dividend_yield": profile_data.dividend_yield if profile_data else None,
                "eps": profile_data.eps if profile_data else None,
            },
            "technical_indicators": tech_data,
            "latest_research": latest_research,
            "data_available": quote_data is not None or profile_data is not None or tech_data is not None,
            "error": quote_err if (quote_data is None and profile_data is None and tech_data is None) else None,
        })

    return {"companies": results}
