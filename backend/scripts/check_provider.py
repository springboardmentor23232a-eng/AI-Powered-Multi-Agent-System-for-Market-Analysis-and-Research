"""Live check of the market data provider and (optionally) Gemini.

Usage (from backend/):  python -m scripts.check_provider RELIANCE NSE
                        python -m scripts.check_provider AAPL NASDAQ --agent
"""

import argparse
import json

from app.agents.fundamental_agent import FundamentalAnalysisAgent
from app.agents.llm import get_llm
from app.market_data.markets import AnalysisPeriod, Market
from app.market_data.provider import get_market_data_provider
from app.market_data.validation import summarize_prices, validate_price_history


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("ticker")
    ap.add_argument("market", choices=[m.value for m in Market])
    ap.add_argument("--period", default="1Y", choices=[p.value for p in AnalysisPeriod])
    ap.add_argument("--agent", action="store_true", help="also run the Fundamental Analysis Agent")
    a = ap.parse_args()
    market, period = Market(a.market), AnalysisPeriod(a.period)
    provider = get_market_data_provider()

    print("Search:", [r.model_dump() for r in provider.search(a.ticker, market)][:3])
    history, report = validate_price_history(provider.get_price_history(a.ticker, market, period))
    print("Prices:", json.dumps(summarize_prices(history), default=str))
    print("Validation issues:", len(report.issues))
    profile = provider.get_profile(a.ticker, market)
    print("Profile:", profile.name, "|", profile.sector, "|", profile.currency, profile.current_price)
    fin = provider.get_financials(a.ticker, market)
    print("Statement periods:", sorted(fin.income_statement))

    if a.agent:
        llm = get_llm()
        print("LLM:", llm.model_name if llm else "none (rule-based)")
        out = FundamentalAnalysisAgent(provider, llm).run(a.ticker, market)
        print(json.dumps(out.interpretation.model_dump(), indent=2))
        print("Ungrounded numbers:", out.ungrounded_numbers, "| LLM error:", out.llm_error)


if __name__ == "__main__":
    main()
