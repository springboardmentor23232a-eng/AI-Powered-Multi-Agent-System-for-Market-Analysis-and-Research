"""Translating between our (ticker, market) pairs and Yahoo Finance symbols.

Users type plain tickers such as RELIANCE or AAPL and pick a market. Yahoo
Finance needs a suffix for Indian exchanges (RELIANCE.NS, RELIANCE.BO) and no
suffix for US exchanges.
"""

from app.models.enums import AnalysisPeriod, Market

YAHOO_SUFFIX = {
    Market.NSE: ".NS",
    Market.BSE: ".BO",
    Market.NYSE: "",
    Market.NASDAQ: "",
}

# Exchange codes that Yahoo returns in search results.
YAHOO_EXCHANGE_TO_MARKET = {
    "NSI": Market.NSE,
    "BSE": Market.BSE,
    "BOM": Market.BSE,
    "NYQ": Market.NYSE,
    "NMS": Market.NASDAQ,  # Nasdaq Global Select
    "NGM": Market.NASDAQ,  # Nasdaq Global Market
    "NCM": Market.NASDAQ,  # Nasdaq Capital Market
    "NAS": Market.NASDAQ,
}

MARKET_CURRENCY = {
    Market.NSE: "INR",
    Market.BSE: "INR",
    Market.NYSE: "USD",
    Market.NASDAQ: "USD",
}

MARKET_TIMEZONE = {
    Market.NSE: "Asia/Kolkata",
    Market.BSE: "Asia/Kolkata",
    Market.NYSE: "America/New_York",
    Market.NASDAQ: "America/New_York",
}

# Our analysis periods -> the period strings yfinance understands.
YAHOO_PERIOD = {
    AnalysisPeriod.ONE_MONTH: "1mo",
    AnalysisPeriod.THREE_MONTHS: "3mo",
    AnalysisPeriod.SIX_MONTHS: "6mo",
    AnalysisPeriod.ONE_YEAR: "1y",
    AnalysisPeriod.TWO_YEARS: "2y",
    AnalysisPeriod.FIVE_YEARS: "5y",
}

# Approximate number of calendar days in each period (used to trim longer downloads).
PERIOD_DAYS = {
    AnalysisPeriod.ONE_MONTH: 31,
    AnalysisPeriod.THREE_MONTHS: 92,
    AnalysisPeriod.SIX_MONTHS: 183,
    AnalysisPeriod.ONE_YEAR: 366,
    AnalysisPeriod.TWO_YEARS: 731,
    AnalysisPeriod.FIVE_YEARS: 1827,
}


# Market index each stock is compared with for beta (Module 6).
BENCHMARK = {
    Market.NSE: ("^NSEI", "NIFTY 50"),
    Market.BSE: ("^NSEI", "NIFTY 50"),
    Market.NYSE: ("^GSPC", "S&P 500"),
    Market.NASDAQ: ("^GSPC", "S&P 500"),
}


def to_yahoo_symbol(ticker: str, market: Market) -> str:
    return f"{ticker.upper()}{YAHOO_SUFFIX[market]}"


def from_yahoo_symbol(symbol: str) -> str:
    """RELIANCE.NS -> RELIANCE, AAPL -> AAPL."""
    for suffix in (".NS", ".BO"):
        if symbol.upper().endswith(suffix):
            return symbol[: -len(suffix)].upper()
    return symbol.upper()


def market_from_exchange(exchange_code: str | None) -> Market | None:
    if not exchange_code:
        return None
    return YAHOO_EXCHANGE_TO_MARKET.get(exchange_code.upper())


def yahoo_quote_url(ticker: str, market: Market) -> str:
    """Public web page for the symbol, recorded as the data source."""
    return f"https://finance.yahoo.com/quote/{to_yahoo_symbol(ticker, market)}"
