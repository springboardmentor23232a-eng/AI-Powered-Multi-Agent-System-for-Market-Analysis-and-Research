# Sprint 6: Module 6 (Risk Analysis Agent)

**Sprint goal:** an agent that measures how risky a stock has been (volatility, drawdowns, bad-day losses, market sensitivity), reads the other three agents' results for financial, sector, news and data risks, highlights where the agents disagree, prices alternative scenarios and explains its uncertainty, all summed up in a risk score whose every part is visible.

**Status:** Done

## How the agent works

```
GET /agents/risk/{market}/{ticker}?period=1Y
        │
        ▼
RiskAnalysisAgent.run(ticker, market, period, fundamental=None, technical=None, news=None)
  1. other agents ── not passed in? run Fundamental, Technical and News in parallel (thread pool)
  2. prices for the period (validated, Module 2) ── fewer than 30 days → "unavailable"
  3. metrics.py  ── volatility, downside deviation, max drawdown, VaR 95% (historical + normal),
                    expected shortfall, Sharpe, Sortino, period return
  4. benchmark   ── NIFTY 50 (^NSEI) for NSE/BSE, S&P 500 (^GSPC) for NYSE/Nasdaq → beta, correlation
  5. scenarios   ── 3-month bear / base / bull (lognormal), worst / best 3 months, repeat of max drawdown
  6. crosscheck.py ── stances, conflicts between agents, financial + sector + news risks, missing data
  7. score       ── six parts × weights → 0-100, level low / moderate / high
        │
        ▼
RiskAnalysis (Pydantic)
```

In Module 7 the Supervisor will run the three agents once and pass their results in, so nothing is computed twice.

## Risk measures

| Measure | Formula | Meaning |
|---|---|---|
| Volatility | std(daily returns) × √252 | typical yearly swing |
| Downside deviation | √mean(min(r, 0)²) × √252 | only the falls count |
| Maximum drawdown | min(price ÷ running peak − 1) | worst fall from a high, with peak, trough and recovery dates |
| Current drawdown | 1 − price ÷ period high | how far below its high today |
| VaR 95%, 1 day | −5th percentile of daily returns | the loss beaten on only 1 day in 20 |
| VaR 95% (normal model) | −(mean − 1.645 × std) | the same assuming a bell curve; lower than historical = fat tails |
| Expected shortfall 95% | −mean of returns ≤ −VaR | average of the worst 1-in-20 days |
| Beta | cov(stock, index) ÷ var(index) | 1.0 moves with the market |
| Correlation | corr(stock, index) | −1 to 1 |
| Sharpe | (mean − rf/252) ÷ std × √252 | return per unit of risk (rf: 6.5% India, 4% US) |
| Sortino | (annual return − rf) ÷ downside deviation | the same with only falls as risk |
| Scenarios (3 months) | price × exp(63·μ ± 1.645·σ·√63) of daily log returns | 5th / 50th / 95th percentile if the period's behaviour continues |

## Risk score

| Part | Weight | Points |
|---|---|---|
| Volatility | 27% | < 20%: 20 · 20–35%: 45 · 35–50%: 70 · > 50%: 90 |
| Maximum drawdown | 18% | < 15%: 20 · 15–30%: 45 · 30–50%: 70 · > 50%: 90 |
| Beta | 13% | < 0.8: 25 · 0.8–1.2: 45 · 1.2–1.6: 70 · > 1.6: 90 · missing: 50 |
| Financial risk | 18% | red-flag points (high 2, medium 1): 0 → 15 · 1 → 40 · 2–3 → 65 · 4+ → 85 · fundamentals unavailable → 50 |
| News risk | 14% | positive 25 · neutral 40 · negative 75 · +15 for a negative legal/regulatory story · unavailable 50 |
| Disagreement between agents | 10% | none 10 · one 50 · two or more 80 |

Score = Σ points × weight, rounded. **Low** below 35, **moderate** 35–59, **high** 60 and above.

## Cross-checks with the other agents

| Check | Rule |
|---|---|
| Upward trend but falling profits (the PDF's example) | technical verdict upward AND (net income or revenue growth < 0 OR net margin / operating margin / ROE graded weak) |
| Strong fundamentals but downward trend | fundamental verdict strong AND technical verdict downward |
| Opposite stances | news vs technical, news vs fundamental: one bullish, the other bearish |
| Divided news | the news agent found conflicting reports |
| Financial red flags | D/E > 1.5 (not banks), interest cover < 2, current ratio < 1, loss-making, negative FCF, falling revenue, P/E > 40, negative equity |
| Sector risks | a general note for the company's sector (11 sectors), marked low severity |
| News risks | negative news flow, a negative legal/regulatory story, unconfirmed reports |
| Missing / outdated information | an agent unavailable; warnings such as outdated statements, short history, stale or few news stories, no official source |

## Design decisions

| Decision | Reason |
|---|---|
| Transparent weighted score with every part shown | A single opaque number cannot be checked; here each part's value, points, weight and rule are on screen |
| The Risk Agent consumes the other agents' outputs | "Detection of conflicting findings across agents" needs their results; accepting them as arguments prepares Module 7 |
| Benchmark = the main index of the stock's country | Beta against the wrong market means little (Indian stocks vs NIFTY 50, US vs S&P 500) |
| Historical and normal-model VaR side by side | When the historical VaR is clearly larger, the stock has fat tails, which the normal model hides |
| Lognormal scenarios plus historical stress cases | The model gives a range; the worst real three months and a repeat of the maximum drawdown show what actually happened |
| Sector risks shown as general notes | They are true of the industry, not findings about the company, and are labelled that way |

## Product backlog and task status

| ID | Story / task | Priority | Status |
|---|---|---|---|
| M6-01 | Volatility, downside deviation, drawdown, VaR, expected shortfall, Sharpe, Sortino | Must | Done |
| M6-02 | Benchmark index data and beta / correlation | Must | Done |
| M6-03 | Alternative scenarios (bear / base / bull + stress) | Must | Done |
| M6-04 | Financial and sector risks from the fundamental agent | Must | Done |
| M6-05 | Conflicts across agents | Must | Done |
| M6-06 | Missing and outdated information | Must | Done |
| M6-07 | Transparent 0-100 risk score | Should | Done |
| M6-08 | `GET /agents/risk/{market}/{ticker}?period=` | Must | Done |
| M6-09 | Risk tab in the React app | Must | Done |
| M6-10 | Tests and documentation | Must | Done |

## Requirements review against the PDF

| PDF requirement (Module 6) | Where | Result |
|---|---|---|
| Historical volatility analysis | volatility, downside deviation, VaR, histogram | Met |
| Maximum drawdown calculation | `max_drawdown` with dates, drawdown chart | Met |
| Identification of financial and sector-related risks | `crosscheck.financial_risks`, sector notes | Met |
| Detection of conflicting findings across agents | `crosscheck.find_conflicts`, Conflicting findings card | Met |
| Identification of missing or outdated information | `crosscheck.missing_information` | Met |
| Analysis of alternative scenarios | `scenarios` (6 cases) | Met |
| Explanation of uncertainty and limitations | summary, limitations, VaR model comparison, score rules | Met |
| PDF example: positive technicals with declining profitability are highlighted | first conflict rule, tested | Met |
| Milestone 2: risk metrics are calculated reproducibly | pure functions + tests with fixed data | Met |

## Bugs and findings during the sprint

| # | Finding | How found | Action |
|---|---|---|---|
| 1 | Sharpe ratio of 6×10¹⁶ when returns never vary (rounding left a std of 1e-19) | Unit test | Standard deviations below 1e-12 count as zero |
| 2 | JPMorgan: strong fundamentals with a downward price trend | Live run | Added the reverse of the PDF's case as its own conflict rule |
| 3 | Running the three agents one after another took about 9 s | Live run | Run in parallel threads (about 4–6 s, mostly network) |

## Known issues and limitations

1. **Past risk only.** All measures describe the chosen period; a calm year says little about a crisis.
2. **The scenario model assumes normally distributed log returns**; real markets have more extreme days (compare the two VaR figures).
3. **Score thresholds are rules of thumb**, the same for every stock; they are shown so they can be questioned.
4. **Risk-free rates are fixed approximations** (6.5% India, 4% US), used only for Sharpe and Sortino.
5. **Results are not saved yet**; the Supervisor stores all agent results from Module 7.
