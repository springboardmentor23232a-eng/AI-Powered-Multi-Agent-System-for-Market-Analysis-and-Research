# Module 8 test report

**Date:** 2026-12-23
**Overall result:** 348/348 backend tests passed (321 from Modules 1–7 + 27 new), 36/36 frontend tests passed (34 + 2 new), ESLint and the production build passed, live and browser checks passed.

How to re-run: `pytest tests/test_report.py` in `backend`, `npm test` in `frontend`. No internet and no language model are needed.

## 1. Content (`test_report.py`)

| Test | Expected | Status |
|---|---|---|
| Sections | all six, complete, with disclaimer and limitations | Pass |
| Citations | every fact and calculation has a source; numbers are 1..n; every source has a link and a time; coverage 100% | Pass |
| Labels | all three kinds are used | Pass |
| Numbers | ratios, risk score and score parts equal the agents' results | Pass |
| Risk factors | cite the sources of the agent that found them | Pass |
| Consistency | technical and risk report the same price, date, return and days | Pass |
| News stories | each cites its own article with its publication date | Pass |
| Failed analysis | section "unavailable", listed as a gap, named in the summary, 5 of 6 sections | Pass |
| Partial request / no analysis / error in the builder | "not requested" / no report / analyses are kept | Pass |

## 2. Summary checks

| Test | Expected | Status |
|---|---|---|
| No model | rule-based text | Pass |
| Correct model text | used, with the model's name | Pass |
| Changed number, invented number, advice, promise, too short (5) | rejected with the reason, rule-based text used | Pass |
| Second attempt | the problems are sent back; a corrected text is accepted | Pass |
| Model down | rule-based text, reason noted | Pass |
| HTTP request | right address, key and messages; errors never contain the key | Pass |

## 3. Files and API

| Test | Expected | Status |
|---|---|---|
| Markdown | all nine headings, all labels, well-formed tables | Pass |
| Hostile headline (pipes, HTML, link, ₹, Hindi) | cannot break the table, add HTML or a link; the PDF is still created | Pass |
| PDF read back | title, sections, chart legend, page numbers, disclaimer, working links | Pass |
| Downloads | correct type and file name; Markdown equals the stored report | Pass |
| Privacy | 404 for another user, 401 without login | Pass |
| Failed task | no report, 404 | Pass |

## 4. Frontend (`research.test.jsx`, 2 new)

Report with labels, citation links, chart, gaps and sources; PDF and Markdown downloads with their file names, and the message when a download fails. Both pass.

## 5. Live check (real data, 2026-12-23)

| Stock | Sections | Sources | Citation coverage | Whole run |
|---|---|---|---|---|
| JPM (NYSE, 1Y) | 6 of 6 | 15 | 100% (17 of 17) | 2.9 s |
| INFY (NSE, 6M) | 6 of 6 | 8 | 100% (17 of 17) | 1.6 s |

The JPM PDF (5 pages) was checked page by page; findings 1–4 in the sprint notes come from that.

**Not covered:** a real language model (no API key available).
