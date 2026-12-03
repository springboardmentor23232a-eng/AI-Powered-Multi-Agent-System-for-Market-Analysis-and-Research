"""Peer groups for comparison.

Free data sources do not offer a reliable "competitors" list, so peers are a
small hand-picked list per industry for the most-researched stocks. A stock that
is not in any group gets no peer table (and the report says so) rather than a
list of unrelated companies.
"""

from app.models.enums import Market

PEER_GROUPS: dict[str, list[tuple[str, Market]]] = {
    "Indian IT services": [
        ("TCS", Market.NSE), ("INFY", Market.NSE), ("HCLTECH", Market.NSE),
        ("WIPRO", Market.NSE), ("TECHM", Market.NSE),
    ],
    "Indian private banks": [
        ("HDFCBANK", Market.NSE), ("ICICIBANK", Market.NSE), ("KOTAKBANK", Market.NSE),
        ("AXISBANK", Market.NSE), ("INDUSINDBK", Market.NSE),
    ],
    "Indian public sector banks": [
        ("SBIN", Market.NSE), ("BANKBARODA", Market.NSE), ("PNB", Market.NSE), ("CANBK", Market.NSE),
    ],
    "Indian oil and gas": [
        ("RELIANCE", Market.NSE), ("ONGC", Market.NSE), ("IOC", Market.NSE), ("BPCL", Market.NSE),
    ],
    "Indian FMCG": [
        ("HINDUNILVR", Market.NSE), ("ITC", Market.NSE), ("NESTLEIND", Market.NSE),
        ("BRITANNIA", Market.NSE), ("DABUR", Market.NSE),
    ],
    "Indian automobiles": [
        ("MARUTI", Market.NSE), ("M&M", Market.NSE), ("BAJAJ-AUTO", Market.NSE),
        ("EICHERMOT", Market.NSE), ("HEROMOTOCO", Market.NSE),
    ],
    "Indian pharmaceuticals": [
        ("SUNPHARMA", Market.NSE), ("DRREDDY", Market.NSE), ("CIPLA", Market.NSE), ("DIVISLAB", Market.NSE),
    ],
    "US big tech": [
        ("AAPL", Market.NASDAQ), ("MSFT", Market.NASDAQ), ("GOOGL", Market.NASDAQ),
        ("AMZN", Market.NASDAQ), ("META", Market.NASDAQ),
    ],
    "US semiconductors": [
        ("NVDA", Market.NASDAQ), ("AMD", Market.NASDAQ), ("INTC", Market.NASDAQ),
        ("AVGO", Market.NASDAQ), ("QCOM", Market.NASDAQ),
    ],
    "US banks": [
        ("JPM", Market.NYSE), ("BAC", Market.NYSE), ("WFC", Market.NYSE), ("C", Market.NYSE), ("GS", Market.NYSE),
    ],
    "US retail": [
        ("WMT", Market.NYSE), ("COST", Market.NASDAQ), ("TGT", Market.NYSE), ("HD", Market.NYSE),
    ],
}

INDIAN = {Market.NSE, Market.BSE}


def find_peer_group(ticker: str, market: Market) -> tuple[str, list[tuple[str, Market]]] | None:
    """Return (group name, members) for a stock, or None.

    A company listed on BSE is matched with the NSE group, and NYSE / Nasdaq are
    treated as one US market.
    """
    for name, members in PEER_GROUPS.items():
        for member_ticker, member_market in members:
            same_country = (member_market in INDIAN) == (market in INDIAN)
            if member_ticker == ticker and same_country:
                return name, members
    return None
