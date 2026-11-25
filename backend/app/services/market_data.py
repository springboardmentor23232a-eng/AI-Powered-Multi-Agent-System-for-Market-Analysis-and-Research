import hashlib
import json
import math
import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Callable, Protocol
from uuid import UUID
from zoneinfo import ZoneInfo

import pandas as pd
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.data.markets import get_market
from app.models import MarketSnapshot, SourceDocument
from app.services.validation import Issue, ValidationReport, validate_financials, validate_ohlcv

DEFAULT_TTL = timedelta(hours=12)
SUFFIX = {"NSE": ".NS", "BSE": ".BO"}
IST = ZoneInfo("Asia/Kolkata")


class ProviderError(Exception):
    pass


class MarketDataProvider(Protocol):
    name: str

    def get_ohlcv(self, symbol: str, period: str) -> pd.DataFrame: ...

    def get_financials(self, symbol: str) -> dict: ...


class YahooProvider:
    """yfinance adapter. Live behaviour is unverified in CI; tests use a fake provider."""

    name = "yfinance"

    def get_ohlcv(self, symbol: str, period: str) -> pd.DataFrame:
        import yfinance as yf

        try:
            df = yf.Ticker(symbol).history(period=period, auto_adjust=False)
        except Exception as exc:  # network, rate limit, delisted
            raise ProviderError(str(exc)) from exc
        if df is None or df.empty:
            raise ProviderError(f"No price data returned for {symbol}")
        df = df.reset_index().rename(columns=str.lower)
        df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None)
        return df[["date", "open", "high", "low", "close", "volume"]]

    def get_financials(self, symbol: str) -> dict:
        import yfinance as yf

        try:
            t = yf.Ticker(symbol)
            info, fin, bs, cf = t.info or {}, t.financials, t.balance_sheet, t.cashflow
        except Exception as exc:
            raise ProviderError(str(exc)) from exc

        def row(df, labels, col):
            for label in labels:
                if df is not None and label in df.index:
                    v = df.loc[label, col]
                    return None if pd.isna(v) else float(v)
            return None

        annual = []
        if fin is not None and not fin.empty:
            for col in fin.columns:
                in_bs = bs is not None and col in bs.columns
                in_cf = cf is not None and col in cf.columns
                annual.append({
                    "year": int(pd.Timestamp(col).year),
                    "revenue": row(fin, ["Total Revenue"], col),
                    "gross_profit": row(fin, ["Gross Profit"], col),
                    "ebit": row(fin, ["EBIT", "Operating Income"], col),
                    "operating_income": row(fin, ["Operating Income"], col),
                    "interest_expense": row(fin, ["Interest Expense", "Interest Expense Non Operating"], col),
                    "net_income": row(fin, ["Net Income"], col),
                    "diluted_eps": row(fin, ["Diluted EPS"], col),
                    "total_assets": row(bs, ["Total Assets"], col) if in_bs else None,
                    "total_liabilities": row(bs, ["Total Liabilities Net Minority Interest", "Total Liab"], col) if in_bs else None,
                    "current_assets": row(bs, ["Current Assets"], col) if in_bs else None,
                    "current_liabilities": row(bs, ["Current Liabilities"], col) if in_bs else None,
                    "total_debt": row(bs, ["Total Debt"], col) if in_bs else None,
                    "total_equity": row(bs, ["Stockholders Equity", "Total Equity Gross Minority Interest"], col)
                    if in_bs else None,
                    "cash": row(bs, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"], col)
                    if in_bs else None,
                    "operating_cash_flow": row(cf, ["Operating Cash Flow", "Total Cash From Operating Activities"], col)
                    if in_cf else None,
                    "capital_expenditure": row(cf, ["Capital Expenditure", "Capital Expenditures"], col)
                    if in_cf else None,
                    "free_cash_flow": row(cf, ["Free Cash Flow"], col) if in_cf else None,
                })
        profile = {k: info.get(k) for k in (
            "longName", "sector", "industry", "exchange", "marketCap", "currency", "sharesOutstanding",
            "trailingPE", "priceToBook", "returnOnEquity")}
        if not annual and not profile.get("longName"):
            raise ProviderError(f"No financial data returned for {symbol}")
        return {"profile": profile, "annual": annual}

    _EXCHANGES = {
        "NSE": {"NSI", "NSE"},
        "BSE": {"BSE", "BOM"},
        "NASDAQ": {"NMS", "NGM", "NCM", "NAS"},
        "NYSE": {"NYQ", "NYS"},
    }
    _EXCHANGE_TO_MARKET = {
        "NSI": "NSE", "NSE": "NSE",
        "BSE": "BSE", "BOM": "BSE",
        "NMS": "NASDAQ", "NGM": "NASDAQ", "NCM": "NASDAQ", "NAS": "NASDAQ",
        "NYQ": "NYSE", "NYS": "NYSE",
    }

    def search(self, query: str, market: str = "NSE", limit: int = 10) -> list[dict]:
        import yfinance as yf

        mkt = market.upper()
        allowed = None if mkt == "ALL" else self._EXCHANGES.get(mkt, set())
        try:
            quotes = yf.Search(query, max_results=25).quotes or []
        except Exception:
            quotes = []
        out = []
        for q in quotes:
            if str(q.get("quoteType") or "").upper() not in ("", "EQUITY"):
                continue
            sym = str(q.get("symbol") or "").upper()
            exch = str(q.get("exchange") or "").upper()
            if not sym or (allowed is not None and exch not in allowed):
                continue
            resolved_mkt = self._EXCHANGE_TO_MARKET.get(exch, mkt if mkt != "ALL" else "")
            if not resolved_mkt:
                continue
            clean = normalize_ticker(sym)
            if not clean or "-" in clean:
                continue
            name = q.get("shortname") or q.get("longname") or clean
            out.append({"ticker": clean, "name": name, "market": resolved_mkt, "exchange": resolved_mkt})
            if len(out) >= limit:
                break
        # Direct ticker fallback when yf.Search returns no matches (e.g. exact symbol)
        if not out and " " not in query.strip() and 1 <= len(query.strip()) <= 15:
            clean_q = normalize_ticker(query)
            check_markets = ("NSE", "BSE", "NASDAQ", "NYSE") if mkt == "ALL" else (mkt,)
            for cm in check_markets:
                if self.verify_symbol(provider_symbol(clean_q, cm)):
                    out.append({"ticker": clean_q, "name": clean_q, "market": cm, "exchange": cm})
                    if len(out) >= limit:
                        break
        return out

    def verify_symbol(self, symbol: str) -> bool:
        import yfinance as yf

        try:
            df = yf.Ticker(symbol).history(period="5d", auto_adjust=False)
            return df is not None and not df.empty
        except Exception:
            return False


def normalize_ticker(ticker: str) -> str:
    t = ticker.strip().upper()
    return re.sub(r"\.(NS|BO)$", "", t)


def provider_symbol(ticker: str, market: str) -> str:
    mkt = get_market(market)
    suffix = mkt["yahoo_suffix"] if mkt else SUFFIX.get(market.upper(), "")
    return normalize_ticker(ticker) + suffix


def _market_close_cutoff(market: str) -> tuple[ZoneInfo, time]:
    mkt = get_market(market)
    if not mkt:
        return IST, time(16, 0)
    tz = ZoneInfo(mkt["timezone"])
    hh, mm = (int(x) for x in mkt["close_time"].split(":"))
    close_dt = datetime.combine(date(2000, 1, 1), time(hh, mm)) + timedelta(minutes=int(mkt["close_buffer_minutes"]))
    return tz, close_dt.time()


def content_hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _period_days(period: str) -> int | None:
    m = re.fullmatch(r"(\d+)(d|mo|y)", period)
    if not m:
        return None
    return int(m.group(1)) * {"d": 1, "mo": 30, "y": 365}[m.group(2)]


def fact_line(year: int, field: str, value: float) -> str:
    """Canonical text line for one financial figure; FACT claims quote it verbatim."""
    return f"FY{year} {field}={value!r}"


PROFILE_FIELDS = ("longName", "sector", "industry", "exchange", "marketCap", "currency")


def profile_line(field: str, value) -> str:
    """Canonical text line for one provider-supplied company profile field."""
    if isinstance(value, float) and not math.isfinite(value):
        value = None
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"profile.{field}={encoded}"


def financials_excerpt(annual: list[dict], profile: dict | None = None) -> str:
    fields = (
        "revenue", "gross_profit", "ebit", "operating_income", "interest_expense", "net_income", "diluted_eps",
        "total_assets", "total_liabilities", "current_assets", "current_liabilities",
        "total_debt", "total_equity", "cash",
        "operating_cash_flow", "capital_expenditure", "free_cash_flow",
    )
    profile = profile or {}
    lines = [profile_line(field, profile.get(field)) for field in PROFILE_FIELDS]
    lines.extend(fact_line(y["year"], f, y[f]) for y in annual for f in fields if y.get(f) is not None)
    return "\n".join(lines)


def last_close_line(date_str: str, close: float) -> str:
    return f"last_close={date_str}:{close!r}"


def extract_last_completed_price(snap: MarketSnapshot | None, market: str = "NSE") -> dict:
    """Extract last completed close, previous close, change, change percentage, and as-of date from cached snapshot."""
    if not snap or not snap.payload or "rows" not in snap.payload:
        return {"last_close": None, "prev_close": None, "change": None, "change_pct": None, "as_of": None}
    rows = snap.payload.get("rows", [])
    if not rows:
        return {"last_close": None, "prev_close": None, "change": None, "change_pct": None, "as_of": None}

    # A same-day bar retrieved before the market's close + buffer is unfinished
    tz, cutoff = _market_close_cutoff(market)
    retrieved_at = _aware(snap.retrieved_at)
    retrieved_local = retrieved_at.astimezone(tz)
    if (len(rows) > 0 and rows[-1].get("date") == str(retrieved_local.date())
            and retrieved_local.time() < cutoff):
        rows = rows[:-1]

    if not rows:
        return {"last_close": None, "prev_close": None, "change": None, "change_pct": None, "as_of": None}

    last_row = rows[-1]
    last_close = float(last_row["close"]) if last_row.get("close") is not None else None
    as_of = str(last_row.get("date")) if last_row.get("date") else None
    prev_close = None
    change = None
    change_pct = None
    if len(rows) >= 2 and rows[-2].get("close") is not None and last_close is not None:
        prev_close = float(rows[-2]["close"])
        change = round(last_close - prev_close, 2)
        change_pct = round((change / prev_close) * 100, 2) if prev_close != 0 else 0.0

    return {
        "last_close": last_close,
        "prev_close": prev_close,
        "change": change,
        "change_pct": change_pct,
        "as_of": as_of,
    }


class Source(BaseModel):
    provider: str
    retrieved_at: datetime
    retrieved_at_local: str | None = None
    timezone: str = "Asia/Kolkata"
    content_hash: str
    from_cache: bool
    source_document_id: UUID | None = None
    stale_cache: bool = False


def _attach_local_time(src: Source, market: str) -> None:
    mkt = get_market(market)
    tz_name = mkt["timezone"] if mkt else "Asia/Kolkata"
    src.timezone = tz_name
    src.retrieved_at_local = _aware(src.retrieved_at).astimezone(ZoneInfo(tz_name)).strftime("%Y-%m-%d %H:%M %Z")


def _cached(db: Session, provider, symbol: str, kind: str, period: str,
            fetch: Callable[[], dict], now: datetime, ttl: timedelta,
            expire_preclose_prices: bool = False, market: str = "NSE") -> tuple[dict, Source]:
    snap = db.scalar(select(MarketSnapshot).where(
        MarketSnapshot.symbol == symbol, MarketSnapshot.kind == kind, MarketSnapshot.period == period))
    preclose_snapshot_expired = False
    if snap and kind == "prices" and expire_preclose_prices:
        tz, cutoff = _market_close_cutoff(market)
        retrieved_at = _aware(snap.retrieved_at)
        retrieved_local = retrieved_at.astimezone(tz)
        close_at = datetime.combine(retrieved_local.date(), cutoff, tzinfo=tz)
        preclose_snapshot_expired = (
            retrieved_local.time() < cutoff
            and _aware(now).astimezone(tz) >= close_at
        )
    if snap and now - _aware(snap.retrieved_at) < ttl and not preclose_snapshot_expired:
        return snap.payload, Source(provider=snap.provider, retrieved_at=_aware(snap.retrieved_at),
                                    content_hash=snap.content_hash, from_cache=True)
    try:
        payload = fetch()
    except ProviderError:
        if snap:  # fall back to the old snapshot, flagged as stale
            return snap.payload, Source(provider=snap.provider, retrieved_at=_aware(snap.retrieved_at),
                                        content_hash=snap.content_hash, from_cache=True, stale_cache=True)
        raise
    h = content_hash(payload)
    if snap:
        snap.payload, snap.content_hash, snap.retrieved_at, snap.provider = payload, h, now, provider.name
    else:
        db.add(MarketSnapshot(symbol=symbol, kind=kind, period=period, provider=provider.name,
                              payload=payload, content_hash=h, retrieved_at=now))
    try:
        db.commit()
    except IntegrityError:  # another worker stored the same snapshot first; use theirs
        db.rollback()
        snap = db.scalar(select(MarketSnapshot).where(
            MarketSnapshot.symbol == symbol, MarketSnapshot.kind == kind, MarketSnapshot.period == period))
        if snap is None:
            raise
        return snap.payload, Source(provider=snap.provider, retrieved_at=_aware(snap.retrieved_at),
                                    content_hash=snap.content_hash, from_cache=True)
    return payload, Source(provider=provider.name, retrieved_at=now, content_hash=h, from_cache=False)


def canonical_url(symbol: str, kind: str = "quote") -> str:
    """Canonical Yahoo Finance URL for quotes, financials, or profile."""
    base = f"https://finance.yahoo.com/quote/{symbol}"
    if kind == "financials":
        return f"{base}/financials/"
    if kind == "profile":
        return f"{base}/"
    return f"{base}/history/"


def _log_source(db: Session, task_id, source_type: str, title: str, src: Source, excerpt: str,
                url: str | None = None):
    if task_id is None:
        return None
    exists = db.scalar(select(SourceDocument).where(
        SourceDocument.task_id == task_id, SourceDocument.content_hash == src.content_hash,
        SourceDocument.source_type == source_type))
    if exists:
        existing_lines = (exists.content_excerpt or "").splitlines()
        merged_lines = list(dict.fromkeys([*existing_lines, *excerpt.splitlines()]))
        merged_excerpt = "\n".join(merged_lines)
        if exists.content_excerpt != merged_excerpt or exists.source_url != url:
            exists.content_excerpt, exists.source_url = merged_excerpt, url
            db.commit()
        return exists.source_id
    document = SourceDocument(task_id=task_id, source_type=source_type, title=title, source_url=url,
                              retrieved_at=src.retrieved_at, content_hash=src.content_hash,
                              content_excerpt=excerpt)
    db.add(document)
    db.flush()
    source_document_id = document.source_id
    db.commit()
    return source_document_id


class PriceResult(BaseModel):
    ticker: str
    market: str
    symbol: str
    period: str
    as_of: date | None
    rows: list[dict]
    validation: ValidationReport
    source: Source
    url: str = ""


class FinancialsResult(BaseModel):
    ticker: str
    market: str
    symbol: str
    as_of: date | None = None
    data: dict
    issues: list[Issue]
    source: Source
    url: str = ""


def get_prices(db: Session, provider: MarketDataProvider, ticker: str, market: str = "NSE",
               period: str = "2y", as_of: date | None = None, task_id=None,
               now: datetime | None = None, ttl: timedelta = DEFAULT_TTL) -> PriceResult:
    now = now or datetime.now(timezone.utc)
    symbol = provider_symbol(ticker, market)
    fetch_period = "max" if as_of else period

    def fetch() -> dict:
        df = provider.get_ohlcv(symbol, fetch_period)
        df = df.copy()
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
        df = df.astype(object).where(df.notna(), None)  # NaN is not valid JSON (Postgres rejects it)
        return {"rows": df.to_dict("records")}

    payload, src = _cached(db, provider, symbol, "prices", fetch_period, fetch, now, ttl,
                           expire_preclose_prices=as_of is None, market=market)
    df = pd.DataFrame(payload["rows"])
    ref = as_of or now.date()
    if as_of:  # replay: drop everything after as_of, then trim to requested lookback
        df = df[pd.to_datetime(df["date"]) <= pd.Timestamp(as_of)]
        days = _period_days(period)
        if days:
            df = df[pd.to_datetime(df["date"]) >= pd.Timestamp(as_of) - pd.Timedelta(days=days)]
    clean, report = validate_ohlcv(df, reference_date=ref)

    # A same-day bar retrieved before the market's close + buffer is still in progress.
    if as_of is None and not clean.empty:
        tz, cutoff = _market_close_cutoff(market)
        retrieved_local = src.retrieved_at.astimezone(tz)
        latest_bar_date = pd.to_datetime(clean["date"].iloc[-1]).date()
        if (latest_bar_date == retrieved_local.date()
                and retrieved_local.time() < cutoff):
            clean = clean.iloc[:-1].copy()
            tz_label = retrieved_local.tzname() or str(tz)
            report.issues.append(Issue(
                code="unfinished_session_dropped",
                severity="warning",
                message=(
                    f"Prices retrieved before {cutoff.strftime('%H:%M')} {tz_label} ({retrieved_local.strftime('%H:%M')} {tz_label}); "
                    f"dropped unfinished intraday bar for {latest_bar_date}"
                )
            ))

    if src.stale_cache:
        report.issues.append(Issue(code="provider_unavailable", severity="warning",
                                   message="Live fetch failed; serving cached snapshot"))
    rows = clean.assign(date=clean["date"].dt.strftime("%Y-%m-%d")).to_dict("records")
    url = canonical_url(symbol, "quote")
    _attach_local_time(src, market)
    if rows:
        src.source_document_id = _log_source(
            db, task_id, "price", f"{symbol} OHLCV {period} via {src.provider}", src,
            f"rows={len(rows)} range={rows[0]['date']}..{rows[-1]['date']} "
            + last_close_line(rows[-1]["date"], rows[-1]["close"]), url=url)
    return PriceResult(ticker=normalize_ticker(ticker), market=market.upper(), symbol=symbol, period=period,
                       as_of=as_of, rows=rows, validation=report, source=src, url=url)


def get_financials(db: Session, provider: MarketDataProvider, ticker: str, market: str = "NSE",
                   task_id=None, now: datetime | None = None, ttl: timedelta = DEFAULT_TTL,
                   source_type: str = "financials") -> FinancialsResult:
    now = now or datetime.now(timezone.utc)
    symbol = provider_symbol(ticker, market)
    payload, src = _cached(db, provider, symbol, "financials", "", lambda: provider.get_financials(symbol), now, ttl)
    mkt = get_market(market)
    expected_currency = mkt["currency"] if mkt else None
    issues = validate_financials(payload, expected_currency=expected_currency)
    if src.stale_cache:
        issues.append(Issue(code="provider_unavailable", severity="warning",
                            message="Live fetch failed; serving cached snapshot"))
    _attach_local_time(src, market)
    fin_as_of = _aware(src.retrieved_at).astimezone(ZoneInfo(src.timezone)).date()
    url = canonical_url(symbol, "financials")
    src.source_document_id = _log_source(
        db, task_id, source_type, f"{symbol} financial statements via {src.provider}", src,
        financials_excerpt(payload.get("annual", []), payload.get("profile")), url=url)
    return FinancialsResult(ticker=normalize_ticker(ticker), market=market.upper(), symbol=symbol,
                            as_of=fin_as_of, data=payload, issues=issues, source=src, url=url)
