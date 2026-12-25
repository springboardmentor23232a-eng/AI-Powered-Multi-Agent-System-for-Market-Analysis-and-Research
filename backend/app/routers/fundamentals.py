"""Module 3: Fundamental Analysis API. Reuses Module 1/2 auth, symbol building, audit log and stored prices."""
import hashlib
import json
import re
from statistics import median
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .. import fundamental_data as fd
from .. import kaggle_fin_store as kstore
from ..database import User, get_db, iso, utcnow
from ..fundamental_analysis import analyse
from ..fundamental_models import FundamentalSnapshot
from ..kaggle_fin_mapping import rows_to_tables
from ..fundamental_schemas import FundamentalReport, PeerComparison, RecentAnalysis
from ..market_data import YAHOO, _audit, build_symbol, latest_stored_close
from ..schemas import Market
from ..security import get_current_user

router = APIRouter(prefix="/api/fundamentals", tags=["fundamental-analysis"])
SYMBOL_RE = re.compile(r"^[A-Z0-9.&\-^]{1,20}$")
METRICS = ["pe", "pb", "roe", "net_margin", "operating_margin", "revenue_growth", "debt_to_equity", "current_ratio"]


def _symbol(ticker: str, market: str) -> str:
    try:
        symbol = build_symbol(ticker, market)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if not SYMBOL_RE.match(symbol):
        raise HTTPException(400, f"'{ticker}' is not a valid ticker symbol.")
    return symbol


def _store(db, user, sym, market, report, tables, source, status="live", error=None, retrieved_at=None):
    """Persist a snapshot (raw tables + report) and write the audit entry. Returns the report dict."""
    raw_hash = hashlib.sha256(json.dumps(tables, sort_keys=True).encode()).hexdigest()
    report.update(symbol=sym, market=market, source=source, retrieved_at=iso(retrieved_at or utcnow()),
                  from_cache=False, content_hash=raw_hash)
    snap = FundamentalSnapshot(user_id=user.user_id, symbol=sym, market=market, company_name=report["name"],
                               source=source, content_hash=raw_hash, raw_json=tables, report_json=report)
    db.add(snap)
    db.flush()
    report["snapshot_id"] = snap.snapshot_id
    snap.report_json = dict(report)  # persist the id inside the stored report too
    _audit(db, user.user_id, sym, "fundamentals", source, status, None, raw_hash, error)
    db.commit()
    return report


def _kaggle_report(db, user, rows, sym=None, market="DATASET", extra_issue=None):
    """Analysis built only from the Kaggle financial-statements dataset (annual figures, no price)."""
    info = kstore.dataset_info(db)
    tables = rows_to_tables([{"year": r.year, "data": r.data} for r in rows])
    report = analyse(tables, {"longName": rows[0].company, "sector": rows[0].category}, None)
    mult = rows[0].multiplier or 1.0
    notes = [
        ("info", "Source", f"Data is from the Kaggle dataset '{rows[0].dataset}' ({rows[0].year}-{rows[-1].year}); only fiscal years are given, "
                           "so 31 December is used for ordering. No quarterly data."),
        ("info", "Units", f"Amounts are shown as stored in the dataset, multiplied by {mult:g} at load time. Currency is not stated by the dataset."),
        ("info", "Valuation", "The dataset has no share price, so price-based ratios (P/E, P/B) are unavailable from this source."),
    ]
    if extra_issue:
        notes.insert(0, extra_issue)
    report["issues"] = [dict(severity=a, area=b, message=c) for a, b, c in notes] + report["issues"]
    return _store(db, user, sym or rows[0].company, market, report, tables,
                  f"Kaggle dataset ({rows[0].dataset})", retrieved_at=info["loaded_at"])


@router.get("/kaggle/companies")
def kaggle_companies(q: str = Query("", max_length=60), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Search companies in the loaded Kaggle financial-statements dataset."""
    info = kstore.dataset_info(db)
    return {"dataset": info["dataset"], "companies_in_dataset": info["companies"],
            "loaded": info["companies"] > 0, "results": kstore.search(db, q)}


@router.get("/kaggle/{company}", response_model=FundamentalReport)
def kaggle_report(company: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = kstore.rows_for_company(db, company)
    if not rows:
        raise HTTPException(404, f"'{company}' is not in the loaded Kaggle dataset. "
                                 "If the dataset has not been loaded yet, run: python -m app.kaggle_fin_loader")
    return _kaggle_report(db, user, rows)


@router.get("/recent", response_model=List[RecentAnalysis])
def recent(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The caller's own recent analyses (one entry per symbol)."""
    rows = (db.query(FundamentalSnapshot).filter(FundamentalSnapshot.user_id == user.user_id)
            .order_by(FundamentalSnapshot.snapshot_id.desc()).limit(60).all())
    seen, out = set(), []
    for r in rows:
        if r.symbol in seen:
            continue
        seen.add(r.symbol)
        out.append(RecentAnalysis(snapshot_id=r.snapshot_id, symbol=r.symbol, market=r.market,
                                  name=r.company_name, retrieved_at=iso(r.retrieved_at)))
        if len(out) == 8:
            break
    return out


@router.get("/{symbol}", response_model=FundamentalReport)
def fundamental_report(symbol: str, market: Market = "NSE", user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    sym = _symbol(symbol, market)
    tables, info, error = fd.fetch_tables(sym)
    has_statements = any(tables.get(k) for k in ("income_annual", "balance_annual", "cashflow_annual",
                                                  "income_quarterly", "balance_quarterly"))
    if has_statements:
        report = analyse(tables, info, latest_stored_close(db, sym))
        if error:
            report["issues"].append(dict(severity="warning", area="Availability",
                                         message=f"Some Yahoo Finance requests failed: {error}"))
        return _store(db, user, sym, market, report, tables, YAHOO, error=error)

    # Yahoo returned nothing: try the Kaggle dataset (exact name/ticker match only), then the last stored snapshot.
    rows = kstore.match_symbol(db, sym, info.get("longName") or info.get("shortName"))
    if rows:
        return _kaggle_report(db, user, rows, sym=sym, market=market, extra_issue=(
            "warning", "Source", "Yahoo Finance returned no statements, so the Kaggle dataset was used instead."))

    # Last resort: the most recent stored snapshot, clearly labelled.
    stored = (db.query(FundamentalSnapshot).filter(FundamentalSnapshot.symbol == sym)
              .order_by(FundamentalSnapshot.snapshot_id.desc()).first())
    if stored:
        report = dict(stored.report_json)
        report.update(from_cache=True, snapshot_id=stored.snapshot_id, retrieved_at=iso(stored.retrieved_at))
        report["issues"] = [dict(severity="warning", area="Freshness",
                                 message="Yahoo Finance returned no statements just now; showing the last stored snapshot.")] + report["issues"]
        _audit(db, user.user_id, sym, "fundamentals", "Stored snapshot", "stored", None, stored.content_hash, error)
        db.commit()
        return report
    msg = error or f"No financial statements are available for {sym}. Check the ticker and market."
    _audit(db, user.user_id, sym, "fundamentals", YAHOO, "error", None, None, msg)
    db.commit()
    raise HTTPException(502 if error else 404, msg)


@router.get("/{symbol}/peers", response_model=PeerComparison)
def peer_comparison(symbol: str, market: Market = "NSE",
                    peers: Optional[str] = Query(None, description="Comma-separated tickers, max 5"),
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sym = _symbol(symbol, market)
    try:
        subject_info = fd.fetch_info(sym)
    except Exception as exc:
        raise HTTPException(502, f"Yahoo Finance request failed: {exc}")
    if not (subject_info.get("longName") or subject_info.get("shortName")):
        raise HTTPException(404, f"No company data found for {sym}.")

    notes, auto = [], False
    suggested = fd.suggest_peers(subject_info, sym)
    if peers:
        wanted = [_symbol(p.strip(), market) for p in peers.split(",") if p.strip()]
        wanted = [w for i, w in enumerate(wanted) if w != sym and w not in wanted[:i]][:5]
    else:
        wanted, auto = suggested, True
        if not wanted:
            notes.append("Yahoo Finance did not provide peer suggestions for this company. Enter peer tickers manually.")
    rows, bad = fd.fetch_peers(wanted) if wanted else ([], [])
    all_rows = [fd.peer_metrics(sym, subject_info, True)] + rows
    medians = {}
    for m in METRICS:
        vals = [r[m] for r in rows if r.get(m) is not None]
        medians[m] = round(median(vals), 4) if vals else None
    if len(rows) == 1:
        notes.append("Only one peer returned data, so the 'median' is that single peer.")
    if any(r["currency"] != all_rows[0]["currency"] for r in rows if r.get("currency")):
        notes.append("Peers trade in different currencies. Ratios are comparable; market caps are not.")
    notes.append("Peer metrics are the values reported by Yahoo Finance for each company (trailing figures), not recomputed from statements.")
    _audit(db, user.user_id, sym, "fundamentals-peers", YAHOO, "live" if rows else "error", None, None,
           None if rows else "No peer data")
    db.commit()
    return dict(symbol=sym, source=YAHOO, retrieved_at=iso(utcnow()), rows=all_rows, medians=medians,
                suggested=suggested, auto_suggested=auto, unavailable=bad, notes=notes)
