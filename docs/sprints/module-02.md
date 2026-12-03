# Sprint 2: Module 2 (Stock Search and Market Data Collection)

**Sprint goal:** let a signed-in user find a company by name or ticker on NSE, BSE, NYSE or Nasdaq and see its validated price history, company profile and financial statements, with the source and retrieval time of every piece of data.

**Status:** Done

## Design decisions

| Decision | Reason |
|---|---|
| Yahoo Finance through the `yfinance` library | Free, no API key, covers all four markets the app supports (NSE `.NS`, BSE `.BO`, NYSE and Nasdaq) and has prices, profiles and annual statements in one place |
| A `MarketDataProvider` interface with one Yahoo implementation | The rest of the app never imports yfinance directly. Tests swap in an offline fake, and another provider (Alpha Vantage, NSE API) can be added later without touching agents or routes |
| Validation in its own module (`validation.py`) | The same checks run on every download, and each rule has its own unit test |
| Fix or drop bad rows, and always report what was done | The PDF asks to "validate missing values, duplicate dates, and inconsistent data". Silently fixing data would hide problems from the user |
| Statements reduced to ~22 named line items | Yahoo uses 40–80 rows with names that differ between companies. Agents need stable keys (`total_revenue`, `net_income`, ...). Items that cannot be found are listed as missing, never guessed |
| 15-minute in-memory cache | Opening a stock page makes 3–4 provider calls; the cache keeps repeat visits fast and avoids rate limits. Configurable with `MARKET_DATA_CACHE_SECONDS` |
| Source + timestamp returned with the data, not yet stored in `source_documents` | `source_documents` rows belong to a research task (`task_id`), and tasks are created by the Supervisor in Module 7. The same `DataSource` object will be saved there then |

## Product backlog and task status

| ID | Story / task | Priority | Status |
|---|---|---|---|
| M2-01 | Add the missing `.env.example` files (left out of the Module 1 upload) | Must | Done |
| M2-02 | Map ticker + market to provider symbols (`.NS`, `.BO`, none for US) | Must | Done |
| M2-03 | Search companies by name or ticker, equities only, optional market filter | Must | Done |
| M2-04 | Daily OHLCV history for 1M–5Y | Must | Done |
| M2-05 | Company profile (sector, industry, market cap, description, website) | Must | Done |
| M2-06 | Annual income statement, balance sheet and cash flow (up to 5 years) | Must | Done |
| M2-07 | Source URL and retrieval time on every response | Must | Done |
| M2-08 | Validation: missing values, duplicate dates, inconsistent prices, future dates, zero volume, gaps, extreme moves, short history | Must | Done |
| M2-09 | `/stocks/*` API endpoints with 404 for unknown symbols and 503 for provider outages | Must | Done |
| M2-10 | Watchlist checks that the stock exists (closes Module 1 known issue #1) | Should | Done |
| M2-11 | React: search box, stock page with candlestick + volume chart, key figures, data quality, profile, statements | Must | Done |
| M2-12 | Tests (offline fake provider) and documentation | Must | Done |

## Requirements review against the PDF

| PDF requirement (Module 2) | Where | Result |
|---|---|---|
| Search for companies using their name or ticker symbol | `GET /stocks/search`, `StockSearch.jsx` | Met |
| Retrieve historical stock prices | `GET /stocks/{market}/{ticker}/history` | Met |
| Collect OHLCV data | `PriceBar` (open, high, low, close, adj_close, volume) | Met |
| Retrieve company profiles and financial statements | `/profile`, `/financials` | Met |
| Record data sources and retrieval timestamps | `DataSource` on every response, shown under each card | Met (stored in DB from Module 7) |
| Validate missing values, duplicate dates and inconsistent data | `services/market_data/validation.py`, Data quality card | Met |
| Support NSE/BSE or NYSE/Nasdaq | All four, selected per request | Met |
| Milestone 1: stock search and historical price retrieval | as above | Met |
| Milestone 1: basic stock search interface functional | header search + stock page | Met |

## Validation rules

| Code | Severity | What happens |
|---|---|---|
| `no_data` | error | Nothing to show; the API answers 404 |
| `unsorted_dates` | info | Rows sorted by date |
| `duplicate_dates` | warning | Last row per date kept |
| `future_dates` | error | Rows removed |
| `missing_prices` | warning | Rows with a missing or non-numeric open/high/low/close removed |
| `non_positive_prices` | error | Rows with a price ≤ 0 removed |
| `high_below_low` | error | Impossible rows removed |
| `open_close_outside_range` | warning | Kept, but flagged (0.5% tolerance for rounding) |
| `missing_volume` | info | Set to 0 |
| `zero_volume` | info | Kept (holiday entries, trading halts) |
| `long_gaps` | info | Gaps of more than 7 calendar days are listed |
| `extreme_moves` | warning | One-day moves above 25% are listed (split or bad tick) |
| `short_history` | warning | Fewer than 60% of the expected trading days survived |

## Bugs and findings during the sprint

| # | Finding | How found | Action |
|---|---|---|---|
| 1 | Yahoo returns only ~15 days of 1-year history for `RELIANCE.BO` (BSE), while `RELIANCE.NS` has the full year | Live check of all four markets | Added the `short_history` warning so the user sees the gap instead of a misleading chart |
| 2 | Statements showed an empty "FY 2022" column for Reliance | Browser check | Years where every line item is empty are now dropped |
| 3 | `react-plotly.js` pulled in the full `plotly.js` package (≈220 npm packages) as a peer dependency | `npm ls` | Replaced it with a 40-line wrapper around the smaller `plotly.js-finance-dist-min` bundle |
| 4 | The header scrolled away on long stock pages, so search was out of reach | Browser check | Header is now sticky |
| 5 | ESLint `react-hooks/set-state-in-effect` errors in the first version of the stock page | `npm run lint` | Data loading moved into a `useApiData` hook that stores results with their request key |

## Known issues and limitations

1. **Yahoo Finance is an unofficial source.** yfinance reads Yahoo's public web endpoints. It is fine for a research project but has no service guarantee; outages are reported as HTTP 503 and the UI shows a clear message.
2. **BSE history can be incomplete on Yahoo** (finding #1). NSE data for the same company is complete, and the app warns about the gap.
3. **Banks and insurers have no gross profit, operating income or current assets** in their statements. These are listed under "Not reported by the provider" rather than estimated.
4. **The cache is per process and in memory.** It is cleared on restart, which is acceptable for a single server.
5. **Sources are not stored in `source_documents` yet** (see design decisions).
