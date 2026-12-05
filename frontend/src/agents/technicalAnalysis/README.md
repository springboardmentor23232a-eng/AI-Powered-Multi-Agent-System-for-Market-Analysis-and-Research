# Module 4: Technical Analysis Agent

Official Implementation of Module 4: Technical Analysis Agent for SAI ANALYSIS.

## Capabilities Implemented

1. **Task 1: Historical price trend analysis**
   - Ordinary Least Squares (OLS) linear regression on historical closing prices.
   - Percentage change and trend classification (`UPWARD`, `DOWNWARD`, `SIDEWAYS`).
   - Endpoint: `GET /api/technical-analysis/{ticker}/trend`

2. **Task 2: Simple Moving Average (SMA)**
   - Rolling arithmetic mean over configurable time periods.
   - Initial null warm-up handling without zero drops.
   - Endpoint: `GET /api/technical-analysis/{ticker}/sma`

3. **Task 3: Exponential Moving Average (EMA)**
   - Recursive exponential moving average with standard smoothing factor $\alpha = 2 / (N + 1)$.
   - SMA seed initialization and chronological alignment.
   - Endpoint: `GET /api/technical-analysis/{ticker}/ema`

4. **Task 4: Relative Strength Index (RSI)**
   - Wilder's exponential smoothing momentum oscillator (0–100 scale).
   - Reference threshold evaluation at 30 (oversold) and 70 (overbought).
   - Endpoint: `GET /api/technical-analysis/{ticker}/rsi`

5. **Task 5: Moving Average Convergence Divergence (MACD)**
   - MACD line (Fast EMA − Slow EMA), Signal line (9-period EMA), and Histogram bars.
   - Symmetric oscillator visualization with zero baseline center line.
   - Endpoint: `GET /api/technical-analysis/{ticker}/macd`

6. **Task 6: Historical volatility calculation**
   - Sample standard deviation ($ddof=1$) of unbridged daily logarithmic returns.
   - Annualization via $\sqrt{252} \times 100$.
   - Continuity reset and recovery on missing/invalid observations.
   - Endpoint: `GET /api/technical-analysis/{ticker}/volatility`

7. **Task 7: Price and indicator charts**
   - Pure React + SVG responsive charting components:
     - `components/HistoricalPriceChart.jsx` (Candlestick + Line view toggle, dynamic wicks & bodies, volume bar pane, crosshair hover HUD, period presets)
     - `components/SMAChart.jsx` (Dual-series price & SMA, configurable window, difference badge)
     - `components/EMAChart.jsx` (Dual-series price & EMA, configurable window, difference badge)
     - `components/RSIChart.jsx` (0–100 scale, 30/70 reference lines, shaded zones, tier badge)
     - `components/MACDChart.jsx` (Dual-line MACD/Signal, symmetric histogram bars, zero baseline)
     - `components/HistoricalVolatilityChart.jsx` (Annualized volatility, regime bands, rolling window)
   - Complete Technical Analysis Dashboard with ticker search, period controls, sub-tab navigation, and parameter adjustments.
   - Clean API service client: `services/technicalAnalysisService.js`.

8. **Task 8: Identification of predefined technical conditions**
   - Deterministic rule-based evaluation of 25 predefined technical conditions:
     - 4 Price Trend conditions (Upward, Downward, Sideways, Insufficient Data)
     - 6 Moving Average conditions (Price Above/Below SMA & EMA, Bullish/Bearish SMA crossovers)
     - 4 RSI conditions (Overbought, Oversold, Neutral, Insufficient Data)
     - 6 MACD conditions (Bullish/Bearish crossovers, Positive/Negative/Neutral histogram, Insufficient Data)
     - 5 Historical Volatility conditions (Low, Moderate, High, Extreme, Insufficient Data)
   - Strict consecutive-session crossover logic without bridging missing observations.
   - Non-predictive educational governance disclaimer.
   - Component: `components/TechnicalConditionsView.jsx`.
   - Endpoint: `GET /api/technical-analysis/{ticker}/conditions`

---

## Premium UI/UX Enhancements & Institutional Features

1. **Interactive Candlestick & Volume Charting (`HistoricalPriceChart.jsx`):**
   - Seamless toggle between interactive Candlestick view (OHLC bars with green/red bodies and wicks) and Line view with gradient fill.
   - Synchronized lower Volume bar pane with logarithmic scaling and dynamic coloring.
   - Interactive crosshair tracking Open, High, Low, Close, Volume, and Session % Change in a real-time HUD.
   - Period selector presets (`1M`, `3M`, `6M`, `1Y`, `2Y`, `5Y`, `MAX`) with OLS trend overlay.

2. **Institutional Technical Overview Card (`TechnicalOverviewCard.jsx`):**
   - High-density summary header displaying ticker, company name, latest price, date, price change & %, and currency.
   - 6 domain KPI tiles: Price Trend, Moving Averages, RSI Momentum, MACD Oscillator, Volatility Regime, and Detected Condition count.
   - Direct action triggers for Watchlist bookmarking, indicator configuration, CSV export, and print preview.

3. **Indicator Agreement Consensus Matrix (`IndicatorAgreementPanel.jsx`):**
   - Synthesis of signals across 5 technical domains: Trend, Moving Averages, RSI, MACD, and Historical Volatility.
   - Objective state classification (Bullish, Bearish, Neutral) with consensus progress bars.
   - Non-predictive educational governance banner emphasizing rule-based alignment over speculative trading signals.

4. **Indicator Configuration Modal (`IndicatorConfigModal.jsx`):**
   - Fine-tune parameters for SMA window, EMA window, RSI window, MACD Fast/Slow/Signal periods, and Volatility window.
   - Client-side validation (`fast < slow`, positive integer boundaries) with informative error messages.
   - Reset to default presets with one click.
   - "Save as Default" persists preferences to `localStorage` under `sai_technical_analysis_prefs` for automatic hydration.

5. **Multi-Stock Relative Performance Comparison (`MultiStockComparisonView.jsx`):**
   - Normalized relative return charting comparing 2–4 stocks from a shared baseline ($Day_0 = 0.0\%$).
   - Multi-ticker management with benchmark presets (INFY, TCS, RELIANCE, AAPL, MSFT, NVDA).
   - Side-by-side metric comparison table detailing latest return, price, OLS trend, and RSI values.

6. **Enhanced Technical Conditions Explorer (`TechnicalConditionsView.jsx`):**
   - Category filtering across Trend, Moving Averages, RSI, MACD, and Volatility.
   - Status filtering chips (`All Statuses`, `Detected Only`, `Not Detected`, `Insufficient Data`).
   - Default sorting placing `detected` conditions first.
   - Expandable condition cards revealing underlying mathematical formulas, exact observed values, thresholds, condition IDs, and observation dates.
   - Expand All / Collapse All bulk toggles.

7. **Institutional Export & Reporting (`exportUtils.js`):**
   - Clean, structured CSV export containing metadata, historical prices, calculated indicators, and all 25 condition evaluations.
   - Browser print stylesheet integration for generating clean, distraction-free PDF reports.

8. **Integrated Watchlist Synchronization:**
   - Automatic integration with `GET /api/watchlist` and `POST /api/watchlist`.
   - One-click quick-select pills in dashboard header for active user watchlist stocks.
   - Direct bookmarking toggle on the Technical Overview Card.
