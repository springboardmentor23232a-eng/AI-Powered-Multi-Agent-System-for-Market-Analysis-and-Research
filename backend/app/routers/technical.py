"""Module 4: Technical Analysis API. Reuses Module 1 price retrieval/validation/storage, login and audit log."""
import re
from typing import List

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import User, get_db, iso, utcnow
from ..market_data import DataError, _audit, build_symbol, fetch_history
from ..schemas import Market, Period
from ..security import get_current_user
from ..technical_indicators import analyse_technical, compute_indicators
from ..technical_ml import run_models
from ..technical_models import TechnicalAnalysis
from ..technical_schemas import MLReport, RecentTechnical, TechnicalReport

router = APIRouter(prefix="/api/technical", tags=["technical-analysis"])
SYMBOL_RE = re.compile(r"^[A-Z0-9.&\-^]{1,20}$")


def _load(db: Session, user: User, ticker: str, market: str):
    """Up to 5 years of validated daily prices (Yahoo Finance, stored in the database; stored rows if Yahoo is down)."""
    try:
        symbol = build_symbol(ticker, market)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if not SYMBOL_RE.match(symbol):
        raise HTTPException(400, f"'{ticker}' is not a valid ticker symbol.")
    try:
        res = fetch_history(db, symbol, market, "5y", user.user_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except DataError as exc:
        raise HTTPException(exc.status_code, str(exc))
    return symbol, res, pd.DataFrame(res["data"])


@router.get("/recent", response_model=List[RecentTechnical])
def recent(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The caller's own recent technical analyses (one per symbol)."""
    rows = (db.query(TechnicalAnalysis).filter(TechnicalAnalysis.user_id == user.user_id)
            .order_by(TechnicalAnalysis.analysis_id.desc()).limit(60).all())
    seen, out = set(), []
    for r in rows:
        if r.symbol in seen:
            continue
        seen.add(r.symbol)
        out.append(RecentTechnical(analysis_id=r.analysis_id, symbol=r.symbol, market=r.market, period=r.period,
                                   verdict=r.verdict, as_of=r.as_of, created_at=iso(r.created_at)))
        if len(out) == 8:
            break
    return out


@router.get("/{symbol}", response_model=TechnicalReport)
def technical_report(symbol: str, market: Market = "NSE", period: Period = "1y",
                     user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sym, res, df = _load(db, user, symbol, market)
    try:
        out = analyse_technical(df, period)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    out.update(symbol=sym, market=market, period=period, source=res["source"], source_url=res["source_url"],
               retrieved_at=res["retrieved_at"], from_cache=res["from_cache"], content_hash=res["content_hash"],
               validation=res["validation"])
    if res["from_cache"]:
        out["warnings"] = ["Yahoo Finance was unreachable; this analysis uses previously stored prices."] + out["warnings"]
    summary = {k: v for k, v in out.items() if k != "series"}   # the chart series can be recomputed; keep the summary
    row = TechnicalAnalysis(user_id=user.user_id, symbol=sym, market=market, period=period, as_of=out["as_of"],
                            verdict=out["verdict"]["label"], source=res["source"], content_hash=res["content_hash"],
                            summary_json=summary)
    db.add(row)
    db.flush()
    out["snapshot_id"] = row.analysis_id
    _audit(db, user.user_id, sym, "technical", res["source"], "stored" if res["from_cache"] else "live", None,
           res["content_hash"], None)
    db.commit()
    return out


@router.get("/{symbol}/ml", response_model=MLReport)
def technical_ml(symbol: str, market: Market = "NSE", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Logistic Regression + Random Forest estimates, with walk-forward evidence of whether they beat a no-skill baseline."""
    sym, res, df = _load(db, user, symbol, market)
    out = run_models(compute_indicators(df))
    out.update(symbol=sym, market=market, source=res["source"], from_cache=res["from_cache"])
    _audit(db, user.user_id, sym, "technical-ml", res["source"], "stored" if res["from_cache"] else "live", None,
           res["content_hash"], None if out["status"] == "ok" else out["reason"])
    db.commit()
    return out
