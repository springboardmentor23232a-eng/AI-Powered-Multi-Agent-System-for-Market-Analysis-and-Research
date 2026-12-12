
from services.stock_data_service import collect_stock_data
from services.stock_prediction_service import generate_stock_prediction


# ==========================================================
# CONFIGURATION
# ==========================================================

TICKER = "RELIANCE"
MARKET = "NSI"
PERIOD = "5y"

EXPECTED_FORECAST_PATH_HORIZON = 100


# ==========================================================
# HELPER: PRINT METRICS SAFELY
# ==========================================================

def print_metrics(metrics):
    """Display model or baseline metrics safely."""

    if not isinstance(metrics, dict) or not metrics:
        print("No metrics available.")
        return

    for metric, value in metrics.items():

        if isinstance(value, (int, float)) and not isinstance(value, bool):
            print(f"  {metric}: {value:.6f}")

        else:
            print(f"  {metric}: {value}")


# ==========================================================
# HELPER: PRINT CHART DATA SUMMARY
# ==========================================================

def print_chart_summary(chart_data, chart_name):
    """Display chart data count and sample records."""

    print(f"\n{chart_name}")
    print("-" * 60)

    if not isinstance(chart_data, list) or not chart_data:
        print("WARNING: No chart data available.")
        return

    print("Total records:", len(chart_data))
    print("First record:", chart_data[0])
    print("Last record:", chart_data[-1])

    print("\nLast 5 records:")

    for item in chart_data[-5:]:
        print(item)


# ==========================================================
# HELPER: VALIDATE PREDICTION RESPONSE
# ==========================================================

def validate_prediction(prediction):
    """Check whether important prediction fields are available."""

    required_fields = [
        "ticker",
        "current_price",
        "predicted_price",
        "predicted_return_percentage",
        "forecast_horizon_trading_days",
        "selected_model",
        "historical_chart_data",
        "historical_volatility_data",
    ]

    missing_fields = [
        field
        for field in required_fields
        if field not in prediction
    ]

    if missing_fields:

        print("\nWARNING: Missing prediction fields:")

        for field in missing_fields:
            print(" -", field)

        return False

    print("\nPrediction response validation: PASSED")

    return True


# ==========================================================
# HELPER: VALIDATE 100-SESSION FORECAST PATH
# ==========================================================

def validate_forecast_path(prediction):
    """
    Validate the complete 100-session future forecast path.
    """

    print("\n========== FORECAST PATH TEST ==========")
    print("-" * 60)

    future_predictions = prediction.get(
        "future_predictions",
        []
    )

    forecast_horizon = prediction.get(
        "forecast_path_horizon_trading_days"
    )

    print("Forecast horizon:", forecast_horizon)

    print(
        "Number of future predictions:",
        len(future_predictions)
        if isinstance(future_predictions, list)
        else "Invalid data type"
    )

    if not isinstance(future_predictions, list):
        raise AssertionError(
            "future_predictions must be a list."
        )

    print(
        "First forecast:",
        future_predictions[0] if future_predictions else None
    )

    print(
        "Last forecast:",
        future_predictions[-1] if future_predictions else None
    )

    # ------------------------------------------------------
    # CHECK 1: FORECAST HORIZON
    # ------------------------------------------------------

    assert forecast_horizon == EXPECTED_FORECAST_PATH_HORIZON, (
        f"Expected forecast horizon "
        f"{EXPECTED_FORECAST_PATH_HORIZON}, "
        f"got {forecast_horizon}"
    )

    # ------------------------------------------------------
    # CHECK 2: NUMBER OF FORECAST RECORDS
    # ------------------------------------------------------

    assert len(future_predictions) == EXPECTED_FORECAST_PATH_HORIZON, (
        f"Expected {EXPECTED_FORECAST_PATH_HORIZON} future predictions, "
        f"got {len(future_predictions)}"
    )

    # ------------------------------------------------------
    # CHECK 3: FIRST AND LAST SESSION
    # ------------------------------------------------------

    assert future_predictions[0].get("session") == 1, (
        "First forecast session must be 1."
    )

    assert future_predictions[-1].get("session") == 100, (
        "Last forecast session must be 100."
    )

    # ------------------------------------------------------
    # CHECK 4: SEQUENTIAL SESSION NUMBERS
    # ------------------------------------------------------

    sessions = [
        item.get("session")
        for item in future_predictions
    ]

    expected_sessions = list(
        range(1, EXPECTED_FORECAST_PATH_HORIZON + 1)
    )

    assert sessions == expected_sessions, (
        "Forecast sessions must be sequential from 1 to 100."
    )

    # ------------------------------------------------------
    # CHECK 5: VALID FORECAST RECORDS
    # ------------------------------------------------------

    for index, item in enumerate(future_predictions, start=1):

        assert isinstance(item, dict), (
            f"Forecast record {index} must be a dictionary."
        )

        predicted_price = item.get("predicted_price")

        predicted_return = item.get(
            "predicted_return_percentage"
        )

        assert isinstance(predicted_price, (int, float)), (
            f"Forecast {index} has an invalid predicted price."
        )

        assert predicted_price > 0, (
            f"Forecast {index} has a non-positive predicted price."
        )

        assert isinstance(predicted_return, (int, float)), (
            f"Forecast {index} has an invalid predicted return."
        )

        assert item.get("date"), (
            f"Forecast {index} is missing its date."
        )

    print("\nAll forecast records are valid.")

    print("Sequential sessions: PASSED")
    print("Positive predicted prices: PASSED")
    print("Valid forecast returns: PASSED")
    print("Valid forecast dates: PASSED")

    print("\nForecast path test passed!")


# ==========================================================
# MAIN TEST FUNCTION
# ==========================================================

def main():

    ticker = TICKER
    market = MARKET
    period = PERIOD

    try:

        # --------------------------------------------------
        # STEP 1: DOWNLOAD HISTORICAL STOCK DATA
        # --------------------------------------------------

        print("\nDownloading historical stock data...")

        stock_data = collect_stock_data(
            ticker=ticker,
            market=market,
            period=period
        )

        if not isinstance(stock_data, dict):
            raise ValueError(
                "Stock data service returned an invalid response."
            )

        print("Historical data downloaded successfully.")

        historical_records = stock_data.get(
            "historical_data",
            []
        )

        print("Historical records:", len(historical_records))

        if not historical_records:
            raise ValueError(
                "No historical stock records were downloaded."
            )

        # --------------------------------------------------
        # STEP 2: GENERATE STOCK PREDICTION
        # --------------------------------------------------

        print("\nGenerating stock prediction...")

        prediction = generate_stock_prediction(stock_data)

        if not isinstance(prediction, dict):
            raise ValueError(
                "Prediction service returned an invalid result."
            )

        # --------------------------------------------------
        # STEP 3: VALIDATE RESPONSE
        # --------------------------------------------------

        validate_prediction(prediction)

        # --------------------------------------------------
        # STEP 4: HISTORICAL PRICE CHART DATA
        # --------------------------------------------------

        historical_chart_data = prediction.get(
            "historical_chart_data",
            []
        )

        print_chart_summary(
            historical_chart_data,
            "HISTORICAL PRICE CHART DATA"
        )

        # --------------------------------------------------
        # STEP 5: HISTORICAL VOLATILITY DATA
        # --------------------------------------------------

        volatility_data = prediction.get(
            "historical_volatility_data",
            []
        )

        print_chart_summary(
            volatility_data,
            "HISTORICAL VOLATILITY DATA"
        )

        # --------------------------------------------------
        # STEP 6: 100-SESSION FORECAST PATH TEST
        # --------------------------------------------------

        validate_forecast_path(prediction)

        # --------------------------------------------------
        # STEP 7: PREDICTION REPORT
        # --------------------------------------------------

        print("\n" + "=" * 60)
        print("STOCK PREDICTION REPORT")
        print("=" * 60)

        print("Ticker:", prediction.get("ticker", "N/A"))

        print("Company:", prediction.get("company_name", "N/A"))

        print(
            "Current Price:",
            prediction.get("current_price", "N/A"),
            prediction.get("currency", "")
        )

        print(
            "Forecast Horizon:",
            prediction.get(
                "forecast_horizon_trading_days",
                "N/A"
            ),
            "trading sessions"
        )

        print(
            "Forecast Path Horizon:",
            prediction.get(
                "forecast_path_horizon_trading_days",
                "N/A"
            ),
            "trading sessions"
        )

        print(
            "Predicted Return:",
            prediction.get(
                "predicted_return_percentage",
                "N/A"
            ),
            "%"
        )

        print(
            "Predicted Price:",
            prediction.get("predicted_price", "N/A")
        )

        print(
            "Estimated Lower Price:",
            prediction.get("estimated_lower_price", "N/A")
        )

        print(
            "Estimated Upper Price:",
            prediction.get("estimated_upper_price", "N/A")
        )

        print(
            "Forecast Direction:",
            prediction.get("forecast_direction", "N/A")
        )

        print(
            "Selected Model:",
            prediction.get("selected_model", "N/A")
        )

        print(
            "Model Beats Baseline:",
            prediction.get("model_beats_baseline", "N/A")
        )

        print(
            "Reliability Status:",
            prediction.get("reliability_status", "N/A")
        )

        # --------------------------------------------------
        # STEP 8: MODEL COMPARISON
        # --------------------------------------------------

        print("\nMODEL COMPARISON")
        print("-" * 60)

        model_comparison = prediction.get(
            "model_comparison",
            {}
        )

        if model_comparison:

            for model_name, metrics in model_comparison.items():

                print(f"\n{model_name}:")
                print_metrics(metrics)

        else:
            print("No model comparison data available.")

        # --------------------------------------------------
        # STEP 9: BACKTESTING RESULTS
        # --------------------------------------------------

        print("\nBACKTESTING RESULTS")
        print("-" * 60)

        backtesting = prediction.get(
            "backtesting",
            {}
        )

        if backtesting:

            for key, value in backtesting.items():

                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    print(f"{key}: {value:.6f}")

                else:
                    print(f"{key}: {value}")

        else:
            print("No backtesting results available.")

        # --------------------------------------------------
        # STEP 10: BASELINE COMPARISON
        # --------------------------------------------------

        print("\nBASELINE COMPARISON")
        print("-" * 60)

        baseline_comparison = prediction.get(
            "baseline_comparison",
            {}
        )

        if baseline_comparison:

            for baseline_name, metrics in baseline_comparison.items():

                print(f"\n{baseline_name}:")
                print_metrics(metrics)

        else:
            print("No baseline comparison data available.")

        # --------------------------------------------------
        # STEP 11: DEVELOPMENT MODEL COMPARISON
        # --------------------------------------------------

        print("\nDEVELOPMENT MODEL COMPARISON")
        print("-" * 60)

        development_comparison = prediction.get(
            "development_model_comparison",
            {}
        )

        if development_comparison:

            for model_name, metrics in development_comparison.items():

                print(f"\n{model_name}:")
                print_metrics(metrics)

        else:
            print("No development comparison available.")

        # --------------------------------------------------
        # STEP 12: DEVELOPMENT BASELINE COMPARISON
        # --------------------------------------------------

        print("\nDEVELOPMENT BASELINE COMPARISON")
        print("-" * 60)

        development_baselines = prediction.get(
            "development_baseline_comparison",
            {}
        )

        if development_baselines:

            for baseline_name, metrics in development_baselines.items():

                print(f"\n{baseline_name}:")
                print_metrics(metrics)

        else:
            print("No development baseline data available.")

        # --------------------------------------------------
        # STEP 13: UNCERTAINTY ANALYSIS
        # --------------------------------------------------

        print("\nUNCERTAINTY ANALYSIS")
        print("-" * 60)

        uncertainty = prediction.get(
            "uncertainty",
            {}
        )

        if uncertainty:

            print(
                "Method:",
                uncertainty.get("method", "N/A")
            )

            print(
                "Estimated Return Error:",
                uncertainty.get(
                    "estimated_return_error_percentage",
                    "N/A"
                ),
                "%"
            )

            print(
                "Interpretation:",
                uncertainty.get(
                    "interpretation",
                    "N/A"
                )
            )

        else:
            print("No uncertainty information available.")

        # --------------------------------------------------
        # STEP 14: DISCLAIMER
        # --------------------------------------------------

        print("\nDISCLAIMER")
        print("-" * 60)

        print(
            prediction.get(
                "disclaimer",
                "Forecasts are experimental and are not guaranteed."
            )
        )

        # --------------------------------------------------
        # STEP 15: FINAL RESULT
        # --------------------------------------------------

        print("\n" + "=" * 60)
        print("PREDICTION TEST COMPLETED SUCCESSFULLY")
        print("=" * 60)

    except Exception as error:

        print("\nPREDICTION TEST FAILED")
        print("Error:", str(error))

        raise


# ==========================================================
# EXECUTION
# ==========================================================

if __name__ == "__main__":
    main()
