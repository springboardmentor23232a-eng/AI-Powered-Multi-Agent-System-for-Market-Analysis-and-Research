# Intelligence Engine Design

All four intelligence capabilities run as deterministic Python modules/rules feeding structured context to the existing agents (`fundamental`, `technical`, `news`, `risk`) — avoiding extra standalone LLM agents or unverified arithmetic.

## 1. Financial Health Intelligence (Module 3)
- **Implemented:** 5-year statement comparison, 3Y+ CAGR, `gross_margin`, `operating_margin`, `net_margin`, `roe`, `roa`, `debt_to_equity`, `net_debt`, `debt_to_assets`, `interest_coverage`, `current_ratio`, `fcf_margin`, `cash_conversion`, `Financial Services` exclusions, and `_check_fundamental_consistency`.
- **Planned Enhancements:**
  - **Cash-flow vs. earnings divergence rule:** Flag when `operating_cash_flow < net_income` or `cash_conversion < 0.7` across consecutive fiscal years.
  - **Margin deterioration rule:** Flag consecutive YoY declines in `operating_margin` or `net_margin`.
  - **Ratio anomaly detection:** Flag sharp multi-period jumps in `debt_to_equity` paired with declining `interest_coverage`.

## 2. Market Behaviour Intelligence (Module 4)
- **Implemented:** `SMA(20/50/200)`, `EMA(20/50)`, `RSI(14)`, `MACD(12,26,9)`, annualised volatility (`ddof=1`, `sqrt(252)`), 12 deterministic conditions (`conditions.py`), rolling 20-session volatility, and non-prediction disclaimer.
- **Planned Enhancements:**
  - **Volatility regime classification:** Deterministic tagging (`low` / `normal` / `elevated` / `high`) relative to rolling historical percentiles.
  - **Volume-price divergence & unusual move flags:** Detect price highs/lows on contracting volume or `> 3σ` single-session moves.
  - **Support/resistance & benchmark context:** Rolling 52-week/90-day high/low bounds and relative return vs. market benchmark index (e.g., `^NSEI`, `^GSPC`) when available.

## 3. Corporate Event Intelligence (Module 5)
- **Implemented:** `event_type` classification (`earnings`, `acquisition`, `ownership_change`, `regulatory`, `roundup`, `price_commentary`, `market_wide`), 30-day window, `is_non_article_page`, `publisher` attribution, and per-event conflict detection.
- **Planned Enhancements:**
  - **Chronological catalyst timeline:** Ordered event list grouped by `event_type` with retrieval/publication timestamps.
  - **Duplicate narrative clustering:** Group overlapping headlines under one narrative cluster in UI/report without dropping distinct source URLs.
  - **Event-to-financial linkage:** Surface earnings/regulatory events alongside the nearest fiscal period metrics.

## 4. Hidden Risk & Disagreement Intelligence (Module 6)
- **Implemented:** `historical_volatility`, `max_drawdown`, financial/sector risk flags, `detect_contradictions` (opposing signals, bullish tech vs. declining net margin, bullish news vs. declining revenue), qualitative scenarios, and `stale_or_missing`.
- **Planned Enhancements:**
  - **Drawdown peak/trough dates:** Record peak date, trough date, and recovery status in `tools/risk.py`.
  - **Structured risk objects:** Category, description, supporting claim IDs, severity, observation timestamp, and data limitations.
  - **Horizon/scope-aware disagreement notes:** Distinguish short-term price momentum vs. multi-year fundamental trends in `ContradictionOut`.

