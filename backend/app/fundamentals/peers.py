"""Default peer groups by sector, used when the user doesn't pick peers.

Deliberately small and editable. Sector names follow Yahoo Finance.
"""

from app.market_data.markets import Market

US_PEERS: dict[str, list[tuple[str, Market]]] = {
    "Technology": [("AAPL", Market.NASDAQ), ("MSFT", Market.NASDAQ), ("NVDA", Market.NASDAQ), ("ORCL", Market.NYSE)],
    "Communication Services": [("GOOGL", Market.NASDAQ), ("META", Market.NASDAQ), ("NFLX", Market.NASDAQ), ("DIS", Market.NYSE)],
    "Consumer Cyclical": [("AMZN", Market.NASDAQ), ("TSLA", Market.NASDAQ), ("HD", Market.NYSE), ("NKE", Market.NYSE)],
    "Consumer Defensive": [("WMT", Market.NYSE), ("PG", Market.NYSE), ("KO", Market.NYSE), ("COST", Market.NASDAQ)],
    "Financial Services": [("JPM", Market.NYSE), ("BAC", Market.NYSE), ("WFC", Market.NYSE), ("GS", Market.NYSE)],
    "Healthcare": [("JNJ", Market.NYSE), ("PFE", Market.NYSE), ("MRK", Market.NYSE), ("ABBV", Market.NYSE)],
    "Energy": [("XOM", Market.NYSE), ("CVX", Market.NYSE), ("COP", Market.NYSE)],
    "Industrials": [("CAT", Market.NYSE), ("HON", Market.NASDAQ), ("GE", Market.NYSE), ("UPS", Market.NYSE)],
    "Basic Materials": [("LIN", Market.NYSE), ("APD", Market.NYSE), ("NEM", Market.NYSE)],
    "Utilities": [("NEE", Market.NYSE), ("DUK", Market.NYSE), ("SO", Market.NYSE)],
    "Real Estate": [("PLD", Market.NYSE), ("AMT", Market.NYSE), ("O", Market.NYSE)],
}

INDIA_PEERS: dict[str, list[str]] = {
    "Technology": ["TCS", "INFY", "HCLTECH", "WIPRO", "TECHM"],
    "Financial Services": ["HDFCBANK", "ICICIBANK", "SBIN", "KOTAKBANK", "AXISBANK"],
    "Energy": ["RELIANCE", "ONGC", "BPCL", "IOC"],
    "Consumer Defensive": ["HINDUNILVR", "ITC", "NESTLEIND", "BRITANNIA"],
    "Consumer Cyclical": ["MARUTI", "M&M", "EICHERMOT", "BAJAJ-AUTO"],
    "Healthcare": ["SUNPHARMA", "DRREDDY", "CIPLA", "DIVISLAB"],
    "Basic Materials": ["TATASTEEL", "JSWSTEEL", "HINDALCO", "ULTRACEMCO"],
    "Communication Services": ["BHARTIARTL", "IDEA"],
    "Industrials": ["LT", "SIEMENS", "ABB"],
    "Utilities": ["NTPC", "POWERGRID", "TATAPOWER"],
}


def default_peers(sector: str | None, ticker: str, market: Market, limit: int = 3) -> list[tuple[str, Market]]:
    if not sector:
        return []
    if market in (Market.NSE, Market.BSE):
        candidates = [(t, market) for t in INDIA_PEERS.get(sector, [])]
    else:
        candidates = US_PEERS.get(sector, [])
    return [(t, m) for t, m in candidates if t != ticker][:limit]
