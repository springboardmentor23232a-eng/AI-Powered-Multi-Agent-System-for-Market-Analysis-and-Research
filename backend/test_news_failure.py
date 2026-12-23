from app.agents.supervisor import Supervisor

def broken_news(request, prior):
    raise RuntimeError("news provider down")

final = Supervisor(runners={"news": broken_news}).run(
    {"ticker": "TCS.NS", "market": "NSE", "period": "1y"}
)

for e in final["events"]:
    print(e["agent"], "|", e["kind"], "|", e["message"])
print("STATUS:", final["status"])
print(final["report"]["notes"])
