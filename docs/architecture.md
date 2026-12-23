# Architecture

## Big picture (target system, all 10 modules)

```
 React dashboard (frontend/)                       External data (Module 2+)
        │  HTTPS + JSON, JWT in Authorization header      market data, financials, news
        ▼                                                         ▲
 FastAPI backend (backend/app) ───────────────────────────────────┘
   ├── api/routes      HTTP endpoints (thin: validate input, call a service, return a schema)
   ├── services        business logic (no HTTP details)
   ├── agents/         Module 3–8: fundamental, technical, news, risk, supervisor, report
   ├── models          SQLAlchemy tables
   └── schemas         Pydantic request/response shapes
        │
        ▼
 PostgreSQL (SQLite allowed for local development and tests)
```

## What exists after Module 1

| Layer | Implemented now |
|---|---|
| Frontend | Register, login, protected workspace: watchlist, preferences, research history |
| API | `/auth/*`, `/users/me/preferences`, `/watchlist`, `/research/history`, `/health` |
| Services | `user_service`, `watchlist_service`, `research_service` |
| Database | All 7 tables created by the Alembic migration `0001_initial_schema` |

## What Module 2 added

| Layer | Added |
|---|---|
| Frontend | Header search box, `/stocks/:market/:ticker` page, Plotly price chart, data quality / profile / statements cards |
| API | `/stocks/search`, `/stocks/{market}/{ticker}/history`, `/profile`, `/financials` |
| Services | `services/market_data/`: `provider.py` (Yahoo via yfinance), `symbols.py`, `validation.py`, `statements.py`, `service.py` (cache + sources) |

```
route (stocks.py) ──> MarketDataService ──> MarketDataProvider (YahooFinanceProvider | FakeMarketProvider in tests)
                          │
                          ├── validation.validate_ohlcv()   clean + DataQualityReport
                          ├── statements.normalise_statement()   fixed line items + missing list
                          └── DataSource(provider, url, retrieved_at) on every response
```

## What Modules 3 and 4 added: the first two agents

| Layer | Added |
|---|---|
| Frontend | Fundamentals and Technical tabs on the stock page (`components/analysis/`) |
| API | `/agents/fundamental/{market}/{ticker}`, `/agents/technical/{market}/{ticker}?period=` |
| Agents | `agents/fundamental/` (ratios, peers, agent) and `agents/technical/` (indicators, conditions, agent) |
| Schemas | `schemas/agents.py`: `FundamentalAnalysis`, `TechnicalAnalysis` and their parts |

```
route (agents.py) ──> FundamentalAnalysisAgent ──┐
                  └─> TechnicalAnalysisAgent ────┴──> MarketDataService (Module 2)
```

Both agents share one output pattern (`AgentOutputBase`): `status` (success / unavailable),
`summary`, `findings` (each labelled fact / calculated / interpretation), `data_issues`,
`limitations` and `sources`. This is what the Supervisor (Module 7) will check, store in
`agent_results.output_json` and compare across agents. Agents never call the internet
directly and never invent numbers: missing data gives `status = unavailable` or a `None`
value with a note.

## What Modules 5 and 6 added

| Layer | Added |
|---|---|
| Frontend | News and Risk tabs (`components/analysis/NewsPanel.jsx`, `RiskPanel.jsx`) |
| API | `/agents/news/{market}/{ticker}`, `/agents/risk/{market}/{ticker}?period=` |
| Agents | `agents/news/` (sentiment, events, agent) and `agents/risk/` (metrics, crosscheck, agent) |
| Services | `MarketDataService.get_news()` and `get_benchmark_frame()`; `services/filings.py` (SEC EDGAR) |

```
                         ┌── FundamentalAnalysisAgent ──┐
RiskAnalysisAgent ──runs─┼── TechnicalAnalysisAgent ────┼──> MarketDataService ──> Yahoo Finance
   (or receives)         └── NewsSentimentAgent ────────┘          │
        │                          └──> SEC EDGAR (US filings)     └── benchmark index (^NSEI / ^GSPC)
        └── metrics.py (prices) + crosscheck.py (the three results) ──> RiskAnalysis
```

The Risk Agent is the first agent that reads other agents' outputs. It accepts them as
arguments, which is exactly how the LangGraph Supervisor (Module 7) will call it: run the
three analysis agents once, pass their results to the Risk Agent, then to the report.

## What Module 7 added: the Supervisor

| Layer | Added |
|---|---|
| Frontend | New research card, `/research/:id` page with live progress, clickable history |
| API | `POST /research`, `GET /research/{id}`, `GET /research/{id}/agents/{agent}`, `DELETE /research/{id}` |
| Agents | `agents/supervisor/`: `request.py` (understands the request), `checks.py` (validates outputs), `graph.py` (LangGraph workflow) |
| Services | `research_service.py`: background run, progress and sources saved after every step |

```
POST /research ──> resolve_request ──> research_tasks (pending) ──> reply 202
                                              │ background
                                              ▼
 plan ──> fundamental ─┐
      ├─> technical   ─┼─> review ──failed? (max 3 attempts)──> that agent again
      └─> news        ─┘      │
                              └──> risk ──> review_risk ──> finish
                    after every step: agent_results + supervisor log
```

The browser polls `GET /research/{id}` every 1.5 seconds until the task is
`completed`, `partial` (some analyses missing) or `failed`.

## What Module 8 added: the report

```
risk ──> review_risk ──> report ──> finish
                           │
   build_report(results) ──┴─> ResearchReportDocument (labelled claims, tables, numbered sources)
                                   ├─> web page     GET /research/{id}/report
                                   ├─> Markdown     GET /research/{id}/report.md   (research_reports)
                                   └─> PDF          GET /research/{id}/report.pdf
```

The report agent calculates nothing. It selects, labels and cites what the other agents
found. The optional language model sees only the finished findings, and its text is
checked against them before it is used (`agents/report/summary.py`).

## Request flow example: adding a stock to the watchlist

1. The React `WatchlistCard` calls `api.addToWatchlist(token, "RELIANCE", "NSE")`.
2. `POST /api/v1/watchlist` arrives with `Authorization: Bearer <JWT>`.
3. `get_current_user` (api/deps.py) checks the token signature and expiry and loads the user. If anything is wrong, the reply is 401.
4. Pydantic `SavedStockCreate` trims and upper-cases the ticker and checks its format and the market. A bad value gets a 422 reply.
5. `watchlist_service.add_saved_stock` checks for duplicates and the per-user limit, then saves the stock.
6. The response is shaped by `SavedStockOut`, so only public fields are returned.

## Key design decisions

| Decision | Reason |
|---|---|
| One codebase, extended each week (no `module-N` copies) | The modules are parts of one application, and copies would drift apart |
| Routes → services → models | Agents in later modules can reuse services without going through HTTP |
| All tables created in Module 1 | The PDF requires the schema to be finalized in Milestone 1 |
| Enums stored as VARCHAR + CHECK constraint | Works the same on PostgreSQL and SQLite |
| Argon2id password hashing (pwdlib) | Current recommended algorithm for password storage |
| Stateless JWT access tokens (60 min) | Simple and standard. There is no refresh token, so users sign in again after expiry |
| OAuth2 password form for login | Makes the "Authorize" button in `/docs` work |
| Same error for unknown email and wrong password | Does not reveal which emails are registered |
| 404 (not 403) for other users' items | Does not reveal that the item exists |
| Settings only from environment variables | No secrets in Git (PDF requirement) |

## How later modules plug in

- **Module 2** adds `services/market_data/` and `/stocks/*` routes. The watchlist will then also check that a ticker exists.
- **Modules 3–6** add `agents/` with typed Pydantic outputs, stored in `agent_results.output_json`.
- **Module 7** creates `research_tasks` rows. The history endpoint and UI already display them.
- **Module 8** fills `research_reports` and `source_documents`.
- **Modules 9–10** extend the existing React app and the CI pipeline and add deployment.
