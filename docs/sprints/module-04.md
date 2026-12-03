# Sprint 4: Module 4 (Technical Analysis Agent)

**Sprint goal:** an agent that studies a stock's price history with standard indicators (SMA, EMA, RSI, MACD, volatility), checks a fixed list of technical conditions and explains whether they show an upward trend, a downward trend or mixed signals, with charts.

**Status:** Done

## How the agent works

```
GET /agents/technical/{market}/{ticker}?period=1Y
        │
        ▼
TechnicalAnalysisAgent.run(ticker, market, period)
  1. MarketDataService.get_history_frame(period, extra_days=300)
         validated prices for the period + 300 earlier days (warm-up so SMA200 exists on day 1)
         fewer than 30 rows → status "unavailable"
  2. indicators.py   SMA 20/50/200, EMA 20/50, RSI 14, MACD 12/26/9, 20-day volatility
  3. conditions.py   10 predefined rules on the latest values → bullish / bearish / neutral
  4. verdict         upward / downward / mixed (rule below)
  5. statistics      period return, trend line (slope + R²), volatility, high / low  ── requested period only
  6. chart series, findings, summary
        │
        ▼
TechnicalAnalysis (Pydantic)
```

## Indicators

| Indicator | Definition used |
|---|---|
| SMA(n) | average of the last n closes |
| EMA(n) | first value = SMA of the first n closes, then EMA = close·k + previous EMA·(1−k), k = 2/(n+1) |
| RSI(14) | Wilder: first average gain/loss = plain average of 14 changes, then avg = (prev·13 + today)/14; RSI = 100 − 100/(1 + avg gain / avg loss) |
| MACD | EMA(12) − EMA(26); signal = EMA(9) of MACD; histogram = MACD − signal |
| Volatility | standard deviation of daily log returns × √252 (whole period, and rolling 20 days) |
| Trend line | least-squares line through log prices: slope → % per year, R² → how closely prices followed it |

## Predefined conditions

| Key | Bullish when | Bearish when |
|---|---|---|
| `price_vs_sma50` | close > SMA50 | close < SMA50 |
| `price_vs_sma200` | close > SMA200 | close < SMA200 |
| `sma50_vs_sma200` | SMA50 > SMA200 (long-term uptrend) | SMA50 < SMA200 |
| `golden_death_cross` | SMA50 crossed above SMA200 in the last 20 days | crossed below |
| `ema20_vs_ema50` | EMA20 > EMA50 (short-term uptrend) | EMA20 < EMA50 |
| `rsi_level` | RSI < 30 (oversold) | RSI > 70 (overbought) |
| `macd_vs_signal` | MACD > signal | MACD < signal |
| `macd_cross` | MACD crossed above signal in the last 10 days | crossed below |
| `range_position` | close within 5% of the 52-week high | within 5% of the 52-week low |
| `volatility_regime` | informational only: 20-day volatility > 1.5× its one-year median | |

**Verdict:** upward when bullish − bearish ≥ 2 and the close is above SMA50; downward when bearish − bullish ≥ 2 and the close is below SMA50; otherwise mixed. Fewer than 3 triggered conditions → insufficient data.

## Design decisions

| Decision | Reason |
|---|---|
| Indicators written out in our own code instead of a library | Every formula is visible and explainable; the library `ta` is used only in tests as an outside reference |
| 300 days of warm-up history | A 200-day average needs ~200 trading days before its first value. Without warm-up a 6-month chart would have no SMA200 at all |
| Statistics (return, trend, volatility, high/low) only over the chosen period | They answer "what happened in this period", while indicators need the longer history |
| Fixed, documented conditions and a counting rule for the verdict | Reproducible and explainable; the PDF asks for "identification of predefined technical conditions" |
| Volatility regime is informational | High volatility is a risk signal, not a direction, so it does not push the verdict either way |
| The agent returns chart series | The frontend draws exactly the numbers the agent used for its conditions |
| Disclaimer in the summary and the limitations | The PDF states that indicators "should not be treated as guaranteed predictions" |

## Product backlog and task status

| ID | Story / task | Priority | Status |
|---|---|---|---|
| M4-01 | SMA, EMA, RSI, MACD, historical volatility, trend line | Must | Done |
| M4-02 | Validate indicators: hand examples, independent loop implementation, `ta` library | Must | Done |
| M4-03 | Warm-up history so long averages exist for the whole chart | Must | Done |
| M4-04 | Predefined technical conditions (10) | Must | Done |
| M4-05 | Upward / downward / mixed verdict with summary and findings | Must | Done |
| M4-06 | `GET /agents/technical/{market}/{ticker}?period=` | Must | Done |
| M4-07 | Technical tab: price + moving averages, RSI and MACD charts, conditions table | Must | Done |
| M4-08 | Tests and documentation | Must | Done |

## Requirements review against the PDF

| PDF requirement (Module 4) | Where | Result |
|---|---|---|
| Historical price trend analysis | period return, trend line slope and R² | Met |
| Simple Moving Average (SMA) | SMA 20 / 50 / 200 | Met |
| Exponential Moving Average (EMA) | EMA 20 / 50 | Met |
| Relative Strength Index (RSI) | RSI 14 (Wilder) + chart | Met |
| MACD | 12 / 26 / 9 + chart | Met |
| Historical volatility calculation | whole-period and rolling 20-day | Met |
| Price and indicator charts | Technical tab (3 Plotly charts) | Met |
| Identification of predefined technical conditions | `conditions.py`, conditions table | Met |
| Explains upward trend, downward trend or mixed signals | `verdict` + summary | Met |
| Indicators are not predictions | summary sentence + limitations | Met |
| Milestone 2: technical indicators validated, technical charts available | tests + Technical tab | Met |

## Bugs and findings during the sprint

| # | Finding | How found | Action |
|---|---|---|---|
| 1 | `ta` gives slightly different early EMA/RSI values | Reference test | `ta` starts the average from the first price instead of an SMA seed. Values agree to within 0.00001 after a 150-day warm-up, which the test checks |
| 2 | One year of fake test data has 263 weekdays, real exchanges ~250 trading days | Test failure | Test range widened; explained in the test |
| 3 | RELIANCE on BSE has almost no history on Yahoo | Live run | Agent returns "unavailable" with the reason, instead of indicators on 1 day of data |

## Known issues and limitations

1. **Prices are not adjusted for dividends**, and splits appear as large one-day moves (flagged by the Module 2 data checks).
2. **Thresholds are standard textbook values** (RSI 70/30, 5% from the 52-week high, etc.) and are not tuned per stock.
3. **The latest bar can be incomplete during market hours**, because Yahoo returns today's partial candle.
4. **Results are not saved yet**; the Supervisor stores agent results from Module 7.
