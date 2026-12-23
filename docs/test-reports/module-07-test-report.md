# Module 7 test report

**Date:** 2026-12-23
**Overall result:** 321/321 backend tests passed (280 from Modules 1–6 + 41 new), 34/34 frontend tests passed (29 + 5 new), ESLint and the production build passed, live and browser checks passed.

How to re-run: `pytest tests/test_supervisor.py tests/test_research_api.py` in `backend`, `npm test` in `frontend`. No internet is needed.

## 1. Workflow (`test_supervisor.py`)

| Test | Expected | Status |
|---|---|---|
| All agents | each runs once and succeeds; risk last; risk depends on the other three | Pass |
| No double work | news is fetched once although risk needs it too | Pass |
| Selected agents | only "technical"; "technical + risk" with the gaps listed; "risk" alone | Pass |
| Statements fail once | fundamental has 2 attempts and succeeds; technical is not run again | Pass |
| Statements always fail | exactly 3 attempts, `failed`, no result; risk still succeeds | Pass |
| News feed down once / always | recovers / 3 attempts then `unavailable` with no articles | Pass |
| Unknown company | `unavailable` after 1 attempt | Pass |
| Bug inside an agent | that agent `failed`, the others succeed | Pass |
| Everything down | ends after 3 attempts per agent | Pass |
| Output checks | wrong stock, no content, no sources, broken schema, no result are all caught; an invalid output is dropped | Pass |
| Sentences (6) | Infosys 6M NSE · default period · Apple 2Y NASDAQ · Reliance BSE 1M · AAPL 3M · HCL 5Y | Pass |
| Topics, explicit fields, unclear requests | "only risk and news" limits; explicit values win; two unclear requests refused | Pass |

## 2. API and storage (`test_research_api.py`)

| Test | Expected | Status |
|---|---|---|
| Login | 401 | Pass |
| Full run | 202 `pending` → `completed`; five `agent_results` rows; market data and news in `source_documents`, all with hashes | Pass |
| Saved output, sentence, history, preferences | readable; AAPL 6M; one history entry; BSE and 3M used as defaults | Pass |
| Bad requests (5) | 422 | Pass |
| Unknown stock | 404 and no task saved | Pass |
| One source down | `partial`, fundamental `failed` after 3 attempts with the reason | Pass |
| All down / workflow crash | `failed` | Pass |
| 4th running task | 429 | Pass |
| Tasks left by a restart | closed as `failed`, a new one starts | Pass |
| Privacy and deletion | another user gets 404; deleting removes results and sources | Pass |

## 3. Frontend (`research.test.jsx`)

Start from a sentence and follow the run to the end; a request that is not understood; start from the stock page with the chosen period; a partial run and the delete confirmation; history links and a missing task. All pass.

## 4. Live and browser check (real data, 2026-12-23)

| Request | Understood as | Result | Time |
|---|---|---|---|
| Analyse Infosys over 6 months | INFY, NSE, 6M | 4 of 4 | 12.6 s (first run, nothing cached) |
| JPMorgan on NYSE | JPM, NYSE, 1Y | 4 of 4 | 3.2 s |
| Analyse JPMorgan over 6 months (browser) | JPM, NYSE, 6M | completed, 2 conflicts shown | 2.8 s |
