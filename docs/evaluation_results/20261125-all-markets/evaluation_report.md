# Veritas Evaluation Report

Provider: yfinance · News: google-news-rss · Tickers: 59 · Generated: 2026-11-25T17:50:51 UTC · Wall time: 159.1s

## Summary

| Metric | Result | Target | Status |
|---|---|---|---|
| Calculation accuracy (vs independent reference, tol 1e-06) | 100.0% of 2791 | 100% | PASS |
| Citation coverage (FACT claims with a stored source) | 100.0% of 942 | ≥95% | PASS |
| Citation correctness, automated (quote found in source) | 100.0% | ≥95% | PASS |
| Source-link coverage | 100.0% (565/565 documents) | report only | n/a |
| Citation correctness, manual audit | see `citation_audit_sample.csv` (40 rows) | label then score | pending |
| Claims verified by the Verifier | 100.0% (4443/4443) | 100% | PASS |
| Task completion rate (all four agents) | 69.49% | report only | n/a |
| Usable report rate (completed + partial) | 100.0% | report only | n/a |
| Report completeness (all required sections) | 100.0% | 100% | PASS |
| Failure drills passed | 5/5 | all | PASS |
| Latency p50 / p95 | 2048 ms / 6688 ms | report only | n/a |
| Cost per report | 0.0 tokens, est. $0.0 at $0.0/Mtok | report only | n/a |

## Calculation accuracy

| Function | Agreed | Total |
|---|---|---|
| book_value_per_share | 59 | 59 |
| cagr | 117 | 117 |
| cash_conversion | 59 | 59 |
| condition_check | 540 | 540 |
| current_ratio | 43 | 43 |
| debt_to_assets | 58 | 58 |
| debt_to_equity | 58 | 58 |
| distance_from_extreme | 90 | 90 |
| ema | 90 | 90 |
| eps | 116 | 116 |
| growth_rate | 171 | 171 |
| historical_volatility | 90 | 90 |
| interest_coverage | 42 | 42 |
| macd | 45 | 45 |
| margin | 347 | 347 |
| max_drawdown | 45 | 45 |
| net_debt | 58 | 58 |
| pb_ratio | 45 | 45 |
| pe_ratio | 45 | 45 |
| peer_median | 75 | 75 |
| peer_rank | 75 | 75 |
| ps_ratio | 45 | 45 |
| roa | 59 | 59 |
| roe | 59 | 59 |
| rsi | 45 | 45 |
| sma | 135 | 135 |
| total_return | 180 | 180 |

Max absolute error: 1.33e-15. Unreferenced functions: 0.

## Claim ledger

| Type | Verified | Total |
|---|---|---|
| FACT | 942 | 942 |
| CALCULATED | 2791 | 2791 |
| INTERPRETATION | 710 | 710 |

## Agent reliability

Status counts: {'completed': 41, 'partial': 18}. Retries used: 0.

| Agent | Success | p50 latency (ms) |
|---|---|---|
| fundamental | 100.0% | 172 |
| news | 84.75% | 897 |
| risk | 76.27% | 12 |
| technical | 76.27% | 147 |

## Failure drills

| Drill | Result | Detail |
|---|---|---|
| News API down for the whole run | PASS | task=partial, news=unavailable after 3 attempts, news claims=0 |
| News API fails once, then recovers | PASS | news=success, attempts=2 |
| Market data down, stale snapshot available | PASS | task=completed, stale-cache warning in report=True |
| Total outage with no cache | PASS | task=failed, report produced=False |
| Dirty price data (duplicates, null price) | PASS | technical=success, issues reported in limitations=True |

## Replay calibration (technical signal)

Horizon 30 days. Windows: 135, directional calls: 48, hits: 28, hit rate: 58.3% (95% CI (44.3, 71.2)), base rate of up-moves: 43.7%.

A hit rate is only informative relative to the base rate and its confidence interval. Fundamental signal not scored: financial statements are not point-in-time.

## Limitations

- Small sample (one universe, one time window); replay windows overlap and are not independent.
- Manual citation audit is required to measure whether sources truly support claims; the automated check only confirms the quoted text exists.
- Cost uses the assumed per-million-token rate; the offline template LLM uses zero tokens.
- News sentiment labels are AI-classified from headlines and snippets and are not scored here.
