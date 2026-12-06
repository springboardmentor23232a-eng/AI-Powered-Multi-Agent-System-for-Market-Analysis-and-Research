"""Reads the Kaggle "New York Stock Exchange" dataset (dgawlik/nyse), downloaded by the user.

Files used, placed in backend/data/kaggle/ (or KAGGLE_DATA_DIR):
  prices-split-adjusted.csv   date, symbol, open, close, low, high, volume
  securities.csv              Ticker symbol, Security, GICS Sector, GICS Sub Industry, ...
  fundamentals.csv            annual statements per ticker and "Period Ending"
Column names are matched ignoring case, spaces and punctuation.
"""
import re
from pathlib import Path

import pandas as pd

from .base import MarketDataProvider, ProviderError, SymbolNotFound

PERIOD_DAYS = {"1M": 30, "3M": 91, "6M": 182, "1Y": 365, "5Y": 1826}
PREFERRED = ["AAPL", "MSFT", "AMZN", "GOOGL", "JPM", "KO", "XOM", "WMT", "PFE", "JNJ", "T", "GE"]
# internal line item -> normalised Kaggle column, per statement
INCOME = {"Total Revenue": "totalrevenue", "Cost Of Revenue": "costofrevenue", "Gross Profit": "grossprofit",
          "Operating Income": "operatingincome", "Interest Expense": "interestexpense", "Net Income": "netincome",
          "Basic EPS": "earningspershare"}
BALANCE = {"Total Assets": "totalassets", "Total Liabilities": "totalliabilities", "Stockholders Equity": "totalequity",
           "Cash And Cash Equivalents": "cashandcashequivalents", "Current Assets": "totalcurrentassets",
           "Current Liabilities": "totalcurrentliabilities"}
CASHFLOW = {"Operating Cash Flow": "netcashflowoperating", "Capital Expenditure": "capitalexpenditures"}
SHORT_DEBT = "shorttermdebtcurrentportionoflongtermdebt"


def _norm(c) -> str:
    return re.sub(r"[^a-z0-9]", "", str(c).lower())


class KaggleProvider(MarketDataProvider):
    name = "Kaggle: New York Stock Exchange (S&P 500)"
    kind = "kaggle"

    def __init__(self, data_dir):
        self.dir = Path(data_dir)
        self._cache = {}

    def _table(self, key):
        if key not in self._cache:
            spec = {"prices": ("prices-split-adjusted.csv", "symbol", ["date", "open", "high", "low", "close", "volume"]),
                    "securities": ("securities.csv", "tickersymbol", ["security", "gicssector", "gicssubindustry"]),
                    "fundamentals": ("fundamentals.csv", "tickersymbol", ["periodending"])}[key]
            path = self.dir / spec[0]
            if not path.exists():
                raise ProviderError(f"{spec[0]} was not found in {self.dir}. See data/kaggle/README.md for how to download the dataset.")
            df = pd.read_csv(path)
            df.columns = [_norm(c) for c in df.columns]
            missing = [c for c in [spec[1]] + spec[2] if c not in df.columns]
            if missing:
                raise ProviderError(f"{spec[0]} is missing the expected columns: {', '.join(missing)}")
            df[spec[1]] = df[spec[1]].astype(str).str.strip().str.upper()
            self._cache[key] = df.set_index(spec[1]).sort_index()
        return self._cache[key]

    def history(self, symbol, period):
        try:
            rows = self._table("prices").loc[[symbol.upper()]]
        except KeyError:
            raise SymbolNotFound(f"{symbol} is not in the Kaggle dataset, which covers S&P 500 companies listed in the US only.") from None
        dates = pd.to_datetime(rows["date"], errors="coerce")
        start = dates.max() - pd.Timedelta(days=PERIOD_DAYS[period])  # measured back from the dataset's last date
        keep = (dates >= start) | dates.isna()
        out = rows.loc[keep, ["open", "high", "low", "close", "volume"]].copy()
        out.insert(0, "date", dates[keep].dt.strftime("%Y-%m-%d").where(dates[keep].notna(), rows.loc[keep, "date"].astype(str)))
        return out.reset_index(drop=True)

    def profile(self, symbol):
        sec = self._table("securities")
        if symbol.upper() not in sec.index:
            return None
        r = sec.loc[symbol.upper()]
        r = r.iloc[0] if isinstance(r, pd.DataFrame) else r
        return {"name": r["security"], "sector": r["gicssector"], "industry": r["gicssubindustry"],
                "currency": "USD", "country": "United States"}

    def financials(self, symbol):
        try:
            rows = self._table("fundamentals").loc[[symbol.upper()]]
        except KeyError:
            return {}
        out = {"income_statement": {}, "balance_sheet": {}, "cash_flow": {}}
        for _, r in rows.iterrows():
            d = pd.to_datetime(r["periodending"], errors="coerce")
            if pd.isna(d):
                continue
            num = lambda c: None if c not in r or pd.isna(r[c]) else float(r[c])  # noqa: E731
            lt, st = num("longtermdebt"), num(SHORT_DEBT)
            parts = {
                "income_statement": {k: num(c) for k, c in INCOME.items()},
                "balance_sheet": {**{k: num(c) for k, c in BALANCE.items()}, "Total Debt": None if lt is None and st is None else (lt or 0) + (st or 0)},
                "cash_flow": {k: num(c) for k, c in CASHFLOW.items()},
            }
            for stmt, items in parts.items():
                items = {k: v for k, v in items.items() if v is not None}
                if items:
                    out[stmt][d.strftime("%Y-%m-%d")] = items
        return {k: v for k, v in out.items() if v}

    def catalog(self):
        sec = self._table("securities")
        return [{"symbol": s, "name": r["security"], "market": "US", "sector": r["gicssector"]} for s, r in sec.iterrows()]

    def symbols(self):
        sec = self._table("securities")
        picks = [s for s in PREFERRED if s in sec.index] or list(sec.index[:12])
        return [{"symbol": s, "name": sec.loc[s, "security"], "market": m, "sector": sec.loc[s, "gicssector"]}
                for s in picks for m in ("NYSE", "NASDAQ")]
