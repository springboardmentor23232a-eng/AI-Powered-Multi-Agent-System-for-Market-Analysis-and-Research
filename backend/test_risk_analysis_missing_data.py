
"""
MarketMind AI - Missing Prediction Data Integration Test

Purpose:
1. Verify all seven Risk Analysis components execute.
2. Verify missing prediction data is identified.
3. Verify valid financial records are recognized.
4. Verify no false technical-prediction conflict is reported.
5. Verify scenario limitations are reported.
"""

from services.risk_analysis_service import analyze_risk


# ---------------------------------------------------------
# 1. HISTORICAL STOCK PRICES
# ---------------------------------------------------------

closing_prices = [
    1000, 1020, 1010, 1040, 1030,
    1060, 1050, 1080, 1070, 1100,
    1090, 1110, 1080, 1050, 1020,
    1000, 980, 960, 990, 1010,
    1030, 1050, 1040, 1070, 1090,
    1120, 1100, 1130, 1150, 1170
]


# ---------------------------------------------------------
# 2. FUNDAMENTAL ANALYSIS
# ---------------------------------------------------------

fundamental_analysis = {

    "revenue_analysis": [
        {"year": "2024", "revenue": 900000},
        {"year": "2025", "revenue": 950000}
    ],

    "profitability_analysis": [
        {
            "year": "2024",
            "net_income": 80000,
            "net_profit_margin": 8.5
        },
        {
            "year": "2025",
            "net_income": 90000,
            "net_profit_margin": 9.2
        }
    ],

    "financial_stability": [
        {
            "year": "2024",
            "debt_to_equity_ratio": 0.65,
            "total_debt": 150000,
            "current_ratio": 1.3
        },
        {
            "year": "2025",
            "debt_to_equity_ratio": 0.55,
            "total_debt": 140000,
            "current_ratio": 1.5
        }
    ],

    "cash_flow_analysis": [
        {"year": "2024", "free_cash_flow": 45000},
        {"year": "2025", "free_cash_flow": 52000}
    ]
}


# ---------------------------------------------------------
# 3. COMBINED RESEARCH REPORT
# ---------------------------------------------------------

# IMPORTANT:
# prediction_analysis is intentionally missing.

combined_report = {

    "technical_analysis_data": {
        "ticker": "RELIANCE.NS",
        "current_price": 1170,
        "trend": "Bullish",
        "signal": "Buy",
        "risk_level": "Medium",
        "rsi_14": 58.5,
        "sma_20": 1080,
        "total_records": 30,
        "bullish_conditions": 5,
        "bearish_conditions": 2
    },

    "fundamental_analysis": fundamental_analysis,

    "peer_comparison": {
        "status": "success",
        "peer_comparison_available": True
    },

    "news_sentiment_analysis": {
        "status": "success",

        "sentiment_summary": {
            "positive": 6,
            "negative": 2,
            "neutral": 2
        },

        "articles": [
            {
                "title": "Company reports business growth",
                "published_at": "2026-12-10T10:00:00Z"
            },
            {
                "title": "Company announces new business plans",
                "published_at": "2026-12-12T10:00:00Z"
            }
        ]
    }

    # prediction_analysis intentionally omitted.
}


# ---------------------------------------------------------
# 4. RUN RISK ANALYSIS
# ---------------------------------------------------------

print("=" * 60)
print("MARKETMIND AI - MISSING PREDICTION DATA TEST")
print("=" * 60)

result = analyze_risk(
    combined_report=combined_report,
    closing_prices=closing_prices,
    sector="information technology"
)


# ---------------------------------------------------------
# 5. EXTRACT RESULTS
# ---------------------------------------------------------

analyses = result.get("analyses", {})
summary = result.get("summary", {})

data_quality = analyses.get("data_quality", {})
financial_risks = analyses.get("financial_risks", {})
conflicts = analyses.get("agent_conflicts", {})
scenarios = analyses.get("alternative_scenarios", {})


# ---------------------------------------------------------
# 6. DISPLAY GENERAL RESULTS
# ---------------------------------------------------------

print("\nANALYSIS STATUS")
print("-" * 60)

print("Analysis Status:", result.get("analysis_status"))
print("Risk Analysis Available:", result.get("risk_analysis_available"))
print("Sector:", result.get("sector"))


# ---------------------------------------------------------
# 7. DISPLAY COMPONENT SUMMARY
# ---------------------------------------------------------

print("\nCOMPONENT EXECUTION SUMMARY")
print("-" * 60)

print("Total Components:", summary.get("total_components"))
print("Successful Components:", summary.get("successful_components"))
print("Failed Components:", summary.get("failed_components"))
print("Warning Components:", summary.get("warning_components"))
print("Unavailable Components:", summary.get("unavailable_components"))


# ---------------------------------------------------------
# 8. DISPLAY FINANCIAL RISK RESULTS
# ---------------------------------------------------------

print("\nFINANCIAL RISK CHECK")
print("-" * 60)

print("Status:", financial_risks.get("analysis_status"))
print("Financial Risk Count:", financial_risks.get("risk_count"))
print("Missing Data:", financial_risks.get("missing_data"))


# ---------------------------------------------------------
# 9. DISPLAY DATA QUALITY RESULTS
# ---------------------------------------------------------

print("\nDATA QUALITY CHECK")
print("-" * 60)

print("Status:", data_quality.get("analysis_status"))
print("Quality:", data_quality.get("data_quality_status"))
print("Total Issues:", data_quality.get("total_issues"))

for issue in data_quality.get("issues", []):
    print("-", issue)


# ---------------------------------------------------------
# 10. DISPLAY CONFLICT RESULTS
# ---------------------------------------------------------

print("\nAGENT CONFLICT CHECK")
print("-" * 60)

print("Status:", conflicts.get("analysis_status"))
print("Conflicts Detected:", conflicts.get("conflicts_detected"))
print("Conflict Count:", conflicts.get("conflict_count"))
print("Missing Data:", conflicts.get("missing_data"))


# ---------------------------------------------------------
# 11. DISPLAY SCENARIO RESULTS
# ---------------------------------------------------------

print("\nALTERNATIVE SCENARIO CHECK")
print("-" * 60)

print("Status:", scenarios.get("analysis_status"))
print("Overall Direction:", scenarios.get("overall_direction"))
print("Scenario Support:", scenarios.get("scenario_support"))

print("Limitations:")

for limitation in scenarios.get("limitations", []):
    print("-", limitation)


# ---------------------------------------------------------
# 12. RUN INTEGRATION ASSERTIONS
# ---------------------------------------------------------

print("\nRUNNING MISSING DATA ASSERTIONS")
print("-" * 60)

expected_components = {
    "historical_volatility",
    "maximum_drawdown",
    "financial_risks",
    "sector_risks",
    "agent_conflicts",
    "data_quality",
    "alternative_scenarios"
}

# All seven components must be returned.
assert set(analyses.keys()) == expected_components

# Risk analysis should remain available.
assert result.get("risk_analysis_available") is True

# All seven components should be counted.
assert summary.get("total_components") == 7

# No component should fail because prediction is missing.
assert summary.get("failed_components") == 0

# Valid financial records must be recognized.
assert financial_risks.get("risk_count") == 0

assert financial_risks.get("data_completeness") == "Complete"

# Data Quality must identify missing prediction data.
assert any(
    issue.get("category") == "missing_agent_data"
    and "prediction" in issue.get("message", "").lower()
    for issue in data_quality.get("issues", [])
)

# Valid financial sections must not be reported missing.
assert not any(
    issue.get("category") == "missing_financial_records"
    for issue in data_quality.get("issues", [])
)

# Technical-prediction conflict must not be invented.
assert conflicts.get("conflicts_detected") is not True

assert conflicts.get("conflict_count", 0) == 0

# Scenario analysis must identify the unavailable prediction.
assert any(
    "prediction" in limitation.lower()
    for limitation in scenarios.get("limitations", [])
)

print("\n" + "=" * 60)
print("MISSING DATA INTEGRATION TEST PASSED")
print("=" * 60)

print("All seven components returned valid results.")
print("Missing prediction data was correctly identified.")
print("Financial records were recognized correctly.")
print("No false financial-data issues were reported.")
print("No false technical-prediction conflict was detected.")
print("Scenario limitations were correctly identified.")

print("\nDisclaimer:")
print(
    "This Risk Analysis combines historical indicators, "
    "rule-based assessments and model findings. It does not "
    "guarantee future stock performance or constitute "
    "personalized investment advice."
)
