
import json
import getpass
import requests
from pprint import pprint

token = getpass.getpass("Access token: ")

response = requests.get(
    "http://127.0.0.1:8000/research/tasks",
    headers={"Authorization": f"Bearer {token}"},
    timeout=30
)

response.raise_for_status()

tasks = response.json()

task = next(
    (item for item in tasks if item["research_id"] == 133),
    None
)

if task is None:
    print("Research ID 133 not found.")
    raise SystemExit

if task["status"] != "Completed":
    print("Research status:", task["status"])
    raise SystemExit

report = json.loads(task["report_content"])
peer_data = report.get("peer_comparison", {})

print("\n========== PEER COMPARISON VERIFICATION ==========")
print("Research ID:", task["research_id"])
print("Company:", task["company_name"])
print("Ticker:", task["ticker"])

print("\n========== SUMMARY ==========")
print("Available:", peer_data.get("peer_comparison_available"))
print("Discovery method:", peer_data.get("peer_discovery_method"))
print("Category:", peer_data.get("category"))
print("Peer count:", peer_data.get("peer_count"))

print("\n========== DISCOVERY DETAILS ==========")
pprint(peer_data.get("peer_discovery_details"))

print("\n========== PEER RESULTS ==========")

for peer in peer_data.get("peers", []):
    print("\nTicker:", peer.get("ticker"))
    print("Company:", peer.get("company_name"))
    print("Financial similarity:", peer.get("financial_similarity"))
    print("Market cap similarity:", peer.get("market_cap_similarity"))
    print("Comparable metrics:", peer.get("comparable_metrics"))

print("\n========== COMPLETE JSON ==========")
pprint(peer_data)
