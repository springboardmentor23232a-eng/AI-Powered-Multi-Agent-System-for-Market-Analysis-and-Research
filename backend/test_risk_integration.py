
from services.stock_data_service import collect_benchmark_data
from services.risk_analysis_service import analyze_risk


# =====================================================
# STEP 1: RETRIEVE BENCHMARK DATA
# =====================================================

print("\n========== BENCHMARK DATA RETRIEVAL ==========")

benchmark = collect_benchmark_data(
    market="NSI",
    period="1y"
)

benchmark_data = benchmark["historical_data"]

print("Benchmark:", benchmark.get("benchmark_ticker"))
print("Benchmark records:", len(benchmark_data))


# =====================================================
# STEP 2: GENERATE SAMPLE STOCK OHLCV DATA
# =====================================================

historical_data = []

for i, row in enumerate(benchmark_data):

    close = row["close"] * (
        1 + 0.001 * ((i % 5) - 2)
    )

    historical_data.append({

        "date": row["date"],

        "open": close,

        "high": close * 1.01,

        "low": close * 0.99,

        "close": close,

        "volume": 100000

    })


closing_prices = [
    row["close"]
    for row in historical_data
]

print("Stock records:", len(historical_data))


# =====================================================
# STEP 3: EXECUTE COMPLETE RISK ANALYSIS
# =====================================================

print("\n========== RUNNING COMPLETE RISK ANALYSIS ==========")

result = analyze_risk(

    combined_report={},

    closing_prices=closing_prices,

    sector="Information Technology",

    historical_data=historical_data,

    market="NSI",

    analysis_period="1y"

)


# =====================================================
# STEP 4: VALIDATE FINAL RESULT
# =====================================================

if not isinstance(result, dict):

    raise ValueError(
        "Risk Analysis returned an invalid result."
    )

analyses = result.get("analyses", {})

summary = result.get("summary", {})

print("\n========== RISK ANALYSIS SUMMARY ==========")

print(
    "Overall status:",
    result.get("analysis_status")
)

print(
    "Risk report available:",
    result.get("risk_analysis_available")
)

print(
    "Total components:",
    summary.get("total_components")
)

print(
    "Successful components:",
    summary.get("successful_components")
)

print(
    "Failed components:",
    summary.get("failed_components")
)

print(
    "Warning components:",
    summary.get("warning_components")
)

print(
    "Unavailable components:",
    summary.get("unavailable_components")
)


# =====================================================
# STEP 5: HISTORICAL VOLATILITY RESULTS
# =====================================================

print("\n========== HISTORICAL VOLATILITY ==========")

volatility = analyses.get(
    "historical_volatility",
    {}
)

print(
    "Analysis status:",
    volatility.get("analysis_status")
)

print(
    "Annualized volatility:",
    volatility.get("annualized_volatility")
)

print(
    "Daily volatility:",
    volatility.get("daily_volatility")
)

print(
    "Beta:",
    volatility.get("beta")
)

print(
    "Beta status:",
    volatility.get("beta_status")
)

print(
    "Risk classification:",
    volatility.get("risk_classification")
)


# =====================================================
# STEP 6: VOLATILITY WINDOWS
# =====================================================

print("\n========== VOLATILITY WINDOWS ==========")

windows = volatility.get(
    "volatility_windows",
    {}
)

for window_name, window_result in windows.items():

    print(f"\n{window_name}:")

    print(
        "Status:",
        window_result.get("status")
    )

    print(
        "Observations:",
        window_result.get("observations")
    )

    print(
        "Annualized volatility:",
        window_result.get("annualized_volatility")
    )


# =====================================================
# STEP 7: BENCHMARK INFORMATION
# =====================================================

print("\n========== BENCHMARK INFORMATION ==========")

benchmark_info = volatility.get(
    "benchmark",
    {}
)

print(
    "Benchmark available:",
    benchmark_info.get("benchmark_available")
)

print(
    "Benchmark ticker:",
    benchmark_info.get("benchmark_ticker")
)

print(
    "Matched trading days:",
    benchmark_info.get("matched_trading_days")
)

print(
    "Beta available:",
    benchmark_info.get("beta_available")
)


# =====================================================
# STEP 8: OTHER RISK COMPONENTS
# =====================================================

print("\n========== ALL RISK COMPONENTS ==========")

for name, component in analyses.items():

    print(f"\n{name.upper()}")

    if isinstance(component, dict):

        print(
            "Status:",
            component.get("analysis_status")
        )

        if component.get("message"):

            print(
                "Message:",
                component.get("message")
            )

        if component.get("error"):

            print(
                "Error:",
                component.get("error")
            )


# =====================================================
# STEP 9: FAILED COMPONENT DETAILS
# =====================================================

print("\n========== FAILED COMPONENT DETAILS ==========")

failed_names = summary.get(
    "failed_analysis_names",
    []
)

if failed_names:

    for name in failed_names:

        print(f"\nFAILED COMPONENT: {name.upper()}")

        print(
            analyses.get(name)
        )

else:

    print("No failed components.")


# =====================================================
# STEP 10: FINAL TEST RESULT
# =====================================================

print("\n========== FINAL TEST RESULT ==========")

if (
    volatility.get("analysis_status") == "completed"
    and volatility.get("beta_status") == "success"
):

    print(
        "PASS: Historical Volatility and Beta "
        "integration working."
    )

else:

    print(
        "CHECK: Historical Volatility or Beta "
        "integration requires investigation."
    )


print("\n========== TEST COMPLETED ==========")
