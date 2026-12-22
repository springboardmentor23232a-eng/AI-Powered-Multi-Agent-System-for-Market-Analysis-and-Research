
from services.stock_data_service import collect_stock_data

from services.ml_volatility_forecast_service import (
    predict_ml_volatility
)


def main():

    ticker = "TCS"
    market = "NSI"
    period = "5y"

    print("=" * 65)
    print("MARKETMIND AI - ML VOLATILITY FORECAST TEST")
    print("=" * 65)

    print(f"\nCollecting historical data for {ticker}...")

    stock_data = collect_stock_data(
        ticker=ticker,
        market=market,
        period=period
    )

    historical_data = stock_data["historical_data"]

    print(
        f"Historical observations: {len(historical_data)}"
    )

    print("\nGenerating volatility forecast...")

    result = predict_ml_volatility(
        historical_data
    )

    print("\n" + "=" * 65)
    print("VOLATILITY FORECAST RESULT")
    print("=" * 65)

    for key, value in result.items():

        print(f"\n{key}: {value}")

    print("\n" + "=" * 65)

    if result.get("analysis_available"):

        print("TEST STATUS: SUCCESS")

    else:

        print("TEST STATUS: UNAVAILABLE")

    print("=" * 65)


if __name__ == "__main__":
    main()
