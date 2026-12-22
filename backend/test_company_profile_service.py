
from services.company_profile_service import (
    get_company_profile,
    are_profiles_compatible,
)


print("\n========== COMPANY PROFILE TEST ==========")

target = get_company_profile("TCS.NS")

print("\nTCS.NS profile:")
print(target)

assert target is not None, "TCS.NS profile could not be retrieved."

assert target["sector"] == "Technology"
assert target["industry"] == "Information Technology Services"
assert target["currency"] == "INR"

candidate = get_company_profile("INFY.NS")

print("\nINFY.NS profile:")
print(candidate)

assert candidate is not None, "INFY.NS profile could not be retrieved."

print("\nCompatibility:")
print(are_profiles_compatible(target, candidate))

assert are_profiles_compatible(
    target,
    candidate
), "TCS.NS and INFY.NS should be compatible."

print("\n========== TEST PASSED ==========")
