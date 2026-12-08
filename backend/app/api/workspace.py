import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.api.deps import current_user
from app.core.database import get_db
from app.api.stocks import get_provider
from app.data.markets import get_market_universe, supported_market_codes
from app.data.universe import UNIVERSE
from app.models import MarketSnapshot, SavedStock, User
from app.schemas.research import ALLOWED_PERIODS
from app.services.market_data import extract_last_completed_price, normalize_ticker, provider_symbol

router = APIRouter(tags=["workspace"])


class WatchlistAdd(BaseModel):
    ticker: str = Field(min_length=1, max_length=32)
    sheet: str | None = None
    market: str | None = None


class SheetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)


class SheetRename(BaseModel):
    old_name: str = Field(min_length=1, max_length=64)
    new_name: str = Field(min_length=1, max_length=64)


class SheetActive(BaseModel):
    name: str = Field(min_length=1, max_length=64)


class Preferences(BaseModel):
    market: str = Field(default="NSE")
    analysis_period: str = Field(default="2y", pattern=r"^\d+(d|mo|y)$")


def _get_user_watchlists(user: User, db: Session) -> tuple[dict[str, list[str]], str]:
    prefs = dict(user.preferences or {})
    watchlists: dict[str, list[str]] = dict(prefs.get("watchlists") or {})
    active: str = prefs.get("active_watchlist") or "Watchlist 1"

    # Migrate legacy sheet names if any
    changed = False
    if "Sheet 1" in watchlists and "Watchlist 1" not in watchlists:
        watchlists["Watchlist 1"] = watchlists.pop("Sheet 1")
        if active == "Sheet 1":
            active = "Watchlist 1"
        changed = True

    # Fetch tickers saved in DB
    db_stocks = [r.ticker for r in db.scalars(select(SavedStock).where(SavedStock.user_id == user.user_id).order_by(SavedStock.created_at)).all()]

    if not watchlists:
        watchlists = {"Watchlist 1": db_stocks}
        prefs["watchlists"] = watchlists
        prefs["active_watchlist"] = "Watchlist 1"
        user.preferences = prefs
        flag_modified(user, "preferences")
        db.add(user)
        db.commit()
    else:
        all_in_sheets = {t for sheet_tickers in watchlists.values() for t in sheet_tickers}
        orphans = [t for t in db_stocks if t not in all_in_sheets]
        if orphans:
            first_sheet = next(iter(watchlists.keys()), "Watchlist 1")
            watchlists.setdefault(first_sheet, []).extend(orphans)
            changed = True

        if active not in watchlists:
            active = next(iter(watchlists.keys()), "Watchlist 1")
            changed = True

        if changed:
            prefs["watchlists"] = watchlists
            prefs["active_watchlist"] = active
            user.preferences = prefs
            flag_modified(user, "preferences")
            db.add(user)
            db.commit()

    return watchlists, active


def _normalize_market(market: str | None, fallback: str = "NSE") -> str:
    mkt = (market or fallback or "NSE").strip().upper()
    supported = supported_market_codes()
    if mkt not in supported:
        raise HTTPException(
            422,
            f"Market '{mkt}' is not supported. Supported exchanges: {', '.join(supported)}.",
        )
    return mkt


def _save_user_watchlists(
    user: User,
    db: Session,
    watchlists: dict[str, list[str]],
    active: str,
    ticker_markets: dict[str, str] | None = None,
):
    prefs = dict(user.preferences or {})
    prefs["watchlists"] = watchlists
    prefs["active_watchlist"] = active
    user.preferences = prefs
    flag_modified(user, "preferences")
    db.add(user)

    default_market = (prefs.get("market") or "NSE").strip().upper()
    all_tickers = {t for sheet_tickers in watchlists.values() for t in sheet_tickers}
    existing_rows = db.scalars(select(SavedStock).where(SavedStock.user_id == user.user_id)).all()
    existing_map = {r.ticker: r for r in existing_rows}

    for t in all_tickers:
        mkt = (ticker_markets or {}).get(t)
        if t not in existing_map:
            db.add(SavedStock(user_id=user.user_id, ticker=t, market=(mkt or default_market)))
        elif mkt and existing_map[t].market != mkt:
            existing_map[t].market = mkt

    for t, row in existing_map.items():
        if t not in all_tickers:
            db.delete(row)

    db.commit()


@router.get("/watchlist/sheets")
def get_watchlist_sheets(db: Session = Depends(get_db), user: User = Depends(current_user)):
    watchlists, active = _get_user_watchlists(user, db)
    return {
        "sheets": list(watchlists.keys()),
        "active": active,
        "counts": {s: len(ts) for s, ts in watchlists.items()},
    }


@router.post("/watchlist/sheets", status_code=201)
def create_watchlist_sheet(body: SheetCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Watchlist name cannot be empty")
    watchlists, active = _get_user_watchlists(user, db)
    if name in watchlists:
        raise HTTPException(409, f"Watchlist '{name}' already exists")
    watchlists[name] = []
    _save_user_watchlists(user, db, watchlists, name)
    return {
        "sheets": list(watchlists.keys()),
        "active": name,
        "counts": {s: len(ts) for s, ts in watchlists.items()},
    }


@router.delete("/watchlist/sheets/{name}")
def delete_watchlist_sheet(name: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    watchlists, active = _get_user_watchlists(user, db)
    if len(watchlists) <= 1:
        raise HTTPException(400, "Cannot delete the only watchlist")
    if name not in watchlists:
        raise HTTPException(404, f"Watchlist '{name}' not found")
    del watchlists[name]
    new_active = active if active in watchlists else next(iter(watchlists.keys()))
    _save_user_watchlists(user, db, watchlists, new_active)
    return {
        "sheets": list(watchlists.keys()),
        "active": new_active,
        "counts": {s: len(ts) for s, ts in watchlists.items()},
    }


@router.put("/watchlist/sheets/rename")
def rename_watchlist_sheet(body: SheetRename, db: Session = Depends(get_db), user: User = Depends(current_user)):
    old_name = body.old_name.strip()
    new_name = body.new_name.strip()
    if not new_name:
        raise HTTPException(422, "New watchlist name cannot be empty")
    watchlists, active = _get_user_watchlists(user, db)
    if old_name not in watchlists:
        raise HTTPException(404, f"Watchlist '{old_name}' not found")
    if new_name in watchlists and new_name != old_name:
        raise HTTPException(409, f"Watchlist '{new_name}' already exists")
    new_watchlists = {}
    for k, v in watchlists.items():
        if k == old_name:
            new_watchlists[new_name] = v
        else:
            new_watchlists[k] = v
    new_active = new_name if active == old_name else active
    _save_user_watchlists(user, db, new_watchlists, new_active)
    return {
        "sheets": list(new_watchlists.keys()),
        "active": new_active,
        "counts": {s: len(ts) for s, ts in new_watchlists.items()},
    }


@router.put("/watchlist/sheets/active")
def set_active_watchlist_sheet(body: SheetActive, db: Session = Depends(get_db), user: User = Depends(current_user)):
    name = body.name.strip()
    watchlists, _ = _get_user_watchlists(user, db)
    if name not in watchlists:
        raise HTTPException(404, f"Sheet '{name}' not found")
    _save_user_watchlists(user, db, watchlists, name)
    return {
        "sheets": list(watchlists.keys()),
        "active": name,
        "counts": {s: len(ts) for s, ts in watchlists.items()},
    }


@router.get("/watchlist")
def get_watchlist(sheet: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    watchlists, active = _get_user_watchlists(user, db)
    preferred_market = (user.preferences or {}).get("market", "NSE")

    target_sheet = sheet if sheet is not None else active
    if target_sheet.lower() == "all":
        tickers = list(dict.fromkeys(t for ts in watchlists.values() for t in ts))
    else:
        tickers = watchlists.get(target_sheet, [])

    saved_rows = db.scalars(select(SavedStock).where(SavedStock.user_id == user.user_id)).all()
    market_by_ticker = {r.ticker: (r.market or preferred_market or "NSE").upper() for r in saved_rows}

    symbols = list({provider_symbol(t, market_by_ticker.get(t, preferred_market)) for t in tickers})
    snapshots = {}
    if symbols:
        for s in db.scalars(
            select(MarketSnapshot).where(
                MarketSnapshot.symbol.in_(symbols),
                MarketSnapshot.kind == "prices",
            ).order_by(MarketSnapshot.retrieved_at.desc())
        ).all():
            if s.symbol not in snapshots:
                snapshots[s.symbol] = s

    result = []
    for t in tickers:
        item_market = market_by_ticker.get(t, preferred_market)
        univ = get_market_universe(item_market)
        symbol = provider_symbol(t, item_market)
        snap = snapshots.get(symbol)
        if not snap and item_market != "NSE":
            snap = db.scalar(
                select(MarketSnapshot).where(
                    MarketSnapshot.symbol == provider_symbol(t, "NSE"),
                    MarketSnapshot.kind == "prices",
                ).order_by(MarketSnapshot.retrieved_at.desc()).limit(1)
            )
        calc = extract_last_completed_price(snap, market=item_market)
        result.append({
            "ticker": t,
            "name": univ.get(t) or UNIVERSE.get(t),
            "market": item_market,
            "sheet": target_sheet,
            "added_at": None,
            "last_close": calc["last_close"],
            "change": calc["change"],
            "change_pct": calc["change_pct"],
            "as_of": calc["as_of"],
        })
    return result


@router.post("/watchlist", status_code=201)
def add_to_watchlist(body: WatchlistAdd, db: Session = Depends(get_db),
                     provider=Depends(get_provider), user: User = Depends(current_user)):
    t = normalize_ticker(body.ticker)
    preferred_market = _normalize_market(body.market, (user.preferences or {}).get("market") or "NSE")
    univ = get_market_universe(preferred_market)
    display_name = univ.get(t) or UNIVERSE.get(t)
    if t not in univ and t not in UNIVERSE:
        if hasattr(provider, "verify_symbol") and provider.verify_symbol(provider_symbol(t, preferred_market)):
            display_name = t
        else:
            raise HTTPException(
                404,
                f"'{body.ticker}' was not found on {preferred_market}.",
            )
    watchlists, active = _get_user_watchlists(user, db)
    sheet_name = body.sheet or active
    if sheet_name not in watchlists:
        watchlists[sheet_name] = []

    if t in watchlists[sheet_name]:
        raise HTTPException(409, f"'{t}' is already in {sheet_name}")

    watchlists[sheet_name].append(t)
    _save_user_watchlists(user, db, watchlists, active, ticker_markets={t: preferred_market})
    return {"ticker": t, "name": display_name or t, "market": preferred_market, "sheet": sheet_name}


@router.delete("/watchlist/{ticker}", status_code=204)
def remove_from_watchlist(ticker: str, sheet: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    t = normalize_ticker(ticker)
    watchlists, active = _get_user_watchlists(user, db)
    target_sheet = sheet or active

    found = False
    if sheet is not None:
        if sheet in watchlists and t in watchlists[sheet]:
            watchlists[sheet].remove(t)
            found = True
    else:
        if target_sheet in watchlists and t in watchlists[target_sheet]:
            watchlists[target_sheet].remove(t)
            found = True
        else:
            for s_name, t_list in watchlists.items():
                if t in t_list:
                    t_list.remove(t)
                    found = True

    if not found:
        raise HTTPException(404, "Not in watchlist")

    _save_user_watchlists(user, db, watchlists, active)


@router.get("/preferences")
def get_preferences(user: User = Depends(current_user)):
    return {"market": "NSE", "analysis_period": "2y", **(user.preferences or {})}


@router.put("/preferences")
def put_preferences(body: Preferences, db: Session = Depends(get_db), user: User = Depends(current_user)):
    market = body.market.upper()
    supported = supported_market_codes()
    if market not in supported:
        raise HTTPException(422, f"Market '{market}' is not supported. Supported exchanges: {', '.join(supported)}.")
    if body.analysis_period not in ALLOWED_PERIODS:
        raise HTTPException(422, f"Analysis period '{body.analysis_period}' is not supported. Supported periods: {', '.join(ALLOWED_PERIODS)}")
    prefs = dict(user.preferences or {})
    prefs["market"] = market
    prefs["analysis_period"] = body.analysis_period
    user.preferences = prefs
    flag_modified(user, "preferences")
    db.add(user)
    db.commit()
    return {"market": market, "analysis_period": body.analysis_period}
