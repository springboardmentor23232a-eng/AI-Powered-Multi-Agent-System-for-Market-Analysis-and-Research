
import yfinance as yf


def collect_stock_data(ticker: str, market: str, period: str):
    """
    Collect historical stock market data for research
    using Yahoo Finance.
    """

    # Step 1: Validate input
    if not ticker or not ticker.strip():
        raise ValueError("Ticker symbol cannot be empty.")

    if not market or not market.strip():
        raise ValueError("Stock exchange cannot be empty.")

    if not period or not period.strip():
        raise ValueError("Analysis period cannot be empty.")

    ticker = ticker.strip().upper()
    market = market.strip().upper()
    period = period.strip().lower()

    # Step 2: Validate supported analysis periods
    allowed_periods = {"1mo", "3mo", "6mo", "1y", "5y"}

    if period not in allowed_periods:
        raise ValueError(
            f"Unsupported analysis period: {period}. "
            f"Choose from {sorted(allowed_periods)}."
        )

    # Step 3: Handle different stock exchanges

    if market in ["NSI", "NSE"]:

        # NIFTY 50 is an index and must not receive .NS
        if ticker != "^NSEI" and not ticker.endswith(".NS"):
            ticker += ".NS"

    elif market == "BSE":

        if not ticker.endswith(".BO"):
            ticker += ".BO"

    elif market in ["NMS", "NASDAQ", "NYQ", "NYSE"]:

        # US stocks do not require an exchange suffix
        pass

    else:
        raise ValueError(
            f"Unsupported stock exchange: {market}."
        )

    # Step 4: Fetch stock data from Yahoo Finance
    try:

        stock = yf.Ticker(ticker)

        history = stock.history(
            period=period,
            interval="1d"
        )

    except Exception as error:

        raise ValueError(
            f"Unable to retrieve market data for {ticker}. "
            f"Yahoo Finance error: {str(error)}"
        ) from error

    # Step 5: Validate historical data
    if history is None or history.empty:
        raise ValueError(
            f"Invalid ticker or no market data available for "
            f"{ticker}. Please verify the ticker symbol and "
            f"selected market."
        )

    if "Close" not in history.columns:
        raise ValueError(
            f"Closing price data is unavailable for {ticker}."
        )

    history = history.dropna(subset=["Close"])

    if history.empty:
        raise ValueError(
            f"No valid closing prices available for {ticker}."
        )

    # Step 6: Collect company information
    try:
        stock_info = stock.info or {}

    except Exception:
        stock_info = {}

    # Step 7: Calculate current market information
    latest_price = float(history["Close"].iloc[-1])

    previous_close = (
        float(history["Close"].iloc[-2])
        if len(history) >= 2 else None
    )

    percentage_change = None

    if previous_close is not None and previous_close != 0:

        percentage_change = (
            (latest_price - previous_close) / previous_close
        ) * 100

    # Step 8: Prepare historical OHLCV data
    historical_data = []

    for date, row in history.iterrows():

        historical_data.append({
            "date": date.strftime("%Y-%m-%d"),

            "open": (
                round(float(row["Open"]), 2)
                if row.get("Open") is not None else None
            ),

            "high": (
                round(float(row["High"]), 2)
                if row.get("High") is not None else None
            ),

            "low": (
                round(float(row["Low"]), 2)
                if row.get("Low") is not None else None
            ),

            "close": round(float(row["Close"]), 2),

            "volume": (
                int(row["Volume"])
                if row.get("Volume") is not None else None
            )
        })

    # Step 9: Return stock market data
    return {
        "ticker": ticker,

        "company_name": stock_info.get(
            "longName",
            ticker
        ),

        "currency": stock_info.get("currency"),

        "current_price": round(latest_price, 2),

        "previous_close": (
            round(previous_close, 2)
            if previous_close is not None else None
        ),

        "percentage_change": (
            round(percentage_change, 2)
            if percentage_change is not None else None
        ),

        "historical_data": historical_data
    }
