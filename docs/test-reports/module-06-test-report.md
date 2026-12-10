# Module 6 test report

**Date:** 2026-12-11
**Overall result:** 280/280 backend tests passed (246 from Modules 1–5 + 34 new), 29/29 frontend tests passed (28 + 1 new), ESLint and the production build passed, and the live data and browser checks passed.

How to re-run:
- Backend: `cd backend` then `pytest` (only this module: `pytest tests/test_risk_metrics.py tests/test_risk_agent.py`)
- Frontend: `cd frontend` then `npm test`

## 1. Risk measures (`test_risk_metrics.py`, 16 tests)

| # | Test | Input | Expected | Status |
|---|---|---|---|---|
| 1 | Max drawdown | 100, 120, 90, 95, 130, 125 | 25% (120 → 90), peak day 2, trough day 3, recovered day 5, current 1 − 125/130 | Pass |
| 2 | Not recovered | 100, 80, 60, 70 | 40%, no recovery date, current 30% | Pass |
| 3 | Only rising | 1, 2, 3, 4 | 0, no dates | Pass |
| 4 | Drawdown series | 100, 120, 90 | 0, 0, −25% | Pass |
| 5 | Volatility, downside deviation | ±1% alternating | std × √252; √0.00005 × √252; one return → None | Pass |
| 6 | Historical VaR | 500 random returns | equals a hand-written linear-interpolation percentile | Pass |
| 7 | VaR on a known set | −0.50 … 0.49; and only 10 days | manual 5th percentile; None | Pass |
| 8 | Expected shortfall | 500 random returns | average of returns ≤ −VaR, and ≥ VaR | Pass |
| 9 | Normal-model VaR | 500 random returns | −(mean − 1.6449 × std) | Pass |
| 10 | Beta of 2× and −1× the index | constructed returns | beta 2, corr 1; beta −1, corr −1 | Pass |
| 11 | Common days only | 40 vs 35 overlapping days | 35 days compared, beta 2; 10 days → None | Pass |
| 12 | Beta vs numpy | noisy 1.3× stock | equals `np.cov` ratio | Pass |
| 13 | Sharpe and Sortino | +0.2% / −0.1% alternating, rf 2.52% | hand formulas; constant returns → None | Pass |
| 14 | Scenarios without volatility | constant +0.1% a day | bear = base = bull = 100 × 1.001⁶³ | Pass |
| 15 | Scenario spread | random returns | bear < base < bull; bull ÷ base = exp(1.645 σ √63) | Pass |
| 16 | Worst / best stretch | 100, 110, 90, 99, 120 over 2 days | −10% and +33.3%; window too long → None | Pass |

## 2. Agent, cross-checks and API (`test_risk_agent.py`, 18 tests)

| # | Test case | Expected result | Status |
|---|---|---|---|
| 1 | Result shape | score 0–100, level, all key metrics, NIFTY 50 benchmark, chart series aligned, three agent stances, disclaimer | Pass |
| 2 | Score arithmetic | weights sum to 1; score = round(Σ points × weight); level from the thresholds | Pass |
| 3 | Scenarios | bear < base < bull, 63-day horizon, worst/best past present | Pass |
| 4 | US stock | S&P 500 benchmark | Pass |
| 5 | Agents passed in | no statements or news requests are made again | Pass |
| 6 | Volatile, falling stock (≈70% volatility) | level high; "High volatility" and "Deep drawdown" factors | Pass |
| 7 | Unknown stock | unavailable, no score, data factors listed | Pass |
| 8 | **PDF example** | technical upward + net income growth −18% → conflict between technical and fundamental with that evidence | Pass |
| 9 | Strong fundamentals, downward trend | conflict reported | Pass |
| 10 | News vs technical | positive news, downward trend → conflict | Pass |
| 11 | All agree | no conflicts | Pass |
| 12 | Financial red flags | D/E 3 → high debt (high), cover 0.8 → high, loss-making → high, P/E 55 → medium, sector note low | Pass |
| 13 | Banks | D/E 6 is not flagged for a bank | Pass |
| 14 | Legal news | "regulatory probe and lawsuit over fraud" → high-severity news risk | Pass |
| 15 | Missing information | unavailable technical agent and "no official source" listed | Pass |
| 16–18 | API | 401 without login; 6M result with 6 score parts; unknown → unavailable; provider down → 503 | Pass |

## 3. Frontend (`stock.test.jsx`, 1 new)

| # | Test case | Expected result | Status |
|---|---|---|---|
| 1 | Risk tab | 43/100 and "Moderate risk"; 6 score parts with "70 pts × 18%"; agent stances; the conflict; drawdown chart (Drawdown + Price) and histogram; "not recovered yet"; 3 scenarios; risk factor; NIFTY 50 card; choosing 2Y re-runs the agent | Pass |

## 4. Live data check (2026-12-11, period 1Y)

| Stock | Score | Level | Volatility | Max drawdown | VaR 95% | Beta | 3-month bear / bull | Conflicts | Stances (F / T / N) |
|---|---|---|---|---|---|---|---|---|---|
| RELIANCE (NSE) | 35 | moderate | 24.5% | 27.3% | 2.2% | 0.94 | −21.2% / +17.5% | 0 | neutral / neutral / neutral |
| INFY (NSE) | 37 | moderate | 32.9% | 41.7% | 3.3% | 0.74 | −28.2% / +23.4% | 0 | bullish / bullish / neutral |
| HDFCBANK (NSE) | 43 | moderate | 24.3% | 32.1% | 2.3% | 1.28 | −20.9% / +18.1% | 0 | bullish / neutral / neutral |
| AAPL (NASDAQ) | 26 | low | 25.1% | 12.7% | 2.1% | 0.59 | −14.4% / +29.6% | 0 | bullish / neutral / bullish |
| JPM (NYSE) | 40 | moderate | 22.4% | 16.3% | 2.4% | 0.74 | −17.2% / +19.9% | 2 | bullish / bearish / neutral |

JPMorgan's two conflicts: strong fundamentals against a downward price trend, and divided news coverage on guidance.

## 5. Browser check

`/stocks/NYSE/JPM` → Risk: score and level, score parts with their rules, agent stances, both conflicts with evidence, all 12 measures with formulas, the drawdown chart (16.3% from 2026-08-12, not recovered), the return histogram with the VaR line at −2.4%, six scenarios, risk factors and the S&P 500 comparison all display.
