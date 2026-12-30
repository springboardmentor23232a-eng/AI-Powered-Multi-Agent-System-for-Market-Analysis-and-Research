# Testing and evaluation

## 1. Automated tests (pytest)
Run `cd backend && python -m pytest -q`. The same command runs in GitHub Actions on every push (`.github/workflows/ci.yml`), together with the frontend production build.

| Area | Test files | What is checked |
|---|---|---|
| Calculations | `test_fundamental_analysis`, `test_technical`, `test_risk_analysis`, `test_validation` | Ratios, indicators, drawdown, volatility and data cleaning against hand-computed values |
| Independent reference | `test_evaluation` | The real Module 3, 4 and 6 engines against separately written formulas; tampered values are detected |
| News and sentiment | `test_news_rules`, `test_news_sources`, `test_sentiment_eval` | Event rules, parsers, conflict detection, the sentiment test helper |
| Agent routing, retries, errors | `test_supervisor_core` | Order of agents, bounded retries, "unavailable" instead of invented data, LangGraph wiring |
| AI layer | `test_ai` | A fake model: invented numbers, bad citations and advice are dropped, failures fall back to rules, planning cannot change the agents |
| Reports | `test_report_builder` | Sections, labels, citations, Markdown and PDF output |
| API endpoints | `test_supervisor_api` and the other `test_*_api` files | Login, privacy between users, task flow, reports, evaluation, security headers (FastAPI test client) |

The API tests need the full backend packages, so they run in Colab (notebook Cell 7) or in CI. A Postman collection for manual API testing is in `docs/postman`.

## 2. Evaluation metrics (page: Testing & Evaluation)
All metrics are measured from stored results. Nothing is re-run and nothing is estimated.

| Manual's metric | How it is measured |
|---|---|
| Calculation accuracy | Each reported ratio, indicator and risk figure is recomputed with independent formulas from the raw statement lines or stored prices (tolerance 0.01%; the Risk agent stores two decimals) |
| Citation coverage | Share of factual and calculated report statements that cite a source |
| Citation correctness | The cited source has a suitable type, link, hash and retrieval date, and a cited news headline matches its claim |
| Agent completion rate | Completed tasks, and tasks where all four analyses and a report succeeded, per agent too |
| Error recovery | Of agent runs that needed a retry, how many recovered |
| Response time | Mean, median and 90th percentile of task duration |
| Operational cost | Tokens reported by the model API for planning and report wording, at the configured prices, per task |
| Report completeness | Required report parts present and analyses available |
| AI text check (extra) | Every AI sentence re-checked against the report's own factual content |

## 3. Results
Run at least five tasks on different stocks (for example AAPL, MSFT, NVDA, INFY, TCS), then open **Testing & Evaluation** and choose **Export results (Markdown)**. Paste that document below. Do not edit the numbers.

> Results from the author's own run go here. No figures are stored in the repository, because they depend on the stocks, the date and the data sources available when the tasks run.
