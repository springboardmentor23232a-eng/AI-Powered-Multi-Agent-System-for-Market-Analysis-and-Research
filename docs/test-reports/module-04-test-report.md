# Module 4 test report

**Date:** 2026-12-03
**Overall result:** 196/196 backend tests passed (168 from Modules 1–3 + 28 new), 26/26 frontend tests passed (25 + 1 new), ESLint and the production build passed, and the live data and browser checks passed.

How to re-run:
- Backend: `cd backend` then `pytest` (only this module: `pytest tests/test_technical_indicators.py tests/test_technical_agent.py`)
- Frontend: `cd frontend` then `npm test`

## 1. Indicator tests (`test_technical_indicators.py`)

### Hand-worked examples

| # | Test | Input | Expected | Status |
|---|---|---|---|---|
| 1 | SMA | 1..6, n = 3 | NaN, NaN, 2, 3, 4, 5 | Pass |
| 2 | EMA | 10..14, n = 3 (k = 0.5) | seed 11, then 12, 13 | Pass |
| 3 | EMA after leading gaps | NaN, NaN, 10..13 | starts after the gap | Pass |
| 4 | RSI | 1, 2, 1, 2, 3 with n = 2 | 50, 75, 87.5 (worked out in the test comments) | Pass |
| 5 | RSI extremes | only gains / only losses / flat / too short | 100 / 0 / 50 / NaN | Pass |
| 6 | MACD | random walk | line = EMA12 − EMA26, histogram = line − signal, line starts at day 26, signal at day 34 | Pass |
| 7 | Volatility | log returns ±1% alternating | 0.01·√(n/(n−1))·√252; flat → 0; one price → None | Pass |
| 8 | Rolling volatility | same, 20-day window | first value on day 21, value as above | Pass |
| 9 | Trend line | exactly +0.1% a day | slope e^0.252 − 1, R² = 1 | Pass |

### Second implementation (plain Python loops, written separately in the test file)

| # | Indicator | Data | Tolerance | Status |
|---|---|---|---|---|
| 10 | SMA 50 | 600-day random walk (fixed seed) | relative 1e-10, every value | Pass |
| 11 | EMA 20 | same | relative 1e-10, every value | Pass |
| 12 | RSI 14 | same | relative 1e-10, every value | Pass |

### Outside reference: the open-source `ta` library (v0.11.0)

| # | Indicator | Compared from day | Max difference allowed | Status |
|---|---|---|---|---|
| 13 | SMA 50, EMA 20, RSI 14, MACD line, signal, histogram | 150 | 1e-9 (SMA), 1e-6 (EMA), 1e-3 (RSI), 1e-4 (MACD) | Pass |

`ta` seeds its averages with the first price instead of an SMA, so the first values differ; after the warm-up the measured differences were about 1e-8 (EMA), 1e-5 (RSI) and 3e-6 (MACD).

## 2. Agent tests (`test_technical_agent.py`)

| # | Test case | Expected result | Status |
|---|---|---|---|
| 14 | Result shape (INFY, 1Y) | success, ~1 year of chart rows, all 11 series the same length, indicators present, as-of date, source | Pass |
| 15 | Warm-up | SMA200 and RSI have values from the first chart day of a 6M request | Pass |
| 16 | Period statistics | return = last / first close of the period; high / low cover the chart | Pass |
| 17 | Steady rise (+0.2% a day) | verdict upward; price and SMA50 above SMA200; near 52-week high; RSI overbought; slope e^0.504 − 1, R² 1 | Pass |
| 18 | Steady fall | verdict downward; price below SMA50; RSI oversold; negative return | Pass |
| 19 | Sideways (sine wave) | mixed or insufficient data | Pass |
| 20 | 120 days of history | success, `short_for_sma200` note, SMA50/200 rule not triggered | Pass |
| 21 | 15 days of history | status unavailable, reason in the summary | Pass |
| 22 | Unknown stock | unavailable, no conditions, empty chart | Pass |
| 23 | Summary and limitations | "not a prediction", PDF disclaimer present, trend findings | Pass |
| 24 | Crossover helper | detects up / down crossings, ignores crossings older than the window | Pass |
| 25–28 | API | login required; 6M result for `infy` with matching series lengths; period `9Y` → 422; unknown → unavailable, provider down → 503 | Pass |

## 3. Frontend test (`stock.test.jsx`, new)

| # | Test case | Expected result | Status |
|---|---|---|---|
| 1 | Technical tab | verdict "Mixed signals", summary, −13.60% return; price chart with Close + SMA 50 + SMA 200, ticking EMA 20 adds a line; RSI and MACD charts; conditions table with 3 rules; choosing 3M re-runs the agent for 3M | Pass |

## 4. Live data check (real Yahoo Finance, 2026-12-03)

| Stock | Period | Verdict | Bullish / bearish | Notes |
|---|---|---|---|---|
| RELIANCE (NSE) | 1Y | mixed | 3 / 3 | above SMA50 and SMA200 but SMA50 < SMA200; MACD just crossed below its signal |
| AAPL (NASDAQ) | 6M | upward | 5 / 2 | above all averages, near the 52-week high; MACD bearish crossover |
| TCS (NSE) | 1M | upward | 5 / 1 | MACD bullish crossover |
| RELIANCE (BSE) | 1Y | unavailable | – | provider history incomplete (see Module 2) |

## 5. Browser check

`/stocks/NASDAQ/AAPL` → Technical: verdict and summary, return / trend line / R² / volatility / RSI figures, price chart with SMA 50 and SMA 200 (overlays switch on and off), RSI chart with 70/30 lines, MACD with coloured histogram, conditions table, indicator values with descriptions, data checks, limitations and sources all display.
