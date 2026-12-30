"""Stock search, OHLCV, profile and financial statements, with validation."""
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from ..config import ON_VERCEL, settings

SUFFIX = {"NSE": ".NS", "BSE": ".BO", "US": ""}


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def to_symbol(ticker: str, market: str) -> str:
    ticker = ticker.strip().upper()
    if ticker.endswith((".NS", ".BO")):
        return ticker
    return ticker + SUFFIX[market]


def validate_ohlcv(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Remove duplicate dates and bad rows. Every change is reported."""
    issues = []
    if df is None or df.empty:
        return pd.DataFrame(), ["No price data returned"]
    df = df.sort_index()
    dup = df.index.duplicated(keep="last")
    if dup.any():
        issues.append(f"Removed {int(dup.sum())} duplicate date(s)")
        df = df[~dup]
    cols = ["Open", "High", "Low", "Close", "Volume"]
    missing = df[cols].isna().any(axis=1)
    if missing.any():
        issues.append(f"Removed {int(missing.sum())} row(s) with missing values")
        df = df[~missing]
    bad = (df[["Open", "High", "Low", "Close"]] <= 0).any(axis=1) | (df["High"] < df["Low"]) | (df["Volume"] < 0)
    if bad.any():
        issues.append(f"Removed {int(bad.sum())} inconsistent row(s)")
        df = df[~bad]
    return df, issues


class YahooProvider:
    name = "Yahoo Finance (via yfinance)"

    def __init__(self):
        if ON_VERCEL:  # only /tmp is writable there
            import yfinance as yf
            yf.set_tz_cache_location("/tmp/yfinance")

    def url(self, symbol, page=""):
        return f"https://finance.yahoo.com/quote/{symbol}/{page}"

    def search(self, query: str, market: str):
        import yfinance as yf
        wanted = {"NSE": {"NSI"}, "BSE": {"BSE"}, "US": {"NMS", "NYQ", "NGM", "NCM", "ASE"}}[market]
        return [{"symbol": q["symbol"], "name": q.get("longname") or q.get("shortname", q["symbol"]),
                 "exchange": q.get("exchange")}
                for q in yf.Search(query, max_results=25).quotes
                if q.get("quoteType") == "EQUITY" and q.get("exchange") in wanted]

    def history(self, symbol: str, period: str) -> pd.DataFrame:
        import yfinance as yf
        return yf.Ticker(symbol).history(period=period, auto_adjust=True)

    def fundamentals(self, symbol: str) -> dict:
        """Annual statements, newest first."""
        import yfinance as yf
        t = yf.Ticker(symbol)
        info, inc, bs = t.info or {}, t.income_stmt, t.balance_sheet
        periods = [c for c in inc.columns][:4] if inc is not None and not inc.empty else []

        def row(frame, *names):
            for n in names:
                if frame is not None and not frame.empty and n in frame.index:
                    vals = [frame.at[n, p] if p in frame.columns else None for p in periods]
                    return [None if v is None or pd.isna(v) else float(v) for v in vals]
            return [None] * len(periods)

        return {
            "name": info.get("longName", symbol), "sector": info.get("sector"), "industry": info.get("industry"),
            "summary": info.get("longBusinessSummary", ""), "currency": info.get("currency"),
            "financial_currency": info.get("financialCurrency"), "market_cap": info.get("marketCap"),
            "periods": [p.strftime("%Y-%m-%d") for p in periods],
            "revenue": row(inc, "Total Revenue"), "gross_profit": row(inc, "Gross Profit"),
            "operating_income": row(inc, "Operating Income"), "net_income": row(inc, "Net Income"),
            "equity": row(bs, "Stockholders Equity", "Common Stock Equity"), "total_debt": row(bs, "Total Debt"),
            "current_assets": row(bs, "Current Assets"), "current_liabilities": row(bs, "Current Liabilities"),
        }


class SampleProvider:
    """SYNTHETIC data for offline tests and UI demos. Not real market data."""
    name = "SYNTHETIC SAMPLE DATA (not real)"

    def url(self, symbol, page=""):
        return f"https://example.com/synthetic/{symbol}/{page}"

    def search(self, query, market):
        s = to_symbol("DEMO", market)
        return [{"symbol": s, "name": "Demo Industries (synthetic)", "exchange": market}]

    def history(self, symbol, period):
        n = {"6mo": 126, "1y": 252, "2y": 504, "5y": 1260}[period]
        rng = np.random.default_rng(sum(map(ord, symbol)))
        close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.015, n)))
        idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=n)
        return pd.DataFrame({"Open": close * 0.998, "High": close * 1.012, "Low": close * 0.988,
                             "Close": close, "Volume": rng.integers(1e5, 1e6, len(idx))}, index=idx)

    def fundamentals(self, symbol):
        y = pd.Timestamp.today().year
        return {
            "name": "Demo Industries (synthetic)", "sector": "Technology", "industry": "Software",
            "summary": "A made-up company used only for testing.", "currency": "INR", "financial_currency": "INR",
            "market_cap": 24000.0, "periods": [f"{y-1}-03-31", f"{y-2}-03-31", f"{y-3}-03-31"],
            "revenue": [10000.0, 8800.0, 8000.0], "gross_profit": [4000.0, 3700.0, 3400.0],
            "operating_income": [1800.0, 1800.0, 1650.0], "net_income": [1200.0, 1300.0, 1100.0],
            "equity": [6000.0, 5400.0, 4800.0], "total_debt": [1500.0, 1400.0, 1300.0],
            "current_assets": [5000.0, 4500.0, 4100.0], "current_liabilities": [2500.0, 2300.0, 2200.0],
        }


def get_provider():
    return SampleProvider() if settings.data_provider == "sample" else YahooProvider()


def price_history(symbol: str, period: str):
    provider = get_provider()
    df, issues = validate_ohlcv(provider.history(symbol, period))
    meta = {"source": provider.name, "url": provider.url(symbol, "history"), "retrieved_at": utcnow()}
    return df, issues, meta
