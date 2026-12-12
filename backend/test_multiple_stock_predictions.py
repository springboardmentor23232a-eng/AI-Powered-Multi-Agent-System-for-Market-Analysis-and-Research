
import numpy as np

from services.stock_data_service import collect_stock_data
from services.stock_prediction_service import generate_stock_prediction


# ==========================================================
# CONFIGURATION
# ==========================================================

STOCKS = [
    {"ticker": "RELIANCE", "market": "NSI"},
    {"ticker": "TCS", "market": "NSI"},
    {"ticker": "INFY", "market": "NSI"},
    {"ticker": "HDFCBANK", "market": "NSI"},
    {"ticker": "ITC", "market": "NSI"},
]

PERIOD = "5y"

FORECAST_HORIZON = 21


# ==========================================================
# HELPER: SAFE FLOAT CONVERSION
# ==========================================================

def safe_float(value):
    """Convert a value to a finite float safely."""

    try:
        result = float(value)

        if np.isfinite(result):
            return result

        return None

    except (TypeError, ValueError, OverflowError):
        return None


# ==========================================================
# HELPER: PRINT METRICS
# ==========================================================

def print_metrics(metrics, indent="    "):
    """Print model or baseline metrics safely."""

    if not isinstance(metrics, dict) or not metrics:
        print(f"{indent}No metrics available.")
        return

    for metric, value in metrics.items():

        numeric_value = safe_float(value)

        if numeric_value is not None:
            print(f"{indent}{metric}: {numeric_value:.6f}")

        else:
            print(f"{indent}{metric}: {value}")


# ==========================================================
# HELPER: SAFE METRIC EXTRACTION
# ==========================================================

def get_metric(metrics, metric_name):
    """Return a finite metric value or None."""

    if not isinstance(metrics, dict):
        return None

    return safe_float(metrics.get(metric_name))


# ==========================================================
# HELPER: DISPLAY ONE STOCK PREDICTION
# ==========================================================

def display_prediction_summary(prediction):

    print("\nPREDICTION SUMMARY")
    print("-" * 60)

    print("Ticker:", prediction.get("ticker", "N/A"))
    print("Company:", prediction.get("company_name", "N/A"))

    print(
        "Current Price:",
        prediction.get("current_price", "N/A"),
        prediction.get("currency", "")
    )

    print(
        "Predicted Return:",
        prediction.get("predicted_return_percentage", "N/A"),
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
        "Forecast Horizon:",
        prediction.get("forecast_horizon_trading_days", "N/A"),
        "trading sessions"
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


# ==========================================================
# HELPER: DISPLAY CHART DATA
# ==========================================================

def display_chart_summary(prediction):

    historical_chart_data = prediction.get(
        "historical_chart_data",
        []
    )

    volatility_data = prediction.get(
        "historical_volatility_data",
        []
    )

    print("\nCHART DATA VALIDATION")
    print("-" * 60)

    print(
        "Historical price records:",
        len(historical_chart_data)
        if isinstance(historical_chart_data, list)
        else 0
    )

    print(
        "Historical volatility records:",
        len(volatility_data)
        if isinstance(volatility_data, list)
        else 0
    )

    if isinstance(historical_chart_data, list) and historical_chart_data:
        print("Latest historical price:", historical_chart_data[-1])

    else:
        print("WARNING: Historical price chart data unavailable.")

    if isinstance(volatility_data, list) and volatility_data:
        print("Latest volatility:", volatility_data[-1])

    else:
        print("WARNING: Historical volatility data unavailable.")


# ==========================================================
# TEST ONE STOCK
# ==========================================================

def test_single_stock(ticker, market):
    """Download data and evaluate one stock."""

    print("\n" + "=" * 75)
    print(f"TESTING STOCK: {ticker}")
    print("=" * 75)

    try:

        # --------------------------------------------------
        # STEP 1: DOWNLOAD HISTORICAL DATA
        # --------------------------------------------------

        print("\nDownloading historical stock data...")

        stock_data = collect_stock_data(
            ticker=ticker,
            market=market,
            period=PERIOD
        )

        if not isinstance(stock_data, dict):
            raise ValueError(
                "Stock data service returned an invalid response."
            )

        historical_records = stock_data.get(
            "historical_data",
            []
        )

        print(
            "Company:",
            stock_data.get("company_name", "N/A")
        )

        print(
            "Ticker:",
            stock_data.get("ticker", ticker)
        )

        print(
            "Historical records:",
            len(historical_records)
        )

        if not historical_records:
            raise ValueError(
                "No historical records available."
            )

        # --------------------------------------------------
        # STEP 2: GENERATE PREDICTION
        # --------------------------------------------------

        print("\nGenerating prediction...")

        prediction = generate_stock_prediction(stock_data)

        if not isinstance(prediction, dict):
            raise ValueError(
                "Prediction service returned an invalid response."
            )

        # --------------------------------------------------
        # STEP 3: DISPLAY PREDICTION
        # --------------------------------------------------

        display_prediction_summary(prediction)

        # --------------------------------------------------
        # STEP 4: DISPLAY CHART DATA
        # --------------------------------------------------

        display_chart_summary(prediction)

        # --------------------------------------------------
        # STEP 5: MODEL COMPARISON
        # --------------------------------------------------

        print("\nMODEL COMPARISON")
        print("-" * 60)

        model_comparison = prediction.get(
            "model_comparison",
            {}
        )

        if isinstance(model_comparison, dict) and model_comparison:

            for model_name, metrics in model_comparison.items():

                print(f"\n{model_name}:")
                print_metrics(metrics)

        else:
            print("No model comparison available.")

        # --------------------------------------------------
        # STEP 6: BASELINE COMPARISON
        # --------------------------------------------------

        print("\nBASELINE COMPARISON")
        print("-" * 60)

        baseline_comparison = prediction.get(
            "baseline_comparison",
            {}
        )

        if isinstance(baseline_comparison, dict) and baseline_comparison:

            for baseline_name, metrics in baseline_comparison.items():

                print(f"\n{baseline_name}:")
                print_metrics(metrics)

        else:
            print("No baseline comparison available.")

        # --------------------------------------------------
        # STEP 7: BACKTESTING INFORMATION
        # --------------------------------------------------

        backtesting = prediction.get(
            "backtesting",
            {}
        )

        if not isinstance(backtesting, dict):
            backtesting = {}

        print("\nBACKTESTING INFORMATION")
        print("-" * 60)

        print(
            "Test observations:",
            backtesting.get("test_samples", "N/A")
        )

        print(
            "Training observations:",
            backtesting.get("training_samples", "N/A")
        )

        print(
            "Development observations:",
            backtesting.get("development_samples", "N/A")
        )

        print(
            "Validation folds:",
            backtesting.get("validation_folds", "N/A")
        )

        print(
            "Validation block size:",
            backtesting.get("validation_block_size", "N/A")
        )

        print(
            "Final MAE:",
            backtesting.get("mae", "N/A")
        )

        print(
            "Final RMSE:",
            backtesting.get("rmse", "N/A")
        )

        # --------------------------------------------------
        # STEP 8: RETURN STRUCTURED RESULTS
        # --------------------------------------------------

        return {
            "ticker": prediction.get("ticker", ticker),

            "company_name": prediction.get(
                "company_name",
                "N/A"
            ),

            "current_price": safe_float(
                prediction.get("current_price")
            ),

            "predicted_price": safe_float(
                prediction.get("predicted_price")
            ),

            "predicted_return_percentage": safe_float(
                prediction.get("predicted_return_percentage")
            ),

            "selected_model": prediction.get(
                "selected_model"
            ),

            "model_beats_baseline": prediction.get(
                "model_beats_baseline"
            ),

            "reliability_status": prediction.get(
                "reliability_status"
            ),

            "forecast_direction": prediction.get(
                "forecast_direction"
            ),

            "model_comparison": model_comparison,

            "baseline_comparison": baseline_comparison,

            "development_model_comparison": prediction.get(
                "development_model_comparison",
                {}
            ),

            "development_baseline_comparison": prediction.get(
                "development_baseline_comparison",
                {}
            ),

            "test_samples": backtesting.get(
                "test_samples"
            ),

            "validation_folds": backtesting.get(
                "validation_folds"
            ),

            "mae": safe_float(
                backtesting.get("mae")
            ),

            "rmse": safe_float(
                backtesting.get("rmse")
            ),

            "historical_price_records": len(
                prediction.get("historical_chart_data", [])
            ),

            "historical_volatility_records": len(
                prediction.get("historical_volatility_data", [])
            ),

            "status": "Success"
        }

    except Exception as error:

        print("\nSTOCK TEST FAILED")
        print("Ticker:", ticker)
        print("Error:", str(error))

        return {
            "ticker": ticker,
            "status": "Failed",
            "error": str(error)
        }


# ==========================================================
# OVERALL: MACHINE-LEARNING MODEL COMPARISON
# ==========================================================

def display_model_comparison(results):

    print("\nMACHINE-LEARNING MODEL PERFORMANCE")
    print("-" * 100)

    print(
        f"{'Ticker':<15}"
        f"{'Model':<28}"
        f"{'MAE':<15}"
        f"{'RMSE':<15}"
        f"{'Direction %':<15}"
    )

    print("-" * 100)

    for result in results:

        model_comparison = result.get(
            "model_comparison",
            {}
        )

        if not isinstance(model_comparison, dict):
            continue

        for model_name, metrics in model_comparison.items():

            mae = get_metric(metrics, "mae")
            rmse = get_metric(metrics, "rmse")
            direction = get_metric(
                metrics,
                "directional_accuracy"
            )

            print(
                f"{result['ticker']:<15}"
                f"{model_name:<28}"
                f"{mae if mae is not None else 'N/A':<15}"
                f"{rmse if rmse is not None else 'N/A':<15}"
                f"{direction if direction is not None else 'N/A':<15}"
            )


# ==========================================================
# OVERALL: BASELINE COMPARISON
# ==========================================================

def display_baseline_comparison(results):

    print("\nBASELINE PERFORMANCE")
    print("-" * 100)

    print(
        f"{'Ticker':<15}"
        f"{'Baseline':<28}"
        f"{'MAE':<15}"
        f"{'RMSE':<15}"
        f"{'Direction %':<15}"
    )

    print("-" * 100)

    for result in results:

        baseline_comparison = result.get(
            "baseline_comparison",
            {}
        )

        if not isinstance(baseline_comparison, dict):
            continue

        for baseline_name, metrics in baseline_comparison.items():

            mae = get_metric(metrics, "mae")
            rmse = get_metric(metrics, "rmse")
            direction = get_metric(
                metrics,
                "directional_accuracy"
            )

            print(
                f"{result['ticker']:<15}"
                f"{baseline_name:<28}"
                f"{mae if mae is not None else 'N/A':<15}"
                f"{rmse if rmse is not None else 'N/A':<15}"
                f"{direction if direction is not None else 'N/A':<15}"
            )


# ==========================================================
# OVERALL: CHECK WHETHER SELECTED MODEL BEATS BASELINES
# ==========================================================

def display_baseline_wins(results):

    print("\nMODEL PERFORMANCE SUMMARY")
    print("-" * 75)

    model_wins = 0
    evaluated_stocks = 0

    for result in results:

        model_comparison = result.get(
            "model_comparison",
            {}
        )

        baseline_comparison = result.get(
            "baseline_comparison",
            {}
        )

        selected_model = result.get(
            "selected_model"
        )

        if not isinstance(model_comparison, dict):
            continue

        if not isinstance(baseline_comparison, dict):
            continue

        selected_metrics = model_comparison.get(
            selected_model
        )

        if not selected_metrics or not baseline_comparison:
            print(
                f"{result['ticker']}: Insufficient comparison data"
            )
            continue

        model_mae = get_metric(selected_metrics, "mae")
        model_rmse = get_metric(selected_metrics, "rmse")

        if model_mae is None or model_rmse is None:
            print(
                f"{result['ticker']}: Invalid model metrics"
            )
            continue

        valid_baselines = [
            metrics for metrics in baseline_comparison.values()
            if get_metric(metrics, "mae") is not None
            and get_metric(metrics, "rmse") is not None
        ]

        if not valid_baselines:
            print(
                f"{result['ticker']}: No valid baseline metrics"
            )
            continue

        beats_every_baseline = all(
            model_mae < get_metric(baseline, "mae")
            and model_rmse < get_metric(baseline, "rmse")
            for baseline in valid_baselines
        )

        evaluated_stocks += 1

        if beats_every_baseline:
            model_wins += 1

        print(
            f"{result['ticker']}: "
            f"{'Beats every baseline' if beats_every_baseline else 'Does not beat every baseline'}"
        )

    print("\nStocks where selected ML model beat every baseline:")

    print(
        f"{model_wins} / {evaluated_stocks}"
    )


# ==========================================================
# OVERALL: AVERAGE MODEL PERFORMANCE
# ==========================================================

def display_average_model_performance(results):

    print("\nAVERAGE MODEL PERFORMANCE ACROSS STOCKS")
    print("-" * 75)

    model_names = [
        "Random Forest",
        "HistGradientBoosting"
    ]

    for model_name in model_names:

        mae_values = []
        rmse_values = []
        direction_values = []

        for result in results:

            model_comparison = result.get(
                "model_comparison",
                {}
            )

            if not isinstance(model_comparison, dict):
                continue

            metrics = model_comparison.get(model_name)

            if not metrics:
                continue

            mae = get_metric(metrics, "mae")
            rmse = get_metric(metrics, "rmse")
            direction = get_metric(
                metrics,
                "directional_accuracy"
            )

            if mae is not None:
                mae_values.append(mae)

            if rmse is not None:
                rmse_values.append(rmse)

            if direction is not None:
                direction_values.append(direction)

        print(f"\n{model_name}:")

        if mae_values:
            print(
                "Average MAE:",
                round(float(np.mean(mae_values)), 6)
            )
        else:
            print("Average MAE: N/A")

        if rmse_values:
            print(
                "Average RMSE:",
                round(float(np.mean(rmse_values)), 6)
            )
        else:
            print("Average RMSE: N/A")

        if direction_values:
            print(
                "Average Directional Accuracy:",
                round(float(np.mean(direction_values)), 2),
                "%"
            )
        else:
            print("Average Directional Accuracy: N/A")


# ==========================================================
# OVERALL COMPARISON
# ==========================================================

def display_overall_comparison(results):

    successful_results = [
        result for result in results
        if result.get("status") == "Success"
    ]

    failed_results = [
        result for result in results
        if result.get("status") == "Failed"
    ]

    print("\n\n" + "=" * 100)
    print("MARKETMIND AI - OVERALL MULTI-STOCK EVALUATION")
    print("=" * 100)

    print("Total stocks:", len(results))
    print("Successful stocks:", len(successful_results))
    print("Failed stocks:", len(failed_results))

    if not successful_results:
        print("\nNo successful stock evaluations.")
        return

    # Display successful and failed stocks.

    print("\nSTOCK TEST STATUS")
    print("-" * 75)

    for result in results:

        print(
            f"{result['ticker']:<15}"
            f"{result['status']}"
        )

    # Display performance tables.

    display_model_comparison(successful_results)

    display_baseline_comparison(successful_results)

    display_baseline_wins(successful_results)

    display_average_model_performance(successful_results)

    # Display failed stocks.

    if failed_results:

        print("\nFAILED STOCK DETAILS")
        print("-" * 75)

        for result in failed_results:

            print(
                result["ticker"],
                ":",
                result.get("error", "Unknown error")
            )


# ==========================================================
# MAIN FUNCTION
# ==========================================================

def main():

    print("\n" + "=" * 100)
    print("MARKETMIND AI - MULTI-STOCK PREDICTION TEST")
    print("=" * 100)

    print("Forecast horizon:", FORECAST_HORIZON, "trading sessions")
    print("Historical period:", PERIOD)
    print("Number of stocks:", len(STOCKS))

    results = []

    # Test each stock independently.

    for stock in STOCKS:

        result = test_single_stock(
            ticker=stock["ticker"],
            market=stock["market"]
        )

        results.append(result)

    # Generate overall comparison.

    display_overall_comparison(results)

    print("\n" + "=" * 100)
    print("MULTI-STOCK TESTING COMPLETED")
    print("=" * 100)


# ==========================================================
# EXECUTION
# ==========================================================

if __name__ == "__main__":
    main()
