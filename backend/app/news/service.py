import os
from pathlib import Path

from sqlalchemy.orm import Session

from ..marketdata.providers.base import ProviderError
from ..models import NewsAnalysis
from . import sources
from .agent import analyze

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "news"


def run(db: Session, provider, user_id: int, *, ticker: str, market: str, company_name: str | None = None) -> NewsAnalysis:
    ticker = ticker.strip().upper()
    days = int(os.getenv("NEWS_LOOKBACK_DAYS", "30"))
    mode = os.getenv("NEWS_SOURCE", "live").lower()
    company = company_name
    if not company:
        try:
            company = (provider.profile(ticker) or {}).get("name")
        except Exception:
            company = None
    arts, status = sources.collect(ticker, company or ticker, market, days, mode, DATA_DIR, provider)
    if not arts:
        why = "; ".join(f"{s['source']}: {s.get('error', 'no articles')}" for s in status)
        raise ProviderError(f"No news could be retrieved for {ticker}. {why}. Check your internet connection, or set NEWS_SOURCE=file to use data/news/*.csv.")
    result = analyze(arts, ticker, company or ticker, market, days, source_status=status)
    row = NewsAnalysis(user_id=user_id, ticker=ticker, company_name=result["company"], market=market, as_of=result["as_of"],
                       overall_label=result["overall_label"], overall_score=result["overall_score"], result=result)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row
