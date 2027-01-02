# Task-wise code map

## Milestone 1 (Week 1-2): requirements, database, backend setup
| Task | File |
|---|---|
| Scope, market, universe, period | README.md, .env.example, app/schemas.py |
| Data and news providers | Yahoo Finance, Google News RSS, SEC EDGAR (app/services) |
| Database schema (6 tables) | backend/app/models.py |
| FastAPI backend | app/main.py, config.py, db.py |
| Auth (JWT), preferences | app/security.py, routers/auth.py |
| PostgreSQL / SQLite | app/db.py (DATABASE_URL) |
| React skeleton | frontend/src |
| Stock search, price history, watchlist | app/routers/stocks.py, services/market_data.py |
| Data validation | validate_ohlcv() |

## Milestone 2 (Week 3-4): tools and agents
| Task | File |
|---|---|
| Financial ratios | app/analysis/ratios.py |
| SMA, EMA, RSI, MACD, volatility, drawdown | app/analysis/indicators.py |
| Fundamental Agent | app/agents/fundamental.py |
| Technical Agent | app/agents/technical.py |
| News source | app/services/news.py |
| News and Sentiment Agent | app/agents/news.py, analysis/sentiment.py |
| Risk Agent | app/agents/risk.py |
| Structured inputs/outputs | app/agents/schemas.py |
| Independent validation | tests/test_m2.py |

## Milestone 3 (Week 5-6): supervisor and report
| Task | File |
|---|---|
| Supervisor, routing, state, retries | app/agents/supervisor.py |
| Report Generation Agent | app/agents/report.py, services/llm.py |
| Persist tasks, results, sources, reports | app/routers/research.py |
| Workflow tests | tests/test_m3.py |

## Milestone 4 (Week 7-8): dashboard, evaluation, deployment
| Task | File |
|---|---|
| Dashboard, charts, history, watchlist | frontend/src/App.jsx, Panels.jsx, Charts.jsx |
| PDF / Markdown export | app/services/export.py, routers/export.py |
| Evaluation | backend/eval/evaluate.py |
| Deployment, CI | Dockerfiles, docker-compose.yml, .github/workflows/ci.yml |
