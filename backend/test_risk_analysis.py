
"""
Integration Test - MarketMind AI Risk Analysis Agent

Tests all seven components:
1. Historical Volatility
2. Maximum Drawdown
3. Financial Risk Analysis
4. Sector Risk Analysis
5. Agent Conflict Detection
6. Data Quality Analysis
7. Alternative Scenario Analysis
"""

from services.risk_analysis_service import analyze_risk


# =========================================================
# 1. SAMPLE HISTORICAL CLOSING PRICES
# =========================================================

closing_prices = [
    1000, 1020, 1010, 1040, 1030,
    1060, 1050, 1080, 1070, 1100,
    1090, 1110, 1080, 1050, 1020,
    1000, 980, 960, 990, 1010,
    1030, 1050, 1040, 1070, 1090,
    1120, 1100, 1130, 1150, 1170
]


# =========================================================
# 2. SAMPLE COMBINED RESEARCH REPORT
# =========================================================

combined_report = {

    # -----------------------------------------------------
    # TECHNICAL ANALYSIS
    # -----------------------------------------------------

    "technical_analysis_data": {
        "ticker": "RELIANCE.NS",
        "current_price": 1170,
        "trend": "bullish",
        "risk_level": "medium",
        "signal": "buy",
        "rsi_14": 58.5,
        "sma_20": 1080,
        "total_records": 30,
        "bullish_conditions": 5,
        "bearish_conditions": 2
    },

    # -----------------------------------------------------
    # FUNDAMENTAL ANALYSIS
    # -----------------------------------------------------

    "fundamental_analysis": {

        "revenue_analysis": [
            {
                "year": 2024,
                "revenue": 900000
            },
            {
                "year": 2025,
                "revenue": 950000
            }
        ],

        "profitability_analysis": [
            {
                "year": 2024,
                "net_income": 80000,
                "net_profit_margin": 8.5
            },
            {
                "year": 2025,
                "net_income": 90000,
                "net_profit_margin": 9.2
            }
        ],

        "financial_stability": [
            {
                "year": 2024,
                "debt_to_equity_ratio": 0.65,
                "current_ratio": 1.3,
                "total_debt": 150000
            },
            {
                "year": 2025,
                "debt_to_equity_ratio": 0.55,
                "current_ratio": 1.5,
                "total_debt": 140000
            }
        ],

        "cash_flow_analysis": [
            {
                "year": 2024,
                "free_cash_flow": 45000
            },
            {
                "year": 2025,
                "free_cash_flow": 52000
            }
        ]
    },

    # -----------------------------------------------------
    # STOCK PREDICTION
    # -----------------------------------------------------

    "prediction_analysis": {
        "ticker": "RELIANCE.NS",
        "forecast_direction": "bullish",
        "predicted_price": 1200,
        "predicted_return_percentage": 2.56,
        "model_beats_baseline": True,
        "reliability_status": "reliable"
    },

    # -----------------------------------------------------
    # PEER COMPARISON
    # -----------------------------------------------------

    "peer_comparison": {
        "company": "Reliance Industries",
        "peer_comparison_available": True,
        "details": []
    },

    # -----------------------------------------------------
    # NEWS SENTIMENT ANALYSIS
    # -----------------------------------------------------

    "news_sentiment_analysis": {
        "sentiment_distribution": {
            "positive": 6,
            "negative": 2,
            "neutral": 2
        },
        "articles": [
            {
                "title": "Company reports improved performance",
                "published_datetime_utc": "2026-12-10T10:00:00Z"
            },
            {
                "title": "Company announces business expansion",
                "published_datetime_utc": "2026-12-12T10:00:00Z"
            }
        ]
    }
}


# =========================================================
# 3. RUN COMPLETE RISK ANALYSIS
# =========================================================

result = analyze_risk(
    combined_report=combined_report,
    closing_prices=closing_prices,
    sector="information technology"
)


# =========================================================
# 4. DISPLAY OVERALL RESULTS
# =========================================================

print("\n" + "=" * 60)
print("MARKETMIND AI - RISK ANALYSIS AGENT")
print("=" * 60)

print(
    "\nAnalysis Status:",
    result.get("analysis_status")
)

print(
    "Risk Analysis Available:",
    result.get("risk_analysis_available")
)

print(
    "Sector:",
    result.get("sector")
)


# =========================================================
# 5. DISPLAY COMPONENT SUMMARY
# =========================================================

summary = result.get("summary", {})

print("\n" + "-" * 60)
print("COMPONENT EXECUTION SUMMARY")
print("-" * 60)

print("Total Components:", summary.get("total_components"))
print("Successful Components:", summary.get("successful_components"))
print("Failed Components:", summary.get("failed_components"))
print("Failed Component Names:", summary.get("failed_analysis_names"))


# =========================================================
# 6. DISPLAY INDIVIDUAL ANALYSIS RESULTS
# =========================================================

analyses = result.get("analyses", {})

for component_name, component_result in analyses.items():

    print("\n" + "=" * 60)
    print(component_name.upper().replace("_", " "))
    print("=" * 60)

    if not isinstance(component_result, dict):
        print("Invalid component result.")
        continue

    print(
        "Status:",
        component_result.get(
            "analysis_status",
            component_result.get("status", "not available")
        )
    )

    if "message" in component_result:
        print("Message:", component_result["message"])

    # Historical volatility
    if component_name == "historical_volatility":

        print(
            "Daily Volatility:",
            component_result.get("daily_volatility")
        )

        print(
            "Annualized Volatility:",
            component_result.get("annualized_volatility")
        )

        print(
            "Interpretation:",
            component_result.get("interpretation")
        )

    # Maximum drawdown
    elif component_name == "maximum_drawdown":

        print(
            "Maximum Drawdown:",
            component_result.get("maximum_drawdown")
        )

        print(
            "Peak Price:",
            component_result.get("peak_price")
        )

        print(
            "Trough Price:",
            component_result.get("trough_price")
        )

    # Financial risks
    elif component_name == "financial_risks":

        print(
            "Total Financial Risks:",
            component_result.get("risk_count")
        )

        print(
            "High Risks:",
            component_result.get("high_risk_count")
        )

        print(
            "Medium Risks:",
            component_result.get("medium_risk_count")
        )

    # Sector risks
    elif component_name == "sector_risks":

        print(
            "Sector Risk Count:",
            component_result.get("risk_count")
        )

        print(
            "High Risks:",
            component_result.get("high_risk_count")
        )

    # Agent conflicts
    elif component_name == "agent_conflicts":

        print(
            "Conflicts Detected:",
            component_result.get("conflict_detected")
        )

        print(
            "Conflict Count:",
            component_result.get("conflict_count")
        )

    # Data quality
    elif component_name == "data_quality":

        print(
            "Data Quality:",
            component_result.get("data_quality_status")
        )

        print(
            "Total Issues:",
            component_result.get("total_issues")
        )

    # Alternative scenarios
    elif component_name == "alternative_scenarios":

        print(
            "Overall Direction:",
            component_result.get("overall_direction")
        )

        print(
            "Scenario Support:",
            component_result.get("scenario_support")
        )

        print(
            "Limitations:",
            component_result.get("limitations")
        )


# =========================================================
# 7. INTEGRATION TEST ASSERTIONS
# =========================================================

expected_components = {
    "historical_volatility",
    "maximum_drawdown",
    "financial_risks",
    "sector_risks",
    "agent_conflicts",
    "data_quality",
    "alternative_scenarios"
}

print("\n" + "=" * 60)
print("RUNNING INTEGRATION ASSERTIONS")
print("=" * 60)

# Check overall execution status
assert result.get("analysis_status") in (
    "completed",
    "completed_with_errors"
), "Unexpected overall analysis status."

# Check availability
assert result.get("risk_analysis_available") is True, (
    "Risk analysis is not available."
)

# Check component dictionary
assert isinstance(analyses, dict), (
    "Analysis results must be a dictionary."
)

# Check that all seven components exist
assert expected_components.issubset(
    set(analyses.keys())
), (
    "One or more Risk Analysis components are missing. "
    f"Found: {list(analyses.keys())}"
)

# Check that exactly seven components are returned
assert len(analyses) == 7, (
    f"Expected 7 components, found {len(analyses)}."
)

# Check component summary
assert summary.get("total_components") == 7, (
    "Expected exactly seven total components."
)

assert summary.get("failed_components") == 0, (
    "One or more components failed."
)

# Check each component returned a dictionary
for component_name in expected_components:

    component_result = analyses[component_name]

    assert isinstance(component_result, dict), (
        f"{component_name} returned an invalid result."
    )

    component_status = component_result.get(
        "analysis_status",
        component_result.get("status")
    )

    assert component_status not in (
        "failed",
        "invalid_data"
    ), (
        f"{component_name} returned an unsuccessful status: "
        f"{component_status}"
    )


# =========================================================
# 8. DISPLAY FINAL TEST RESULT
# =========================================================

print("\n" + "=" * 60)
print("INTEGRATION TEST PASSED")
print("=" * 60)

print("All seven Risk Analysis components returned valid results.")
print("No component reported a failed or invalid-data status.")

print("\nExecution Summary:")
print(f"Total Components: {summary.get('total_components')}")
print(f"Successful Components: {summary.get('successful_components')}")
print(f"Failed Components: {summary.get('failed_components')}")

print("\nDisclaimer:")
print(result.get("disclaimer"))
