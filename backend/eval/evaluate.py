"""Runs research on several tickers and writes the evaluation metrics.

  python eval/evaluate.py --tickers TCS INFY RELIANCE --market NSE

Writes eval/results.json and eval/citation_review.csv. Fill the `supported`
column of the CSV by hand (yes/no), then run with --score to get citation
correctness, which cannot be measured automatically.
"""
import argparse
import csv
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
HERE = Path(__file__).parent


def run(tickers, market):
    from app.agents.schemas import Request
    from app.agents.supervisor import graph
    from app.config import settings

    runs, rows = [], []
    for t in tickers:
        start = time.perf_counter()
        out = graph.invoke({"request": Request(ticker=t, market=market)})
        results = out["results"]
        sources = {s.id: s for r in results.values() for s in r.sources}
        claims = [(a, f) for a, r in results.items() for f in r.findings if f.kind != "interpretation"]
        for agent, f in claims:
            rows.append([t, agent, f.claim, " ".join(sources[i].url for i in f.source_ids if i in sources), ""])
        md = out["report"]["markdown"]
        needed = ["Company overview", "Fundamental analysis", "Technical analysis", "News and sentiment",
                  "Risk assessment", "Conflicting findings", "Data limitations", "Sources"]
        workers = [r for a, r in results.items() if a != "risk"]
        runs.append({
            "ticker": t, "response_time_s": round(time.perf_counter() - start, 2),
            "cost": out["tokens"] / 1000 * settings.llm_cost_per_1k_tokens, "llm_tokens": out["tokens"],
            "agent_completion": sum(r.status in ("completed", "partial") for r in workers) / len(workers),
            "citation_coverage": sum(any(i in sources for i in f.source_ids) for _, f in claims) / max(len(claims), 1),
            "report_completeness": sum(f"## {n}" in md for n in needed) / len(needed),
        })
    keys = [k for k in runs[0] if k != "ticker"]
    summary = {k: round(statistics.mean(r[k] for r in runs), 4) for k in keys}
    (HERE / "results.json").write_text(json.dumps({"provider": settings.data_provider, "summary": summary, "runs": runs}, indent=2))
    with open(HERE / "citation_review.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["ticker", "agent", "claim", "source_urls", "supported"])
        w.writerows(rows)
    print(json.dumps(summary, indent=2))


def score():
    with open(HERE / "citation_review.csv", encoding="utf-8") as fh:
        marks = [r["supported"].strip().lower() for r in csv.DictReader(fh) if r["supported"].strip()]
    if not marks:
        print("No rows marked yet")
    else:
        print(f"Citation correctness: {marks.count('yes') / len(marks):.1%} of {len(marks)} reviewed claims")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--tickers", nargs="+", default=["TCS", "INFY", "RELIANCE"])
    p.add_argument("--market", default="NSE", choices=["NSE", "BSE", "US"])
    p.add_argument("--score", action="store_true")
    a = p.parse_args()
    score() if a.score else run(a.tickers, a.market)
