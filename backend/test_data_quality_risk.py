
from services.data_quality_risk_service import analyze_data_quality


# =====================================================
# SAMPLE RESEARCH REPORT
# =====================================================

sample_report = {

    "technical_analysis_data": {
        "ticker": "MSFT",
        "current_price": 457.89,
        "trend": "Bearish",
        "risk_level": "Medium",
        "signal": "Hold",
        "rsi_14": 36.48,
        "sma_20": 489.92,
        "total_records": 247
    },

    "fundamental_analysis": {

        "revenue_analysis": [
            {
                "year": 2025,
                "revenue": 100000
            },
            {
                "year": 2026,
                "revenue": 120000
            }
        ],

        "profitability_analysis": [
            {
                "year": 2025,
                "net_income": 50000,
                "net_profit_margin": 30
            },
            {
                "year": 2026,
                "net_income": 60000,
                "net_profit_margin": 35
            }
        ],

        "financial_stability": [
            {
                "year": 2025,
                "debt_to_equity_ratio": 0.30,
                "current_ratio": 1.5
            },
            {
                "year": 2026,
                "debt_to_equity_ratio": 0.20,
                "current_ratio": 1.6
            }
        ],

        "cash_flow_analysis": [
            {
                "year": 2025,
                "free_cash_flow": 30000
            },
            {
                "year": 2026,
                "free_cash_flow": 40000
            }
        ]
    },

    "prediction_analysis": {

        "forecast_direction": "Bullish",
        "predicted_price": 470,
        "predicted_return_percentage": 2.5,
        "model_beats_baseline": False

    },

    "news_sentiment_analysis": {

        "articles": [
            {
                "title": "Old Microsoft financial news",
                "published_datetime_utc": "2025-01-01T10:00:00Z"
            }
        ]

    },

    "peer_comparison": {

        "peer_comparison_available": True

    }
}


# =====================================================
# RUN DATA QUALITY ANALYSIS
# =====================================================

result = analyze_data_quality(sample_report)


# =====================================================
# DISPLAY RESULTS
# =====================================================

print("\nMARKETMIND AI - DATA QUALITY RISK TEST")
print("--------------------------------------")

print("Analysis Status:", result["analysis_status"])

print("Data Quality Status:", result["data_quality_status"])

print("Total Issues:", result["total_issues"])

print("\nSeverity Summary:")

print(
    "High:",
    result["high_severity_issues"]
)

print(
    "Medium:",
    result["medium_severity_issues"]
)

print(
    "Low:",
    result["low_severity_issues"]
)

print("\nDetected Issues:")

for issue in result["issues"]:

    print("\nCategory:", issue["category"])

    print("Severity:", issue["severity"])

    print("Message:", issue["message"])


print("\nMissing Sections:")

for section in result["missing_sections"]:
    print("-", section)


print("\nOutdated Sections:")

for section in result["outdated_sections"]:
    print("-", section)


print("\nObservations:")

for observation in result["observations"]:
    print("-", observation)


print("\nTEST COMPLETED")
