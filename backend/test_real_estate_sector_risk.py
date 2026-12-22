
from services.sector_risk_service import analyze_sector_risks

print("=" * 65)
print("MARKETMIND AI - REAL ESTATE SECTOR RISK TEST")
print("=" * 65)

test_sectors = [
    "Real Estate",
    "real estate",
    "REIT",
    "property",
    "Information Technology",
    "Banking",
    "Energy",
    "Unknown Sector"
]

for sector in test_sectors:

    result = analyze_sector_risks(sector)

    print("\nSector:", sector)
    print("Status:", result["status"])
    print("Normalized sector:", result.get("sector"))
    print("Risk count:", result.get("risk_count", 0))

    if result["status"] == "success":

        print(
            "High risks:",
            result["high_risk_count"]
        )

        print(
            "Medium risks:",
            result["medium_risk_count"]
        )

print("\n" + "=" * 65)
print("TEST COMPLETED")
print("=" * 65)
