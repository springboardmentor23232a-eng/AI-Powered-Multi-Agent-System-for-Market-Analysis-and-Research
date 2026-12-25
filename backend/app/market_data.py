"""Yahoo Finance access + storage of validated prices in the database.

Flow for history: fetch from Yahoo Finance -> validate -> upsert into price_bars -> return.
If Yahoo is unreachable, previously stored rows (Yahoo or Kaggle) are returned and clearly labelled.
Nothing is ever generated or estimated.
"""
import hashlib
from datetime import date, timedelta
from typing import Optional

import pandas as pd
import yfinance as yf
from sqlalchemy.orm import Session

from .database import MarketDataAudit, PriceBar, iso, utcnow
from .validation import validate_ohlcv

MARKETS = {"NSE": ".NS", "BSE": ".BO", "NYSE": "", "NASDAQ": ""}
PERIODS = {"1mo": 31, "3mo": 92, "6mo": 183, "1y": 366, "5y": 1830}
YAHOO = "Yahoo Finance (yfinance)"


class DataError(Exception):
    def __init__(self, message: str, status_code: int = 404):
        super().__init__(message)
        self.status_code = status_code


def build_symbol(ticker: str, market: str) -> str:
    ticker = ticker.strip().upper()
    market = market.strip().upper()
    if not ticker:
        raise ValueError("Ticker cannot be empty.")
    if market not in MARKETS:
        raise ValueError(f"Unsupported market '{market}'. Use one of {list(MARKETS)}.")
    suffix = MARKETS[market]
    if suffix and not ticker.endswith(suffix):
        ticker += suffix
    return ticker


def market_from_symbol(symbol: str, fallback: str = "NASDAQ") -> str:
    if symbol.endswith(".NS"):
        return "NSE"
    if symbol.endswith(".BO"):
        return "BSE"
    return fallback


def _num(x):
    try:
        if x is None or pd.isna(x):
            return None
        return float(x)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- search
def search_companies(query: str, market: Optional[str] = None, limit: int = 10):
    query = query.strip()
    if len(query) < 2:
        raise ValueError("Search text must be at least 2 characters.")
    try:
        quotes = yf.Search(query, max_results=25).quotes
    except Exception as exc:
        raise DataError(f"Yahoo Finance search failed: {exc}", 502)

    suffix_filter = {"NSE": ".NS", "BSE": ".BO"}
    results = []
    for q in quotes:
        if q.get("quoteType") != "EQUITY":
            continue
        symbol = q.get("symbol") or ""
        exch = (q.get("exchDisp") or q.get("exchange") or "")
        if market in suffix_filter and not symbol.endswith(suffix_filter[market]):
            continue
        if market == "NASDAQ" and "nasdaq" not in exch.lower():
            continue
        if market == "NYSE" and "nyse" not in exch.lower():
            continue
        results.append({
            "symbol": symbol,
            "name": q.get("longname") or q.get("shortname"),
            "exchange": exch,
            "market": market_from_symbol(symbol, market or "NASDAQ"),
        })
        if len(results) >= limit:
            break
    return results


# --------------------------------------------------------------- history
def _bars_to_records(bars):
    return [{
        "date": b.trade_date.isoformat(), "open": round(b.open, 4), "high": round(b.high, 4),
        "low": round(b.low, 4), "close": round(b.close, 4), "volume": int(b.volume),
    } for b in bars]


def _upsert_bars(db: Session, symbol: str, market: str, df: pd.DataFrame, source: str):
    existing = {
        b.trade_date: b for b in db.query(PriceBar).filter(
            PriceBar.symbol == symbol, PriceBar.source == source,
            PriceBar.trade_date >= df["Date"].min().date(),
        )
    }
    now = utcnow()
    for row in df.itertuples(index=False):
        d = row.Date.date()
        bar = existing.get(d)
        if bar is None:
            db.add(PriceBar(symbol=symbol, market=market, trade_date=d, open=float(row.Open),
                            high=float(row.High), low=float(row.Low), close=float(row.Close),
                            volume=int(row.Volume), source=source, retrieved_at=now))
        else:
            bar.open, bar.high, bar.low = float(row.Open), float(row.High), float(row.Low)
            bar.close, bar.volume, bar.retrieved_at = float(row.Close), int(row.Volume), now


def fetch_history(db: Session, ticker: str, market: str, period: str, user_id: Optional[int] = None):
    if period not in PERIODS:
        raise ValueError(f"Unsupported period '{period}'. Use one of {list(PERIODS)}.")
    symbol = build_symbol(ticker, market)
    market = market.upper()
    retrieved_at = utcnow()

    live_error = None
    try:
        raw = yf.Ticker(symbol).history(period=period, auto_adjust=False)
    except Exception as exc:
        raw, live_error = None, str(exc)

    if raw is not None and not raw.empty:
        df = raw.reset_index()[["Date", "Open", "High", "Low", "Close", "Volume"]]
        df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None).dt.normalize()
        df, report = validate_ohlcv(df)
        if df.empty:
            _audit(db, user_id, symbol, "history", YAHOO, "error", report, None, "All rows failed validation")
            raise DataError(f"All rows for {symbol} failed validation.", 422)

        _upsert_bars(db, symbol, market, df, "yahoo")
        out = df.copy()
        out["Date"] = out["Date"].dt.strftime("%Y-%m-%d")
        for c in ["Open", "High", "Low", "Close"]:
            out[c] = out[c].round(4)
        out["Volume"] = out["Volume"].astype("int64")
        out.columns = [c.lower() for c in out.columns]
        content_hash = hashlib.sha256(out.to_csv(index=False).encode()).hexdigest()
        _audit(db, user_id, symbol, "history", YAHOO, "live", report, content_hash, None)
        db.commit()
        return {
            "symbol": symbol, "market": market, "period": period, "source": YAHOO,
            "source_url": f"https://finance.yahoo.com/quote/{symbol}",
            "retrieved_at": iso(retrieved_at), "from_cache": False,
            "content_hash": content_hash, "validation": report,
            "data": out.to_dict(orient="records"),
        }

    # Yahoo gave nothing: fall back to rows we stored earlier, and say so.
    since = date.today() - timedelta(days=PERIODS[period])
    bars = (db.query(PriceBar).filter(PriceBar.symbol == symbol, PriceBar.trade_date >= since)
            .order_by(PriceBar.trade_date, PriceBar.source).all())
    if not bars:
        msg = (f"Yahoo Finance request failed: {live_error}" if live_error
               else f"No price data found for {symbol}. Check the ticker and market.")
        _audit(db, user_id, symbol, "history", YAHOO, "error", None, None, msg)
        db.commit()
        raise DataError(msg, 502 if live_error else 404)

    by_date = {}
    for b in bars:  # prefer Yahoo rows over Kaggle rows for the same date
        if b.trade_date not in by_date or b.source == "yahoo":
            by_date[b.trade_date] = b
    chosen = [by_date[k] for k in sorted(by_date)]
    sources = sorted({b.source for b in chosen})
    last_seen = max(b.retrieved_at for b in chosen)
    records = _bars_to_records(chosen)
    content_hash = hashlib.sha256(str(records).encode()).hexdigest()
    warnings = ["Yahoo Finance is unreachable or returned no data; showing previously stored data. "
                f"Latest stored bar: {records[-1]['date']}."]
    if len(records) < 20:
        warnings.append("Fewer than 20 rows available.")
    report = {"rows_received": len(records), "missing_values_dropped": 0, "duplicate_dates_dropped": 0,
              "inconsistent_rows_dropped": 0, "zero_volume_days": sum(1 for r in records if r["volume"] == 0),
              "rows_returned": len(records), "warnings": warnings}
    label = {"yahoo": YAHOO, "kaggle": "Kaggle dataset"}
    _audit(db, user_id, symbol, "history", " + ".join(label[s] for s in sources), "stored", report, content_hash, live_error)
    db.commit()
    return {
        "symbol": symbol, "market": market, "period": period,
        "source": " + ".join(label[s] for s in sources) + " (stored in database)",
        "source_url": f"https://finance.yahoo.com/quote/{symbol}",
        "retrieved_at": iso(last_seen), "from_cache": True,
        "content_hash": content_hash, "validation": report, "data": records,
    }


def latest_stored_close(db: Session, symbol: str):
    bar = (db.query(PriceBar).filter(PriceBar.symbol == symbol)
           .order_by(PriceBar.trade_date.desc(), PriceBar.source).first())
    if not bar:
        return None
    return {"close": round(bar.close, 4), "date": bar.trade_date.isoformat(),
            "source": bar.source, "retrieved_at": iso(bar.retrieved_at)}


# --------------------------------------------------------------- profile
def fetch_profile(db: Session, symbol: str, user_id: Optional[int] = None):
    symbol = symbol.strip().upper()
    try:
        info = yf.Ticker(symbol).info or {}
    except Exception as exc:
        _audit(db, user_id, symbol, "profile", YAHOO, "error", None, None, str(exc))
        db.commit()
        raise DataError(f"Could not fetch profile for {symbol}: {exc}", 502)
    if not (info.get("longName") or info.get("shortName")):
        _audit(db, user_id, symbol, "profile", YAHOO, "error", None, None, "No profile found")
        db.commit()
        raise DataError(f"No company profile available for {symbol}.")
    keys = ["longName", "shortName", "sector", "industry", "country", "website", "exchange",
            "currency", "fullTimeEmployees", "marketCap", "trailingPE", "dividendYield",
            "fiftyTwoWeekHigh", "fiftyTwoWeekLow", "longBusinessSummary"]
    profile = {k: info.get(k) for k in keys}
    _audit(db, user_id, symbol, "profile", YAHOO, "live", None, None, None)
    db.commit()
    return {"symbol": symbol, "source": YAHOO, "retrieved_at": iso(utcnow()), "profile": profile}


# ------------------------------------------------------------ financials
def _statement(df: Optional[pd.DataFrame], max_cols: int = 4):
    if df is None or df.empty:
        return None
    df = df.iloc[:, :max_cols]
    columns = [pd.Timestamp(c).strftime("%Y-%m-%d") for c in df.columns]
    rows = [{"item": str(idx), "values": [_num(v) for v in row]} for idx, row in zip(df.index, df.values)]
    return {"columns": columns, "rows": rows}


def fetch_financials(db: Session, symbol: str, user_id: Optional[int] = None):
    symbol = symbol.strip().upper()
    try:
        t = yf.Ticker(symbol)
        statements = {
            "income_statement": _statement(t.income_stmt),
            "balance_sheet": _statement(t.balance_sheet),
            "cash_flow": _statement(t.cashflow),
        }
    except Exception as exc:
        _audit(db, user_id, symbol, "financials", YAHOO, "error", None, None, str(exc))
        db.commit()
        raise DataError(f"Could not fetch financials for {symbol}: {exc}", 502)
    available = [k for k, v in statements.items() if v]
    _audit(db, user_id, symbol, "financials", YAHOO, "live" if available else "error", None, None,
           None if available else "No statements available")
    db.commit()
    return {"symbol": symbol, "source": YAHOO, "retrieved_at": iso(utcnow()),
            "available": available, "statements": statements}


# ----------------------------------------------------------------- audit
def _audit(db, user_id, symbol, endpoint, source, status, report, content_hash, error):
    db.add(MarketDataAudit(
        user_id=user_id, symbol=symbol, endpoint=endpoint, source=source, status=status,
        rows_received=report["rows_received"] if report else None,
        rows_returned=report["rows_returned"] if report else None,
        warnings=report["warnings"] if report else None,
        content_hash=content_hash, error_message=error,
    ))
