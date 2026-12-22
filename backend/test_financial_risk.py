
from services.financial_risk_service import (
    analyze_financial_risks
)


# Sample Fundamental Analysis report
# These figures are illustrative, not real company data.

fundamental_analysis = {

    "company": "Example Company",

    "revenue_analysis": [
        {
            "year": "2023",
            "revenue": 1000
        },
        {
            "year": "2024",
            "revenue": 900
        }
    ],

    "profitability_analysis": [
        {
            "year": "2023",
            "net_income": 200,
            "net_profit_margin": 20
        },
        {
            "year": "2024",
            "net_income": 120,
            "net_profit_margin": 13.33
        }
    ],

    "financial_stability": [
        {
            "year": "2023",
            "total_debt": 300,
            "debt_to_equity_ratio": 0.5,
            "current_ratio": 1.5
        },
        {
            "year": "2024",
            "total_debt": 500,
            "debt_to_equity_ratio": 0.8,
            "current_ratio": 0.8
        }
    ],

    "cash_flow_analysis": [
        {
            "year": "2023",
            "free_cash_flow": 100
        },
        {
            "year": "2024",
            "free_cash_flow": -50
        }
    ]
}


# Run Financial Risk Analysis
result = analyze_financial_risks(
    fundamental_analysis
)


# Display the report
print("\nFINANCIAL RISK ANALYSIS")
print("--------------------------------")

print("Status:", result["status"])

print("\nIdentified Risks:")

for risk in result["financial_risks"]:
    print("\nCategory:", risk["category"])
    print("Severity:", risk["severity"])
    print("Message:", risk["message"])

print("\nRisk Summary:")
print("Total Risks:", result["risk_count"])
print("High Risks:", result["high_risk_count"])
print("Medium Risks:", result["medium_risk_count"])
print("Low Risks:", result["low_risk_count"])

print("\nMissing Data:", result["missing_data"])
print("Data Completeness:", result["data_completeness"])
