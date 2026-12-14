import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..marketdata.collector import collect
from ..marketdata.providers.base import MarketDataProvider
from ..models import DataCollection, PriceBar, TechnicalAnalysis
from .agent import analyze, with_model


def run(db: Session, provider: MarketDataProvider, user_id: int, *, ticker, market, company_name=None, period="1Y") -> TechnicalAnalysis:
    # Indicators such as the 200-day average and the models need long history, so always collect 5 years
    # and show the user's chosen period on the charts.
    col = collect(db, provider, user_id, ticker, company_name, market, "5Y")
    bars = db.scalars(select(PriceBar).where(PriceBar.collection_id == col.collection_id).order_by(PriceBar.date)).all()
    prices = pd.DataFrame([{"date": b.date, "open": b.open, "high": b.high, "low": b.low, "close": b.close, "volume": b.volume} for b in bars])
    result = with_model(analyze(prices, col.profile, col.ticker, col.market, period), prices)
    q = getattr(provider, "quote", None)
    try:
        result["live"] = q(col.ticker) if q else None
    except Exception:
        result["live"] = None
    row = TechnicalAnalysis(user_id=user_id, collection_id=col.collection_id, ticker=col.ticker, company_name=col.company_name,
                            market=col.market, source=col.source, as_of=result["as_of"], verdict=result["verdict"], result=result)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row
