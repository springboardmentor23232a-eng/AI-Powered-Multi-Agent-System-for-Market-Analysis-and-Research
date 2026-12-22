
from services.peer_comparison_service import (
    compare_with_peers
)


print("\n========== DYNAMIC PEER COMPARISON TEST ==========")

result = compare_with_peers("TCS.NS")

print("\nCompany:")
print(result.get("company"))

print("\nCategory:")
print(result.get("category"))

print("\nPeer comparison available:")
print(result.get("peer_comparison_available"))

print("\nDiscovery details:")
print(result.get("peer_discovery_details"))

print("\nPeer count:")
print(result.get("peer_count"))

print("\nPeers:")

for peer in result.get("peers", []):

    print("\nTicker:", peer.get("ticker"))
    print("Company:", peer.get("company_name"))
    print("Financial similarity:", peer.get("financial_similarity"))
    print("Market cap similarity:", peer.get("market_cap_similarity"))
    print("Comparable metrics:", peer.get("comparable_metrics"))
    print("Metrics:", peer.get("metrics"))

print("\nMessage:")
print(result.get("message"))

print("\n========== TEST COMPLETED ==========")
