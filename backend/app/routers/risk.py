"""Module 6: Risk Analysis API. Measures price risk from Module 1 prices and combines the latest Module 3/4/5 results the
user already produced for this stock. It does not re-run those agents (the Supervisor, Module 7, does that)."""
import re
from typing import Any, Dict, Optional, Tuple

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import User, get_db, iso
from ..fundamental_models import FundamentalSnapshot
from ..market_data import DataError, build_symbol, fetch_history
from ..news_models import NewsAnalysis
from ..risk_analysis import CORE_AGENTS, analyse_risk
from ..risk_schemas import RiskReport
from ..schemas import Market
from ..security import get_current_user
from ..technical_models import TechnicalAnalysis

router = APIRouter(prefix="/api/risk", tags=["risk-analysis"])
SYMBOL_RE = re.compile(r"^[A-Z0-9.&\-^]{1,20}$")


def clean_symbol(ticker: str, market: str) -> str:
    try:
        symbol = build_symbol(ticker, market)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if not SYMBOL_RE.match(symbol):
        raise HTTPException(400, f"'{ticker}' is not a valid ticker symbol.")
    return symbol


def load_prices(db: Session, symbol: str, market: str, user_id: int) -> Tuple[Optional[pd.DataFrame], Optional[Dict[str, Any]], Optional[str]]:
    """(dataframe, fetch result, error text). Up to 5 years of validated daily prices, as Module 4 uses."""
    try:
        res = fetch_history(db, symbol, market, "5y", user_id)
    except DataError as exc:
        return None, None, str(exc)
    except ValueError as exc:
        return None, None, str(exc)
    return pd.DataFrame(res["data"]), res, None


def stored_agents(db: Session, user_id: int, symbol: str) -> Dict[str, Dict[str, Any]]:
    """The user's latest stored Module 3/4/5 result for this symbol. Anything not run yet is reported as such, never filled in."""
    out: Dict[str, Dict[str, Any]] = {}
    f = (db.query(FundamentalSnapshot).filter(FundamentalSnapshot.user_id == user_id, FundamentalSnapshot.symbol == symbol)
         .order_by(FundamentalSnapshot.snapshot_id.desc()).first())
    t = (db.query(TechnicalAnalysis).filter(TechnicalAnalysis.user_id == user_id, TechnicalAnalysis.symbol == symbol)
         .order_by(TechnicalAnalysis.analysis_id.desc()).first())
    n = (db.query(NewsAnalysis).filter(NewsAnalysis.user_id == user_id, NewsAnalysis.symbol == symbol)
         .order_by(NewsAnalysis.analysis_id.desc()).first())
    for name, row, payload, when, page in (("fundamental", f, f and f.report_json, f and f.retrieved_at, "Fundamental Analysis"),
                                           ("technical", t, t and t.summary_json, t and t.created_at, "Technical Analysis"),
                                           ("news", n, n and n.report_json, n and n.created_at, "News & Sentiment")):
        if row is None or not payload:
            out[name] = {"status": "not_run", "output": None, "reason": f"No stored result. Run the {page} page for {symbol} first.", "run_at": None}
        else:
            out[name] = {"status": "completed", "output": dict(payload), "reason": None, "run_at": iso(when)}
    return out


def build_risk(db: Session, user: User, symbol: str, market: str, agents: Dict[str, Dict[str, Any]],
               company: Optional[str] = None, prices_result=None) -> Dict[str, Any]:
    """Shared by this router and the Supervisor. `agents` uses status completed | unavailable | not_run."""
    df, res, err = prices_result if prices_result is not None else load_prices(db, symbol, market, user.user_id)
    report = analyse_risk(df, agents, symbol=symbol, company=company or next(
        (a["output"].get("company") or a["output"].get("name") for a in agents.values() if a.get("output")), None))
    if err:
        report["data_gaps"].insert(0, {"agent": "risk", "severity": "error", "message": f"Price history could not be retrieved: {err}"})
    for a in report["agents"]:
        a["run_at"] = (agents.get(a["agent"]) or {}).get("run_at")
    report.update(market=market, price_source=(res or {}).get("source"), price_retrieved_at=(res or {}).get("retrieved_at"),
                  price_from_cache=bool((res or {}).get("from_cache")))
    if report["price_from_cache"]:
        report["data_gaps"].append({"agent": "risk", "severity": "warning", "message": "Prices came from stored data because Yahoo Finance was unreachable."})
    return report


@router.get("/{symbol}", response_model=RiskReport)
def risk_report(symbol: str, market: Market = "NSE", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sym = clean_symbol(symbol, market)
    return build_risk(db, user, sym, market, stored_agents(db, user.user_id, sym))
