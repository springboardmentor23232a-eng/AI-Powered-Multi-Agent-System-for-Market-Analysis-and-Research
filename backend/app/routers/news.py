"""Module 5: News & Sentiment Analysis API. Reuses Module 1 login, company profile lookup and audit log."""
import hashlib
import re
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import User, get_db, iso, utcnow
from ..market_data import DataError, _audit, build_symbol, fetch_profile
from ..news_models import NewsAnalysis
from ..news_rules import build_report
from ..news_schemas import NewsReport, RecentNews
from ..news_sentiment import LexiconEngine, get_engine
from ..news_sources import collect
from ..schemas import Market
from ..security import get_current_user

router = APIRouter(prefix="/api/news", tags=["news-sentiment"])
SYMBOL_RE = re.compile(r"^[A-Z0-9.&\-^]{1,20}$")
DISCLAIMER = ("News sentiment describes what recent reports say. It is not a prediction of the share price and not investment "
              "advice. Labels are produced automatically and can be wrong; check the linked sources before relying on any item.")


def _symbol(ticker: str, market: str) -> str:
    try:
        symbol = build_symbol(ticker, market)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if not SYMBOL_RE.match(symbol):
        raise HTTPException(400, f"'{ticker}' is not a valid ticker symbol.")
    return symbol


def _company_name(db: Session, user: User, symbol: str) -> str:
    """Company name from the Module 1 Yahoo profile; falls back to the ticker if the profile is unavailable."""
    try:
        p = fetch_profile(db, symbol, user.user_id)["profile"]
        return p.get("longName") or p.get("shortName") or symbol
    except DataError:
        return symbol
    except Exception:
        return symbol


def _warnings(report: dict, sources: list, market: str, engine_note) -> List[str]:
    w = []
    for s in sources:
        if s["status"] == "failed":
            w.append(f"{s['name']} could not be reached: {s['error']}")
    sec = next((s for s in sources if s["id"] == "sec"), None)
    if sec and sec["status"] == "not_applicable":
        w.append(sec["note"])
    if engine_note:
        w.append(engine_note)
    if report["overall"]["limited_data"] and report["items"]:
        w.append("Fewer than 5 company-specific items were found, so the sentiment summary is based on very little evidence.")
    if report["dropped"]["missing_date"]:
        w.append(f"{report['dropped']['missing_date']} item(s) came without a publication date; the date is shown as unavailable.")
    return w


def _jsonable(report: dict) -> dict:
    for it in report["items"]:
        it.pop("published_at", None)          # datetime objects: the ISO string (published_at_iso) is what is kept
        it.pop("item_codes", None)
    return report


@router.get("/recent", response_model=List[RecentNews])
def recent(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The caller's own recent news analyses (one per symbol)."""
    rows = (db.query(NewsAnalysis).filter(NewsAnalysis.user_id == user.user_id)
            .order_by(NewsAnalysis.analysis_id.desc()).limit(60).all())
    seen, out = set(), []
    for r in rows:
        if r.symbol in seen:
            continue
        seen.add(r.symbol)
        out.append(RecentNews(analysis_id=r.analysis_id, symbol=r.symbol, market=r.market, company=r.company,
                              overall_label=r.overall_label, score=r.score, total_items=r.total_items, created_at=iso(r.created_at)))
        if len(out) == 8:
            break
    return out


@router.get("/{symbol}", response_model=NewsReport)
def news_report(symbol: str, market: Market = "NSE", days: int = Query(30, ge=1, le=180),
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sym = _symbol(symbol, market)
    company = _company_name(db, user, sym)
    raw, sources = collect(sym, market, company, days)
    reached = [s for s in sources if s["status"] == "ok"]

    if not reached:                                           # nothing could be fetched: show the user's last stored result
        row = (db.query(NewsAnalysis).filter(NewsAnalysis.user_id == user.user_id, NewsAnalysis.symbol == sym)
               .order_by(NewsAnalysis.analysis_id.desc()).first())
        errors = "; ".join(f"{s['name']}: {s['error']}" for s in sources if s["status"] == "failed") or "no news source is enabled"
        _audit(db, user.user_id, sym, "news", "none", "error", None, None, errors[:500])
        db.commit()
        if row:
            out = dict(row.report_json)
            out.update(from_cache=True, snapshot_id=row.analysis_id, retrieved_at=iso(row.created_at), sources=sources)
            out["warnings"] = [f"No news source could be reached just now ({errors}). Showing the analysis stored on "
                               f"{iso(row.created_at)}, not fresh news."] + [w for w in out.get("warnings", []) if "stored on" not in w]
            return out
        raise HTTPException(502, f"No news source could be reached for {sym}: {errors}")

    engine, engine_note = get_engine()
    official_ok = any(s["id"] == "sec" and s["status"] == "ok" for s in sources)

    def scorer(items):
        nonlocal engine, engine_note
        try:
            return engine.score(items)
        except Exception as exc:                              # e.g. FinBERT runtime error: fall back, and say so
            engine, engine_note = LexiconEngine(), f"The sentiment model failed ({type(exc).__name__}); the word-list engine was used."
            return engine.score(items)

    report = build_report(raw, scorer, company=company, symbol=sym, market=market, window_days=days,
                          now=datetime.now(timezone.utc), official_available=official_ok)
    _jsonable(report)
    digest = hashlib.sha256("|".join(sorted(i["id"] for i in report["items"])).encode()).hexdigest()
    out = {"symbol": sym, "market": market, "company": company, "window_days": days, "retrieved_at": iso(utcnow()),
           "from_cache": False, "snapshot_id": None, "sources": sources,
           "engine": {"name": engine.name, "label": engine.label, "note": engine.note, "fallback_note": engine_note},
           "warnings": _warnings(report, sources, market, engine_note), "content_hash": digest, "disclaimer": DISCLAIMER, **report}
    row = NewsAnalysis(user_id=user.user_id, symbol=sym, market=market, company=company, window_days=days,
                       overall_label=out["overall"]["label"], score=out["overall"]["score"], total_items=out["stats"]["total"],
                       content_hash=digest, report_json=out)
    db.add(row)
    db.flush()
    out["snapshot_id"] = row.analysis_id
    _audit(db, user.user_id, sym, "news", ", ".join(s["name"] for s in reached), "live", None, digest, None)
    db.commit()
    return out
