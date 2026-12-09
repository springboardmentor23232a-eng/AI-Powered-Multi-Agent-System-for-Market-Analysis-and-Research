from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user, require_csrf_for_cookie_auth
from ..models import PaperOrder, User
from ..services.fundamentals import catalog
from ..services.prices import price_history

router = APIRouter(prefix="/api/paper", tags=["paper trading"],
                   dependencies=[Depends(require_csrf_for_cookie_auth)])


class OrderRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=30)
    side: Literal["BUY", "SELL"]
    quantity: int = Field(gt=0, le=1_000_000)
    through: date | None = None


def orders_for(db, user_id):
    return db.scalars(select(PaperOrder).where(PaperOrder.user_id == user_id)
                      .order_by(PaperOrder.created_at, PaperOrder.order_id)).all()


def positions(orders):
    result = {}
    for order in orders:
        qty, basis = result.get(order.ticker, (0, Decimal(0)))
        if order.side == "BUY":
            result[order.ticker] = (qty + order.quantity, basis + order.quantity * order.price)
        else:
            remaining = qty - order.quantity
            result[order.ticker] = (remaining, basis * remaining / qty)
    return result


@router.get("")
def portfolio(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    orders = orders_for(db, user.user_id)
    return {"orders": [
        {"order_id": row.order_id, "ticker": row.ticker, "side": row.side,
         "quantity": row.quantity, "price": row.price, "price_date": row.price_date,
         "total": row.price * row.quantity, "created_at": row.created_at} for row in reversed(orders)
    ], "holdings": [
        {"ticker": ticker, "quantity": qty, "average_price": basis / qty, "cost_basis": basis}
        for ticker, (qty, basis) in positions(orders).items() if qty > 0
    ]}


@router.post("/orders", status_code=201)
def place_order(payload: OrderRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ticker = payload.ticker.strip().upper()
    if not any(company["ticker"] == ticker for company in catalog(ticker)):
        raise HTTPException(404, "Ticker is absent from the financial dataset.")
    prices = price_history(ticker, min(payload.through or date.today(), date.today()))
    if not prices["bars"]:
        raise HTTPException(422, "A matching local closing price is required for a paper trade.")
    bar = prices["bars"][-1]
    price = Decimal(str(bar["close"])).quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)
    if not 0 < price < Decimal("1000000000000"):
        raise HTTPException(422, "Closing price is outside the supported range.")
    # Serialize writes per account before reading holdings. SQLite serializes this write for the DB.
    db.execute(update(User).where(User.user_id == user.user_id).values(user_id=User.user_id))
    owned, _ = positions(orders_for(db, user.user_id)).get(ticker, (0, Decimal(0)))
    if payload.side == "SELL" and owned < payload.quantity:
        raise HTTPException(409, "Insufficient paper shares to sell.")
    order = PaperOrder(user_id=user.user_id, ticker=ticker, side=payload.side,
                       quantity=payload.quantity, price=price, price_date=date.fromisoformat(bar["date"]))
    db.add(order)
    db.commit()
    return {"order_id": order.order_id, "price": price, "price_date": order.price_date}
