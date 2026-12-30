import time
from datetime import datetime, timezone
from typing import Any
import httpx
import numpy as np
import pandas as pd
import yfinance as yf
from sklearn.linear_model import LinearRegression

PERIOD_MAP = {
    "1M": "1mo",
    "3M": "3mo",
    "6M": "6mo",
    "1Y": "1y",
    "5Y": "5y",
}

MARKET_SUFFIX = {
    "NSE": ".NS",
    "BSE": ".BO",
    "NASDAQ": "",
    "NYSE": "",
}

EXCHANGE_CODES = {
    "NSE": {"NSI", "NSE"},
    "BSE": {"BSE", "BOM"},
    "NASDAQ": {"NMS", "NGM", "NCM", "NAS", "NASDAQ"},
    "NYSE": {"NYQ", "NYSE"},
}

YF_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
}

_SEARCH_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_QUOTE_SEARCH_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_SEARCH_CACHE_TTL_SEC = 600


def utc_iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def format_yfinance_ticker(ticker: str, market: str) -> str:
    clean = ticker.strip().upper()
    if "." in clean:
        return clean
    suffix = MARKET_SUFFIX.get(market.upper(), "")
    return f"{clean}{suffix}"


def validate_and_clean_ohlcv(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Validate and clean OHLCV data for missing values, duplicate dates, and inconsistent prices."""
    df = raw_df.copy()
    df.index = pd.to_datetime(df.index).tz_localize(None)

    dup_count = int(df.index.duplicated(keep="last").sum())
    if dup_count > 0:
        df = df[~df.index.duplicated(keep="last")]
    df = df.sort_index()

    required_cols = ["Open", "High", "Low", "Close", "Volume"]
    for col in required_cols:
        if col not in df.columns:
            df[col] = np.nan

    missing_before = int(df[required_cols].isna().sum().sum())
    df["Volume"] = df["Volume"].fillna(0)
    df[["Open", "High", "Low", "Close"]] = df[["Open", "High", "Low", "Close"]].ffill().bfill()
    df = df.dropna(subset=["Open", "High", "Low", "Close"])

    inconsistent_mask = (
        (df["Open"] <= 0)
        | (df["High"] <= 0)
        | (df["Low"] <= 0)
        | (df["Close"] <= 0)
        | (df["Volume"] < 0)
        | (df["High"] < df["Low"])
        | (df["High"] < df[["Open", "Close"]].max(axis=1))
        | (df["Low"] > df[["Open", "Close"]].min(axis=1))
    )
    inconsistent_count = int(inconsistent_mask.sum())
    if inconsistent_count > 0:
        df = df[(df["Open"] > 0) & (df["High"] > 0) & (df["Low"] > 0) & (df["Close"] > 0)].copy()
        df["Volume"] = df["Volume"].clip(lower=0)
        df["High"] = df[["Open", "High", "Low", "Close"]].max(axis=1)
        df["Low"] = df[["Open", "High", "Low", "Close"]].min(axis=1)

    report = {
        "total_valid_rows": int(len(df)),
        "duplicate_dates_removed": dup_count,
        "missing_values_handled": missing_before,
        "inconsistent_rows_fixed": inconsistent_count,
        "validation_status": "Passed" if (dup_count == 0 and missing_before == 0 and inconsistent_count == 0) else "Cleaned",
    }
    return df, report


def _fetch_chart_api_df(yf_symbol: str, yf_period: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Direct Yahoo Finance v8 chart API fallback across query1 and query2."""
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        url = f"https://{host}/v8/finance/chart/{yf_symbol}"
        try:
            with httpx.Client(timeout=15.0, headers=YF_HEADERS, follow_redirects=True) as client:
                resp = client.get(url, params={"range": yf_period, "interval": "1d"})
                if resp.status_code != 200:
                    continue
                data = resp.json()
                result = (data.get("chart") or {}).get("result") or []
                if not result:
                    continue
                item = result[0]
                meta = item.get("meta") or {}
                timestamps = item.get("timestamp") or []
                quote = ((item.get("indicators") or {}).get("quote") or [{}])[0]
                if not timestamps or not quote.get("close"):
                    continue
                df = pd.DataFrame(
                    {
                        "Open": quote.get("open", []),
                        "High": quote.get("high", []),
                        "Low": quote.get("low", []),
                        "Close": quote.get("close", []),
                        "Volume": quote.get("volume", []),
                    },
                    index=pd.to_datetime(timestamps, unit="s", utc=True),
                )
                return df.dropna(subset=["Close"]), meta
        except Exception:
            continue
    return pd.DataFrame(), {}


def _fetch_quote_summary_direct(yf_symbol: str) -> dict[str, Any]:
    """Fetch company profile & financial statements directly via Yahoo Finance quoteSummary with fresh cookie+crumb."""
    modules = (
        "assetProfile,summaryDetail,defaultKeyStatistics,financialData,"
        "incomeStatementHistory,balanceSheetHistory,cashflowStatementHistory"
    )
    try:
        with httpx.Client(timeout=15.0, headers=YF_HEADERS, follow_redirects=True) as client:
            client.get("https://fc.yahoo.com")
            crumb_resp = client.get("https://query1.finance.yahoo.com/v1/test/getcrumb")
            if crumb_resp.status_code != 200 or not crumb_resp.text:
                return {}
            crumb = crumb_resp.text.strip()
            url = f"https://query1.finance.yahoo.com/v10/finance/quoteSummary/{yf_symbol}"
            resp = client.get(url, params={"modules": modules, "crumb": crumb})
            if resp.status_code != 200:
                return {}
            results = ((resp.json().get("quoteSummary") or {}).get("result")) or []
            return results[0] if results else {}
    except Exception:
        return {}


_POPULAR_PROFILE_FALLBACK: dict[str, dict[str, str]] = {
    "TCS": {
        "sector": "Technology",
        "industry": "Information Technology Services",
        "website": "https://www.tcs.com",
        "country": "India",
        "longBusinessSummary": (
            "Tata Consultancy Services Limited (TCS) provides information technology (IT) services, "
            "consulting, and business solutions worldwide across banking, financial services, retail, "
            "manufacturing, telecom, and healthcare."
        ),
    },
    "RELIANCE": {
        "sector": "Energy",
        "industry": "Oil & Gas Refining & Marketing",
        "website": "https://www.ril.com",
        "country": "India",
        "longBusinessSummary": (
            "Reliance Industries Limited operates across hydrocarbons exploration and production, "
            "oil refining and marketing, petrochemicals, organized retail, and digital services "
            "(Jio) in India and internationally."
        ),
    },
    "INFY": {
        "sector": "Technology",
        "industry": "Information Technology Services",
        "website": "https://www.infosys.com",
        "country": "India",
        "longBusinessSummary": (
            "Infosys Limited provides consulting, technology, outsourcing, and next-generation "
            "digital services across North America, Europe, India, and global markets."
        ),
    },
    "HDFCBANK": {
        "sector": "Financial Services",
        "industry": "Banks - Regional",
        "website": "https://www.hdfcbank.com",
        "country": "India",
        "longBusinessSummary": (
            "HDFC Bank Limited provides a wide range of banking and financial services in India, "
            "including retail banking, wholesale banking, treasury operations, loans, and digital payments."
        ),
    },
    "WIPRO": {
        "sector": "Technology",
        "industry": "Information Technology Services",
        "website": "https://www.wipro.com",
        "country": "India",
        "longBusinessSummary": (
            "Wipro Limited operates as an information technology, consulting, and business process "
            "services company delivering cloud, AI, engineering, and cybersecurity solutions globally."
        ),
    },
    "AAPL": {
        "sector": "Technology",
        "industry": "Consumer Electronics",
        "website": "https://www.apple.com",
        "country": "United States",
        "longBusinessSummary": (
            "Apple Inc. designs, manufactures, and markets smartphones, personal computers, tablets, "
            "wearables, and accessories, and provides digital services worldwide."
        ),
    },
    "MSFT": {
        "sector": "Technology",
        "industry": "Software - Infrastructure",
        "website": "https://www.microsoft.com",
        "country": "United States",
        "longBusinessSummary": (
            "Microsoft Corporation develops and supports software, cloud infrastructure (Azure), "
            "productivity tools, AI platforms, devices, and gaming solutions globally."
        ),
    },
    "GOOGL": {
        "sector": "Communication Services",
        "industry": "Internet Content & Information",
        "website": "https://abc.xyz",
        "country": "United States",
        "longBusinessSummary": (
            "Alphabet Inc. operates Google Services (Search, YouTube, Android, Chrome), Google Cloud, "
            "and Other Bets across global markets."
        ),
    },
}


def _fetch_search_profile_meta(yf_symbol: str) -> dict[str, str]:
    """Lightweight Yahoo Finance search endpoint (rarely rate-limited on cloud IPs) for sector/industry."""
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        try:
            url = f"https://{host}/v1/finance/search"
            with httpx.Client(timeout=8.0, headers=YF_HEADERS, follow_redirects=True) as client:
                resp = client.get(url, params={"q": yf_symbol, "quotesCount": 5, "newsCount": 0})
                if resp.status_code != 200:
                    continue
                quotes = (resp.json() or {}).get("quotes") or []
                for q in quotes:
                    sym = (q.get("symbol") or "").upper()
                    if sym == yf_symbol.upper() or sym.split(".")[0] == yf_symbol.upper().split(".")[0]:
                        out: dict[str, str] = {}
                        if q.get("sector"):
                            out["sector"] = q["sector"]
                        if q.get("industry"):
                            out["industry"] = q["industry"]
                        if q.get("longname") or q.get("shortname"):
                            out["longName"] = q.get("longname") or q.get("shortname")
                        if out:
                            return out
        except Exception:
            continue
    return {}


def _latest_statement_value(rows: list[dict[str, Any]], names: tuple[str, ...]) -> float | None:
    targets = {n.lower() for n in names}
    for r in rows or []:
        if (r.get("metric") or "").lower() in targets:
            vals = r.get("values") or {}
            for dt in sorted(vals.keys(), reverse=True):
                v = vals.get(dt)
                if v not in (None, 0, 0.0):
                    try:
                        return float(v)
                    except (TypeError, ValueError):
                        pass
    return None


def _fill_missing_profile_fields(
    yf_symbol: str,
    info: dict[str, Any],
    stock: Any,
    income: list[dict[str, Any]],
) -> dict[str, Any]:
    """Fill missing Company Profile fields using fast_info, Yahoo search, derived P/E, and popular fallback."""
    if not info.get("marketCap"):
        try:
            fi = getattr(stock, "fast_info", None)
            mc = getattr(fi, "market_cap", None) if fi is not None else None
            if mc is None and isinstance(fi, dict):
                mc = fi.get("marketCap") or fi.get("market_cap")
            if mc:
                info["marketCap"] = float(mc)
        except Exception:
            pass

    if not info.get("trailingPE") and info.get("marketCap"):
        net_inc = _latest_statement_value(
            income,
            ("net income", "net income common stockholders", "net income from continuing operation net minority interest"),
        )
        if net_inc and net_inc > 0:
            pe = float(info["marketCap"]) / net_inc
            if 0 < pe < 1000:
                info["trailingPE"] = round(pe, 2)

    if not info.get("sector") or not info.get("industry"):
        search_meta = _fetch_search_profile_meta(yf_symbol)
        for k, v in search_meta.items():
            if not info.get(k):
                info[k] = v

    base_ticker = yf_symbol.upper().split(".")[0]
    fb = _POPULAR_PROFILE_FALLBACK.get(base_ticker)
    if fb:
        for k, v in fb.items():
            if not info.get(k):
                info[k] = v

    return info


def _extract_raw(val: Any) -> Any:
    if isinstance(val, dict):
        return val.get("raw")
    return val


def _parse_direct_statements(qs: dict[str, Any], history_key: str, list_key: str) -> list[dict[str, Any]]:
    items = (qs.get(history_key) or {}).get(list_key) or []
    if not items:
        return []
    skip_keys = {"maxAge", "endDate"}
    metrics: dict[str, dict[str, Any]] = {}
    for entry in items[:4]:
        end_date = (entry.get("endDate") or {}).get("fmt") or "Period"
        for k, v in entry.items():
            if k in skip_keys:
                continue
            raw_val = _extract_raw(v)
            if raw_val is None:
                continue
            label = "".join([" " + c if c.isupper() else c for c in k]).strip().title()
            metrics.setdefault(label, {})[end_date] = float(raw_val)
    return [{"metric": m, "values": vals} for m, vals in list(metrics.items())[:80]]


def _fetch_history_df(yf_symbol: str, yf_period: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    try:
        stock = yf.Ticker(yf_symbol)
        hist = stock.history(period=yf_period)
        if hist is not None and not hist.empty:
            return hist, {}
    except Exception:
        pass

    try:
        dl = yf.download(yf_symbol, period=yf_period, progress=False, auto_adjust=True)
        if dl is not None and not dl.empty:
            if isinstance(dl.columns, pd.MultiIndex):
                dl.columns = dl.columns.get_level_values(0)
            return dl, {}
    except Exception:
        pass

    return _fetch_chart_api_df(yf_symbol, yf_period)


def _search_yahoo_quotes(query: str) -> list[dict[str, Any]]:
    cache_key = query.strip().lower()
    now = time.monotonic()
    cached = _QUOTE_SEARCH_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _SEARCH_CACHE_TTL_SEC:
        return list(cached[1])

    quotes: list[dict[str, Any]] = []
    try:
        search = yf.Search(query, max_results=12)
        quotes = getattr(search, "quotes", []) or []
    except Exception:
        quotes = []

    if not quotes:
        try:
            with httpx.Client(timeout=4.0, headers=YF_HEADERS, follow_redirects=True) as client:
                resp = client.get(
                    "https://query1.finance.yahoo.com/v1/finance/search",
                    params={"q": query, "quotesCount": 12, "newsCount": 0},
                )
                if resp.status_code == 200:
                    quotes = resp.json().get("quotes", []) or []
        except Exception:
            quotes = []

    if quotes:
        _QUOTE_SEARCH_CACHE[cache_key] = (now, list(quotes))
    return quotes


def _resolve_symbol_with_fallback(ticker: str, market: str, yf_period: str) -> tuple[str, pd.DataFrame, dict[str, Any]]:
    primary = format_yfinance_ticker(ticker, market)
    hist, meta = _fetch_history_df(primary, yf_period)
    if not hist.empty:
        return primary, hist, meta

    clean = ticker.strip().upper().split(".")[0]
    for candidate in (f"{clean}.NS", f"{clean}.BO", clean):
        if candidate == primary:
            continue
        hist, meta = _fetch_history_df(candidate, yf_period)
        if not hist.empty:
            return candidate, hist, meta

    for q in _search_yahoo_quotes(ticker.strip()):
        sym = (q.get("symbol") or "").upper()
        if sym:
            hist, meta = _fetch_history_df(sym, yf_period)
            if not hist.empty:
                return sym, hist, meta

    return primary, pd.DataFrame(), {}


def _serialize_statement(df: pd.DataFrame, max_cols: int = 4, max_rows: int = 12) -> list[dict[str, Any]]:
    if df is None or df.empty:
        return []
    trimmed = df.iloc[:max_rows, :max_cols]
    rows: list[dict[str, Any]] = []
    for metric, series in trimmed.iterrows():
        values = {}
        for col, val in series.items():
            col_label = col.strftime("%Y-%m-%d") if hasattr(col, "strftime") else str(col)
            values[col_label] = None if pd.isna(val) else float(val)
        rows.append({"metric": str(metric), "values": values})
    return rows



_TS_INCOME_TYPES = [
    ("annualTotalRevenue", "Total Revenue"),
    ("annualCostOfRevenue", "Cost Of Revenue"),
    ("annualGrossProfit", "Gross Profit"),
    ("annualOperatingExpense", "Total Operating Expenses"),
    ("annualOperatingIncome", "Operating Income"),
    ("annualEBIT", "EBIT"),
    ("annualEBITDA", "EBITDA"),
    ("annualTaxProvision", "Income Tax Expense"),
    ("annualNetIncome", "Net Income"),
]
_TS_BALANCE_TYPES = [
    ("annualTotalAssets", "Total Assets"),
    ("annualCurrentAssets", "Current Assets"),
    ("annualCurrentLiabilities", "Current Liabilities"),
    ("annualTotalDebt", "Total Debt"),
    ("annualStockholdersEquity", "Stockholders Equity"),
    ("annualTotalEquityGrossMinorityInterest", "Total Equity Gross Minority Interest"),
    ("annualCashAndCashEquivalents", "Cash And Cash Equivalents"),
]
_TS_CASHFLOW_TYPES = [
    ("annualOperatingCashFlow", "Operating Cash Flow"),
    ("annualCapitalExpenditure", "Capital Expenditure"),
    ("annualFreeCashFlow", "Free Cash Flow"),
]


def _fetch_fundamentals_timeseries(yf_symbol: str, field_defs: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """Fetch annual statement rows from Yahoo Finance fundamentals-timeseries API."""
    now_ts = int(time.time())
    start_ts = now_ts - 6 * 365 * 86400
    types_param = ",".join(t for t, _ in field_defs)
    label_map = dict(field_defs)
    url = (
        f"https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{yf_symbol}"
        f"?symbol={yf_symbol}&type={types_param}&period1={start_ts}&period2={now_ts}"
    )
    try:
        with httpx.Client(timeout=8.0, headers=YF_HEADERS, follow_redirects=True) as client:
            resp = client.get(url)
            if resp.status_code != 200:
                return []
            results = ((resp.json() or {}).get("timeseries") or {}).get("result") or []
    except Exception:
        return []

    rows: list[dict[str, Any]] = []
    seen_labels: set[str] = set()
    for item in results:
        meta_types = (item.get("meta") or {}).get("type") or []
        if not meta_types:
            continue
        t_key = meta_types[0]
        label = label_map.get(t_key)
        series = item.get(t_key) or []
        if not label or not series or label in seen_labels:
            continue
        vals: dict[str, float] = {}
        for pt in sorted(series, key=lambda x: x.get("asOfDate", ""), reverse=True)[:4]:
            dt = pt.get("asOfDate")
            raw_v = _extract_raw(pt.get("reportedValue"))
            if dt and raw_v is not None:
                try:
                    vals[dt] = float(raw_v)
                except (TypeError, ValueError):
                    continue
        if vals:
            seen_labels.add(label)
            rows.append({"metric": label, "values": vals})
    return rows


def _statement_mostly_zero(rows: list[dict[str, Any]]) -> bool:
    if not rows:
        return True
    non_zero = 0
    for r in rows:
        vals = (r.get("values") or {}).values()
        if any(v not in (None, 0, 0.0) for v in vals):
            non_zero += 1
    return non_zero <= 2


def _fill_derived_income_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_metric = {r["metric"].lower(): r["values"] for r in rows}
    rev = by_metric.get("total revenue") or {}
    cost = by_metric.get("cost of revenue") or {}
    gp = by_metric.get("gross profit") or {}
    if rev and cost and (not gp or all(v in (None, 0, 0.0) for v in gp.values())):
        computed_gp = {dt: round(rev[dt] - cost[dt], 2) for dt in rev if dt in cost}
        if computed_gp:
            if gp:
                for r in rows:
                    if r["metric"].lower() == "gross profit":
                        r["values"] = computed_gp
            else:
                rows.append({"metric": "Gross Profit", "values": computed_gp})
    return rows


def _get_profile_and_financials(yf_symbol: str) -> tuple[dict[str, Any], dict[str, Any]]:
    stock = yf.Ticker(yf_symbol)
    info = {}
    try:
        info = stock.info or {}
    except Exception:
        info = {}

    income = _serialize_statement(getattr(stock, "income_stmt", None), max_cols=5, max_rows=80)
    balance = _serialize_statement(getattr(stock, "balance_sheet", None), max_cols=5, max_rows=80)
    cashflow = _serialize_statement(getattr(stock, "cashflow", None), max_cols=5, max_rows=80)

    # If yfinance info/statements hit 429, use direct quoteSummary with fresh cookie+crumb
    if not info.get("sector") or not income or not balance:
        qs = _fetch_quote_summary_direct(yf_symbol)
        if qs:
            ap = qs.get("assetProfile") or {}
            sd = qs.get("summaryDetail") or {}
            ks = qs.get("defaultKeyStatistics") or {}
            fd = qs.get("financialData") or {}
            info.setdefault("sector", ap.get("sector"))
            info.setdefault("industry", ap.get("industry"))
            info.setdefault("website", ap.get("website"))
            info.setdefault("country", ap.get("country"))
            info.setdefault("fullTimeEmployees", ap.get("fullTimeEmployees"))
            info.setdefault("longBusinessSummary", ap.get("longBusinessSummary"))
            info.setdefault("marketCap", _extract_raw(sd.get("marketCap")))
            info.setdefault("trailingPE", _extract_raw(sd.get("trailingPE")))
            info.setdefault("forwardPE", _extract_raw(ks.get("forwardPE")))
            info.setdefault("fiftyTwoWeekHigh", _extract_raw(sd.get("fiftyTwoWeekHigh")))
            info.setdefault("fiftyTwoWeekLow", _extract_raw(sd.get("fiftyTwoWeekLow")))
            info.setdefault("priceToBook", _extract_raw(ks.get("priceToBook")))
            info.setdefault("trailingEps", _extract_raw(ks.get("trailingEps")))
            info.setdefault("sharesOutstanding", _extract_raw(ks.get("sharesOutstanding")))
            info.setdefault("returnOnEquity", _extract_raw(fd.get("returnOnEquity")))
            info.setdefault("returnOnAssets", _extract_raw(fd.get("returnOnAssets")))
            info.setdefault("debtToEquity", _extract_raw(fd.get("debtToEquity")))
            info.setdefault("currentRatio", _extract_raw(fd.get("currentRatio")))
            info.setdefault("grossMargins", _extract_raw(fd.get("grossMargins")))
            info.setdefault("ebitda", _extract_raw(fd.get("ebitda")))
            info.setdefault("freeCashflow", _extract_raw(fd.get("freeCashflow")))

            if not income:
                income = _parse_direct_statements(qs, "incomeStatementHistory", "incomeStatementHistory")
            if not balance:
                balance = _parse_direct_statements(qs, "balanceSheetHistory", "balanceSheetStatements")
            if not cashflow:
                cashflow = _parse_direct_statements(qs, "cashflowStatementHistory", "cashflowStatements")

    # Replace empty or legacy-zero Yahoo statement snapshots using fundamentals-timeseries API
    if _statement_mostly_zero(income):
        ts_inc = _fetch_fundamentals_timeseries(yf_symbol, _TS_INCOME_TYPES)
        if not _statement_mostly_zero(ts_inc):
            income = ts_inc
    if _statement_mostly_zero(balance):
        ts_bal = _fetch_fundamentals_timeseries(yf_symbol, _TS_BALANCE_TYPES)
        if not _statement_mostly_zero(ts_bal):
            balance = ts_bal
    if _statement_mostly_zero(cashflow):
        ts_cf = _fetch_fundamentals_timeseries(yf_symbol, _TS_CASHFLOW_TYPES)
        if not _statement_mostly_zero(ts_cf):
            cashflow = ts_cf

    income = _fill_derived_income_rows(income)
    info = _fill_missing_profile_fields(yf_symbol, info, stock, income)

    return info, {
        "income_statement": income,
        "balance_sheet": balance,
        "cash_flow": cashflow,
    }


def search_companies(query: str, market: str) -> dict[str, Any]:
    clean_query = query.strip()
    target_market = market.upper()
    cache_key = f"{target_market}|{clean_query.lower()}"
    now = time.monotonic()
    cached = _SEARCH_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _SEARCH_CACHE_TTL_SEC:
        return dict(cached[1])

    retrieved_at = utc_iso_now()
    allowed_exchanges = EXCHANGE_CODES.get(target_market, set())

    matches: list[dict[str, Any]] = []
    for q in _search_yahoo_quotes(clean_query):
        symbol = (q.get("symbol") or "").upper()
        exchange = (q.get("exchange") or "").upper()
        exch_disp = (q.get("exchDisp") or "").upper()
        if not symbol:
            continue

        is_match = (
            exchange in allowed_exchanges
            or exch_disp in allowed_exchanges
            or (target_market == "NSE" and symbol.endswith(".NS"))
            or (target_market == "BSE" and symbol.endswith(".BO"))
        )
        if not is_match:
            continue

        base_ticker = symbol.split(".")[0] if target_market in ("NSE", "BSE") else symbol
        matches.append(
            {
                "ticker": base_ticker,
                "yf_symbol": symbol,
                "company_name": q.get("longname") or q.get("shortname") or base_ticker,
                "market": target_market,
                "exchange": exchange or target_market,
                "quote_type": q.get("quoteType", "EQUITY"),
            }
        )

    if not matches:
        yf_symbol, hist, meta = _resolve_symbol_with_fallback(clean_query, target_market, "5d")
        if hist.empty:
            raise ValueError(f"No matching companies or tickers found for '{clean_query}'.")
        inferred_market = "NSE" if yf_symbol.endswith(".NS") else "BSE" if yf_symbol.endswith(".BO") else target_market
        base_ticker = yf_symbol.split(".")[0] if inferred_market in ("NSE", "BSE") else yf_symbol
        matches.append(
            {
                "ticker": base_ticker,
                "yf_symbol": yf_symbol,
                "company_name": meta.get("longName") or meta.get("shortName") or yf_symbol,
                "market": inferred_market,
                "exchange": meta.get("exchangeName") or inferred_market,
                "quote_type": "EQUITY",
                "latest_price": round(float(hist["Close"].iloc[-1]), 2),
                "currency": meta.get("currency") or ("INR" if inferred_market in ("NSE", "BSE") else "USD"),
            }
        )

    payload = {
        "query": clean_query,
        "market": target_market,
        "results": matches,
        "data_source": "Yahoo Finance (yfinance)",
        "source_url": f"https://finance.yahoo.com/lookup?s={clean_query}",
        "retrieved_at": retrieved_at,
    }
    _SEARCH_CACHE[cache_key] = (now, dict(payload))
    return payload


def fetch_company_fundamentals(ticker: str, market: str) -> dict[str, Any]:
    retrieved_at = utc_iso_now()
    yf_symbol, _, meta = _resolve_symbol_with_fallback(ticker, market, "5d")
    info, financials = _get_profile_and_financials(yf_symbol)

    if not info and not meta:
        raise ValueError(f"Company profile not available for {yf_symbol}.")

    profile = {
        "company_name": info.get("longName") or info.get("shortName") or meta.get("longName") or meta.get("shortName") or ticker.upper(),
        "yf_symbol": yf_symbol,
        "market": market.upper(),
        "exchange": info.get("exchange") or meta.get("exchangeName") or market.upper(),
        "currency": info.get("currency") or meta.get("currency") or ("INR" if yf_symbol.endswith((".NS", ".BO")) else "USD"),
        "sector": info.get("sector") or "N/A",
        "industry": info.get("industry") or "N/A",
        "website": info.get("website"),
        "country": info.get("country"),
        "full_time_employees": info.get("fullTimeEmployees"),
        "business_summary": info.get("longBusinessSummary"),
        "market_cap": info.get("marketCap"),
        "pe_ratio": info.get("trailingPE"),
        "forward_pe": info.get("forwardPE"),
        "fifty_two_week_high": info.get("fiftyTwoWeekHigh") or meta.get("fiftyTwoWeekHigh"),
        "fifty_two_week_low": info.get("fiftyTwoWeekLow") or meta.get("fiftyTwoWeekLow"),
    }

    return {
        "profile": profile,
        "financial_statements": financials,
        "data_source": "Yahoo Finance (yfinance)",
        "source_url": f"https://finance.yahoo.com/quote/{yf_symbol}",
        "retrieved_at": retrieved_at,
    }


def fetch_stock_history(ticker: str, market: str, analysis_period: str) -> dict[str, Any]:
    retrieved_at = utc_iso_now()
    yf_period = PERIOD_MAP.get(analysis_period, "1y")
    yf_symbol, raw_hist, meta = _resolve_symbol_with_fallback(ticker, market, yf_period)
    if raw_hist is None or raw_hist.empty:
        raise ValueError(f"No historical OHLCV data found for {yf_symbol} ({yf_period}).")

    df, data_quality = validate_and_clean_ohlcv(raw_hist)
    if df.empty:
        raise ValueError(f"All OHLCV rows for {yf_symbol} failed data validation.")

    info, financials = _get_profile_and_financials(yf_symbol)

    company_name = info.get("longName") or info.get("shortName") or meta.get("longName") or meta.get("shortName") or yf_symbol
    currency = info.get("currency") or meta.get("currency") or ("INR" if yf_symbol.endswith((".NS", ".BO")) else "USD")

    df["SMA_20"] = df["Close"].rolling(window=20, min_periods=1).mean()
    df["SMA_50"] = df["Close"].rolling(window=50, min_periods=1).mean()

    delta = df["Close"].diff()
    gain = delta.clip(lower=0).rolling(window=14, min_periods=1).mean()
    loss = (-delta.clip(upper=0)).rolling(window=14, min_periods=1).mean()
    rs = gain / loss.replace(0, np.nan)
    df["RSI_14"] = (100 - (100 / (1 + rs))).fillna(50.0)

    daily_returns = df["Close"].pct_change().dropna()
    annualized_vol = float(daily_returns.std() * np.sqrt(252) * 100) if len(daily_returns) > 1 else 0.0

    start_price = float(df["Close"].iloc[0])
    latest_price = float(df["Close"].iloc[-1])
    period_return_pct = ((latest_price - start_price) / start_price * 100.0) if start_price else 0.0

    x = np.arange(len(df)).reshape(-1, 1)
    y = df["Close"].values
    model = LinearRegression()
    model.fit(x, y)
    projected_5d_price = float(model.predict(np.array([[len(df) + 4]]))[0])
    slope_per_day = float(model.coef_[0])
    r2_score = float(model.score(x, y)) if len(df) > 2 else 0.0

    dates = [d.strftime("%Y-%m-%d") for d in df.index]

    return {
        "yf_symbol": yf_symbol,
        "company_name": company_name,
        "currency": currency,
        "sector": info.get("sector") or "N/A",
        "industry": info.get("industry") or "N/A",
        "market_cap": info.get("marketCap"),
        "pe_ratio": info.get("trailingPE"),
        "website": info.get("website"),
        "business_summary": info.get("longBusinessSummary"),
        "data_source": "Yahoo Finance (yfinance)",
        "source_url": f"https://finance.yahoo.com/quote/{yf_symbol}",
        "retrieved_at": retrieved_at,
        "data_quality": data_quality,
        "metrics": {
            "latest_price": round(latest_price, 2),
            "period_high": round(float(df["High"].max()), 2),
            "period_low": round(float(df["Low"].min()), 2),
            "period_return_pct": round(period_return_pct, 2),
            "annualized_volatility_pct": round(annualized_vol, 2),
            "latest_sma_20": round(float(df["SMA_20"].iloc[-1]), 2),
            "latest_sma_50": round(float(df["SMA_50"].iloc[-1]), 2),
            "latest_rsi_14": round(float(df["RSI_14"].iloc[-1]), 2),
            "linear_trend_5d_target": round(projected_5d_price, 2),
            "linear_trend_slope": round(slope_per_day, 4),
            "linear_trend_r2": round(r2_score, 4),
        },
        "series": {
            "dates": dates,
            "open": [round(float(v), 2) for v in df["Open"].tolist()],
            "high": [round(float(v), 2) for v in df["High"].tolist()],
            "low": [round(float(v), 2) for v in df["Low"].tolist()],
            "close": [round(float(v), 2) for v in df["Close"].tolist()],
            "volume": [int(v) for v in df["Volume"].fillna(0).tolist()],
            "sma_20": [round(float(v), 2) for v in df["SMA_20"].tolist()],
            "sma_50": [round(float(v), 2) for v in df["SMA_50"].tolist()],
        },
        "financial_statements": financials,
    }