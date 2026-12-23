"""Evaluation: completion, response time, calculation accuracy, citation coverage."""
import json
import statistics
import sys
import time
from datetime import datetime

import numpy as np
import pandas as pd

import app.services.market_data as md
from app.agents.supervisor import run_supervisor

TICKERS = [("TCS.NS", "NSE"), ("INFY.NS", "NSE"), ("RELIANCE.NS", "NSE"),
           ("AAPL", "NASDAQ"), ("MSFT", "NASDAQ")]
if "--quick" in sys.argv:
    TICKERS = TICKERS[:1] + TICKERS[3:4]
CHECK_LINKS = "--check-links" in sys.argv


def ref_rsi(close, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return float(100 - 100 / (1 + up.iloc[-1] / dn.iloc[-1]))


def references(close):
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    logret = np.log(close / close.shift(1))
    return {
        "sma20": float(close.rolling(20).mean().iloc[-1]),
        "sma50": float(close.rolling(50).mean().iloc[-1]),
        "sma200": float(close.rolling(200).mean().iloc[-1]),
        "ema12": float(ema12.iloc[-1]),
        "ema26": float(ema26.iloc[-1]),
        "macd": float(macd.iloc[-1]),
        "macd_signal": float(macd.ewm(span=9, adjust=False).mean().iloc[-1]),
        "rsi": ref_rsi(close),
        "hv20": float(logret.tail(20).std() * np.sqrt(252)),
    }


def compare(name, got, ref, rel=0.01, abs_tol=None):
    if got is None or ref is None:
        return {"metric": name, "got": got, "ref": ref, "ok": None}
    diff = abs(got - ref)
    ok = diff <= abs_tol if abs_tol is not None else diff <= rel * max(abs(ref), 1e-9)
    return {"metric": name, "got": round(got, 4), "ref": round(ref, 4), "ok": bool(ok)}


def check_link(url):
    try:
        import requests
        r = requests.get(url, timeout=8, allow_redirects=True,
                         headers={"User-Agent": "Mozilla/5.0"}, stream=True)
        return r.status_code < 400
    except Exception:
        return False


results = []
for ticker, market in TICKERS:
    print(f"Running {ticker} ...", flush=True)
    t0 = time.time()
    out = run_supervisor({"ticker": ticker, "market": market, "period": "1y"})
    secs = time.time() - t0
    agents = (out.get("report") or {}).get("agents", {})
    row = {"ticker": ticker, "status": out.get("status"), "seconds": round(secs, 1),
           "agents": {a: i["status"] for a, i in agents.items()},
           "attempts": {a: i["attempts"] for a, i in agents.items()},
           "calc": [], "news": {}}

    tech = (agents.get("technical") or {}).get("result")
    if tech:
        try:
            close = md.get_history(ticker, "5y").df["Close"]
            ref = references(close)
            ind = tech["indicators"]
            for k in ("sma20", "sma50", "sma200", "ema12", "ema26", "macd", "macd_signal", "hv20"):
                row["calc"].append(compare(k, ind.get(k), ref[k]))
            row["calc"].append(compare("rsi", ind.get("rsi"), ref["rsi"], abs_tol=1.0))
        except Exception as e:
            row["calc_error"] = f"{type(e).__name__}: {e}"

    rk = (agents.get("risk") or {}).get("result")
    if rk:
        try:
            close = md.get_history(ticker, "5y").df["Close"]
            ref_dd = float((close / close.cummax() - 1).min())
            got_dd = rk["drawdown"]["all"]["value"]
            row["calc"].append(compare("max_drawdown", got_dd, ref_dd, abs_tol=0.005))
        except Exception as e:
            row["calc_error"] = f"{type(e).__name__}: {e}"

    nw = (agents.get("news") or {}).get("result")
    if nw:
        items = [i for i in nw.get("items", []) if isinstance(i, dict)]
        with_link = [i for i in items if i.get("url")]
        with_both = [i for i in with_link if i.get("published_at")]
        row["news"] = {"items": len(items), "with_link_and_date": len(with_both),
                       "name_company": sum(1 for i in items if i.get("mentions_company"))}
        if CHECK_LINKS:
            sample = with_link[:10]
            row["news"]["links_checked"] = len(sample)
            row["news"]["links_ok"] = sum(1 for i in sample if check_link(i["url"]))
    results.append(row)

# ---------- summary ----------
n = len(results)
completed = sum(1 for r in results if r["status"] == "completed")
agent_total = sum(len(r["agents"]) for r in results)
agent_done = sum(1 for r in results for s in r["agents"].values() if s == "done")
times = [r["seconds"] for r in results]
calc = [c for r in results for c in r["calc"] if c["ok"] is not None]
calc_ok = sum(1 for c in calc if c["ok"])
items = sum(r["news"].get("items", 0) for r in results)
cited = sum(r["news"].get("with_link_and_date", 0) for r in results)

summary = {
    "generated_at": datetime.now().isoformat(timespec="seconds"),
    "tickers": [t for t, _ in TICKERS],
    "task_completion_rate": f"{completed}/{n}",
    "agent_completion_rate": f"{agent_done}/{agent_total}",
    "response_time_avg_s": round(statistics.mean(times), 1),
    "response_time_max_s": max(times),
    "calculation_checks": f"{calc_ok}/{len(calc)} within tolerance",
    "citation_coverage": f"{cited}/{items} news items have link and date",
    "cost_per_report": "0 (no paid LLM or API call is used)",
}
if CHECK_LINKS:
    chk = sum(r["news"].get("links_checked", 0) for r in results)
    ok = sum(r["news"].get("links_ok", 0) for r in results)
    summary["citation_correctness_links"] = f"{ok}/{chk} links reachable (some sites block bots)"

json.dump({"summary": summary, "runs": results}, open("evaluation_results.json", "w"), indent=2, default=str)

lines = ["# Evaluation report", ""] + [f"- **{k}**: {v}" for k, v in summary.items()]
lines += ["", "## Per ticker", "", "| Ticker | Status | Seconds | Agents |", "|---|---|---|---|"]
for r in results:
    lines.append(f"| {r['ticker']} | {r['status']} | {r['seconds']} | "
                 + ", ".join(f"{a}:{s}" for a, s in r["agents"].items()) + " |")
bad = [(r["ticker"], c) for r in results for c in r["calc"] if c["ok"] is False]
lines += ["", "## Calculation mismatches", ""]
lines += [f"- {t}: {c['metric']} agent={c['got']} reference={c['ref']}" for t, c in bad] or ["- None"]
open("evaluation_report.md", "w", encoding="utf-8").write("\n".join(lines) + "\n")

print()
for k, v in summary.items():
    print(f"{k}: {v}")
print("\nMismatches:", bad if bad else "none")
print("Saved: evaluation_results.json, evaluation_report.md")
