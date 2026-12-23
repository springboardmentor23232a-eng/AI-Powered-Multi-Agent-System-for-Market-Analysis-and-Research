# Sprint 7: Module 7 (Supervisor Agent and Multi-Agent Orchestration)

**Sprint goal:** one Supervisor that understands a research request, plans the work, runs the four agents in the right order with LangGraph, checks what they return, copes with failures, and saves everything.

**Status:** Done

## The workflow

```
START ─> plan ─┬─> fundamental ─┐
               ├─> technical   ─┼─> review ─┬─ failed agents, attempts left ─> those agents again
               └─> news        ─┘           └─> risk ─> review_risk ─┬─ failed, attempts left ─> risk
                                                                     └─> finish ─> END
```

| Node | What it does |
|---|---|
| `plan` | Turns the request into steps and records how the request was understood |
| `fundamental`, `technical`, `news` | Run the Module 3–5 agents in parallel. Exceptions are caught, so one broken agent cannot stop the others |
| `review` | Checks each output and chooses the next step (conditional edge) |
| `risk` | Runs the Module 6 agent with the results already collected; nothing is fetched twice |
| `review_risk` | Checks the risk output and collects the conflicts between agents |
| `finish` | Counts what is available |

**State** (`ResearchState`) is a typed dictionary: request, plan, results, runs, checks, conflicts, events. Parallel nodes write at the same time, so dictionaries are merged and the event log is appended.

## Rules

| Topic | Rule |
|---|---|
| Output checks | follows its Pydantic schema, is about the requested stock, has a summary; a successful result also needs content (metrics, conditions, articles) and sources |
| What is retried | exceptions, provider outages, invalid outputs, and a news result that is empty because the feed was down |
| What is not retried | a company without data: asking again would not change the answer |
| Limit | `SUPERVISOR_MAX_ATTEMPTS` (3); pause of `SUPERVISOR_RETRY_SECONDS` × 1, × 2 before each retry |
| After the last attempt | marked `failed` or `unavailable`, logged, and the run continues. Risk lists the missing analysis as a gap |
| Task status | `completed`: every requested analysis succeeded · `partial`: some did · `failed`: none did |

## Understanding a request

`"Reliance on BSE for the past month, only risk and news"` → company by search, market `BSE`, period `1M`, agents news and risk. Missing parts come from the user's preferences. Topics limit the agents only together with "only", "just" or "focus on". Every choice is written to `notes` and shown on the page. A request without a recognisable company gets a 422 with the reason.

## Design decisions

| Decision | Reason |
|---|---|
| LangGraph for the workflow | Required by the PDF; parallel branches, shared state and conditional edges are exactly what it offers |
| Routing by fixed rules, not by a language model | The order of the agents never needs guessing. The run is reproducible, free and testable |
| Background task + polling | A run takes 3–15 seconds. The request returns at once and the page shows progress |
| Progress saved after every step | The page shows real state; a crash never loses finished analyses |
| Supervisor log stored as an `agent_results` row | The final schema from Module 1 is enough; no migration needed |
| 3 running tasks per user | Protects the free data provider |
| Tasks older than 15 minutes and still "running" are closed as failed | They were cut off by a server restart |

## Requirements review against the PDF

| PDF requirement (Module 7) | Where | Result |
|---|---|---|
| Understand the user's research request | `request.py` | Met |
| Plan the required research steps | `plan` node | Met |
| Assign tasks to specialized agents | parallel edges, `risk` with `depends_on` | Met |
| Track task progress and agent outputs | state, `agent_results`, progress page | Met |
| Validate structured results | `checks.py` | Met |
| Handle failed data retrieval and incomplete outputs | caught in the node, dropped in `review` | Met |
| Retry failed steps within configured limits | conditional edge + `SUPERVISOR_MAX_ATTEMPTS` | Met |
| Identify conflicting findings | `review_risk`, conflicts card | Met |
| Trigger final report generation when analyses are complete | `finish` | Prepared; the report itself is Module 8 |
| PDF example: retry news or mark it unavailable, never invent it | tested | Met |
| Milestone 3: research tasks and outputs are persisted | `research_service.py` | Met |

## Bugs and findings during the sprint

| # | Finding | How found | Fix |
|---|---|---|---|
| 1 | "How is AAPL doing this last quarter?" searched for the company "AAPL this" | Unit test | "this", "that", "today" … are treated as filler words |
| 2 | The Risk Agent re-ran an agent the Supervisor had already given up on | Design review | `run_missing=False`; the gap is listed as a data risk |
| 3 | Risk was shown as "working" while it waited for the other three | Browser check | Shown as "waiting for the other analyses" |

## Known issues and limitations

1. Background tasks run inside the API process. A restart ends running tasks; they are closed as failed and can be run again.
2. The request reader knows English words and the listed periods only.
3. Results describe the moment of the run. "Run again" creates a new task; old ones stay unchanged.
