
from services.peer_discovery_service import (
    discover_peer_candidates,
)


print("\n========== DYNAMIC PEER DISCOVERY TEST ==========")

result = discover_peer_candidates(
    ticker="TCS.NS",
    max_new_lookups=100,
)

print("\nTarget:", result.get("ticker"))
print("Industry:", result.get("industry"))
print("Sector:", result.get("sector"))
print("Exchange:", result.get("exchange"))
print("Currency:", result.get("currency"))

print("\nNew profiles checked:")
print(result.get("new_profiles_checked"))

print("\nPeer count:")
print(result.get("peer_count"))

print("\nDiscovered peers:")

for peer in result.get("peers", []):

    print(
        peer.get("ticker"),
        "|",
        peer.get("company_name"),
        "|",
        peer.get("industry"),
        "| Market cap:",
        peer.get("market_cap"),
    )

print("\nAvailable:", result.get("available"))
print("Message:", result.get("message"))

print("\n========== TEST COMPLETED ==========")
