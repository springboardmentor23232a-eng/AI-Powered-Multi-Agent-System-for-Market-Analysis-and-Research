"""An offline stand-in for Yahoo Finance used by the tests.

Prices are generated from a simple formula, so every test run sees exactly the
same numbers and no test ever needs the internet.
"""

import math
from datetime import UTC, date, datetime, timedelta

import pandas as pd

from app.services.market_data.provider import (
    NewsItem,
    ProviderUnavailableError,
    SearchMatch,
    SymbolNotFoundError,
)


def story(title, days_ago, summary="", publisher="Test Wire", url=None, tickers=()):
    """A news item published `days_ago` days before now."""
    return NewsItem(
        title=title,
        summary=summary,
        publisher=publisher,
        url=url or f"https://news.example.com/{abs(hash((title, publisher))) % 10**8}",
        published_at=datetime.now(UTC) - timedelta(days=days_ago, hours=1),
        tickers=tuple(tickers),
    )


def default_news(name: str, symbol: str) -> list[NewsItem]:
    """A small, varied news feed: clear good news, bad news, an unconfirmed report,
    the same story from two publishers, an unrelated story and an old one."""
    return [
        story(f"{name} quarterly profit rose 12% and beat estimates", 1, "Revenue grew in every segment.", tickers=[symbol]),
        story(f"{name} in talks to acquire a software startup, sources said", 2, "No decision has been made.", tickers=[symbol]),
        story(f"{name} faces regulatory probe over data practices", 3, "The regulator opened an investigation.", tickers=[symbol]),
        story(f"{name} faces regulatory probe over data practices", 3, "Same story, second outlet.", publisher="Other Wire", tickers=[symbol]),
        story("Global markets: oil prices steady ahead of central bank meeting", 1, "Broad market wrap.", tickers=[symbol]),
        story(f"{name} opens new office", 60, "Too old for the 30-day window.", tickers=[symbol]),
    ]

# symbol -> (name, exchange code, exchange name, base price, daily trend)
KNOWN = {
    "RELIANCE.NS": ("Reliance Industries Limited", "NSI", "NSE", 1400.0, 0.0006),
    "RELIANCE.BO": ("Reliance Industries Limited", "BSE", "BSE", 1401.0, 0.0006),
    "TCS.NS": ("Tata Consultancy Services Limited", "NSI", "NSE", 3500.0, -0.0004),
    "INFY.NS": ("Infosys Limited", "NSI", "NSE", 1500.0, 0.0002),
    "WIPRO.NS": ("Wipro Limited", "NSI", "NSE", 250.0, 0.0001),
    "HCLTECH.NS": ("HCL Technologies Limited", "NSI", "NSE", 1600.0, 0.0003),
    "AAPL": ("Apple Inc.", "NMS", "NASDAQ", 200.0, 0.0008),
    "MSFT": ("Microsoft Corporation", "NMS", "NASDAQ", 420.0, 0.0005),
    "JPM": ("JPMorgan Chase & Co.", "NYQ", "NYSE", 230.0, 0.0003),
}

PERIOD_TRADING_DAYS = {"1mo": 22, "3mo": 64, "6mo": 126, "1y": 252, "2y": 504, "5y": 1260, "10y": 2520}

END_DATE = date(2026, 11, 27)  # a Friday; fixed so results never change

# Symbols starting with this do not exist. Any other unknown symbol gets generic data,
# so tests that only care about the watchlist can use any real-looking ticker.
MISSING_PREFIX = "NOSUCH"


def lookup(symbol: str):
    if symbol in KNOWN:
        return KNOWN[symbol]
    if symbol.upper().startswith(MISSING_PREFIX):
        return None
    return (f"{symbol} Test Company", "NSI", "NSE", 100.0, 0.0002)


def trading_days(count: int, end: date = END_DATE) -> list[date]:
    days, current = [], end
    while len(days) < count:
        if current.weekday() < 5:
            days.append(current)
        current -= timedelta(days=1)
    return list(reversed(days))


def make_prices(base: float, trend: float, count: int) -> pd.DataFrame:
    rows = []
    for i, day in enumerate(trading_days(count)):
        close = base * (1 + trend) ** i * (1 + 0.03 * math.sin(i / 7))
        open_ = close * (1 - 0.004 * math.cos(i / 3))
        high = max(open_, close) * 1.01
        low = min(open_, close) * 0.99
        rows.append((pd.Timestamp(day), open_, high, low, close, close * 0.98, 1_000_000 + 5_000 * (i % 20)))
    frame = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "adj_close", "volume"])
    return frame.set_index("date")


def make_statements(scale: float, shares: float, growth: float = 0.1) -> dict[str, pd.DataFrame]:
    """Four years of tidy statements, newest first."""
    years = [pd.Timestamp(f"{y}-03-31") for y in (2026, 2025, 2024, 2023)]
    revenue = [scale * (1 + growth) ** (3 - i) for i in range(4)]
    income = pd.DataFrame(
        {
            year: {
                "Total Revenue": rev,
                "Cost Of Revenue": rev * 0.6,
                "Gross Profit": rev * 0.4,
                "Operating Income": rev * 0.2,
                "EBITDA": rev * 0.25,
                "Interest Expense": rev * 0.01,
                "Pretax Income": rev * 0.18,
                "Net Income": rev * 0.12,
                "Diluted EPS": rev * 0.12 / shares,
                "Diluted Average Shares": shares,
            }
            for year, rev in zip(years, revenue, strict=True)
        }
    )
    balance = pd.DataFrame(
        {
            year: {
                "Total Assets": rev * 2.0,
                "Total Liabilities Net Minority Interest": rev * 1.0,
                "Stockholders Equity": rev * 1.0,
                "Total Debt": rev * 0.4,
                "Cash And Cash Equivalents": rev * 0.15,
                "Current Assets": rev * 0.6,
                "Current Liabilities": rev * 0.4,
                "Ordinary Shares Number": shares,
            }
            for year, rev in zip(years, revenue, strict=True)
        }
    )
    cashflow = pd.DataFrame(
        {
            year: {
                "Operating Cash Flow": rev * 0.15,
                "Capital Expenditure": -rev * 0.05,
                "Free Cash Flow": rev * 0.10,
                "Cash Dividends Paid": -rev * 0.03,
            }
            for year, rev in zip(years, revenue, strict=True)
        }
    )
    return {"income": income, "balance": balance, "cashflow": cashflow}


class FakeMarketProvider:
    name = "Fake provider (tests)"

    def __init__(self):
        self.calls: list[tuple[str, str]] = []
        self.unavailable = False
        # Tests can replace data for a symbol, e.g. to inject bad rows.
        self.history_override: dict[str, pd.DataFrame] = {}
        self.statements_override: dict[str, dict] = {}
        self.info_override: dict[str, dict] = {}
        self.news_override: dict[str, list[NewsItem]] = {}

    def _check(self, kind, symbol):
        self.calls.append((kind, symbol))
        if self.unavailable:
            raise ProviderUnavailableError("Provider is down (simulated)")

    def search(self, query: str, limit: int) -> list[SearchMatch]:
        self._check("search", query)
        q = query.lower()
        matches = [
            SearchMatch(symbol=s, name=n, exchange_code=code, exchange_name=disp, quote_type="EQUITY")
            for s, (n, code, disp, _b, _t) in KNOWN.items()
            if q in s.lower() or q in n.lower()
        ]
        if "reliance" in q:  # Yahoo also returns non-equity results; the service must skip them
            matches.append(SearchMatch("^RELI", "Reliance Index", "NSI", "NSE", "INDEX"))
        return matches[:limit]

    def history(self, symbol: str, period: str) -> pd.DataFrame:
        self._check("history", symbol)
        if symbol in self.history_override:
            return self.history_override[symbol]
        known = lookup(symbol)
        if known is None:
            raise SymbolNotFoundError(f"No price data found for {symbol}")
        _n, _c, _d, base, trend = known
        return make_prices(base, trend, PERIOD_TRADING_DAYS[period])

    def info(self, symbol: str) -> dict:
        self._check("info", symbol)
        if symbol in self.info_override:
            return self.info_override[symbol]
        known = lookup(symbol)
        if known is None:
            raise SymbolNotFoundError(f"No company information found for {symbol}")
        name, _code, disp, base, _t = known
        indian = symbol.endswith((".NS", ".BO"))
        return {
            "longName": name,
            "fullExchangeName": disp,
            "sector": "Technology" if symbol.split(".")[0] in {"TCS", "INFY", "WIPRO", "HCLTECH", "AAPL", "MSFT"} else "Energy",
            "industry": "Information Technology Services",
            "country": "India" if indian else "United States",
            "currency": "INR" if indian else "USD",
            "financialCurrency": "INR" if indian else "USD",
            "website": "https://example.com",
            "longBusinessSummary": f"{name} is a test company.",
            "fullTimeEmployees": 1000,
            "marketCap": base * 1_000_000,
            "trailingPE": 20.0,
            "priceToBook": 3.0,
            "returnOnEquity": 0.12,
            "profitMargins": 0.12,
            "debtToEquity": 40.0,
            "revenueGrowth": 0.1,
        }

    def statements(self, symbol: str) -> dict[str, pd.DataFrame]:
        self._check("statements", symbol)
        if symbol in self.statements_override:
            return self.statements_override[symbol]
        known = lookup(symbol)
        if known is None:
            empty = pd.DataFrame()
            return {"income": empty, "balance": empty, "cashflow": empty}
        _n, _c, _d, base, _t = known
        return make_statements(scale=base * 1_000_000, shares=1_000_000)

    def news(self, symbol: str, limit: int) -> list[NewsItem]:
        self._check("news", symbol)
        if symbol in self.news_override:
            return self.news_override[symbol][:limit]
        if lookup(symbol) is None:
            return []
        name = lookup(symbol)[0].split()[0]  # "Infosys", "Apple", ...
        return default_news(name, symbol)[:limit]


class FakeFilings:
    """Offline stand-in for SEC EDGAR."""

    name = "Fake SEC (tests)"

    def __init__(self, filings=None, unavailable=False):
        self.filings = filings or {}
        self.unavailable = unavailable
        self.calls = []

    def recent_filings(self, ticker: str, days: int):
        from app.services.filings import FilingsUnavailableError

        self.calls.append((ticker, days))
        if self.unavailable:
            raise FilingsUnavailableError("SEC is down (simulated)")
        return self.filings.get(ticker, [])
