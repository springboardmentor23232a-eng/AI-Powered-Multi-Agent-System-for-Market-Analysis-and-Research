# Veritas Evaluation Report

Provider: yfinance · News: google-news-rss · Tickers: 20 · Generated: 2026-11-25T16:41:51 UTC · Wall time: 125.9s

## Summary

| Metric | Result | Target | Status |
|---|---|---|---|
| Calculation accuracy (vs independent reference, tol 1e-06) | 100.0% of 1085 | 100% | PASS |
| Citation coverage (FACT claims with a stored source) | 100.0% of 281 | ≥95% | PASS |
| Citation correctness, automated (quote found in source) | 100.0% | ≥95% | PASS |
| Source-link coverage | 100.0% (147/147 documents) | report only | n/a |
| Citation correctness, manual audit | see `citation_audit_sample.csv` (40 rows) | label then score | pending |
| Claims verified by the Verifier | 100.0% (1645/1645) | 100% | PASS |
| Task completion rate (all four agents) | 85.0% | report only | n/a |
| Usable report rate (completed + partial) | 100.0% | report only | n/a |
| Report completeness (all required sections) | 100.0% | 100% | PASS |
| Failure drills passed | 5/5 | all | PASS |
| Latency p50 / p95 | 3564 ms / 10414 ms | report only | n/a |
| Cost per report | 0.0 tokens, est. $0.0 at $0.0/Mtok | report only | n/a |

## Calculation accuracy

| Function | Agreed | Total |
|---|---|---|
| book_value_per_share | 20 | 20 |
| cagr | 40 | 40 |
| cash_conversion | 20 | 20 |
| condition_check | 240 | 240 |
| current_ratio | 14 | 14 |
| debt_to_assets | 20 | 20 |
| debt_to_equity | 20 | 20 |
| distance_from_extreme | 40 | 40 |
| ema | 40 | 40 |
| eps | 39 | 39 |
| growth_rate | 57 | 57 |
| historical_volatility | 40 | 40 |
| interest_coverage | 14 | 14 |
| macd | 20 | 20 |
| margin | 113 | 113 |
| max_drawdown | 20 | 20 |
| net_debt | 20 | 20 |
| pb_ratio | 20 | 20 |
| pe_ratio | 20 | 20 |
| peer_median | 24 | 24 |
| peer_rank | 24 | 24 |
| ps_ratio | 20 | 20 |
| roa | 20 | 20 |
| roe | 20 | 20 |
| rsi | 20 | 20 |
| sma | 60 | 60 |
| total_return | 80 | 80 |

Max absolute error: 1.33e-15. Unreferenced functions: 0.

## Claim ledger

| Type | Verified | Total |
|---|---|---|
| FACT | 281 | 281 |
| CALCULATED | 1085 | 1085 |
| INTERPRETATION | 279 | 279 |

## Agent reliability

Status counts: {'completed': 17, 'partial': 3}. Retries used: 2.

| Agent | Success | p50 latency (ms) |
|---|---|---|
| fundamental | 100.0% | 169 |
| news | 85.0% | 1176 |
| risk | 100.0% | 11 |
| technical | 100.0% | 152 |

## Failure drills

| Drill | Result | Detail |
|---|---|---|
| News API down for the whole run | PASS | task=partial, news=unavailable after 3 attempts, news claims=0 |
| News API fails once, then recovers | PASS | news=success, attempts=2 |
| Market data down, stale snapshot available | PASS | task=completed, stale-cache warning in report=True |
| Total outage with no cache | PASS | task=failed, report produced=False |
| Dirty price data (duplicates, null price) | PASS | technical=success, issues reported in limitations=True |

## Replay calibration (technical signal)

Horizon 30 days. Windows: 60, directional calls: 20, hits: 11, hit rate: 55.0% (95% CI (34.2, 74.2)), base rate of up-moves: 41.7%.

A hit rate is only informative relative to the base rate and its confidence interval. Fundamental signal not scored: financial statements are not point-in-time.

## Limitations

- Small sample (one universe, one time window); replay windows overlap and are not independent.
- Manual citation audit is required to measure whether sources truly support claims; the automated check only confirms the quoted text exists.
- Cost uses the assumed per-million-token rate; the offline template LLM uses zero tokens.
- News sentiment labels are AI-classified from headlines and snippets and are not scored here.
