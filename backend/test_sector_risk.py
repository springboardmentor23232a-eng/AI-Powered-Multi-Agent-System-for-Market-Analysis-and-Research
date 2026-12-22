
from services.sector_risk_service import (
    analyze_sector_risks
)


# Test 1: Information Technology
print("\nINFORMATION TECHNOLOGY SECTOR")
print("--------------------------------")

result = analyze_sector_risks("Information Technology")

print("Status:", result["status"])
print("Sector:", result["sector"])

for risk in result["sector_risks"]:

    print("\nRisk:", risk["risk"])
    print("Severity:", risk["severity"])
    print("Description:", risk["description"])

print("\nTotal Risks:", result["risk_count"])
print("High Risks:", result["high_risk_count"])
print("Medium Risks:", result["medium_risk_count"])


# Test 2: Banking
print("\n\nBANKING SECTOR")
print("--------------------------------")

bank_result = analyze_sector_risks("Banking")

print("Status:", bank_result["status"])
print("Sector:", bank_result["sector"])
print("Total Risks:", bank_result["risk_count"])


# Test 3: Unsupported sector
print("\n\nUNSUPPORTED SECTOR TEST")
print("--------------------------------")

unknown_result = analyze_sector_risks("Aerospace")

print("Status:", unknown_result["status"])
print("Message:", unknown_result["message"])
