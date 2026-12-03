# Module 2 test report

**Date:** 2026-12-03
**Overall result:** 136/136 backend tests passed (85 from Module 1 + 51 new), 23/23 frontend tests passed (15 + 8 new), ESLint and the production build passed, and the live data and browser checks passed.

How to re-run:
- Backend: `cd backend` then `pytest`
- Frontend: `cd frontend` then `npm test`

All automated tests use an offline fake provider (`backend/tests/fake_market.py`), so they give the same result every time and need no internet.

## Backend: new test cases

| # | Test case | Input / scenario | Expected result | Status |
|---|---|---|---|---|
| **Validation** (`test_market_validation.py`) ||||
| 1 | Clean data | 3 good rows | usable, no issues | Pass |
| 2 | Empty data | no rows | not usable, `no_data` | Pass |
| 3 | Duplicate dates | same date twice | last row kept, `duplicate_dates` | Pass |
| 4 | Unsorted rows | reversed rows | sorted, `unsorted_dates` | Pass |
| 5 | Missing price | open = None | row removed, example date listed | Pass |
| 6 | Zero / negative price | open = 0, low = −1 | 2 rows removed, severity error | Pass |
| 7 | High below low | high 100, low 104 | row removed | Pass |
| 8 | Close outside range | close above high | row kept, flagged | Pass |
| 9 | Future date | date after "today" | row removed | Pass |
| 10 | Zero and missing volume | 0 and None | both reported, None → 0, int column | Pass |
| 11 | Long gap and extreme move | 16-day gap, +40% | both reported | Pass |
| 12 | Short history | 3 rows, 20 expected | `short_history`; not reported when 4 expected | Pass |
| 13 | Input not modified | validate a frame | original frame unchanged | Pass |
| 14–15 | Non-numeric price (2 cases) | `"abc"`, None | treated as missing | Pass |
| **Market data service** (`test_market_service.py`) ||||
| 16–19 | Symbol mapping (4 cases) | RELIANCE/NSE, RELIANCE/BSE, AAPL/NASDAQ, jpm/NYSE | `.NS`, `.BO`, no suffix; round trip | Pass |
| 20 | Exchange codes | NSI, NMS, NYQ, LSE, None | NSE, NASDAQ, NYSE, None, None | Pass |
| 21 | Search by name | "reliance" | NSE + BSE results, index skipped | Pass |
| 22 | Search with market filter | "reliance", BSE | BSE only | Pass |
| 23 | Search by ticker | "AAPL" | AAPL | Pass |
| 24 | Blank search | spaces | empty list, provider not called | Pass |
| 25 | Price history | RELIANCE, 3M | 64 bars, INR, ordered dates, source URL, timezone-aware time, low ≤ open/close ≤ high | Pass |
| 26 | Bad rows cleaned | duplicate + negative close | both reported, row counts correct | Pass |
| 27 | Extra warm-up days | 6M + 300 days | longer download, trimmed to ~483 days | Pass |
| 28 | Unknown symbol | NOSUCH | `SymbolNotFoundError`, `symbol_exists` False | Pass |
| 29 | Provider outage | provider down | `ProviderUnavailableError` | Pass |
| 30 | Profile | AAPL | name, currency, employees, source | Pass |
| 31 | Statements | INFY | 4 years newest first, revenue growing, no missing items | Pass |
| 32 | Missing items listed | JPM without gross profit etc. | listed in `missing_items` | Pass |
| 33 | Alternative row names | "Operating Revenue" instead of "Total Revenue" | still found | Pass |
| 34 | Empty year dropped | extra all-NaN year | 4 years kept | Pass |
| 35 | No statements | NOSUCH | `SymbolNotFoundError` | Pass |
| 36 | Cache | same request twice, cache on | provider called once | Pass |
| **API** (`test_stocks_api.py`) ||||
| 37 | Login required | 4 endpoints, no token | 401 | Pass |
| 38–39 | Search endpoint | "reliance", with/without BSE filter | correct markets | Pass |
| 40 | Bad search input | empty q, market "LSE" | 422 | Pass |
| 41 | History endpoint | NSE/reliance, 6M | 200, ticker upper-cased, 126 bars, quality + source | Pass |
| 42 | Default period | no period | 1Y, 252 bars | Pass |
| 43 | Bad period / ticker | `7Y`, `<b>` | 422 | Pass |
| 44 | Unknown stock | NOSUCHCO | 404 with the ticker in the message | Pass |
| 45 | Provider outage | provider down | 503 "not responding" | Pass |
| 46 | Profile endpoint | NASDAQ/AAPL | 200, name, source | Pass |
| 47 | Financials endpoint | NSE/INFY | 4 periods, revenue / net income / EPS keys | Pass |
| 48 | Watchlist: unknown stock | NOSUCHCO | 422 "NOSUCHCO was not found on NSE" | Pass |
| 49–50 | Watchlist: real stock (2 cases) | RELIANCE/BSE, JPM/NYSE | 201 | Pass |
| 51 | Watchlist: provider down | TCS while provider down | still 201 | Pass |

## Frontend: new test cases (`stock.test.jsx`)

| # | Test case | Expected result | Status |
|---|---|---|---|
| 1 | Search by name and open a result | 2 results; clicking opens the Reliance page | Pass |
| 2 | Market filter | only the BSE result | Pass |
| 3 | No match | "No listed company matches" | Pass |
| 4 | Stock page content | name, +10.00% change, chart with Price + Volume traces, "5 of 6 rows passed", issue text, statements, missing items, source lines | Pass |
| 5 | Analysis period | first request uses the preferred period (6M); clicking 2Y loads 2Y | Pass |
| 6 | Add to watchlist from stock page | added message; second click says "already in your watchlist" | Pass |
| 7 | Unknown stock | error message and link back | Pass |
| 8 | Watchlist links | AAPL entry links to `/stocks/NASDAQ/AAPL` | Pass |

## Live data check (real Yahoo Finance, 2026-12-03)

| Stock | Market | Result |
|---|---|---|
| RELIANCE | NSE | 247 daily rows for 1Y; one `zero_volume` info row; statements found (EPS not reported) |
| RELIANCE | BSE | Only 14 usable rows → `short_history` warning (provider gap, see sprint finding #1) |
| AAPL | NASDAQ | 251 rows, no issues, all statement items present |
| JPM | NYSE | 251 rows; bank-style statements, 7 items listed as not reported |
| HDFCBANK | NSE | 247 rows; bank-style statements, items listed as not reported |
| Search "infosys" | all | INFY on NYSE, NSE and BSE, plus HCL Infosystems |
| NOSUCHCO | NSE | `symbol_exists` → False |

## Browser check

Backend (uvicorn + SQLite) and frontend (Vite) run locally; signed in as a demo user.
- Search "infosys" in the header shows 4 results with market badges.
- `/stocks/NSE/RELIANCE` shows the candlestick + volume chart, last close and 1Y change, key figures, data quality, company profile and statements, each with "Source: Yahoo Finance · retrieved …".
- The empty FY 2022 column and the non-sticky header were found here and fixed (sprint findings #2 and #4).
