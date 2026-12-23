# Sprint 8: Module 8 (AI-Powered Research Report Generation)

**Sprint goal:** combine the results of all agents into one report that a reader can check: labelled statements, numbered sources, visible gaps, and a PDF or Markdown download.

**Status:** Done

## How a report is made

1. After the last analysis the Supervisor's `report` node calls `build_report`. It is skipped only if no analysis succeeded.
2. The builder picks what matters from each result and gives every statement a **kind** and its **source numbers**. It calculates nothing itself.
3. The executive summary is written from 5–8 key findings.
4. The report is saved: as Markdown in `research_reports`, as structured data in `agent_results` (name `report`).
5. The web page, the Markdown file and the PDF are three views of the same object, so they cannot contradict each other.

| Label | Meaning | Example |
|---|---|---|
| FACT | taken from a source | closing price, reported revenue, a headline |
| CALCULATED | computed from sourced data | net margin, RSI, VaR, risk score |
| INTERPRETATION | a judgement by rules or a language model | "fundamentals are rated strong" |

**Citation coverage** = facts and calculations with at least one source ÷ all facts and calculations. It is measured for every report and printed on it.

## The summary and the optional language model

By default the summary is written by fixed rules: no key, no cost, the same data always gives the same text. With `LLM_BASE_URL` and `LLM_MODEL` set, a language model may phrase it. It receives only the finished findings, and its text must pass these checks:

- every number in it appears in the findings (compared as numbers, so 1,106.00 = 1106)
- no buy, sell or hold advice and no promises
- 80 to 1,500 characters

A text that fails goes back once with the problems listed. If it fails again, or the service is down, the rule-based summary is used and the report says why.

**Not tested with a real model yet.** The checks and the fallback are tested with a simulated one; no API key was available during the sprint.

## Design decisions

| Decision | Reason |
|---|---|
| Structured report first, formats second | One source of truth for page, Markdown and PDF |
| The language model never sees raw data and cannot add numbers | A wrong number in a finance report is worse than a plain sentence |
| Provider-neutral "chat completions" API | Works with many hosted services and with a local model; no vendor lock-in |
| ReportLab for the PDF | Pure Python: no browser or system library to install on a server |
| PDF made on request, Markdown stored | The PDF can always be rebuilt from the saved structured report |
| Missing analyses stay visible as sections | The PDF requires limitations to be shown |

## Requirements review against the PDF

| PDF requirement (Module 8) | Where | Result |
|---|---|---|
| Company overview | `overview` section | Met |
| Fundamental, technical, news and risk sections | one section each | Met |
| Conflicting findings | `conflicts` section with evidence | Met |
| Supporting source links and timestamps | numbered sources with link, publication and retrieval time | Met |
| Data limitations and uncertainty | gaps of this run + limits of the methods | Met |
| Downloadable PDF or Markdown | both | Met |
| Distinguish facts, calculated metrics and AI-generated interpretations | labels on every statement and table; the summary says how it was written | Met |
| Milestone 3: reports include source metadata and limitations, are persisted | `research_reports` | Met |

## Bugs and findings during the sprint

| # | Finding | How found | Fix |
|---|---|---|---|
| 1 | One report showed −4.4% and −5.3% for the same year | Reading the first live PDF | Technical and Risk now use the same download and window |
| 2 | "Unconfirmed reports" cited the price data | Reading the PDF | A risk factor cites the sources of the agent that found it |
| 3 | A heading alone at the end of a page, "Change" broken in two | Looking at the PDF | Headings stay with their text; wider narrow columns |
| 4 | "A fit rises −12%" for a falling price | Reading the report | "has a slope of −12%" |
| 5 | Requested time shown in the wrong time zone with SQLite | Browser check | Times without a zone are sent as UTC |

## Known issues and limitations

1. The PDF uses the built-in Western fonts. Other scripts (for example a Hindi headline) appear as "?" there; the page and the Markdown file show them correctly.
2. The number check proves that a number exists in the findings, not that it is attached to the right word. The labelled sections below the summary remain the reference.
3. Citation coverage shows that sources are given. Whether an article really supports a claim (citation correctness) is part of the evaluation in Module 10.
