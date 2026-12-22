
from services.agent_conflict_service import analyze_agent_conflicts


sample_report = {
    "technical_analysis_data": {
        "trend": "Bearish",
        "bullish_conditions": 0,
        "bearish_conditions": 3
    },

    "fundamental_analysis": {
        "revenue_analysis": [
            {"year": 2025, "revenue": 100},
            {"year": 2026, "revenue": 120}
        ],

        "profitability_analysis": [
            {
                "year": 2025,
                "net_income": 50,
                "net_profit_margin": 20
            },
            {
                "year": 2026,
                "net_income": 60,
                "net_profit_margin": 25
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
                "free_cash_flow": 30
            },
            {
                "year": 2026,
                "free_cash_flow": 40
            }
        ]
    },

    "prediction_analysis": {
        "forecast_direction": "Bullish",
        "predicted_return_percentage": 2.5,
        "predicted_price": 500,
        "model_beats_baseline": False,
        "reliability_status": "Forecast reliability is limited."
    }
}


result = analyze_agent_conflicts(sample_report)

print("\nMARKETMIND AI - RISK ANALYSIS TEST")
print("----------------------------------")

print("Analysis Status:", result["analysis_status"])

print("Conflict Detected:", result["conflict_detected"])

print("Total Conflicts:", result["conflict_count"])

print("\nDetected Conflicts:")

for conflict in result["conflicts"]:
    print("\nType:", conflict["conflict_type"])
    print("Severity:", conflict["severity"])
    print("Explanation:", conflict["explanation"])

print("\nTechnical vs Fundamental:")
print(
    result["technical_fundamental_analysis"]["fundamental_direction"]
)

print("\nTechnical vs Prediction:")
print(
    result["technical_prediction_analysis"]["prediction_direction"]
)

print(
    "Model Beats Baseline:",
    result["technical_prediction_analysis"][
        "prediction_model_beats_baseline"
    ]
)

print("\nObservations:")

for observation in result["observations"]:
    print("-", observation)

print("\nMissing Data:")

for item in result["missing_data"]:
    print("-", item)

print("\nTEST COMPLETED")
