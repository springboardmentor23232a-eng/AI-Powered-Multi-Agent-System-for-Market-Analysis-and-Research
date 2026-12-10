"""Offline provider backed by the cleaned Kaggle NIFTY-50 dataset (notebook 1).

Use it for demos and development without network access: MARKET_DATA_PROVIDER=dataset.
Prices are historical (2000 to 30 Apr 2021); periods are measured back from the last date
in the file. The dataset has no financial statements, so fundamental analysis is
unavailable with this provider.
"""

import threading
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import pandas as pd

from app.market_data.base import (
    CompanyProfile,
    FinancialStatements,
    PriceBar,
    PriceHistory,
    SearchResult,
    SourceInfo,
    TickerNotFoundError,
    with_content_hash,
)
from app.market_data.markets import PERIOD_DAYS, AnalysisPeriod, Market, normalize_ticker

DATASET_URL = "https://www.kaggle.com/datasets/rohanrao/nifty50-stock-market-data"

# NSE industry names in the dataset -> Yahoo-style sectors used for peer groups
INDUSTRY_TO_SECTOR = {
    "IT": "Technology",
    "FINANCIAL SERVICES": "Financial Services",
    "ENERGY": "Energy",
    "CONSUMER GOODS": "Consumer Defensive",
    "AUTOMOBILE": "Consumer Cyclical",
    "PHARMA": "Healthcare",
    "METALS": "Basic Materials",
    "CEMENT & CEMENT PRODUCTS": "Basic Materials",
    "FERTILISERS & PESTICIDES": "Basic Materials",
    "TELECOM": "Communication Services",
    "MEDIA & ENTERTAINMENT": "Communication Services",
    "POWER": "Utilities",
    "CONSTRUCTION": "Industrials",
    "SERVICES": "Industrials",
}


def _industry_name(raw: str) -> str:
    return raw if len(raw) <= 3 else raw.title()  # keep acronyms such as "IT"


class DatasetProvider:
    name = "NIFTY-50 dataset (Kaggle, cleaned)"

    def __init__(self, path: str | Path):
        self.path = Path(path)
        if not self.path.exists():
            raise RuntimeError(f"Dataset not found at {self.path}. Run notebooks/01_data_cleaning.ipynb first.")
        self._lock = threading.Lock()
        self._df: pd.DataFrame | None = None

    @property
    def df(self) -> pd.DataFrame:
        with self._lock:
            if self._df is None:
                self._df = pd.read_csv(self.path, dtype={"symbol": str}).sort_values(["symbol", "date"])
            return self._df

    def _rows(self, ticker: str, market: Market) -> pd.DataFrame:
        if market != Market.NSE:
            raise TickerNotFoundError("The NIFTY-50 dataset only covers NSE stocks")
        symbol = normalize_ticker(ticker, market)
        rows = self.df[self.df["symbol"] == symbol]
        if rows.empty:
            raise TickerNotFoundError(f"{symbol} is not in the NIFTY-50 dataset")
        return rows

    def _source(self, source_type: str, title: str) -> SourceInfo:
        return SourceInfo(provider=self.name, source_type=source_type, title=title, url=DATASET_URL)

    def search(self, query: str, market: Market | None = None, limit: int = 10) -> list[SearchResult]:
        if market not in (None, Market.NSE):
            return []
        q = query.strip().upper()
        names = self.df.drop_duplicates("symbol")[["symbol", "company"]]
        hits = names[names["symbol"].str.contains(q, regex=False) | names["company"].str.upper().str.contains(q, regex=False)]
        hits = hits.assign(exact=hits["symbol"] != q).sort_values(["exact", "symbol"])
        return [
            SearchResult(ticker=r.symbol, market=Market.NSE, name=r.company, exchange="NSE", provider_symbol=r.symbol)
            for r in hits.head(limit).itertuples()
        ]

    def get_price_history(self, ticker: str, market: Market, period: AnalysisPeriod) -> PriceHistory:
        rows = self._rows(ticker, market)
        end = date.fromisoformat(rows["date"].iloc[-1])
        start = (end - timedelta(days=PERIOD_DAYS[period] - 1)).isoformat()
        rows = rows[rows["date"] >= start]
        bars = [
            PriceBar(date=r.date, open=r.open, high=r.high, low=r.low, close=r.close, adj_close=r.close, volume=r.volume)
            for r in rows.itertuples()
        ]
        symbol = rows["symbol"].iloc[0]
        return with_content_hash(PriceHistory(
            ticker=symbol, market=market, provider_symbol=symbol, period=period, currency="INR", bars=bars,
            source=self._source("price_history", f"{symbol} daily OHLCV ({period.value}, to {end}) - NIFTY-50 dataset"),
        ))

    def get_profile(self, ticker: str, market: Market) -> CompanyProfile:
        rows = self._rows(ticker, market)
        last = rows.iloc[-1]
        return with_content_hash(CompanyProfile(
            ticker=last["symbol"], market=market, provider_symbol=last["symbol"], name=last["company"],
            sector=INDUSTRY_TO_SECTOR.get(str(last["industry"]).upper()), industry=_industry_name(str(last["industry"])),
            country="India", currency="INR", financial_currency="INR", current_price=float(last["close"]),
            exchange="NSE",
            description=f"Historical prices from the NIFTY-50 Kaggle dataset, last trading day {last['date']}.",
            source=self._source("company_profile", f"{last['company']} - NIFTY-50 dataset metadata"),
        ))

    def get_financials(self, ticker: str, market: Market) -> FinancialStatements:
        self._rows(ticker, market)
        raise TickerNotFoundError("The NIFTY-50 dataset has no financial statements; use the yfinance provider")

    def get_news(self, ticker: str, market: Market, limit: int = 20):
        raise TickerNotFoundError("The NIFTY-50 dataset has no news")


@lru_cache
def get_dataset_provider(path: str) -> DatasetProvider:
    return DatasetProvider(path)
