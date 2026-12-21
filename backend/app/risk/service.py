import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..fundamental import service as fundamental_service
from ..fundamental.metrics import build_series
from ..marketdata.collector import collect
from ..marketdata.validation import validate_and_clean
from ..models import PriceBar, RiskAnalysis
from ..news import service as news_service
from ..technical import service as technical_service
from .agent import BENCH, analyze


def _benchmark(provider, market):
    sym, name = BENCH[market]
    try:
        h, _ = validate_and_clean(provider.history(sym, "5Y"))
        return h, name
    except Exception:
        return None, name


def assemble(db: Session, provider, user_id: int, col, results: dict, links: dict, errors: dict) -> RiskAnalysis:
    """Risk analysis on results the caller already has (used by the Supervisor Agent, which runs and retries the other agents itself)."""
    bars = db.scalars(select(PriceBar).where(PriceBar.collection_id == col.collection_id).order_by(PriceBar.date)).all()
    prices = pd.DataFrame([{"date": b.date, "open": b.open, "high": b.high, "low": b.low, "close": b.close, "volume": b.volume} for b in bars])
    if len(prices) < 120:
        raise ValueError(f"Only {len(prices)} days of prices are available; risk analysis needs at least 120.")
    series = years = None
    if col.financials:
        years, series = build_series(col.financials)
    bench, bname = _benchmark(provider, col.market)
    result = analyze(prices, bench, bname, series, years, col.profile, col.source, results.get("Fundamental"), results.get("Technical"), results.get("News"),
                     errors, col.ticker, col.market, col.company_name, links)
    q = getattr(provider, "quote", None)
    try:
        result["live"] = q(col.ticker) if q else None
    except Exception:
        result["live"] = None
    row = RiskAnalysis(user_id=user_id, collection_id=col.collection_id, ticker=col.ticker, company_name=col.company_name, market=col.market, source=col.source,
                       as_of=result["as_of"], risk_score=result["risk"]["score"], reliability_score=result["reliability"]["score"], verdict=result["risk"]["verdict"], result=result)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def run(db: Session, provider, user_id: int, *, ticker, market, company_name=None) -> RiskAnalysis:
    """Runs the three research agents on the same stock, then examines risk and cross-checks their findings.
    An agent that fails is recorded as missing evidence instead of stopping the analysis."""
    col = collect(db, provider, user_id, ticker, company_name, market, "5Y")
    results, links, errors = {}, {}, {}
    steps = {"Fundamental": lambda: fundamental_service.run(db, provider, user_id, collection_id=col.collection_id),
             "Technical": lambda: technical_service.run(db, provider, user_id, ticker=col.ticker, market=col.market, company_name=col.company_name),
             "News": lambda: news_service.run(db, provider, user_id, ticker=col.ticker, market=col.market, company_name=col.company_name)}
    for name, fn in steps.items():
        try:
            row = fn()
            results[name], links[name] = row.result, row.analysis_id
        except Exception as e:  # noqa: BLE001
            db.rollback()
            errors[name] = str(e)[:200]
    return assemble(db, provider, user_id, col, results, links, errors)
