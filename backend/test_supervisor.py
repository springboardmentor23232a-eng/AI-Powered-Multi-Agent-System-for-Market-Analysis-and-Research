from app.agents.supervisor import run_supervisor

final = run_supervisor({
    "ticker": "TCS.NS", "market": "NSE", "period": "5y", "peers": [],
})

for e in final["events"]:
    print(e["agent"], "|", e["kind"], "|", e["message"])

print("STATUS:", final["status"])
print("UNAVAILABLE:", final["report"]["unavailable"])
print("CONFLICTS:", final["report"]["conflicts"])
