
from fastapi import APIRouter, HTTPException, Query

from services.stock_data_service import collect_stock_data
from services.stock_prediction_service import generate_stock_prediction


router = APIRouter(
    prefix="/prediction",
    tags=["Experimental Stock Prediction"]
)


SUPPORTED_MARKETS = {
    "NSI",
    "NSE",
    "BSE",
    "NMS",
    "NASDAQ",
    "NYQ",
    "NYSE"
}


@router.get("/{ticker}")
def predict_stock(
    ticker: str,
    market: str = Query(default="NSI")
):
    """
    Generate an experimental 21-trading-session forecast
    and return historical data for frontend visualization.
    """

    if not ticker or not ticker.strip():
        raise HTTPException(
            status_code=400,
            detail="Ticker symbol cannot be empty."
        )

    ticker = ticker.strip().upper()
    market = market.strip().upper()

    if market not in SUPPORTED_MARKETS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported stock exchange."
        )

    try:
        stock_data = collect_stock_data(
            ticker=ticker,
            market=market,
            period="5y"
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve historical stock data."
        )

    try:
        prediction = generate_stock_prediction(stock_data)

        # Historical closing prices for the forecast chart.
        historical_data = stock_data.get("historical_data", [])

        chart_data = [
            {
                "date": item.get("date"),
                "actual_price": item.get("close")
            }
            for item in historical_data
            if item.get("date") is not None
            and item.get("close") is not None
        ]

        prediction["historical_chart_data"] = chart_data

        prediction["analysis_period"] = "5y"

        prediction["data_source"] = (
            "Yahoo Finance (via yfinance)"
        )

        return prediction

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error)
        )

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to generate the stock prediction."
        )
