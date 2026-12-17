"""Run the risk logic on real stocks (live Yahoo Finance) and print risk level, reliability and every disagreement found.

    cd backend
    .venv/Scripts/python scripts/scan_conflicts.py            # the default list below
    .venv/Scripts/python scripts/scan_conflicts.py INFY:NSE AAPL:NASDAQ

Nothing is stored and nothing is made up: an agent that fails is printed as a failure and the risk agent runs without it,
exactly as in a research task. Needs internet access.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.fundamental_agent import FundamentalAnalysisAgent  # noqa: E402
from app.agents.news_agent import NewsAnalysisAgent  # noqa: E402
from app.agents.risk_agent import RiskAnalysisAgent  # noqa: E402
from app.agents.technical_agent import TechnicalAnalysisAgent  # noqa: E402
from app.market_data.markets import AnalysisPeriod, Market  # noqa: E402
from app.market_data.yfinance_provider import YFinanceProvider  # noqa: E402

DEFAULT = [(t, Market.NSE) for t in ("INFY", "TCS", "WIPRO", "HDFCBANK", "ICICIBANK", "RELIANCE", "TATAMOTORS", "ITC", "SUNPHARMA", "BHARTIARTL")] + \
          [(t, Market.NASDAQ) for t in ("AAPL", "MSFT", "TSLA", "INTC")] + [("NKE", Market.NYSE)]


def scan(provider, ticker: str, market: Market):
    failures, out = {}, {}
    for name, fn in (
        ("technical_analysis", lambda: TechnicalAnalysisAgent(provider, None).run(ticker, market, AnalysisPeriod.ONE_YEAR)),
        ("fundamental_analysis", lambda: FundamentalAnalysisAgent(provider, None).run(ticker, market)),
        ("news_analysis", lambda: NewsAnalysisAgent(provider).run(ticker, market)),
    ):
        try:
            out[name] = fn()
        except Exception as exc:  # reported, never hidden
            failures[name] = f"{type(exc).__name__}: {exc}"
    risk = RiskAnalysisAgent(provider).run(ticker, market, technical=out.get("technical_analysis"), fundamental=out.get("fundamental_analysis"),
                                           news=out.get("news_analysis"), failures=failures)
    return risk, failures


def main(argv: list[str]) -> int:
    targets = [(a.split(":")[0].upper(), Market(a.split(":")[1].upper())) for a in argv] if argv else DEFAULT
    provider = YFinanceProvider()
    summary = []
    for ticker, market in targets:
        t0 = time.time()
        print("=" * 100)
        try:
            risk, failures = scan(provider, ticker, market)
        except Exception as exc:
            print(f"{ticker} ({market.value}): risk analysis FAILED: {type(exc).__name__}: {exc}")
            summary.append((ticker, market.value, "failed", "-", "-", []))
            continue
        ov, rel, conf = risk.overall_risk, risk.reliability, risk.conflicts.conflicts
        print(f"{ticker} ({market.value})  as of {risk.as_of}  [{time.time() - t0:.0f}s]")
        print(f"  risk level {ov.level} ({ov.total_points}/{ov.max_points})   reliability {rel.level} ({rel.penalty} penalty)")
        if failures:
            print("  agents that failed:", "; ".join(f"{k}: {v[:90]}" for k, v in failures.items()))
        flagged = [c.name for c in risk.financial_risks if c.status == "flagged"]
        print("  financial risks flagged:", ", ".join(flagged) or "none")
        print("  signals:", " | ".join(f"{s.agent}/{s.key}={s.stance}" for s in risk.conflicts.signals))
        if conf:
            print(f"  DISAGREEMENTS ({len(conf)}):")
            for c in conf:
                second = f"  VERSUS  {c.second.agent}: {c.second.statement}" if c.second else ""
                print(f"    [{c.severity}/{c.kind}] {c.first.agent}: {c.first.statement}{second}")
        else:
            print("  no disagreement between the findings")
        summary.append((ticker, market.value, ov.level, rel.level, len(conf), [f"{c.severity}/{c.kind}" for c in conf]))
    print("=" * 100)
    print(f"{'stock':<12}{'market':<8}{'risk':<10}{'reliability':<13}{'disagreements'}")
    for t, m, lvl, rel, n, kinds in summary:
        print(f"{t:<12}{m:<8}{lvl:<10}{rel:<13}{n}  {', '.join(kinds)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
