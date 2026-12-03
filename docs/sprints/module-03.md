# Sprint 3: Module 3 (Fundamental Analysis Agent)

**Sprint goal:** an agent that reads a company's annual statements and explains its growth, profitability, debt and valuation with numbers that can be traced back to the source data, compared with peers, and checked for missing or inconsistent information.

**Status:** Done

## How the agent works

```
GET /agents/fundamental/{market}/{ticker}
        │
        ▼
FundamentalAnalysisAgent.run(ticker, market)
  1. MarketDataService.get_financials()  ── none? → status "unavailable" (no invented numbers)
  2. get_profile() + get_info()          ── sector (bank or not), provider ratios for cross-checking
  3. get_history_frame(1M)               ── latest share price
  4. currency check                      ── statements in USD, price in INR? convert with USDINR=X
  5. consistency checks                  ── missing items, balance sheet gaps, negative equity, ...
  6. metrics (ratios.py)                 ── 15 ratios, each with formula + inputs + assessment
  7. peers (peers.py)                    ── provider figures for the peer group, ranks
  8. findings, overall verdict, summary  ── rule-based text
        │
        ▼
FundamentalAnalysis (Pydantic) ── stored in agent_results.output_json from Module 7
```

## Metrics and assessment ranges

| Category | Metric | Formula | Strong | Weak |
|---|---|---|---|---|
| Growth | Revenue growth | revenue / previous revenue − 1 | ≥ 10% | < 0% |
| Growth | Revenue CAGR | (latest / earliest)^(1/years) − 1 | ≥ 10% | < 0% |
| Growth | Net income growth | net income / previous − 1 | ≥ 10% | < 0% |
| Profitability | Gross margin | gross profit / revenue | ≥ 40% | < 20% |
| Profitability | Operating margin | operating income / revenue | ≥ 20% | < 10% |
| Profitability | Net margin | net income / revenue | ≥ 15% | < 5% |
| Profitability | ROE | net income / average equity | ≥ 15% | < 8% |
| Profitability | ROA | net income / average assets | ≥ 7% (banks ≥ 1%) | < 3% (banks < 0.5%) |
| Financial health | Debt to equity | total debt / equity | ≤ 0.5 | > 1.5 |
| Financial health | Current ratio | current assets / current liabilities | ≥ 1.5 | < 1.0 |
| Financial health | Interest coverage | operating income / interest expense | ≥ 5x | < 2x |
| Financial health | Free cash flow margin | free cash flow / revenue | ≥ 10% | < 0% |
| Valuation | P/E | price / diluted EPS | < 15 = low | > 30 = high |
| Valuation | P/B | price / (equity / shares) | < 1.5 = low | > 5 = high |
| Valuation | P/S | market cap / revenue | < 1 = low | > 8 = high |

Between the two ranges a metric is "moderate" (valuation: "fair"). The overall verdict is strong when the net share of good measures is at least 30%, weak when the net share of weak measures is at least 30%, otherwise mixed. Valuation is not part of the verdict.

## Design decisions

| Decision | Reason |
|---|---|
| Ratios as small pure functions returning `None` when not meaningful | Easy to verify by hand; a missing input or negative equity never crashes the analysis or produces a misleading number |
| Every metric carries its formula, inputs and fiscal year | The PDF asks to distinguish facts, calculations and interpretations. Anyone can recompute any number |
| The provider's own figure shown next to ours | A free, independent cross-check on every run (e.g. Infosys P/E 15.15 vs provider 15.34) |
| Rule-based summary instead of an LLM in this module | Same data → same text, no API cost, no risk of invented numbers. The LLM is planned for planning and report writing (Modules 7–8), where it will receive this structured output |
| Hand-picked peer groups (11 groups, ~50 stocks) | Free sources have no reliable competitor list. Stocks outside the groups get no peer table, and the result says so |
| Peer table uses provider trailing figures | All peers are measured the same way, without downloading five sets of statements |
| Bank-specific handling (`sector = Financial Services`) | Gross margin, current ratio and debt-to-equity do not apply to banks; ROA uses bank ranges |

## Product backlog and task status

| ID | Story / task | Priority | Status |
|---|---|---|---|
| M3-01 | Ratio formulas (growth, CAGR, margins, ROE, ROA, D/E, current ratio, interest coverage, EPS, P/E, P/B, P/S) | Must | Done |
| M3-02 | Validate formulas by hand and against independent reference data (Kaggle 10-K dataset) | Must | Done |
| M3-03 | Agent output schema (`FundamentalAnalysis`) with typed metrics, findings, issues, sources | Must | Done |
| M3-04 | Revenue, earnings, profitability and debt analysis with assessments | Must | Done |
| M3-05 | Historical comparison (up to 4–5 years) | Must | Done |
| M3-06 | Peer comparison with ranks | Should | Done |
| M3-07 | Missing / inconsistent data detection | Must | Done |
| M3-08 | Currency conversion when statements and price use different currencies | Should | Done |
| M3-09 | `GET /agents/fundamental/{market}/{ticker}` | Must | Done |
| M3-10 | Fundamentals tab in the React app | Must | Done |
| M3-11 | Tests and documentation | Must | Done |

## Requirements review against the PDF

| PDF requirement (Module 3) | Where | Result |
|---|---|---|
| Revenue and earnings analysis | revenue / net income growth, CAGR, history table and chart | Met |
| Profitability analysis | gross, operating, net margin, ROE, ROA | Met |
| Debt and financial stability analysis | D/E, current ratio, interest coverage, FCF margin | Met |
| P/E, P/B and ROE when the data is available | `pe`, `pb`, `roe`; `None` + note when not meaningful | Met |
| Historical financial performance comparison | `history` (newest first) + chart | Met |
| Peer comparison where comparable data is available | `peers` with ranks; explicit note when no group | Met |
| Identification of missing or inconsistent information | `data_issues` (8 checks) | Met |
| Milestone 2: fundamental calculations verified | hand-calculated tests + Kaggle reference + provider cross-check | Met |
| Milestone 2: agents return structured outputs | Pydantic `FundamentalAnalysis` | Met |

## Data checks

| Code | When |
|---|---|
| `missing_items` | The provider did not report some standard line items |
| `single_year` | Only one fiscal year (no growth possible) |
| `outdated_statements` | Latest statement ends more than 15 months ago |
| `balance_sheet_gap` | Assets ≠ liabilities + equity by more than 2% (usually minority interest) |
| `net_income_above_revenue` | One-off gain or data error |
| `negative_equity` | ROE and P/B not meaningful |
| `unusual_revenue_change` | Revenue more than doubled or halved (acquisition, sale, restatement) |
| `currency_converted` / `currency_mismatch` | Statements and price in different currencies |

## Bugs and findings during the sprint

| # | Finding | How found | Fix |
|---|---|---|---|
| 1 | ROE used average equity even when this year's equity was negative, giving 440% | Unit test with injected negative equity | ROE and ROA return `None` if either year's base is zero or negative |
| 2 | Yahoo reports Infosys statements in USD while INFY trades in INR, so valuation was skipped | Browser check with live data | Price converted with the `USDINR=X` rate; the rate is recorded as a source |
| 3 | The first "overall" rule called Reliance "strong" although 9 of 12 measures were only moderate | Live run | Verdict now uses the net share of good / weak measures (30% threshold) |
| 4 | Summary said "covers interest n/a" for Apple (no interest expense reported) | Live run | Missing parts are left out of the sentence |
| 5 | The balance sheet note was repeated once per year | Live run | One note listing all affected years |
| 6 | McDonald's has negative equity in the reference dataset | Reference test | Our ROE is deliberately "not meaningful" there; the test checks for that |

## Known issues and limitations

1. **Annual data only.** Quarterly results after the last fiscal year are not included; the provider's trailing figures are shown next to ours for comparison.
2. **Rule-of-thumb ranges.** "Strong" and "weak" use one set of thresholds for all industries (banks excepted). The peer table is the better comparison.
3. **Peer groups are hand-picked** and cover about 50 large stocks.
4. **Diluted EPS is missing for many Indian companies on Yahoo.** EPS is then calculated as net income / shares outstanding, and the metric note says so.
5. **Results are not saved yet.** Storing them in `agent_results` is part of the Supervisor workflow (Module 7).
