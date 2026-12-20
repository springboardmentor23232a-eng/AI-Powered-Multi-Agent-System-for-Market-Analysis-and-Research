# Evaluation results

Run on 2026-12-18T03:28:23+00:00 UTC with providers: market data = **demo**, news = **demo**, announcements = **demo**, LLM = **none**. Analysis period: 1Y.

Reproduce with `python -m app.tools.evaluate --benchmark --markdown ../docs/EVALUATION.md` (all numbers below come from that command).

> These numbers were produced with the OFFLINE DEMO data provider (synthetic prices). Calculation, citation and recovery results are valid, but response times exclude real network latency. Re-run with `MARKET_DATA_PROVIDER=yahoo` on your machine to evaluate real data.

## Summary

| Metric | Result | How it is measured |
|---|---|---|
| Calculation accuracy | 100.0% | Report numbers vs an independent pandas/numpy recalculation (returns, volatility, drawdown, VaR, SMA/EMA/RSI/MACD, every financial ratio) |
| Citation coverage | 100.0% | Factual/calculated statements and news items that point to a recorded source |
| Citation correctness | 100.0% | Link format, retrieval time, synthetic flag, stored headline, link and SHA-256 hash all match |
| Agent completion rate | 100.0% | Agent runs that ended Completed (24 runs) |
| Error recovery (failure injection) | 40.0% | 2 of 5 agents that failed were saved by retries. This count INCLUDES the scenarios where an agent was made to fail permanently (those can never recover), so only the two transient-failure scenarios below measure recovery itself |
| Response time | mean 0.039 s, median 0.035 s, p95 0.069 s | Task started -> completed |
| Operational cost per task | $0.0 | LLM tokens x LLM_*_PRICE_PER_MTOK; market, news and filing sources are free |
| Report completeness | 100.0% | 12 required parts (summary, overview, 4 sections, sources, limitations, disclaimer, conflicts, 2 charts) |

## Per-stock results

| Stock | Status | Time (s) | Calc. accuracy | Citation coverage | Citation correctness | Completeness |
|---|---|---|---|---|---|---|
| AAPL (NASDAQ) | Completed | 0.035 | 100.0% (24/24) | 100.0% | 100.0% | 100.0% |
| MSFT (NASDAQ) | Completed | 0.03 | 100.0% (24/24) | 100.0% | 100.0% | 100.0% |
| NVDA (NASDAQ) | Completed | 0.026 | 100.0% (24/24) | 100.0% | 100.0% | 100.0% |
| TCS (NSE) | Completed | 0.035 | 100.0% (28/28) | 100.0% | 100.0% | 100.0% |
| RELIANCE (NSE) | Completed | 0.039 | 100.0% (28/28) | 100.0% | 100.0% | 100.0% |
| INFY (NSE) | Completed | 0.069 | 100.0% (28/28) | 100.0% | 100.0% | 100.0% |

## Failure-recovery tests

| Scenario | Expected | Observed | Result |
|---|---|---|---|
| News agent crashes once | Retried once, then Completed | status Completed; attempts {'fundamental': 1, 'technical': 1, 'news': 2, 'risk': 1} | PASS |
| Technical agent crashes twice (the retry limit) | Retried twice, then Completed | status Completed; attempts {'fundamental': 1, 'technical': 3, 'news': 1, 'risk': 1} | PASS |
| News agent never works | Report is still written; the news section says it is unavailable | status Completed; attempts {'fundamental': 1, 'technical': 1, 'news': 3, 'risk': 1} | PASS |
| Technical AND fundamental never work | Task is marked Failed with a clear message; no report is invented | status Failed: Neither the technical nor the fundamental analysis could be completed, so no report was written. | PASS |

## Notes and honest limits

- Accuracy compares the system with a second implementation of the same textbook formulas; it proves the arithmetic, not that the formulas suit every company.
- Citation checks prove a statement points to a stored retrieval, not that the publisher's article says what the headline implies (news articles are scored from headline and summary only).
- VaR is compared with a tolerance of 0.35 percentage points because percentile conventions differ; EMA/RSI/MACD allow a small tolerance because they depend on the whole history.
- 5-year analysis windows are partly skipped for price statistics, because only the latest 300 daily bars are stored in the report.
- Response time depends on network speed and on Yahoo's response time when real data is used.
