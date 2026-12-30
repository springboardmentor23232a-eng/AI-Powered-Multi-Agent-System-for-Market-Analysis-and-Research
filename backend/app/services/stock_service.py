"""Market data service powered by yfinance with strict missing-data transparency."""

from datetime import datetime, timezone
import logging
import time
from typing import Any
import httpx
import pandas as pd
import yfinance as yf

from app.config import get_settings
from app.schemas.stock import (
    OHLCVPoint,
    StockHistoryResponse,
    StockQuoteResponse,
    StockSearchItem,
    StockSearchResponse,
    TechnicalSeriesPoint,
)
from app.utils.calculations import to_float_or_none
from app.utils.indicators import compute_technical_indicators, normalize_ohlcv_dataframe
from app.utils.market_calendar import assess_staleness, detect_session_gaps

logger = logging.getLogger(__name__)

# Directory of well-known tickers for instant matching when search API is rate-limited
KNOWN_TICKERS: list[dict[str, str]] = [
    {"ticker": "AAPL", "name": "Apple Inc.", "exchange": "NASDAQ", "market": "NASDAQ", "currency": "USD", "sector": "Technology"},
    {"ticker": "MSFT", "name": "Microsoft Corporation", "exchange": "NASDAQ", "market": "NASDAQ", "currency": "USD", "sector": "Technology"},
    {"ticker": "GOOGL", "name": "Alphabet Inc.", "exchange": "NASDAQ", "market": "NASDAQ", "currency": "USD", "sector": "Communication Services"},
    {"ticker": "AMZN", "name": "Amazon.com, Inc.", "exchange": "NASDAQ", "market": "NASDAQ", "currency": "USD", "sector": "Consumer Cyclical"},
    {"ticker": "NVDA", "name": "NVIDIA Corporation", "exchange": "NASDAQ", "market": "NASDAQ", "currency": "USD", "sector": "Technology"},
    {"ticker": "TSLA", "name": "Tesla, Inc.", "exchange": "NASDAQ", "market": "NASDAQ", "currency": "USD", "sector": "Consumer Cyclical"},
    {"ticker": "META", "name": "Meta Platforms, Inc.", "exchange": "NASDAQ", "market": "NASDAQ", "currency": "USD", "sector": "Communication Services"},
    {"ticker": "JPM", "name": "JPMorgan Chase & Co.", "exchange": "NYSE", "market": "NYSE", "currency": "USD", "sector": "Financial Services"},
    {"ticker": "V", "name": "Visa Inc.", "exchange": "NYSE", "market": "NYSE", "currency": "USD", "sector": "Financial Services"},
    {"ticker": "JNJ", "name": "Johnson & Johnson", "exchange": "NYSE", "market": "NYSE", "currency": "USD", "sector": "Healthcare"},
    {"ticker": "RELIANCE.NS", "name": "Reliance Industries Limited", "exchange": "NSI", "market": "NSE", "currency": "INR", "sector": "Energy"},
    {"ticker": "TCS.NS", "name": "Tata Consultancy Services Limited", "exchange": "NSI", "market": "NSE", "currency": "INR", "sector": "Technology"},
    {"ticker": "INFY.NS", "name": "Infosys Limited", "exchange": "NSI", "market": "NSE", "currency": "INR", "sector": "Technology"},
    {"ticker": "HDFCBANK.NS", "name": "HDFC Bank Limited", "exchange": "NSI", "market": "NSE", "currency": "INR", "sector": "Financial Services"},
    {"ticker": "ICICIBANK.NS", "name": "ICICI Bank Limited", "exchange": "NSI", "market": "NSE", "currency": "INR", "sector": "Financial Services"},
    {"ticker": "SBIN.NS", "name": "State Bank of India", "exchange": "NSI", "market": "NSE", "currency": "INR", "sector": "Financial Services"},
    {"ticker": "ITC.NS", "name": "ITC Limited", "exchange": "NSI", "market": "NSE", "currency": "INR", "sector": "Consumer Defensive"},
    {"ticker": "RELIANCE.BO", "name": "Reliance Industries Limited", "exchange": "BSE", "market": "BSE", "currency": "INR", "sector": "Energy"},
    {"ticker": "TCS.BO", "name": "Tata Consultancy Services Limited", "exchange": "BSE", "market": "BSE", "currency": "INR", "sector": "Technology"},
    {"ticker": "INFY.BO", "name": "Infosys Limited", "exchange": "BSE", "market": "BSE", "currency": "INR", "sector": "Technology"},
    {"ticker": "HDFCBANK.BO", "name": "HDFC Bank Limited", "exchange": "BSE", "market": "BSE", "currency": "INR", "sector": "Financial Services"},
]


class MarketDataError(Exception):
    """Raised when market data cannot be retrieved."""


class TickerNotFoundError(MarketDataError):
    """Raised when a ticker symbol has no valid market data."""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_ticker(ticker: str, market: str | None = None) -> str:
    """Normalize ticker symbol with exchange suffix for NSE/BSE when needed."""
    cleaned = ticker.strip().upper()
    if not cleaned:
        raise TickerNotFoundError("Ticker symbol cannot be empty.")

    if "." in cleaned:
        return cleaned

    mkt = (market or "US").upper()
    if mkt == "NSE":
        return f"{cleaned}.NS"
    if mkt == "BSE":
        return f"{cleaned}.BO"
    return cleaned


def infer_market_from_ticker(ticker: str, exchange: str | None = None) -> str:
    upper = ticker.upper()
    if upper.endswith(".NS") or (exchange and "NSI" in exchange.upper()):
        return "NSE"
    if upper.endswith(".BO") or (exchange and "BSE" in exchange.upper()):
        return "BSE"
    if exchange:
        ex_u = exchange.upper()
        if "NASDAQ" in ex_u or ex_u in {"NMS", "NGM", "NCM"}:
            return "NASDAQ"
        if "NYSE" in ex_u or ex_u in {"NYQ", "ASE", "PCX"}:
            return "NYSE"
    return "US"


def yahoo_quote_url(ticker: str) -> str:
    return f"https://finance.yahoo.com/quote/{ticker}"


def _retry_call(fn, attempts: int = 2, delay_seconds: float = 0.75):
    last_exc: Exception | None = None
    for idx in range(attempts):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if idx < attempts - 1:
                time.sleep(delay_seconds * (idx + 1))
    raise MarketDataError(str(last_exc) if last_exc else "Market data request failed.")


def search_stocks(query: str, market: str = "ALL", limit: int = 10) -> StockSearchResponse:
    """Search publicly traded companies by name or ticker."""
    settings = get_settings()
    q = query.strip()
    retrieved_at = utc_now_iso()
    if not q:
        return StockSearchResponse(
            query=q,
            market=market,
            results=[],
            provider=settings.market_data_provider,
            retrieved_at=retrieved_at,
        )

    results: list[StockSearchItem] = []
    seen: set[str] = set()
    mkt_upper = market.upper()

    # Try live Yahoo Finance autocomplete API
    try:
        with httpx.Client(timeout=6.0, headers={"User-Agent": "Mozilla/5.0"}) as client:
            resp = client.get(
                "https://query1.finance.yahoo.com/v1/finance/search",
                params={"q": q, "quotesCount": limit * 2, "newsCount": 0},
            )
            if resp.status_code == 200:
                payload = resp.json()
                for item in payload.get("quotes", []):
                    symbol = item.get("symbol")
                    if not symbol:
                        continue
                    qtype = item.get("quoteType", "")
                    if qtype and qtype not in {"EQUITY", "ETF"}:
                        continue
                    exchange = item.get("exchange") or item.get("exchDisp")
                    inferred_mkt = infer_market_from_ticker(symbol, exchange)
                    if mkt_upper not in {"ALL", "US"} and inferred_mkt != mkt_upper:
                        continue
                    if mkt_upper == "US" and inferred_mkt not in {"US", "NYSE", "NASDAQ"}:
                        continue
                    if symbol not in seen:
                        seen.add(symbol)
                        results.append(
                            StockSearchItem(
                                ticker=symbol,
                                name=item.get("longname") or item.get("shortname") or symbol,
                                exchange=item.get("exchDisp") or exchange,
                                market=inferred_mkt,
                                currency=item.get("currency"),
                                sector=item.get("sectorDisp"),
                                quote_type=qtype or None,
                            )
                        )
    except Exception as exc:
        logger.warning("Yahoo search endpoint unavailable (%s); falling back to local symbol directory.", exc)

    # Supplement from known ticker directory without fabricating market prices
    q_lower = q.lower()
    for entry in KNOWN_TICKERS:
        if entry["ticker"] in seen:
            continue
        if mkt_upper not in {"ALL", "US"} and entry["market"] != mkt_upper:
            continue
        if mkt_upper == "US" and entry["market"] not in {"US", "NYSE", "NASDAQ"}:
            continue
        if q_lower in entry["ticker"].lower() or q_lower in entry["name"].lower():
            seen.add(entry["ticker"])
            results.append(StockSearchItem(**entry))

    return StockSearchResponse(
        query=q,
        market=market,
        results=results[:limit],
        provider=settings.market_data_provider,
        retrieved_at=retrieved_at,
    )


def _extract_safe_info(yf_ticker: yf.Ticker) -> dict[str, Any]:
    info: dict[str, Any] = {}
    try:
        raw_info = yf_ticker.info
        if isinstance(raw_info, dict):
            info = raw_info
    except Exception as exc:
        logger.warning("yfinance .info failed: %s", exc)
    return info


def get_stock_quote(ticker: str, market: str | None = None) -> StockQuoteResponse:
    """Retrieve latest available stock quote and profile without fabricating missing fields."""
    settings = get_settings()
    symbol = normalize_ticker(ticker, market)
    retrieved_at = utc_now_iso()

    def _fetch():
        t = yf.Ticker(symbol)
        hist = t.history(period="5d", interval="1d", auto_adjust=False)
        info = _extract_safe_info(t)
        return hist, info

    try:
        hist, info = _retry_call(_fetch)
    except MarketDataError as exc:
        raise MarketDataError(f"Unable to retrieve market data for {symbol}: {exc}") from exc

    clean_hist, quote_validation_notes = normalize_ohlcv_dataframe(hist)
    if clean_hist.empty and not info.get("regularMarketPrice") and not info.get("currentPrice"):
        raise TickerNotFoundError(
            f"No market data found for ticker '{symbol}'. Verify the symbol and exchange."
        )

    latest_bar = clean_hist.iloc[-1] if not clean_hist.empty else None
    prev_bar = clean_hist.iloc[-2] if len(clean_hist) >= 2 else None

    current_price = to_float_or_none(
        info.get("currentPrice")
        or info.get("regularMarketPrice")
        or (latest_bar["close"] if latest_bar is not None else None)
    )
    previous_close = to_float_or_none(
        info.get("previousClose")
        or info.get("regularMarketPreviousClose")
        or (prev_bar["close"] if prev_bar is not None else None)
    )

    price_change: float | None = None
    price_change_pct: float | None = None
    if current_price is not None and previous_close is not None and previous_close != 0:
        price_change = round(current_price - previous_close, 4)
        price_change_pct = round((price_change / previous_close) * 100.0, 4)

    market_ts: str | None = None
    raw_epoch = info.get("regularMarketTime")
    if isinstance(raw_epoch, (int, float)) and raw_epoch > 0:
        market_ts = datetime.fromtimestamp(raw_epoch, tz=timezone.utc).isoformat()
    elif latest_bar is not None:
        market_ts = latest_bar["date"].isoformat()

    day_high = to_float_or_none(
        info.get("dayHigh") or (latest_bar["high"] if latest_bar is not None and "high" in latest_bar else None)
    )
    day_low = to_float_or_none(
        info.get("dayLow") or (latest_bar["low"] if latest_bar is not None and "low" in latest_bar else None)
    )
    raw_vol = info.get("volume") or (latest_bar["volume"] if latest_bar is not None and "volume" in latest_bar else None)
    volume = int(raw_vol) if to_float_or_none(raw_vol) is not None else None

    exchange = info.get("exchange") or info.get("fullExchangeName")
    inferred_market = market.upper() if market else infer_market_from_ticker(symbol, exchange)

    quote_staleness = assess_staleness(market_ts, retrieved_at, inferred_market)
    quote_notes = list(quote_validation_notes)
    if quote_staleness.get("status") and quote_staleness["status"] != "current":
        quote_notes.append(quote_staleness["note"])

    missing_fields: list[str] = []
    field_map = {
        "company_name": info.get("longName") or info.get("shortName"),
        "current_price": current_price,
        "previous_close": previous_close,
        "market_cap": to_float_or_none(info.get("marketCap")),
        "sector": info.get("sector"),
        "volume": volume,
    }
    for fname, fval in field_map.items():
        if fval is None:
            missing_fields.append(fname)

    return StockQuoteResponse(
        ticker=symbol,
        company_name=field_map["company_name"],
        exchange=exchange,
        market=inferred_market,
        currency=info.get("currency"),
        sector=info.get("sector"),
        industry=info.get("industry"),
        website=info.get("website"),
        summary=info.get("longBusinessSummary"),
        current_price=round(current_price, 4) if current_price is not None else None,
        previous_close=round(previous_close, 4) if previous_close is not None else None,
        price_change=price_change,
        price_change_percent=price_change_pct,
        day_high=round(day_high, 4) if day_high is not None else None,
        day_low=round(day_low, 4) if day_low is not None else None,
        volume=volume,
        market_cap=field_map["market_cap"],
        market_data_timestamp=market_ts,
        is_delayed_or_historical=True,
        data_freshness_note=(
            "Market data is retrieved from Yahoo Finance (yfinance) and may be delayed or end-of-day; it is not guaranteed real-time."
        ),
        provider=settings.market_data_provider,
        retrieved_at=retrieved_at,
        source_url=yahoo_quote_url(symbol),
        missing_fields=missing_fields,
        validation_notes=quote_notes,
        staleness=quote_staleness,
    )


def get_stock_history(
    ticker: str,
    period: str = "1y",
    interval: str = "1d",
    market: str | None = None,
) -> tuple[StockHistoryResponse, dict[str, Any]]:
    """Retrieve historical OHLCV data and compute technical indicators."""
    settings = get_settings()
    symbol = normalize_ticker(ticker, market)
    retrieved_at = utc_now_iso()

    def _fetch():
        t = yf.Ticker(symbol)
        hist = t.history(period=period, interval=interval, auto_adjust=False)
        currency = None
        try:
            currency = t.fast_info.get("currency")
        except Exception:
            pass
        return hist, currency

    try:
        hist, currency = _retry_call(_fetch)
    except MarketDataError as exc:
        raise MarketDataError(f"Unable to retrieve historical prices for {symbol}: {exc}") from exc

    clean_df, validation_notes = normalize_ohlcv_dataframe(hist)
    if clean_df.empty:
        raise TickerNotFoundError(
            f"No historical OHLCV records found for ticker '{symbol}' over period '{period}'."
        )

    market_ts = clean_df.iloc[-1]["date"].isoformat()
    history_staleness = assess_staleness(market_ts, retrieved_at, market)
    session_gap_analysis = detect_session_gaps([d.date() for d in clean_df["date"]])

    history_validation_notes = list(validation_notes)
    if history_staleness.get("status") and history_staleness["status"] != "current":
        history_validation_notes.append(history_staleness["note"])

    tech_summary = compute_technical_indicators(clean_df)
    limitations = list(
        dict.fromkeys(history_validation_notes + tech_summary.get("limitations", []))
    )
    if session_gap_analysis.get("missing_weekday_sessions"):
        limitations.append(session_gap_analysis["note"])

    ohlcv_points: list[OHLCVPoint] = []
    for _, row in clean_df.iterrows():
        ohlcv_points.append(
            OHLCVPoint(
                date=row["date"].strftime("%Y-%m-%d"),
                open=round(float(row["open"]), 4) if "open" in row and pd.notna(row["open"]) else None,
                high=round(float(row["high"]), 4) if "high" in row and pd.notna(row["high"]) else None,
                low=round(float(row["low"]), 4) if "low" in row and pd.notna(row["low"]) else None,
                close=round(float(row["close"]), 4) if pd.notna(row["close"]) else None,
                volume=int(row["volume"]) if "volume" in row and pd.notna(row["volume"]) else None,
            )
        )

    indicator_points = [TechnicalSeriesPoint(**pt) for pt in tech_summary.get("series", [])]

    response = StockHistoryResponse(
        ticker=symbol,
        period=period,
        interval=interval,
        currency=currency,
        record_count=len(ohlcv_points),
        ohlcv=ohlcv_points,
        indicators=indicator_points,
        provider=settings.market_data_provider,
        retrieved_at=retrieved_at,
        market_data_timestamp=market_ts,
        source_url=yahoo_quote_url(symbol),
        limitations=limitations,
        validation_notes=history_validation_notes,
        staleness=history_staleness,
        session_gap_analysis=session_gap_analysis,
    )
    return response, tech_summary
