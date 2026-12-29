import logging
import re
from typing import Any, Dict, List, Optional
import yfinance as yf
from app.schemas.stocks import StockSearchResult

logger = logging.getLogger("fincrew.stock_search")

# Curated catalog synchronized with FinCrew's predefined US & Indian equities
CURATED_STOCKS: List[Dict[str, Any]] = [
    # US Market
    {"ticker": "AAPL", "name": "Apple Inc.", "aliases": ["AAPL", "APPLE"], "market": "US", "currency": "USD", "exchange": "NASDAQ", "sector": "Technology"},
    {"ticker": "MSFT", "name": "Microsoft Corporation", "aliases": ["MSFT", "MICROSOFT"], "market": "US", "currency": "USD", "exchange": "NASDAQ", "sector": "Technology"},
    {"ticker": "NVDA", "name": "NVIDIA Corporation", "aliases": ["NVDA", "NVIDIA"], "market": "US", "currency": "USD", "exchange": "NASDAQ", "sector": "Technology"},
    {"ticker": "GOOGL", "name": "Alphabet Inc.", "aliases": ["GOOGL", "GOOG", "GOOGLE", "ALPHABET"], "market": "US", "currency": "USD", "exchange": "NASDAQ", "sector": "Communication Services"},
    {"ticker": "AMZN", "name": "Amazon.com, Inc.", "aliases": ["AMZN", "AMAZON"], "market": "US", "currency": "USD", "exchange": "NASDAQ", "sector": "Consumer Discretionary"},
    {"ticker": "TSLA", "name": "Tesla, Inc.", "aliases": ["TSLA", "TESLA"], "market": "US", "currency": "USD", "exchange": "NASDAQ", "sector": "Consumer Discretionary"},
    {"ticker": "META", "name": "Meta Platforms, Inc.", "aliases": ["META", "META PLATFORMS", "FACEBOOK", "FB"], "market": "US", "currency": "USD", "exchange": "NASDAQ", "sector": "Communication Services"},
    {"ticker": "AVGO", "name": "Broadcom Inc.", "aliases": ["AVGO", "BROADCOM"], "market": "US", "currency": "USD", "exchange": "NASDAQ", "sector": "Technology"},
    {"ticker": "BRK-B", "name": "Berkshire Hathaway Inc.", "aliases": ["BRK-B", "BRK.B", "BERKSHIRE", "BERKSHIRE HATHAWAY"], "market": "US", "currency": "USD", "exchange": "NYSE", "sector": "Financial Services"},
    {"ticker": "JPM", "name": "JPMorgan Chase & Co.", "aliases": ["JPM", "JPMORGAN", "JP MORGAN", "CHASE"], "market": "US", "currency": "USD", "exchange": "NYSE", "sector": "Financial Services"},
    # Indian Market (NSE)
    {"ticker": "RELIANCE.NS", "name": "Reliance Industries", "aliases": ["RELIANCE", "RELIANCE.NS", "RIL"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Energy"},
    {"ticker": "TCS.NS", "name": "Tata Consultancy Services", "aliases": ["TCS", "TCS.NS", "TATA CONSULTANCY"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Technology"},
    {"ticker": "INFY.NS", "name": "Infosys", "aliases": ["INFY", "INFY.NS", "INFOSYS"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Technology"},
    {"ticker": "HDFCBANK.NS", "name": "HDFC Bank", "aliases": ["HDFCBANK", "HDFCBANK.NS", "HDFC", "HDFC BANK"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Financial Services"},
    {"ticker": "ICICIBANK.NS", "name": "ICICI Bank", "aliases": ["ICICIBANK", "ICICIBANK.NS", "ICICI", "ICICI BANK"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Financial Services"},
    {"ticker": "WIPRO.NS", "name": "Wipro", "aliases": ["WIPRO", "WIPRO.NS"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Technology"},
    {"ticker": "TATAMOTORS.NS", "name": "Tata Motors", "aliases": ["TATAMOTORS", "TATAMOTORS.NS", "TATA MOTORS", "TMCV"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Automotive"},
    {"ticker": "ETERNAL.NS", "name": "Eternal (formerly Zomato)", "aliases": ["ZOMATO", "ETERNAL", "ETERNAL.NS", "ZOMATO / ETERNAL"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Consumer Cyclical"},
    {"ticker": "SBIN.NS", "name": "State Bank of India", "aliases": ["SBI", "SBIN", "SBIN.NS", "STATE BANK OF INDIA"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Financial Services"},
    {"ticker": "ITC.NS", "name": "ITC", "aliases": ["ITC", "ITC.NS"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Consumer Defensive"},
    {"ticker": "AXISBANK.NS", "name": "Axis Bank", "aliases": ["AXISBANK", "AXISBANK.NS", "AXIS", "AXIS BANK"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Financial Services"},
    {"ticker": "KOTAKBANK.NS", "name": "Kotak Mahindra Bank", "aliases": ["KOTAKBANK", "KOTAKBANK.NS", "KOTAK", "KOTAK BANK", "KOTAK MAHINDRA"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Financial Services"},
    {"ticker": "BAJFINANCE.NS", "name": "Bajaj Finance", "aliases": ["BAJFINANCE", "BAJFINANCE.NS", "BAJAJ FINANCE", "BAJAJ"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Financial Services"},
    {"ticker": "LT.NS", "name": "Larsen & Toubro", "aliases": ["LT", "LT.NS", "LARSEN", "LARSEN & TOUBRO", "L&T"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Industrials"},
    {"ticker": "MARUTI.NS", "name": "Maruti Suzuki", "aliases": ["MARUTI", "MARUTI.NS", "MARUTI SUZUKI"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Consumer Cyclical"},
    {"ticker": "SUNPHARMA.NS", "name": "Sun Pharmaceutical", "aliases": ["SUNPHARMA", "SUNPHARMA.NS", "SUN PHARMA", "SUN PHARMACEUTICAL"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Healthcare"},
    {"ticker": "TITAN.NS", "name": "Titan Company", "aliases": ["TITAN", "TITAN.NS", "TITAN COMPANY"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Consumer Cyclical"},
    {"ticker": "HINDUNILVR.NS", "name": "Hindustan Unilever", "aliases": ["HINDUNILVR", "HINDUNILVR.NS", "HUL", "HINDUSTAN UNILEVER"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Consumer Defensive"},
    {"ticker": "BHARTIARTL.NS", "name": "Bharti Airtel", "aliases": ["BHARTIARTL", "BHARTIARTL.NS", "AIRTEL", "BHARTI AIRTEL"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Communication Services"},
    {"ticker": "ASIANPAINT.NS", "name": "Asian Paints", "aliases": ["ASIANPAINT", "ASIANPAINT.NS", "ASIAN PAINTS"], "market": "IN", "currency": "INR", "exchange": "NSE", "sector": "Basic Materials"},
]

CURATED_BY_TICKER: Dict[str, Dict[str, Any]] = {item["ticker"]: item for item in CURATED_STOCKS}

INDIAN_EXCHANGES = {"NSI", "NSE", "BSE", "BOM"}
US_EXCHANGES = {"NMS", "NYQ", "NGM", "NCM", "ASE", "PCX", "BTS", "NAS", "NYSE", "NASDAQ"}


def get_curated_stock_metadata(ticker: str) -> Optional[Dict[str, Any]]:
    """Returns curated metadata if ticker is in FinCrew's built-in catalog."""
    if not ticker:
        return None
    return CURATED_BY_TICKER.get(ticker.strip().upper())


def _infer_market_and_currency(symbol: str, exchange: Optional[str]) -> Optional[tuple[str, str, str]]:
    """
    Infers (market, currency, normalized_exchange) for a Yahoo Finance quote.
    Returns None for unsupported non-US/non-Indian foreign exchanges unless explicitly .NS/.BO.
    """
    sym = symbol.upper()
    exch = (exchange or "").upper()

    if sym.endswith(".NS") or exch in ("NSI", "NSE"):
        return ("IN", "INR", "NSE")
    if sym.endswith(".BO") or exch in ("BSE", "BOM"):
        return ("IN", "INR", "BSE")
    if "." not in sym and (exch in US_EXCHANGES or not exch):
        return ("US", "USD", exch or "US")
    # Support US share classes like BRK.B / BF.B on US exchanges
    if exch in US_EXCHANGES:
        return ("US", "USD", exch)
    return None


def search_stocks(
    query: str,
    market: str = "ALL",
    limit: int = 12,
) -> List[StockSearchResult]:
    """
    Searches equities by company name or ticker symbol across US and Indian markets.
    Prioritizes curated FinCrew equities, then augments via Yahoo Finance Search API.
    Handles invalid queries or network errors gracefully without raising 500s.
    """
    clean_q = (query or "").strip()
    target_market = (market or "ALL").strip().upper()
    if target_market not in ("ALL", "US", "IN"):
        target_market = "ALL"

    # 1. Match curated catalog
    q_lower = clean_q.lower()
    results_map: Dict[str, StockSearchResult] = {}

    for item in CURATED_STOCKS:
        if target_market != "ALL" and item["market"] != target_market:
            continue

        if not q_lower or (
            q_lower in item["ticker"].lower()
            or q_lower in item["name"].lower()
            or any(q_lower in alias.lower() for alias in item["aliases"])
        ):
            results_map[item["ticker"]] = StockSearchResult(
                ticker=item["ticker"],
                name=item["name"],
                market=item["market"],
                currency=item["currency"],
                exchange=item["exchange"],
                sector=item["sector"],
                is_curated=True,
            )

    if not clean_q or len(clean_q) < 2:
        return list(results_map.values())[:limit]

    # 2. Live Yahoo Finance search augmentation (no paid API)
    try:
        search_query = clean_q
        if target_market == "IN" and not clean_q.upper().endswith((".NS", ".BO")):
            # Query Yahoo Finance directly; also run raw query so Indian stocks show up
            search_query = clean_q

        yf_search = yf.Search(search_query, max_results=max(limit, 15))
        quotes = getattr(yf_search, "quotes", None) or []

        for q in quotes:
            if not isinstance(q, dict):
                continue

            quote_type = (q.get("quoteType") or "").upper()
            if quote_type and quote_type not in ("EQUITY", "ETF"):
                continue

            symbol = (q.get("symbol") or "").strip().upper()
            if not symbol or not re.match(r"^[A-Z0-9.\-]{1,30}$", symbol):
                continue

            # Map Yahoo's TMCV.NS back cleanly if user searched Tata Motors
            if symbol == "TMCV.NS" and "TATAMOTORS.NS" in results_map:
                continue

            if symbol in results_map:
                continue

            inferred = _infer_market_and_currency(symbol, q.get("exchange"))
            if not inferred:
                continue

            inferred_market, inferred_currency, norm_exchange = inferred
            if target_market != "ALL" and inferred_market != target_market:
                continue

            company_name = (
                q.get("longname")
                or q.get("shortname")
                or symbol
            )
            results_map[symbol] = StockSearchResult(
                ticker=symbol,
                name=str(company_name).strip(),
                market=inferred_market,
                currency=inferred_currency,
                exchange=norm_exchange,
                sector=q.get("sectorDisp") or q.get("sector"),
                is_curated=False,
            )
    except Exception as exc:
        logger.warning("Yahoo Finance live stock search failed for '%s': %s", clean_q, exc)

    return list(results_map.values())[:limit]
