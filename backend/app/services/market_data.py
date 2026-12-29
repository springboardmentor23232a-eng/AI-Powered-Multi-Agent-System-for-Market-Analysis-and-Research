from datetime import date, datetime, timezone
import re
import time
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
import yfinance as yf
from app.schemas.market_data import (
    CompanyProfile,
    DataQualityReport,
    FinancialStatementsData,
    FundamentalMetrics,
    NewsArticle,
    PriceSummary,
    StockMarketData,
    TechnicalIndicators,
)

# Supported configurable historical analysis periods
VALID_ANALYSIS_PERIODS = ("6mo", "1y", "2y")
DEFAULT_DATA_SOURCE = "Yahoo Finance (yfinance)"

# Mapping for corporate actions, demergers, or provider symbol discrepancies
TICKER_ALIASES: Dict[str, str] = {
    "TATAMOTORS.NS": "TMCV.NS",
}

OFFICIAL_ANNOUNCEMENT_PUBLISHERS = (
    "business wire",
    "pr newswire",
    "globenewswire",
    "accesswire",
    "sec",
    "edgar",
    "nse",
    "bse",
)


def validate_period(period: Optional[str]) -> str:
    """Validates and normalizes historical analysis periods ('6mo', '1y', '2y')."""
    if not period:
        return "1y"
    cleaned = str(period).strip().lower()
    if cleaned not in VALID_ANALYSIS_PERIODS:
        raise ValueError(
            f"Unsupported analysis_period '{period}'. Allowed values: {', '.join(VALID_ANALYSIS_PERIODS)}."
        )
    return cleaned


def validate_ticker(ticker: str) -> str:
    """
    Validates and standardizes a stock ticker symbol.
    - Strips leading/trailing whitespace
    - Converts to uppercase
    - Validates 1-30 alphanumeric characters (allowing '.' and '-' for tickers like BRK.B and RELIANCE.NS)
    Raises ValueError on invalid format.
    """
    if not ticker or not isinstance(ticker, str):
        raise ValueError("Ticker symbol cannot be empty.")

    cleaned_ticker = ticker.strip().upper()

    if not re.match(r"^[A-Z0-9.\-]{1,30}$", cleaned_ticker):
        raise ValueError(
            f"Invalid ticker symbol format: '{ticker}'. Ticker must be 1 to 30 alphanumeric characters."
        )

    return cleaned_ticker


def _safe_float(val: Any, round_digits: Optional[int] = 2) -> Optional[float]:
    """Safely converts numerical input to float or returns None; avoids NaN/Inf."""
    if val is None or pd.isna(val):
        return None
    try:
        f = float(val)
        if np.isnan(f) or np.isinf(f):
            return None
        return round(f, round_digits) if round_digits is not None else f
    except (ValueError, TypeError):
        return None


def calculate_rsi_series(series: pd.Series, period: int = 14) -> pd.Series:
    """
    Calculates standard Wilder's 14-period RSI series using exponential smoothing (alpha=1/period)
    without fabricating early points (< period bars remain NaN).
    """
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)

    # Wilder's RMA/SMMA is equivalent to EWM with alpha = 1 / period
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))

    # Edge cases: strictly non-negative gains with zero loss -> 100; both zero -> 50
    zero_loss_mask = (avg_loss == 0) & (avg_gain > 0)
    both_zero_mask = (avg_loss == 0) & (avg_gain == 0)
    rsi = rsi.where(~zero_loss_mask, 100.0)
    rsi = rsi.where(~both_zero_mask, 50.0)
    # First element of diff is always NaN; mask first `period` points
    rsi.iloc[:period] = np.nan
    return rsi


def calculate_rsi(series: pd.Series, period: int = 14) -> Optional[float]:
    """
    Calculates 14-period Relative Strength Index (RSI) from historical closing prices.
    Returns float (0 to 100) or None if insufficient historical data.
    """
    if series is None or len(series) < period + 1:
        return None

    try:
        rsi = calculate_rsi_series(series, period=period)
        last_val = rsi.iloc[-1]
        return _safe_float(last_val, round_digits=2)
    except Exception:
        return None


def extract_news_articles(raw_news: Optional[List[Dict[str, Any]]], max_items: int = 10) -> List[NewsArticle]:
    """
    Safely parses financial news articles from yfinance across different API payload versions.
    Never fabricates news content.
    """
    if not raw_news:
        return []

    articles: List[NewsArticle] = []
    for item in raw_news[:max_items]:
        if not isinstance(item, dict):
            continue

        # Extract content (v1 vs v2 structure compatibility)
        content = item.get("content") if isinstance(item.get("content"), dict) else item

        title = content.get("title") or item.get("title")
        if not title:
            continue

        summary = content.get("summary") or item.get("summary") or content.get("description")
        
        # Publisher
        provider = content.get("provider")
        publisher = None
        if isinstance(provider, dict):
            publisher = provider.get("displayName")
        elif isinstance(provider, str):
            publisher = provider
        elif "publisher" in item:
            publisher = item.get("publisher")

        # URL
        canonical = content.get("canonicalUrl")
        link = None
        if isinstance(canonical, dict):
            link = canonical.get("url")
        elif isinstance(canonical, str):
            link = canonical
        elif "link" in item:
            link = item.get("link")

        pub_lower = (publisher or "").lower()
        title_lower = str(title).lower()
        is_official = (
            any(src in pub_lower for src in OFFICIAL_ANNOUNCEMENT_PUBLISHERS)
            or "8-k" in title_lower
            or "10-k" in title_lower
            or "10-q" in title_lower
            or "press release" in title_lower
            or "exchange filing" in title_lower
        )
        source_type = "OFFICIAL_ANNOUNCEMENT" if is_official else "NEWS"

        # Publication time
        pub_time = content.get("pubDate") or content.get("displayTime") or item.get("providerPublishTime")
        if isinstance(pub_time, (int, float)):
            try:
                pub_time = datetime.fromtimestamp(pub_time, tz=timezone.utc).isoformat()
            except Exception:
                pub_time = str(pub_time)

        articles.append(
            NewsArticle(
                title=str(title).strip(),
                summary=str(summary).strip() if summary else None,
                publisher=str(publisher).strip() if publisher else None,
                link=str(link).strip() if link else None,
                published_at=str(pub_time) if pub_time else None,
                source_type=source_type,
            )
        )

    return articles


def validate_and_clean_history_df(
    hist: Optional[pd.DataFrame],
    period: str = "1y",
) -> Tuple[pd.DataFrame, DataQualityReport]:
    """
    Validates historical OHLCV data without fabricating figures:
    - Detects and removes duplicate trading dates (keeps latest bar).
    - Detects and filters negative or invalid/NaN Close prices and negative volumes.
    - Detects OHLC consistency violations (High < Low, High < Open/Close, Low > Open/Close).
    """
    quality = DataQualityReport(data_source=DEFAULT_DATA_SOURCE, analysis_period=period)
    if hist is None or not isinstance(hist, pd.DataFrame) or hist.empty:
        quality.validation_warnings.append("Historical OHLCV price DataFrame is empty or unavailable.")
        quality.is_valid = False
        return pd.DataFrame(), quality

    df = hist.copy()
    quality.raw_history_bars = len(df)

    # 1. Duplicate date detection on normalized calendar date
    date_keys = pd.Index(
        [idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)[:10] for idx in df.index]
    )
    dup_mask = date_keys.duplicated(keep="last")
    dup_count = int(dup_mask.sum())
    if dup_count > 0:
        quality.duplicate_dates_found = dup_count
        quality.duplicate_dates_removed = dup_count
        df = df.loc[~dup_mask].copy()
        quality.validation_warnings.append(
            f"Detected and removed {dup_count} duplicate historical trading date record(s)."
        )

    # 2. Negative or invalid price / trading volume detection
    if "Close" not in df.columns:
        quality.validation_warnings.append("Historical OHLCV data is missing 'Close' column.")
        quality.is_valid = False
        return pd.DataFrame(), quality

    close_vals = pd.to_numeric(df["Close"], errors="coerce")
    invalid_mask = close_vals.isna() | (close_vals <= 0)

    for col in ("Open", "High", "Low"):
        if col in df.columns:
            col_vals = pd.to_numeric(df[col], errors="coerce")
            invalid_mask = invalid_mask | (col_vals <= 0)

    if "Volume" in df.columns:
        vol_vals = pd.to_numeric(df["Volume"], errors="coerce")
        invalid_mask = invalid_mask | (vol_vals < 0)

    invalid_count = int(invalid_mask.sum())
    if invalid_count > 0:
        quality.invalid_price_or_volume_bars = invalid_count
        df = df.loc[~invalid_mask].copy()
        quality.validation_warnings.append(
            f"Filtered {invalid_count} historical bar(s) with negative, zero, or invalid prices/volumes."
        )

    # 3. OHLC bar consistency check on remaining bars
    if not df.empty and all(c in df.columns for c in ("Open", "High", "Low", "Close")):
        o = pd.to_numeric(df["Open"], errors="coerce")
        h = pd.to_numeric(df["High"], errors="coerce")
        l = pd.to_numeric(df["Low"], errors="coerce")
        c = pd.to_numeric(df["Close"], errors="coerce")
        inconsistent_mask = (
            (h < l)
            | (h < o)
            | (h < c)
            | (l > o)
            | (l > c)
        )
        inconsistent_count = int(inconsistent_mask.fillna(False).sum())
        if inconsistent_count > 0:
            quality.inconsistent_ohlc_bars = inconsistent_count
            quality.validation_warnings.append(
                f"Detected {inconsistent_count} bar(s) with OHLC high/low inconsistency."
            )

    # Ensure chronological sort order
    try:
        df = df.sort_index()
    except Exception:
        pass

    quality.validated_history_bars = len(df)
    if df.empty:
        quality.is_valid = False
        quality.validation_warnings.append("No valid historical OHLCV bars remained after validation.")

    return df, quality


def _extract_statement_periods(
    df: Any,
    row_aliases: Dict[str, List[str]],
    max_periods: int = 4,
) -> List[Dict[str, Any]]:
    """
    Safely parses a yfinance financial statement DataFrame (columns = period dates, index = line items)
    into clean chronological (most-recent-first) dictionaries without fabricating missing items.
    """
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return []

    records: List[Dict[str, Any]] = []
    # Build lowercase lookup map of existing row labels -> original row index label
    row_lookup = {str(idx).strip().lower(): idx for idx in df.index}

    # Sort columns newest first if datetime-like
    cols = list(df.columns)[:max_periods]
    for col in cols:
        period_label = col.strftime("%Y-%m-%d") if hasattr(col, "strftime") else str(col)[:10]
        row_dict: Dict[str, Any] = {"period": period_label}
        has_any_value = False

        for target_key, aliases in row_aliases.items():
            val = None
            for alias in aliases:
                matched_idx = row_lookup.get(alias.lower())
                if matched_idx is not None:
                    raw = df.loc[matched_idx, col]
                    val = _safe_float(raw, round_digits=2)
                    if val is not None:
                        has_any_value = True
                        break
            row_dict[target_key] = val

        if has_any_value:
            records.append(row_dict)

    return records


def extract_financial_statements(
    ticker_obj: Any,
    statement_currency: Optional[str] = None,
) -> FinancialStatementsData:
    """Retrieves multi-period Income Statement, Balance Sheet, and Cash Flow records via yfinance."""
    income_aliases = {
        "total_revenue": ["Total Revenue", "Operating Revenue"],
        "cost_of_revenue": ["Cost Of Revenue", "Reconciled Cost Of Revenue"],
        "gross_profit": ["Gross Profit"],
        "operating_income": ["Operating Income", "Total Operating Income As Reported"],
        "ebit": ["EBIT"],
        "ebitda": ["EBITDA", "Normalized EBITDA"],
        "interest_expense": ["Interest Expense", "Interest Expense Non Operating"],
        "tax_provision": ["Tax Provision"],
        "net_income": [
            "Net Income Common Stockholders",
            "Net Income",
            "Net Income From Continuing Operation Net Minority Interest",
            "Net Income Continuous Operations",
        ],
        "basic_eps": ["Basic EPS"],
        "diluted_eps": ["Diluted EPS"],
    }
    balance_aliases = {
        "total_assets": ["Total Assets"],
        "current_assets": ["Current Assets"],
        "total_liabilities": ["Total Liabilities Net Minority Interest", "Total Liabilities"],
        "current_liabilities": ["Current Liabilities"],
        "stockholders_equity": [
            "Stockholders Equity",
            "Common Stock Equity",
            "Total Equity Gross Minority Interest",
        ],
        "total_debt": ["Total Debt", "Long Term Debt And Capital Lease Obligation"],
        "long_term_debt": ["Long Term Debt"],
        "current_debt": ["Current Debt"],
        "total_cash": ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"],
        "ordinary_shares": ["Ordinary Shares Number", "Share Issued"],
    }
    cashflow_aliases = {
        "operating_cash_flow": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
        "capital_expenditure": ["Capital Expenditure", "Capital Expenditure Reported"],
        "free_cash_flow": ["Free Cash Flow"],
        "investing_cash_flow": ["Investing Cash Flow", "Cash Flow From Continuing Investing Activities"],
        "financing_cash_flow": ["Financing Cash Flow", "Cash Flow From Continuing Financing Activities"],
        "dividends_paid": ["Cash Dividends Paid", "Common Stock Dividend Paid"],
        "stock_repurchase": ["Repurchase Of Capital Stock", "Common Stock Payments"],
    }

    try:
        inc_df = getattr(ticker_obj, "income_stmt", None)
    except Exception:
        inc_df = None
    try:
        bal_df = getattr(ticker_obj, "balance_sheet", None)
    except Exception:
        bal_df = None
    try:
        cf_df = getattr(ticker_obj, "cashflow", None)
    except Exception:
        cf_df = None

    inc_records = _extract_statement_periods(inc_df, income_aliases)
    bal_records = _extract_statement_periods(bal_df, balance_aliases)
    cf_records = _extract_statement_periods(cf_df, cashflow_aliases)

    periods_count = max(len(inc_records), len(bal_records), len(cf_records))
    return FinancialStatementsData(
        income_statement=inc_records,
        balance_sheet=bal_records,
        cash_flow=cf_records,
        statement_currency=statement_currency,
        periods_available=periods_count,
    )


def extract_earnings_calendar(ticker_obj: Any) -> Dict[str, Any]:
    """Safely extracts Yahoo Finance upcoming/recent earnings & dividend calendar metadata."""
    try:
        cal = getattr(ticker_obj, "calendar", None)
    except Exception:
        return {}

    if not isinstance(cal, dict) or not cal:
        return {}

    cleaned: Dict[str, Any] = {}
    for k, v in cal.items():
        key = str(k)
        if isinstance(v, list):
            cleaned[key] = [
                item.isoformat() if isinstance(item, (date, datetime)) else str(item)
                for item in v
            ]
        elif isinstance(v, (date, datetime)):
            cleaned[key] = v.isoformat()
        elif isinstance(v, (int, float, str, bool)) or v is None:
            cleaned[key] = v
        else:
            cleaned[key] = str(v)
    return cleaned


def fetch_sector_peer_comparison(
    ticker: str,
    sector: Optional[str],
    market_currency: str,
    max_peers: int = 3,
) -> List[Dict[str, Any]]:
    """
    Retrieves authentic fundamental comparison metrics for up to `max_peers` peers
    in the same market and sector via curated catalog and Yahoo Finance.
    Never fabricates unavailable peer figures.
    """
    if not sector:
        return []

    is_indian = ticker.endswith((".NS", ".BO")) or market_currency == "INR"
    target_market = "IN" if is_indian else "US"

    try:
        from app.services.stock_search import CURATED_STOCKS
        peer_candidates = [
            item["ticker"]
            for item in CURATED_STOCKS
            if item["ticker"] != ticker
            and item["market"] == target_market
            and (item.get("sector") or "").lower() == sector.lower()
        ]
    except Exception:
        peer_candidates = []

    if len(peer_candidates) < max_peers:
        try:
            search_q = f"{sector} India NSE" if is_indian else sector
            yf_search = yf.Search(search_q, max_results=10)
            for q in getattr(yf_search, "quotes", None) or []:
                sym = (q.get("symbol") or "").strip().upper()
                if not sym or sym == ticker or sym in peer_candidates:
                    continue
                if (q.get("quoteType") or "").upper() not in ("EQUITY", ""):
                    continue
                if is_indian and not sym.endswith((".NS", ".BO")):
                    continue
                if not is_indian and ("." in sym or sym.endswith((".NS", ".BO"))):
                    continue
                q_sector = (q.get("sectorDisp") or q.get("sector") or "").lower()
                if q_sector and sector.lower() not in q_sector and q_sector not in sector.lower():
                    continue
                peer_candidates.append(sym)
                if len(peer_candidates) >= max_peers:
                    break
        except Exception:
            pass

    peers: List[Dict[str, Any]] = []
    for peer_ticker in peer_candidates[:max_peers]:
        try:
            peer_obj = yf.Ticker(TICKER_ALIASES.get(peer_ticker, peer_ticker))
            p_info = getattr(peer_obj, "info", None) or {}
            if not isinstance(p_info, dict) or not p_info:
                continue
            p_name = p_info.get("shortName") or p_info.get("longName") or peer_ticker
            p_pe = _safe_float(p_info.get("trailingPE"))
            p_pb = _safe_float(p_info.get("priceToBook"))
            p_roe = _safe_float(p_info.get("returnOnEquity"), round_digits=4)
            p_margin = _safe_float(p_info.get("profitMargins"), round_digits=4)
            p_cap = _safe_float(p_info.get("marketCap"))
            if all(v is None for v in (p_pe, p_pb, p_roe, p_margin, p_cap)):
                continue
            peers.append({
                "ticker": peer_ticker,
                "company_name": str(p_name),
                "currency": p_info.get("currency") or ("INR" if is_indian else "USD"),
                "market_cap": p_cap,
                "pe_ratio": p_pe,
                "price_to_book": p_pb,
                "roe": p_roe,
                "profit_margins": p_margin,
            })
        except Exception:
            continue

    return peers


def compute_technical_indicators(hist: pd.DataFrame, info: Dict[str, Any]) -> TechnicalIndicators:
    """
    Computes key quantitative chart and trend indicators from historical price data:
    - SMA-50, SMA-200
    - EMA-12, EMA-20, EMA-26, EMA-50
    - Wilder RSI-14
    - MACD (12, 26, 9): line, signal line, histogram
    - Annualized Historical Volatility & Maximum Drawdown
    Never fabricates missing indicator values.
    """
    if hist is None or hist.empty or "Close" not in hist.columns:
        return TechnicalIndicators(
            sma_50=_safe_float(info.get("fiftyDayAverage")),
            sma_200=_safe_float(info.get("twoHundredDayAverage")),
            trend_signal="NEUTRAL",
        )

    close_series = pd.to_numeric(hist["Close"], errors="coerce").dropna()
    total_candles = len(close_series)
    if total_candles == 0:
        return TechnicalIndicators(
            sma_50=_safe_float(info.get("fiftyDayAverage")),
            sma_200=_safe_float(info.get("twoHundredDayAverage")),
            trend_signal="NEUTRAL",
        )

    # Full rolling indicator series for authentic chart overlays (no fabrication)
    sma_50_series = close_series.rolling(window=50).mean() if total_candles >= 50 else pd.Series([np.nan] * total_candles, index=close_series.index)
    sma_200_series = close_series.rolling(window=200).mean() if total_candles >= 200 else pd.Series([np.nan] * total_candles, index=close_series.index)

    ema_12_series = close_series.ewm(span=12, adjust=False, min_periods=12).mean() if total_candles >= 12 else pd.Series([np.nan] * total_candles, index=close_series.index)
    ema_20_series = close_series.ewm(span=20, adjust=False, min_periods=20).mean() if total_candles >= 20 else pd.Series([np.nan] * total_candles, index=close_series.index)
    ema_26_series = close_series.ewm(span=26, adjust=False, min_periods=26).mean() if total_candles >= 26 else pd.Series([np.nan] * total_candles, index=close_series.index)
    ema_50_series = close_series.ewm(span=50, adjust=False, min_periods=50).mean() if total_candles >= 50 else pd.Series([np.nan] * total_candles, index=close_series.index)

    # MACD (12, 26, 9)
    if total_candles >= 26:
        macd_line_series = ema_12_series - ema_26_series
        macd_signal_series = macd_line_series.ewm(span=9, adjust=False, min_periods=9).mean()
        macd_hist_series = macd_line_series - macd_signal_series
    else:
        macd_line_series = pd.Series([np.nan] * total_candles, index=close_series.index)
        macd_signal_series = pd.Series([np.nan] * total_candles, index=close_series.index)
        macd_hist_series = pd.Series([np.nan] * total_candles, index=close_series.index)

    rsi_series = calculate_rsi_series(close_series, period=14) if total_candles >= 15 else pd.Series([np.nan] * total_candles, index=close_series.index)

    # Scalar Moving Averages (fallback to shorter rolling only if <50/<200, or provider summary)
    sma_50 = _safe_float(close_series.rolling(window=min(50, total_candles)).mean().iloc[-1]) if total_candles >= 20 else _safe_float(info.get("fiftyDayAverage"))
    sma_200 = _safe_float(close_series.rolling(window=min(200, total_candles)).mean().iloc[-1]) if total_candles >= 100 else _safe_float(info.get("twoHundredDayAverage"))

    ema_12 = _safe_float(ema_12_series.iloc[-1])
    ema_20 = _safe_float(ema_20_series.iloc[-1])
    ema_26 = _safe_float(ema_26_series.iloc[-1])
    ema_50 = _safe_float(ema_50_series.iloc[-1])

    macd_line = _safe_float(macd_line_series.iloc[-1], round_digits=4)
    macd_signal = _safe_float(macd_signal_series.iloc[-1], round_digits=4)
    macd_histogram = _safe_float(macd_hist_series.iloc[-1], round_digits=4)

    # Annualized historical volatility (%) and maximum drawdown (%)
    daily_returns = close_series.pct_change().dropna()
    annualized_vol_pct = None
    if len(daily_returns) >= 2:
        vol_val = float(daily_returns.std(ddof=1) * np.sqrt(252) * 100.0)
        annualized_vol_pct = _safe_float(vol_val, round_digits=2)

    max_drawdown_pct = None
    if total_candles >= 2:
        rolling_peak = close_series.cummax()
        drawdowns = (close_series / rolling_peak) - 1.0
        max_dd_val = abs(float(drawdowns.min())) * 100.0
        max_drawdown_pct = _safe_float(max_dd_val, round_digits=2)

    # RSI (14 period - Wilder)
    rsi_14 = calculate_rsi(close_series, period=14)

    # 30-day and 90-day returns
    pct_30d = None
    if total_candles >= 22:
        start_p = close_series.iloc[-22]
        end_p = close_series.iloc[-1]
        if start_p > 0:
            pct_30d = _safe_float(((end_p - start_p) / start_p) * 100, round_digits=2)

    pct_90d = None
    if total_candles >= 65:
        start_p90 = close_series.iloc[-65]
        end_p90 = close_series.iloc[-1]
        if start_p90 > 0:
            pct_90d = _safe_float(((end_p90 - start_p90) / start_p90) * 100, round_digits=2)

    # Support & Resistance (recent 6-month / up to 130 trading days min & max)
    sr_series = close_series.tail(130)
    support_level = _safe_float(sr_series.min())
    resistance_level = _safe_float(sr_series.max())

    # Trend Determination
    latest_close = close_series.iloc[-1]
    trend = "NEUTRAL"
    if sma_50 and sma_200:
        if latest_close > sma_50 > sma_200:
            trend = "BULLISH"
        elif latest_close < sma_50 < sma_200:
            trend = "BEARISH"
    elif sma_50:
        if latest_close > sma_50:
            trend = "BULLISH"
        elif latest_close < sma_50:
            trend = "BEARISH"

    # Build OHLCV + indicator history for interactive charts (up to 520 daily bars to support 2Y charts)
    recent_bars = []
    tail_hist = hist.tail(520)
    for index, row in tail_hist.iterrows():
        if index not in close_series.index:
            continue
        date_str = index.strftime("%Y-%m-%d") if hasattr(index, "strftime") else str(index)[:10]
        recent_bars.append({
            "date": date_str,
            "open": _safe_float(row.get("Open")),
            "high": _safe_float(row.get("High")),
            "low": _safe_float(row.get("Low")),
            "close": _safe_float(row.get("Close")),
            "volume": int(row.get("Volume", 0)) if not pd.isna(row.get("Volume")) else 0,
            "sma_50": _safe_float(sma_50_series.loc[index]) if index in sma_50_series.index else None,
            "sma_200": _safe_float(sma_200_series.loc[index]) if index in sma_200_series.index else None,
            "ema_12": _safe_float(ema_12_series.loc[index]) if index in ema_12_series.index else None,
            "ema_20": _safe_float(ema_20_series.loc[index]) if index in ema_20_series.index else None,
            "ema_26": _safe_float(ema_26_series.loc[index]) if index in ema_26_series.index else None,
            "ema_50": _safe_float(ema_50_series.loc[index]) if index in ema_50_series.index else None,
            "rsi_14": _safe_float(rsi_series.loc[index]) if index in rsi_series.index else None,
            "macd_line": _safe_float(macd_line_series.loc[index], round_digits=4) if index in macd_line_series.index else None,
            "macd_signal": _safe_float(macd_signal_series.loc[index], round_digits=4) if index in macd_signal_series.index else None,
            "macd_histogram": _safe_float(macd_hist_series.loc[index], round_digits=4) if index in macd_hist_series.index else None,
        })

    return TechnicalIndicators(
        sma_50=sma_50,
        sma_200=sma_200,
        ema_12=ema_12,
        ema_20=ema_20,
        ema_26=ema_26,
        ema_50=ema_50,
        rsi_14=rsi_14,
        macd_line=macd_line,
        macd_signal=macd_signal,
        macd_histogram=macd_histogram,
        annualized_volatility_pct=annualized_vol_pct,
        max_drawdown_pct=max_drawdown_pct,
        trend_signal=trend,
        price_change_30d_pct=pct_30d,
        price_change_90d_pct=pct_90d,
        support_level=support_level,
        resistance_level=resistance_level,
        recent_history=recent_bars,
    )


def fetch_stock_market_data(ticker_symbol: str, period: str = "1y") -> StockMarketData:
    """
    Fetches real-time and historical financial market data for a given ticker symbol using yfinance.
    Validates ticker & historical OHLCV consistency, collects financial statements,
    and returns a verified Pydantic StockMarketData object. Never fabricates figures.
    """
    # 1. Validate ticker syntax and requested analysis period
    ticker = validate_ticker(ticker_symbol)
    validated_period = validate_period(period)
    lookup_ticker = TICKER_ALIASES.get(ticker, ticker)

    # 2. Query market data provider (with brief retry for transient DNS/network hiccups)
    ticker_obj = None
    info: Dict[str, Any] = {}
    last_exc: Optional[Exception] = None
    for attempt in range(2):
        try:
            ticker_obj = yf.Ticker(lookup_ticker)
            info = ticker_obj.info or {}
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            if attempt == 0:
                time.sleep(0.25)

    if last_exc is not None or ticker_obj is None:
        raise RuntimeError(
            f"Market data provider query failed for '{ticker}': {last_exc}"
        ) from last_exc

    # 3. Verify ticker validity from response
    # Valid tickers return non-null price, symbol, or quoteType
    current_price = _safe_float(info.get("currentPrice") or info.get("regularMarketPrice"))
    if current_price is None and hasattr(ticker_obj, "fast_info"):
        try:
            val = getattr(ticker_obj.fast_info, "last_price", None)
            if isinstance(val, (int, float)):
                current_price = _safe_float(val)
        except Exception:
            pass

    prev_close = _safe_float(info.get("previousClose") or info.get("regularMarketPreviousClose"))
    if prev_close is None and hasattr(ticker_obj, "fast_info"):
        try:
            val = getattr(ticker_obj.fast_info, "previous_close", None)
            if isinstance(val, (int, float)):
                prev_close = _safe_float(val)
        except Exception:
            pass

    company_name = info.get("shortName") or info.get("longName") or info.get("name")
    if ticker == "TATAMOTORS.NS" and (not company_name or "TMCV" in str(company_name)):
        company_name = "Tata Motors Limited"

    if not current_price and not prev_close and not company_name:
        raise ValueError(
            f"Ticker symbol '{ticker}' was not found or has no active market data available."
        )

    # 4. Fetch configurable historical price data & run OHLCV/duplicate/invalid-value validation
    try:
        raw_hist_df = ticker_obj.history(period=validated_period, interval="1d")
    except Exception:
        raw_hist_df = pd.DataFrame()

    hist_df, data_quality = validate_and_clean_history_df(raw_hist_df, period=validated_period)

    # 5. Extract News & Official Announcements / Calendar
    try:
        raw_news = ticker_obj.news
        news_articles = extract_news_articles(raw_news)
    except Exception:
        news_articles = []

    earnings_calendar = extract_earnings_calendar(ticker_obj)
    official_announcements = [
        {
            "title": a.title,
            "publisher": a.publisher,
            "link": a.link,
            "published_at": a.published_at,
            "summary": a.summary,
        }
        for a in news_articles
        if a.source_type == "OFFICIAL_ANNOUNCEMENT"
    ]

    # 6. Build Price Summary
    day_change = None
    day_change_pct = None
    if current_price and prev_close and prev_close > 0:
        day_change = _safe_float(current_price - prev_close)
        day_change_pct = _safe_float(((current_price - prev_close) / prev_close) * 100)

    # Currency detection with Indian market fallback (.NS / .BO)
    raw_curr = info.get("currency")
    currency = raw_curr if isinstance(raw_curr, str) and raw_curr.strip() else None
    if not currency and hasattr(ticker_obj, "fast_info"):
        try:
            val = getattr(ticker_obj.fast_info, "currency", None)
            if isinstance(val, str) and val.strip():
                currency = val.strip()
        except Exception:
            pass
    if not currency:
        currency = "INR" if ticker.endswith((".NS", ".BO")) else "USD"

    day_high = _safe_float(info.get("dayHigh") or info.get("regularMarketDayHigh"))
    day_low = _safe_float(info.get("dayLow") or info.get("regularMarketDayLow"))
    if day_high is not None and day_high <= 0:
        day_high = None
        data_quality.validation_warnings.append("Ignored non-positive day_high from provider.")
    if day_low is not None and day_low <= 0:
        day_low = None
        data_quality.validation_warnings.append("Ignored non-positive day_low from provider.")

    price_summary = PriceSummary(
        current_price=current_price if (current_price is None or current_price > 0) else None,
        previous_close=prev_close if (prev_close is None or prev_close > 0) else None,
        day_change=day_change,
        day_change_percent=day_change_pct,
        day_high=day_high,
        day_low=day_low,
        fifty_two_week_high=_safe_float(info.get("fiftyTwoWeekHigh")),
        fifty_two_week_low=_safe_float(info.get("fiftyTwoWeekLow")),
        market_cap=_safe_float(info.get("marketCap")),
        currency=currency,
    )

    # 7. Retrieve Multi-Period Financial Statements (Income Statement, Balance Sheet, Cash Flow)
    financial_statements = extract_financial_statements(
        ticker_obj,
        statement_currency=info.get("financialCurrency") or currency,
    )
    if financial_statements.periods_available == 0:
        data_quality.missing_fields.append("financial_statements")

    latest_inc = financial_statements.income_statement[0] if financial_statements.income_statement else {}
    latest_bal = financial_statements.balance_sheet[0] if financial_statements.balance_sheet else {}
    latest_cf = financial_statements.cash_flow[0] if financial_statements.cash_flow else {}

    net_income = latest_inc.get("net_income") or _safe_float(info.get("netIncomeToCommon"))
    stockholders_equity = latest_bal.get("stockholders_equity")
    shares_outstanding = (
        latest_bal.get("ordinary_shares")
        or _safe_float(info.get("sharesOutstanding"), round_digits=0)
    )
    eps = latest_inc.get("diluted_eps") or latest_inc.get("basic_eps") or _safe_float(info.get("trailingEps"))
    if eps is None and net_income is not None and shares_outstanding and shares_outstanding > 0:
        eps = _safe_float(net_income / shares_outstanding, round_digits=2)

    bvps = _safe_float(info.get("bookValue"))
    if bvps is None and stockholders_equity is not None and shares_outstanding and shares_outstanding > 0:
        bvps = _safe_float(stockholders_equity / shares_outstanding, round_digits=2)

    roe_info = _safe_float(info.get("returnOnEquity"), round_digits=4)

    sector_val = info.get("sector") or ""
    industry_val = info.get("industry") or ""
    fin_sector_lower = str(sector_val).lower()
    fin_industry_lower = str(industry_val).lower()
    is_bank_or_fin = (
        "financial" in fin_sector_lower
        or any(tok in fin_industry_lower for tok in ("bank", "insurance", "credit", "capital markets"))
    )

    raw_gross_margin = _safe_float(info.get("grossMargins"), round_digits=4)
    # Never treat a false 0.0 placeholder (common for banks/financials) as an authentic 0.0% gross margin
    if raw_gross_margin is not None and raw_gross_margin == 0.0 and (is_bank_or_fin or latest_inc.get("gross_profit") is None):
        raw_gross_margin = None

    # Normalize dividend yield: newer yfinance puts percentage points in dividendYield (0.74 = 0.74%),
    # whereas trailingAnnualDividendYield and older mocks use decimal fraction (0.0074 or 0.015 = 1.5%).
    raw_dy = _safe_float(info.get("dividendYield"), round_digits=6)
    trail_dy = _safe_float(info.get("trailingAnnualDividendYield"), round_digits=6)
    if raw_dy is None:
        normalized_dy = trail_dy if (trail_dy is not None and 0 < trail_dy < 0.25) else None
    elif raw_dy < 0:
        normalized_dy = None
    elif trail_dy is not None and trail_dy > 0:
        if abs((raw_dy / 100.0) - trail_dy) < abs(raw_dy - trail_dy):
            normalized_dy = round(raw_dy / 100.0, 6)
        else:
            normalized_dy = round(raw_dy, 6)
    elif raw_dy >= 0.20:
        normalized_dy = round(raw_dy / 100.0, 6)
    else:
        normalized_dy = round(raw_dy, 6)

    # Build Fundamental Metrics (preserving raw fields for Module 3 calculations)
    fundamentals = FundamentalMetrics(
        pe_ratio=_safe_float(info.get("trailingPE")),
        forward_pe=_safe_float(info.get("forwardPE")),
        price_to_book=_safe_float(info.get("priceToBook")),
        enterprise_to_ebitda=_safe_float(info.get("enterpriseToEbitda")),
        return_on_equity=roe_info,
        profit_margins=_safe_float(info.get("profitMargins"), round_digits=4),
        operating_margins=_safe_float(info.get("operatingMargins"), round_digits=4),
        gross_margins=raw_gross_margin,
        revenue_growth=_safe_float(info.get("revenueGrowth"), round_digits=4),
        earnings_growth=_safe_float(info.get("earningsGrowth"), round_digits=4),
        total_revenue=latest_inc.get("total_revenue") or _safe_float(info.get("totalRevenue")),
        net_income=net_income,
        stockholders_equity=stockholders_equity,
        shares_outstanding=shares_outstanding,
        eps=eps,
        book_value_per_share=bvps,
        ebitda=None if (is_bank_or_fin and latest_inc.get("ebitda") is None and info.get("ebitda") is None) else (latest_inc.get("ebitda") or _safe_float(info.get("ebitda"))),
        total_debt=latest_bal.get("total_debt") or _safe_float(info.get("totalDebt")),
        total_cash=latest_bal.get("total_cash") or _safe_float(info.get("totalCash")),
        debt_to_equity=_safe_float(info.get("debtToEquity")),
        free_cash_flow=latest_cf.get("free_cash_flow") or _safe_float(info.get("freeCashflow")),
        dividend_yield=normalized_dy,
    )

    for field_name in ("pe_ratio", "price_to_book", "total_revenue", "debt_to_equity", "free_cash_flow"):
        if getattr(fundamentals, field_name) is None:
            data_quality.missing_fields.append(field_name)

    # 8. Build Technical Indicators
    technicals = compute_technical_indicators(hist_df, info)

    # 9. Build Company Profile & Peer Comparison
    profile = CompanyProfile(
        ticker=ticker,
        company_name=company_name or ticker,
        sector=info.get("sector"),
        industry=info.get("industry"),
        country=info.get("country"),
        website=info.get("website"),
        beta=_safe_float(info.get("beta")),
        business_summary=info.get("longBusinessSummary") or info.get("shortBusinessSummary"),
    )

    # Avoid extra peer network calls when unit-testing with MagicMock Ticker
    is_mock_ticker = type(ticker_obj).__name__ == "MagicMock"
    peer_comparison = (
        []
        if is_mock_ticker
        else fetch_sector_peer_comparison(
            ticker=ticker,
            sector=profile.sector,
            market_currency=currency,
            max_peers=3,
        )
    )

    return StockMarketData(
        ticker=ticker,
        company_name=company_name or ticker,
        data_source=DEFAULT_DATA_SOURCE,
        analysis_period=validated_period,
        fetched_at=datetime.now(timezone.utc).isoformat(),
        profile=profile,
        price=price_summary,
        fundamentals=fundamentals,
        financial_statements=financial_statements,
        peer_comparison=peer_comparison,
        data_quality=data_quality,
        technicals=technicals,
        news=news_articles,
        earnings_calendar=earnings_calendar,
        official_announcements=official_announcements,
        has_full_data=(current_price is not None and fundamentals.pe_ratio is not None),
    )

