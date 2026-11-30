# Technical Conditions Catalog

Deterministic, reproducible technical conditions implemented in `backend/app/tools/conditions.py` (`condition_check`). Each condition returns `"true"`, `"false"`, or `"unavailable"` (when history is shorter than the required warm-up window) and is recorded as a `CALCULATED` claim. These conditions describe historical market conditions and are not predictions or recommendations.

| Condition ID | Definition | Inputs | Minimum Window |
|---|---|---|---|
| `price_above_sma20` | Latest close > SMA(20) | `values` | 20 sessions |
| `price_above_sma50` | Latest close > SMA(50) | `values` | 50 sessions |
| `price_above_sma200` | Latest close > SMA(200) | `values` | 200 sessions |
| `price_above_ema20` | Latest close > EMA(20) | `values` | 20 sessions |
| `price_above_ema50` | Latest close > EMA(50) | `values` | 50 sessions |
| `sma50_above_sma200` | SMA(50) > SMA(200), plus latest golden/death cross date | `values`, `dates` | 200 sessions |
| `ema20_above_sma50` | EMA(20) > SMA(50) | `values`, `dates` | 50 sessions |
| `rsi_overbought` | RSI(14) > 70 | `values` | 15 sessions |
| `rsi_oversold` | RSI(14) < 30 | `values` | 15 sessions |
| `macd_above_signal` | MACD(12,26,9) line > signal line, plus latest crossover date | `values`, `dates` | 34 sessions |
| `macd_histogram_positive` | MACD(12,26,9) histogram > 0 | `values` | 34 sessions |
| `new_52w_high_5d` | 5-session max close equals 252-session high | `values` | 6 sessions |

