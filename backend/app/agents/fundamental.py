from ..analysis.ratios import valuation, yearly_ratios
from ..services import market_data as md
from .schemas import AgentResult, Finding, Request, make_source, num, pct


def run(req: Request) -> AgentResult:
    provider = md.get_provider()
    symbol = md.to_symbol(req.ticker, req.market)
    f = provider.fundamentals(symbol)
    src = make_source("F1", "financial_statements", f"{f['name']} annual statements ({provider.name})",
                      provider.url(symbol, "financials"), md.utcnow(),
                      f["periods"][0] if f["periods"] else None)
    profile = {k: f.get(k) for k in ("name", "sector", "industry", "summary", "currency", "financial_currency", "market_cap")}
    if not f["periods"]:
        return AgentResult(agent="fundamental", status="unavailable", data={"profile": profile},
                           limitations=["No financial statements available"])
    rows = yearly_ratios(f)
    val, notes = valuation(f)
    cur, last = rows[0], rows[0]["period"]
    findings, score = [], 0

    def add(claim, kind="calculated"):
        findings.append(Finding(claim=claim, kind=kind, source_ids=["F1"]))

    add(f"Latest annual period ends {last}; statement currency {f.get('financial_currency') or 'n/a'}.", "fact")
    for key, label in (("revenue_growth", "Revenue growth"), ("earnings_growth", "Net income growth")):
        if cur[key] is not None:
            add(f"{label} year on year was {pct(cur[key])}.")
            score += 1 if cur[key] > 0 else -1
    add(f"Operating margin {pct(cur['operating_margin'])}, net margin {pct(cur['net_margin'])}, ROE {pct(cur['roe'])}.")
    add(f"Debt to equity {num(cur['debt_to_equity'])}, current ratio {num(cur['current_ratio'])}.")
    add(f"P/E {num(val['pe'])}, P/B {num(val['pb'])} (latest annual figures).")

    peers = []
    for p in req.peers[:4]:
        try:
            pf = provider.fundamentals(md.to_symbol(p, req.market))
            row = yearly_ratios(pf)[0]
            peers.append({"ticker": p.upper(), **{k: row[k] for k in ("net_margin", "roe", "debt_to_equity")}, **valuation(pf)[0]})
        except Exception:
            notes.append(f"Peer {p.upper()} could not be retrieved")
    for p in peers:
        sid = f"F-{p['ticker']}"
        findings.append(Finding(claim=f"Peer {p['ticker']}: net margin {pct(p['net_margin'])}, ROE {pct(p['roe'])}, P/E {num(p['pe'])}.",
                                kind="calculated", source_ids=[sid]))
    sources = [src] + [make_source(f"F-{p['ticker']}", "financial_statements", f"{p['ticker']} annual statements",
                                   provider.url(md.to_symbol(p["ticker"], req.market), "financials"), md.utcnow()) for p in peers]
    if not req.peers:
        notes.append("No peers selected, so no peer comparison")
    missing = [k for k in ("revenue", "net_income", "equity", "total_debt") if f[k][0] is None]
    if missing:
        notes.append("Missing in latest statements: " + ", ".join(missing))
    return AgentResult(agent="fundamental", status="partial" if missing else "completed",
                       signal="positive" if score > 0 else "negative" if score < 0 else "mixed",
                       data={"profile": profile, "years": rows, "valuation": val, "peers": peers},
                       findings=findings, sources=sources, limitations=notes)
