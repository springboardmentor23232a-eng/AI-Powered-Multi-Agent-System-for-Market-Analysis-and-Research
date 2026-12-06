from sqlalchemy import select
from sqlalchemy.orm import Session

from ..marketdata.collector import collect
from ..marketdata.providers.base import MarketDataProvider
from ..models import DataCollection, FundamentalAnalysis, PriceBar
from ..ml.predict import assess
from .agent import analyze
from .metrics import build_series, summary, valuation


def _last_bar(db: Session, collection_id: int):
    return db.scalar(select(PriceBar).where(PriceBar.collection_id == collection_id).order_by(PriceBar.date.desc()).limit(1))


def find_peers(db: Session, user_id: int, col: DataCollection) -> list[dict]:
    """Other companies in the same sector that this user has already collected data for."""
    sector = ((col.profile or {}).get("sector") or "").casefold()
    if not sector:
        return []
    rows = db.scalars(select(DataCollection).where(DataCollection.user_id == user_id).order_by(DataCollection.retrieved_at.desc())).all()
    seen, peers = {col.ticker}, []
    for c in rows:
        if c.ticker in seen:
            continue
        seen.add(c.ticker)
        if c.company_name.casefold() == col.company_name.casefold():  # the same company on another exchange
            continue
        if ((c.profile or {}).get("sector") or "").casefold() != sector or not c.financials:
            continue
        years, s = build_series(c.financials)
        if not years:
            continue
        bar = _last_bar(db, c.collection_id)
        metrics = summary(s, years[-1], valuation(s, years[-1], bar.close if bar else None, c.profile))
        peers.append({"ticker": c.ticker, "company": c.company_name, "market": c.market, "metrics": metrics})
    return peers


def suggest_peers(db: Session, provider: MarketDataProvider, user_id: int, col: DataCollection) -> list[str]:
    symbols = provider.catalog()
    sector = ((col.profile or {}).get("sector") or "").casefold()
    if not sector:
        return []
    have = set(db.scalars(select(DataCollection.ticker).where(DataCollection.user_id == user_id)).all())
    return [s["symbol"] for s in symbols
            if (s.get("sector") or "").casefold() == sector and s["market"] in (col.market, "US")
            and s["symbol"] not in have and s["name"].casefold() != col.company_name.casefold()][:5]


def _ml_signal(ml: dict):
    if not ml.get("available"):
        return None
    v = ml["validation"]
    tone = ("caution" if v["status"] == "conflict" else "neutral" if v["status"] == "low_confidence"
            else {"favourable": "positive", "unfavourable": "caution"}.get(ml["label"], "neutral"))
    return {"area": "AI model", "tone": tone, "text": f"Score {ml['ensemble'] * 100:.0f}%, {ml['label']}. {v['summary']}"}


def run(db: Session, provider: MarketDataProvider, user_id: int, *, collection_id=None, ticker=None,
        market=None, company_name=None, period="1Y") -> FundamentalAnalysis:
    if collection_id is not None:
        col = db.scalar(select(DataCollection).where(DataCollection.collection_id == collection_id, DataCollection.user_id == user_id))
        if not col:
            raise LookupError("Collection not found")
    else:
        col = collect(db, provider, user_id, ticker, company_name, market, period)
    bar = _last_bar(db, col.collection_id)
    result = analyze(col.financials, col.profile, col.market, bar.close if bar else None,
                     bar.date.isoformat() if bar else None, find_peers(db, user_id, col), suggest_peers(db, provider, user_id, col))
    result["ml"] = assess(result)
    sig = _ml_signal(result["ml"])
    if sig:
        result["signals"].append(sig)
    row = FundamentalAnalysis(
        user_id=user_id, collection_id=col.collection_id, ticker=col.ticker, company_name=col.company_name,
        market=col.market, source=col.source, fiscal_year=result["latest_year"],
        issue_count=sum(1 for i in result["data_issues"] if i["kind"] != "note"), result=result,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row
