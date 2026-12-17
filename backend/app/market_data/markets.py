"""Supported markets, analysis periods, and ticker formatting rules."""

import re
from enum import Enum


class Market(str, Enum):
    NSE = "NSE"
    BSE = "BSE"
    NASDAQ = "NASDAQ"
    NYSE = "NYSE"


class AnalysisPeriod(str, Enum):
    ONE_MONTH = "1M"
    THREE_MONTHS = "3M"
    SIX_MONTHS = "6M"
    ONE_YEAR = "1Y"
    FIVE_YEARS = "5Y"


MARKET_LABELS = {
    Market.NSE: "NSE - National Stock Exchange of India",
    Market.BSE: "BSE - BSE Ltd., India",
    Market.NASDAQ: "NASDAQ - US stock exchange",
    Market.NYSE: "NYSE - New York Stock Exchange",
}

PERIOD_LABELS = {
    AnalysisPeriod.ONE_MONTH: "1 Month",
    AnalysisPeriod.THREE_MONTHS: "3 Months",
    AnalysisPeriod.SIX_MONTHS: "6 Months",
    AnalysisPeriod.ONE_YEAR: "1 Year",
    AnalysisPeriod.FIVE_YEARS: "5 Years",
}

# Approximate calendar days per period; used to check how much history the provider returned
PERIOD_DAYS = {
    AnalysisPeriod.ONE_MONTH: 30,
    AnalysisPeriod.THREE_MONTHS: 91,
    AnalysisPeriod.SIX_MONTHS: 182,
    AnalysisPeriod.ONE_YEAR: 365,
    AnalysisPeriod.FIVE_YEARS: 1826,
}

# Yahoo Finance (yfinance) period strings
YFINANCE_PERIODS = {
    AnalysisPeriod.ONE_MONTH: "1mo",
    AnalysisPeriod.THREE_MONTHS: "3mo",
    AnalysisPeriod.SIX_MONTHS: "6mo",
    AnalysisPeriod.ONE_YEAR: "1y",
    AnalysisPeriod.FIVE_YEARS: "5y",
}

# Yahoo symbol suffix per market (RELIANCE -> RELIANCE.NS on NSE, RELIANCE.BO on BSE)
YAHOO_SUFFIX = {Market.NSE: ".NS", Market.BSE: ".BO", Market.NASDAQ: "", Market.NYSE: ""}

# Yahoo exchange codes, used to filter search results by market
YAHOO_EXCHANGES = {
    Market.NSE: {"NSI"},
    Market.BSE: {"BSE", "BOM"},
    Market.NASDAQ: {"NMS", "NGM", "NCM", "NAS", "NASDAQ"},
    Market.NYSE: {"NYQ", "NYS", "NYSE", "ASE", "PCX"},
}

# Benchmark index used for beta and "vs the market" comparisons: Yahoo symbol and display name per market
BENCHMARKS = {
    Market.NSE: ("^NSEI", "NIFTY 50"),
    Market.BSE: ("^NSEI", "NIFTY 50"),
    Market.NASDAQ: ("^GSPC", "S&P 500"),
    Market.NYSE: ("^GSPC", "S&P 500"),
}

MARKET_CURRENCY = {Market.NSE: "INR", Market.BSE: "INR", Market.NASDAQ: "USD", Market.NYSE: "USD"}

# Letters, digits and a few symbols used by real tickers (M&M, BRK.B, BAJAJ-AUTO); BSE also uses numeric codes
_TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9&.\-]{0,19}$")


class InvalidTickerError(ValueError):
    pass


def normalize_ticker(raw: str, market: Market) -> str:
    """Return the base symbol (no exchange suffix), upper-cased and validated."""
    ticker = (raw or "").strip().upper()
    for suffix in (".NS", ".BO"):
        if ticker.endswith(suffix):
            expected = Market.NSE if suffix == ".NS" else Market.BSE
            if market != expected:
                raise InvalidTickerError(f"{raw} looks like a {expected.value} symbol, but market is {market.value}")
            ticker = ticker[: -len(suffix)]
    if not _TICKER_RE.fullmatch(ticker):
        raise InvalidTickerError(f"'{raw}' is not a valid ticker symbol")
    return ticker


def to_yahoo_symbol(ticker: str, market: Market) -> str:
    base = normalize_ticker(ticker, market)
    if market in (Market.NASDAQ, Market.NYSE):
        base = base.replace(".", "-")  # BRK.B -> BRK-B on Yahoo
    return base + YAHOO_SUFFIX[market]


def from_yahoo_symbol(symbol: str) -> tuple[str, Market | None]:
    """Split a Yahoo symbol into (base ticker, market if identifiable from suffix)."""
    s = symbol.upper()
    if s.endswith(".NS"):
        return s[:-3], Market.NSE
    if s.endswith(".BO"):
        return s[:-3], Market.BSE
    return s, None
