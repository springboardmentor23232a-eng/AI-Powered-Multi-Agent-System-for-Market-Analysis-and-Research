# Module 5 test report

**Date:** 2026-12-11
**Overall result:** 246/246 backend tests passed (196 from Modules 1–4 + 50 new), 28/28 frontend tests passed (26 + 2 new), ESLint and the production build passed, and the live data and browser checks passed.

How to re-run:
- Backend: `cd backend` then `pytest` (only this module: `pytest tests/test_news_sentiment.py tests/test_news_events_and_filings.py tests/test_news_agent.py`)
- Frontend: `cd frontend` then `npm test`

## 1. Sentiment scorer (`test_news_sentiment.py`, 15 tests)

| # | Test | Expected | Status |
|---|---|---|---|
| 1–10 | Rule examples | "operating profit rose" +, "net loss narrowed" +, "cut costs" +, "net sales decreased" −, "expenses increased" −, "beat estimates" +, "probe into fraud" −, "downgrades … disappointing" −, two plain facts neutral | Pass |
| 11 | Negation | "did not rise" → negative; "not disappointing" → above 0 | Pass |
| 12 | Reasons | "loss narrowed (+)", "revenue grew (+)" listed | Pass |
| 13 | Score range | very long positive text stays below 1; empty text neutral | Pass |
| 14 | Dataset intact | 2,264 sentences: 1,391 neutral, 570 positive, 303 negative | Pass |
| 15 | Accuracy on the Financial PhraseBank | ≥ 80% overall (measured 82.1%), ≥ 15 points above always-neutral (61.4%), positive recall ≥ 65% (69.5%), negative recall ≥ 50% (56.1%), precision ≥ 75% for both | Pass |

Confusion matrix on the 2,264 all-agree sentences:

| True \ predicted | positive | neutral | negative |
|---|---|---|---|
| positive (570) | 396 | 156 | 18 |
| neutral (1,391) | 84 | 1,292 | 15 |
| negative (303) | 8 | 125 | 170 |

## 2. Events, relevance and SEC filings (`test_news_events_and_filings.py`, 19 tests)

| # | Test | Expected | Status |
|---|---|---|---|
| 1–10 | Event categories | results → earnings, acquire → M&A, SEBI fine → legal/regulatory, guidance, upgrade → analyst rating, CEO resigns → management, buyback → capital, partnership → deal, new plant → business | Pass |
| 11 | No event words | empty list | Pass |
| 12 | "project" is not guidance | not classified as guidance | Pass |
| 13 | Unconfirmed wording | "reportedly", "sources said", "in talks" found; a plain report has none | Pass |
| 14 | Aliases | Infosys/INFY; Apple/iPhone; "Tata" alone never used for TCS; one-letter ticker "C" never used | Pass |
| 15 | Mentions | "TCS" in capitals matches, "Tcs" does not; names ignore case; Tata Motors and Infosys stories do not match TCS | Pass |
| 16–17 | Filing titles | 8-K 2.02 → "Results of operations…", earnings; 5.02 + 8.01 → management + announcement; 10-Q → quarterly report | Pass |
| 18 | SEC client | keeps 8-K and 10-Q, skips form 4 and filings older than 90 days, builds the Archives URL, unknown ticker → no filings | Pass |
| 19 | Share classes | BRK.B is found as BRK-B | Pass |

## 3. Agent and API (`test_news_agent.py`, 16 tests)

The fake news feed has six stories: good results, an unconfirmed acquisition, a regulatory probe told by two outlets, a market wrap that does not name the company, and a 60-day-old story.

| # | Test case | Expected result | Status |
|---|---|---|---|
| 1 | Relevance, age, duplicates | 6 found, 3 used, 2 excluded, probe merged with "Other Wire" | Pass |
| 2 | Per-story analysis | results positive with "profit rose (+)" and earnings; probe negative, legal/regulatory; talks unconfirmed, M&A; links and timezone-aware dates | Pass |
| 3 | Totals | 1 / 1 / 1, score within −1..1, timeline sorted, disclaimer and 82.1% in the method | Pass |
| 4 | Recency weighting | today's good news outweighs 20-day-old bad news | Pass |
| 5 | Headline vs summary | summary-only mention counts half | Pass |
| 6 | Conflicts | "beat" vs "missed" on earnings within a week → one conflict | Pass |
| 7 | Neutral stories only | overall neutral, few_articles warning | Pass |
| 8 | Nothing relevant | status unavailable, "Nothing is invented", 2 found | Pass |
| 9 | Indian stock | no_official_source note, SEC never called | Pass |
| 10 | US filings | 8-K added as official, neutral, event + FACT finding, SEC source listed | Pass |
| 11 | SEC down | news still works, filings_unavailable warning | Pass |
| 12 | News feed down, no filings | unavailable + news_unavailable | Pass |
| 13 | Service order | newest first, source URL ends in `/news` | Pass |
| 14–16 | API | 401 without login; INFY result with 3 stories and all fields; unknown stock → unavailable | Pass |

## 4. Frontend (`stock.test.jsx`, 2 new)

| # | Test case | Expected result | Status |
|---|---|---|---|
| 1 | News tab | "Positive news flow", 2/0/1 bar, day chart, key events, conflict with both titles, 4 stories with unconfirmed / also reported by / reasons; Negative filter shows 1, Official filter shows the 8-K | Pass |
| 2 | No news | "Nothing is invented to fill the gap" | Pass |

## 5. Live data check (2026-12-11)

| Stock | Overall | Score | +/=/− | Used of found | Filings | Notes |
|---|---|---|---|---|---|---|
| RELIANCE (NSE) | neutral | +0.10 | 1 / 5 / 0 | 6 of 25 | – | Jio–Accenture venture, satellite and biogas stories; 3 unconfirmed |
| INFY (NSE) | neutral | +0.16 | 0 / 3 / 0 | 3 of 25 | – | neutral verdict because no story was clearly positive or negative |
| TCS (NSE) | positive | +0.38 | 1 / 0 / 0 | 1 of 25 | – | few_articles warning |
| AAPL (NASDAQ) | positive | +0.28 | 5 / 4 / 1 | 10 of 25 | 3 | 8-K (8.01), 10-K and an earnings 8-K from SEC |
| JPM (NYSE) | neutral | +0.08 | 5 / 9 / 2 | 16 of 25 | 6 | one conflict on guidance / outlook |

## 6. Browser check

`/stocks/NASDAQ/AAPL` → News: verdict, weighted score, sentiment bar, counts line, method note, day chart, key events with official / unconfirmed badges, story list with filters, reasons and links, data checks and sources all display. The thin day bars found here were fixed (sprint finding #6).
