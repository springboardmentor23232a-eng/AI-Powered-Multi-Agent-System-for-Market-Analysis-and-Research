# Module 5 & 6 Implementation Plan

## 1. Module 5 — News and Sentiment Analysis Agent
- **Architecture:**
  - Provider layer (`backend/app/services/news.py`): `GoogleNewsRssProvider` with market-aware locale (`hl`, `gl`, `ceid`, `query_label`), 20s timeout, `ProviderError` propagation for supervisor retries.
  - Agent layer (`backend/app/agents/news.py`): `NewsAgent` filters out articles older than `MAX_AGE_DAYS = 30`, deduplicates by `url or title`, excludes non-article quote/chart pages (`is_non_article_page`), classifies `event_type` (`earnings`, `acquisition`, `ownership_change`, `regulatory`, `roundup`, `price_commentary`, `market_wide`, `other`), and excludes roundups/price commentary/market-wide headlines from sentiment scoring.
- **Data Contract & Persistence:**
  - `NewsItem` (`backend/app/schemas/agents.py`): `title`, `url`, `published_at`, `sentiment`, `event_type`, `content_hash`, `publisher`.
  - `NewsOutput`: `items`, `signal`, `summary`.
  - Persisted via `SourceDocument` (`source_type="news"`, `source_url`, `published_at`, `retrieved_at`, `content_hash`, `content_excerpt`) and `Claim` (`FACT` + `INTERPRETATION`).
- **Frontend:** `NewsPanel` (`frontend/src/components/Panels.tsx`) displaying overall sentiment, item list, event badges, timestamps, publisher, clickable source URLs, and limitations.
- **Official Announcements Blocker:** Automated scraping of BSE/NSE announcement pages returned HTTP 403 / connection reset; kept out of production path and documented in `docs/LIMITATIONS_AND_FUTURE_WORK.md`.

## 2. Module 6 — Risk Analysis Agent
- **Architecture:**
  - Quantitative engine (`backend/app/tools/risk.py`): deterministic `historical_volatility` (log returns, `ddof=1`, `sqrt(252)`) and `max_drawdown` (peak-to-trough decline).
  - Conflict engine (`backend/app/agents/contradictions.py`): `detect_contradictions` checks opposing directional signals across `fundamental`, `technical`, and `news`, plus bullish technical vs. declining net margin, and bullish news vs. declining revenue.
  - Agent layer (`backend/app/agents/risk.py`): `RiskAgent` computes volatility and max drawdown, evaluates financial/sector risks (excluding D/E for `Financial Services`), builds qualitative scenarios, aggregates `stale_or_missing` from upstream agents, and degrades to `unavailable` if price history is unusable.
- **Data Contract & Persistence:**
  - `RiskOutput` & `ContradictionOut` (`backend/app/schemas/agents.py`), persisted in `agent_results`, `claims`, and `contradictions`.
- **Frontend:** `RiskPanel` (`Panels.tsx`) and `ContradictionMatrix` (`frontend/src/components/ContradictionMatrix.tsx`).

## 3. Integration & Testing Strategy
- Orchestrated in `backend/app/graph/workflow.py`: `plan -> [fundamental | technical | news] -> risk -> verify -> report` with bounded retries (`max_retries=2`), schema validation (`OUTPUT_SCHEMAS`), and `Verifier` checks (`backend/app/services/verifier.py`).
- Verified by unit, integration, reference-parity, failure-drill, and frontend suites.
