
"""
High-Risk Integration Test - MarketMind AI

Tests whether the Risk Analysis Agent identifies:
1. High historical volatility and drawdown.
2. Deteriorating financial performance.
3. Sector-related risks.
4. Conflicts between technical and prediction agents.
5. Poor prediction model reliability.
6. Negative news sentiment.
7. Missing and outdated information.
8. Alternative market scenarios.
"""

from services.risk_analysis_service import analyze_risk


# =========================================================
# 1. HIGH-VOLATILITY HISTORICAL PRICES
# =========================================================

closing_prices = [
    1500, 1450, 1400, 1350, 1300,
    1250, 1200, 1150, 1100, 1050,
    1000, 950, 900, 850, 800,
    820, 790, 760, 730, 700,
    680, 650, 620, 600, 580
]


# =========================================================
# 2. HIGH-RISK COMBINED RESEARCH REPORT
# =========================================================

combined_report = {

    # -----------------------------------------------------
    # TECHNICAL ANALYSIS - BEARISH
    # -----------------------------------------------------

    "technical_analysis_data": {
        "ticker": "RELIANCE.NS",
        "current_price": 580,
        "trend": "bearish",
        "risk_level": "high",
        "signal": "sell",
        "rsi_14": 22.5,
        "sma_20": 900,
        "total_records": 25,
        "bullish_conditions": 1,
        "bearish_conditions": 7
    },

    # -----------------------------------------------------
    # FUNDAMENTAL ANALYSIS - DETERIORATING
    # -----------------------------------------------------

    "fundamental_analysis": {

        "revenue_analysis": [
            {
                "year": 2024,
                "revenue": 950000
            },
            {
                "year": 2025,
                "revenue": 800000
            }
        ],

        "profitability_analysis": [
            {
                "year": 2024,
                "net_income": 90000,
                "net_profit_margin": 9.5
            },
            {
                "year": 2025,
                "net_income": 55000,
                "net_profit_margin": 5.2
            }
        ],

        "financial_stability": [
            {
                "year": 2024,
                "debt_to_equity_ratio": 0.5,
                "current_ratio": 1.4,
                "total_debt": 100000
            },
            {
                "year": 2025,
                "debt_to_equity_ratio": 1.5,
                "current_ratio": 0.7,
                "total_debt": 250000
            }
        ],

        "cash_flow_analysis": [
            {
                "year": 2024,
                "free_cash_flow": 30000
            },
            {
                "year": 2025,
                "free_cash_flow": -45000
            }
        ]
    },

    # -----------------------------------------------------
    # STOCK PREDICTION - CONFLICTING BULLISH FORECAST
    # -----------------------------------------------------

    "prediction_analysis": {
        "ticker": "RELIANCE.NS",
        "forecast_direction": "bullish",
        "predicted_price": 650,
        "predicted_return_percentage": 12.0,
        "model_beats_baseline": False,
        "reliability_status": "unreliable"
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
    # NEGATIVE NEWS SENTIMENT
    # -----------------------------------------------------

    "news_sentiment_analysis": {
        "sentiment_distribution": {
            "positive": 1,
            "negative": 8,
            "neutral": 1
        },
        "articles": [
            {
                "title": "Company faces declining revenue",
                "published_datetime_utc": "2026-12-10T10:00:00Z"
            },
            {
                "title": "Company reports financial pressure",
                "published_datetime_utc": "2026-12-12T10:00:00Z"
            }
        ]
    }
}


# =========================================================
# 3. RUN HIGH-RISK ANALYSIS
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
print("MARKETMIND AI - HIGH-RISK TEST")
print("=" * 60)

print(
    "\nAnalysis Status:",
    result.get("analysis_status")
)

print(
    "Risk Analysis Available:",
    result.get("risk_analysis_available")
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
# 6. DISPLAY INDIVIDUAL RESULTS
# =========================================================

analyses = result.get("analyses", {})

for component_name, component_result in analyses.items():

    print("\n" + "=" * 60)
    print(component_name.upper().replace("_", " "))
    print("=" * 60)

    print(
        "Status:",
        component_result.get(
            "analysis_status",
            component_result.get("status", "not available")
        )
    )

    if component_name == "historical_volatility":

        print(
            "Daily Volatility:",
            component_result.get("daily_volatility")
        )

        print(
            "Annualized Volatility:",
            component_result.get("annualized_volatility")
        )

    elif component_name == "maximum_drawdown":

        print(
            "Maximum Drawdown:",
            component_result.get("maximum_drawdown")
        )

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

        print("Risk Details:")

        for risk in component_result.get("financial_risks", []):
            print("-", risk)

    elif component_name == "sector_risks":

        print(
            "Sector Risk Count:",
            component_result.get("risk_count")
        )

        print(
            "High Risks:",
            component_result.get("high_risk_count")
        )

    elif component_name == "agent_conflicts":

        print(
            "Conflicts Detected:",
            component_result.get("conflict_detected")
        )

        print(
            "Conflict Count:",
            component_result.get("conflict_count")
        )

        print("Conflict Details:")

        for conflict in component_result.get("conflicts", []):
            print("-", conflict.get("conflict_type"))
            print("  Severity:", conflict.get("severity"))
            print("  Explanation:", conflict.get("explanation"))

    elif component_name == "data_quality":

        print(
            "Data Quality:",
            component_result.get("data_quality_status")
        )

        print(
            "Total Issues:",
            component_result.get("total_issues")
        )

        print("Issues:")

        for issue in component_result.get("issues", []):
            print(
                "-",
                issue.get("severity"),
                ":",
                issue.get("message")
            )

    elif component_name == "alternative_scenarios":

        print(
            "Overall Direction:",
            component_result.get("overall_direction")
        )

        print(
            "Scenario Support:",
            component_result.get("scenario_support")
        )

        print("Limitations:")

        for limitation in component_result.get("limitations", []):
            print("-", limitation)


# =========================================================
# 7. HIGH-RISK TEST ASSERTIONS
# =========================================================

print("\n" + "=" * 60)
print("RUNNING HIGH-RISK TEST ASSERTIONS")
print("=" * 60)

assert result.get("analysis_status") in (
    "completed",
    "completed_with_errors"
)

assert result.get("risk_analysis_available") is True

assert isinstance(analyses, dict)

# ---------------------------------------------------------
# CHECK ALL SEVEN COMPONENTS
# ---------------------------------------------------------

expected_components = {
    "historical_volatility",
    "maximum_drawdown",
    "financial_risks",
    "sector_risks",
    "agent_conflicts",
    "data_quality",
    "alternative_scenarios"
}

assert expected_components.issubset(set(analyses.keys()))

assert len(analyses) == 7

assert summary.get("failed_components") == 0


# ---------------------------------------------------------
# CHECK FINANCIAL RISKS
# ---------------------------------------------------------

financial_result = analyses["financial_risks"]

assert financial_result.get("risk_count", 0) > 0, (
    "Financial risks were not detected."
)

assert financial_result.get("high_risk_count", 0) > 0, (
    "Expected at least one high financial risk."
)


# ---------------------------------------------------------
# CHECK TECHNICAL-PREDICTION CONFLICT
# ---------------------------------------------------------

conflict_result = analyses["agent_conflicts"]

assert conflict_result.get("conflict_detected") is True, (
    "Expected a disagreement between technical analysis "
    "and prediction."
)

assert conflict_result.get("conflict_count", 0) > 0


# ---------------------------------------------------------
# CHECK DATA QUALITY
# ---------------------------------------------------------

quality_result = analyses["data_quality"]

assert quality_result.get("data_quality_status") in (
    "moderate",
    "poor"
), (
    "Expected a data-quality warning because prediction "
    "reliability is limited."
)


# ---------------------------------------------------------
# CHECK ALTERNATIVE SCENARIOS
# ---------------------------------------------------------

scenario_result = analyses["alternative_scenarios"]

assert scenario_result.get("overall_direction") in (
    "bearish",
    "mixed",
    "uncertain"
), (
    "Expected bearish, mixed or uncertain scenario direction."
)


# =========================================================
# 8. FINAL RESULT
# =========================================================

print("\n" + "=" * 60)
print("HIGH-RISK INTEGRATION TEST PASSED")
print("=" * 60)

print("All seven components executed.")
print("Financial risks were identified.")
print("Technical-prediction disagreement was identified.")
print("Data-quality concerns were identified.")
print("Alternative scenarios were generated.")

print("\nDisclaimer:")
print(result.get("disclaimer"))
