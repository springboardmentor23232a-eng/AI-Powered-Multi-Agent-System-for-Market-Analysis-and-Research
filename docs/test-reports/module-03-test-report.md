# Module 3 test report

**Date:** 2026-12-03
**Overall result:** 168/168 backend tests passed (136 from Modules 1–2 + 32 new), 25/25 frontend tests passed (23 + 2 new), ESLint and the production build passed, and the live data and browser checks passed.

How to re-run:
- Backend: `cd backend` then `pytest` (only this module: `pytest tests/test_fundamental_ratios.py tests/test_fundamental_agent.py`)
- Frontend: `cd frontend` then `npm test`

## 1. Formula tests (`test_fundamental_ratios.py`)

### Hand-calculated examples

| # | Function | Example | Expected | Status |
|---|---|---|---|---|
| 1 | growth | 110 vs 100; 90 vs 100; base 0; base −50 | +10%; −10%; None; None | Pass |
| 2 | cagr | 100 → 133.1 in 3 years | 10.0% (1.1³ = 1.331) | Pass |
| 3 | margin | 25 / 200; −10 / 200; revenue 0 | 12.5%; −5%; None | Pass |
| 4 | return_on_equity | 30 / avg(220, 180) | 15% | Pass |
| 4b | return_on_equity | negative equity this year or last year | None | Pass |
| 5 | return_on_assets | 12 / avg(110, 90) | 12% | Pass |
| 6 | debt_to_equity | 50 / 200; equity 0 or negative | 0.25; None | Pass |
| 7 | current ratio, interest coverage | 150 / 100; 200 / 40 (either sign) | 1.5; 5.0x | Pass |
| 8 | EPS, P/E, P/B, P/S | 1000 / 400; 50 / 2.5; 50 / (2000/400); 20000 / 4000 | 2.5; 20; 10; 5 | Pass |

### Independent reference: Kaggle "Financial Statements of Major Companies (2009–2023)"

The dataset (161 rows, 12 companies, from 10-K reports, Open Database License) is stored in `backend/tests/data/`. It contains revenue, net income and equity together with the ROE and net profit margin calculated by its author. Our functions were run on the raw columns and compared with the author's ratios.

| Check | Rows compared | Tolerance | Result |
|---|---|---|---|
| Net profit margin | 147 (all except Barclays, whose margin uses a different revenue figure) | 0.01 percentage points | 147 / 147 match |
| ROE (net income / year-end equity) | 95 rows of AAPL, AMZN, INTC, MCD, MSFT, NVDA, PYPL | 0.01 percentage points | every positive-equity row matches; MCD negative-equity years correctly return "not meaningful" |
| Revenue growth | Apple FY2021 → FY2022 | 0.01 pp | +7.79% | 

For AIG, Barclays, PG&E, Sears and some Google years the dataset's ROE uses a different equity base (we confirmed by recomputing from its own columns), so those rows are not used for ROE.

## 2. Agent tests (`test_fundamental_agent.py`)

Fake statements follow simple rules (revenue +10% a year, net income 12% of revenue, equity = revenue, debt 40% of revenue, ...), so the expected values are known exactly.

| # | Test case | Expected result | Status |
|---|---|---|---|
| 1 | All metrics vs hand calculation (INFY) | growth 10%, CAGR 10%, gross 40%, operating 20%, net 12%, ROE 0.12·1.331/avg(1.331, 1.21), D/E 0.40, current 1.5, coverage 20x, FCF 10% | Pass |
| 2 | Valuation | P/E = price / EPS, P/B = price / book value per share, price date 2026-11-27 | Pass |
| 3 | Every metric explains itself | formula, inputs and fiscal year present; provider value attached | Pass |
| 4 | History | FY2026 → FY2023, newest first; oldest year has no growth | Pass |
| 5 | Summary, verdict, findings | summary mentions 10.0% revenue change; findings are CALC and INTERP | Pass |
| 6 | Peer comparison | Indian IT group, target marked once, ranks for ROE and P/E | Pass |
| 7 | Peer group lookup | NSE and BSE share a group; NYSE listing of INFY has none; unknown stock has none | Pass |
| 8 | No peer group | empty table with explanation | Pass |
| 9 | Unknown company | status `unavailable`, no metrics, `no_statements` issue | Pass |
| 10 | Bank | no current ratio / gross margin; D/E not graded | Pass |
| 11 | Statements in USD, price in INR | price converted at the fake 80.0 rate; P/E uses the converted price; rate listed as a source | Pass |
| 12 | No exchange rate | valuation skipped with `currency_mismatch` | Pass |
| 13 | EPS not reported | EPS calculated from net income / shares, note says so | Pass |
| 14 | Inconsistent data | net income above revenue, negative equity and balance gap reported; ROE None; summary warns | Pass |
| 15 | Statements 4 years old | `outdated_statements` | Pass |
| 16 | Loss-making company | P/E None with "not meaningful" note; net margin negative | Pass |
| 17–20 | API | login required (401); result for `infy` (upper-cased, 4 categories, sources); unknown stock → `unavailable`; provider down → 503 | Pass |

## 3. Frontend tests (`stock.test.jsx`, new)

| # | Test case | Expected result | Status |
|---|---|---|---|
| 1 | Fundamentals tab | verdict badge, summary, metric cards (7.6%, 0.44x), peer table with 2 companies and ranks, yearly table, chart, data check, INTERP label | Pass |
| 2 | Analysis unavailable | the agent's "unavailable" message is shown | Pass |

## 4. Live data check (real Yahoo Finance, 2026-12-03)

| Stock | Verdict | Our ROE (provider) | Our P/E (provider) | Peers | Data checks |
|---|---|---|---|---|---|
| RELIANCE (NSE) | mixed | 9.2% (8.8%) | 22.38 (22.01) | Indian oil and gas, 4 | missing items, balance sheet gap (minority interest) |
| INFY (NSE) | strong | 31.6% (30.0%) | 15.15 (15.34) | Indian IT services, 5 | price converted at 1 USD = 92.87 INR |
| HDFCBANK (NSE) | strong | 8.9% (11.0%) | 18.83 (18.84) | Indian private banks, 5 | bank rules applied |
| AAPL (NASDAQ) | strong | 142.3% (142.3%) | 38.12 (38.61) | US big tech, 5 | — |
| JPM (NYSE) | strong | 16.1% (18.0%) | 15.14 (13.44) | US banks, 5 | bank rules applied |
| TCS (BSE) | strong | 48.7% (45.6%) | 18.38 (17.52) | Indian IT services, 5 | — |

Our figures use the last annual report; the provider's use the last four quarters, which explains the small differences.

## 5. Browser check

`/stocks/NSE/INFY` → Fundamentals: verdict, summary, metric cards with "How it is calculated", revenue / net income / margin chart, year-by-year table, peer table with ranks, findings, data checks and sources all display. The missing valuation found here led to the currency conversion (sprint finding #2).
