
"""
MarketMind AI - Risk Prediction Model
Stock Universe Configuration

Initial training universe:
50 Indian stocks + 50 US stocks.
"""

INDIAN_STOCKS = [
    "RELIANCE.NS",
    "TCS.NS",
    "INFY.NS",
    "HDFCBANK.NS",
    "ICICIBANK.NS",
    "SBIN.NS",
    "LT.NS",
    "MARUTI.NS",
    "SUNPHARMA.NS",
    "BHARTIARTL.NS",
    "AXISBANK.NS",
    "KOTAKBANK.NS",
    "ITC.NS",
    "HINDUNILVR.NS",
    "TATAMOTORS.NS",
    "TATASTEEL.NS",
    "NTPC.NS",
    "POWERGRID.NS",
    "ONGC.NS",
    "COALINDIA.NS",
    "WIPRO.NS",
    "HCLTECH.NS",
    "TECHM.NS",
    "ADANIENT.NS",
    "ADANIPORTS.NS",
    "ASIANPAINT.NS",
    "BAJFINANCE.NS",
    "BAJAJFINSV.NS",
    "ULTRACEMCO.NS",
    "TITAN.NS",
    "NESTLEIND.NS",
    "GRASIM.NS",
    "JSWSTEEL.NS",
    "INDUSINDBK.NS",
    "DRREDDY.NS",
    "CIPLA.NS",
    "DIVISLAB.NS",
    "APOLLOHOSP.NS",
    "EICHERMOT.NS",
    "HEROMOTOCO.NS",
    "BRITANNIA.NS",
    "BPCL.NS",
    "IOC.NS",
    "TATACONSUM.NS",
    "SBILIFE.NS",
    "HDFCLIFE.NS",
    "BAJAJ-AUTO.NS",
    "PIDILITIND.NS",
    "DABUR.NS",
    "SHRIRAMFIN.NS",
]


US_STOCKS = [
    "AAPL",
    "MSFT",
    "GOOGL",
    "AMZN",
    "NVDA",
    "META",
    "TSLA",
    "BRK-B",
    "JPM",
    "BAC",
    "WFC",
    "GS",
    "MS",
    "C",
    "XOM",
    "CVX",
    "COP",
    "JNJ",
    "PFE",
    "MRK",
    "ABBV",
    "LLY",
    "UNH",
    "PG",
    "KO",
    "PEP",
    "WMT",
    "COST",
    "HD",
    "MCD",
    "NKE",
    "DIS",
    "NFLX",
    "ORCL",
    "CRM",
    "AMD",
    "INTC",
    "QCOM",
    "AVGO",
    "TXN",
    "CAT",
    "DE",
    "GE",
    "BA",
    "HON",
    "UPS",
    "RTX",
    "IBM",
    "CSCO",
    "ADBE",
]


def get_risk_stock_universe():
    """
    Returns all stocks with their market information.
    """

    stock_universe = []

    for ticker in INDIAN_STOCKS:
        stock_universe.append({
            "ticker": ticker,
            "market": "NSE",
            "country": "India"
        })

    for ticker in US_STOCKS:
        stock_universe.append({
            "ticker": ticker,
            "market": "USA",
            "country": "United States"
        })

    return stock_universe


if __name__ == "__main__":

    universe = get_risk_stock_universe()

    print("=" * 55)
    print("MARKETMIND AI - RISK MODEL STOCK UNIVERSE")
    print("=" * 55)

    print(f"Indian stocks: {len(INDIAN_STOCKS)}")
    print(f"US stocks: {len(US_STOCKS)}")
    print(f"Total stocks: {len(universe)}")

    print("\nStock universe validation:")

    print(
        "Unique tickers:",
        len({stock["ticker"] for stock in universe})
    )

    print("\nValidation completed.")
