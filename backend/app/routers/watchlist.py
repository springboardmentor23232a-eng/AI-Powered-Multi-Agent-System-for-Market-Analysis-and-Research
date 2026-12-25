from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import SavedStock, User, get_db, iso
from ..market_data import build_symbol, latest_stored_close
from ..schemas import WatchlistIn
from ..security import get_current_user

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])


def _out(db, s: SavedStock):
    return {"stock_id": s.saved_stock_id, "symbol": s.ticker, "name": s.company_name, "market": s.market,
            "added_at": iso(s.created_at),
            # only a price we actually stored from Yahoo/Kaggle; otherwise null
            "latest_price": latest_stored_close(db, s.ticker)}


@router.get("")
def list_watchlist(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(SavedStock).filter(SavedStock.user_id == user.user_id).order_by(SavedStock.saved_stock_id.desc()).all()
    return [_out(db, r) for r in rows]


@router.post("", status_code=201)
def add_watchlist(body: WatchlistIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        symbol = build_symbol(body.symbol, body.market)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    exists = db.query(SavedStock).filter(SavedStock.user_id == user.user_id, SavedStock.ticker == symbol).first()
    if exists:
        raise HTTPException(409, f"{symbol} is already in your watchlist.")
    row = SavedStock(user_id=user.user_id, ticker=symbol, company_name=body.name, market=body.market)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _out(db, row)


@router.delete("/{stock_id}")
def remove_watchlist(stock_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # filtering by user_id keeps every user's watchlist private
    row = db.query(SavedStock).filter(SavedStock.saved_stock_id == stock_id, SavedStock.user_id == user.user_id).first()
    if not row:
        raise HTTPException(404, "Stock not found in your watchlist.")
    db.delete(row)
    db.commit()
    return {"deleted": stock_id}
