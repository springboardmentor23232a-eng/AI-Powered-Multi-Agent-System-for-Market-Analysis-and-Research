# Multi-Agent Stock Research Analyst: project explanation (Modules 1 to 10)

## 1. Purpose
A web platform where a user enters a listed company (NSE, BSE, NASDAQ or NYSE) and gets a research report built from four analyses: fundamental, technical, news and risk. A supervisor runs the analyses, checks their results and combines them into one report that cites its sources.

**Scope, stated plainly.** Every analysis is rule-based or statistical. A language model (Google Gemini, `gemini-helium` by default) writes only wording: the focus notes of the Supervisor's plan and the report's summary and section interpretations. It receives only stored results, its numbers and citations are checked against them, and its text is labelled "AI-generated". If no key is set or the model fails, the rule-based text is used. Nothing is investment advice. No price, statement, headline or figure is generated or estimated: if data cannot be retrieved, the page says it is unavailable.

## 2. Architecture
| Layer | Technology | Role |
|---|---|---|
| Frontend | React, Tailwind CSS, Recharts, Lucide, React Router, Axios | Pages, charts, navigation |
| Backend | FastAPI (Python), SQLAlchemy, JWT | REST API, authentication, validation, agents |
| Orchestration | LangGraph (with a built-in fallback runner) | Supervisor workflow |
| Language model | Google Gemini API (key from the environment) | Plan focus notes and report wording, always checked |
| Database | SQLite (Colab) / PostgreSQL (Docker) | Users, prices, analyses, tasks, sources, reports |
| Deployment | Docker Compose (3 containers) and a single Colab notebook | Demonstration and local running |

The browser calls the API through Axios with a JWT. The API reads stored data or fetches from the external sources. Every query is filtered by the logged-in user's ID.

## 3. Data sources
| Source | Used for |
|---|---|
| Yahoo Finance (`yfinance`) | Search, daily prices, company profile, financial statements, news |
| Kaggle: NIFTY-50 prices | Fallback for prices, labelled as stored data |
| Kaggle: financial statements of major companies | Fallback and optional source for Module 3 |
| SEC EDGAR | Official filings for US-listed companies |
| Google News RSS | Financial news headlines |
| Kaggle: Sentiment Analysis for Financial News | Labelled headlines used to test the sentiment engine |

## 4. Authentication, privacy and validation (Module 1)
- Passwords are hashed with bcrypt. A login returns a JWT that the frontend sends with each request.
- A user cannot read or delete another user's watchlist, preferences, analyses, tasks or reports.
- Before prices are shown or stored, the backend removes rows with missing values, duplicate dates or inconsistent OHLC (High below Low, negative prices) and reports the counts. Each retrieval is logged in an audit table with source, time, row counts, warnings and a content hash.

## 5. Module 3: Fundamental analysis
- **What it does:** shows overview cards, annual and quarterly statements, profitability, debt, liquidity and return ratios, growth, valuation, a peer comparison and a data-quality report.
- **Ratios:** gross, operating and net margin, ROE, ROA, debt-to-equity, debt-to-assets, current ratio, interest coverage, net debt and net debt to EBITDA. Growth compares each period with the same period a year earlier.
- **Rules:** a ratio with a missing or zero input is shown as unavailable. Negative equity makes ROE and debt-to-equity unavailable.
- **Explanations** are fixed rule templates, not AI text.
- **Storage:** each retrieval is kept as a snapshot (raw statements and the report) so an earlier result can be shown if Yahoo is unreachable.

## 6. Module 4: Technical analysis
- **Indicators:** 50 and 200-day averages, price position against them, SMA and EMA crossovers, MACD, RSI, 20-day volatility and 52-week range, plus period return, maximum drawdown and trend statistics.
- **Labels:** each indicator is Bullish, Bearish, Neutral or Unavailable. The summary score is (bullish minus bearish) divided by the number of conditions evaluated. +0.5 or more is "Upward trend", -0.5 or less is "Downward trend", otherwise "Mixed signals".
- **Machine learning:** Logistic Regression and a 200-tree Random Forest estimate the probability that the price rises. They are tested walk-forward (train on the past, test on later data, with a 5-day gap). An "edge" is declared only if z is at least 2, AUC at least 0.55 and the model beats a no-skill baseline in most test periods. Most stocks therefore show "no demonstrated edge", and the page says so. At least about 250 trading days are needed.
- Indicators describe the past. They are not predictions.

## 7. Module 5: News and sentiment
- **Sources:** SEC EDGAR filings (US-listed companies only), Yahoo Finance news and Google News RSS, within a 7 to 90 day window. A failed source is shown as failed, never hidden. For NSE and BSE companies there are no official announcements, and the page says so.
- **Sentiment:** each item is Positive, Negative or Neutral using a finance word list (optional FinBERT can be switched on). The overall gauge is 50 + 50 x (positive - negative) / items.
- **Events:** earnings, acquisitions, regulatory, management, dividends and others, tagged by rules, each with a "why it may matter" sentence from fixed templates.
- **Conflicts:** the page flags opposite sentiment, hedged wording ("reportedly", "in talks"), single-source reports from the last 24 hours, and media reports of earnings, M&A or management events with no matching filing.
- **Testing:** a notebook cell measures the sentiment engine against the labelled Kaggle headlines and compares it with a "most common label" baseline.
- Filing text is not read, so a filing's sentiment is Neutral unless its form type signals trouble.

## 8. Module 6: Risk analysis
- **Price risk:** annualised volatility, maximum drawdown, historical 1-day value at risk and expected shortfall (95%), worst day.
- **Financial risks:** leverage, interest cover, margins, cash flow and valuation flags from Module 3.
- **Sector notes:** general notes by sector, labelled as general.
- **Conflicts across agents:** for example "technical analysis is up but profitability is declining". The conflict is reported, never hidden.
- **Missing or outdated information** is listed with its effect on reliability.
- **Scenarios:** historical what-ifs taken from the stock's own worst 20-session periods. They are not forecasts.
- **Reliability score:** every deduction is itemised. The thresholds are rule-of-thumb conventions, and the page says so.

## 9. Module 7: Supervisor and orchestration
- **Flow (LangGraph):** understand the request, plan, run the fundamental, technical and news agents, validate each result, retry a failed step, run the risk agent, then trigger the report.
- **Retries:** at most 2 by default (`AGENT_MAX_RETRIES`, maximum 5), with a growing pause, and only when a retry could help. A step that still fails is marked **unavailable** with the reason. Nothing is invented to fill the gap.
- **Tracking:** each task, agent status, attempts, durations and sources are stored in `research_tasks`, `agent_results` and `source_documents`. The page shows live progress.
- If LangGraph cannot be imported, a built-in runner follows the same steps and the page shows which orchestrator ran.
- **AI-assisted planning:** if a model key is set, the model reads the optional research question and writes a one-line reading of the request plus a focus note for each agent. It cannot add, remove or reorder agents, and its text is checked. Validation and retries are fixed rules, not an LLM.

## 10. Module 8: Report generation
- A report is built automatically when a task finishes, from that task's stored results. It never re-runs an agent.
- **Sections:** executive summary, company overview, fundamental, technical, news, risk, conflicting findings, missing information, limitations, and a numbered source list with link, publication date, retrieval date and content hash.
- **Labels on every statement:** *Factual* (as retrieved), *Calculated* (computed by the platform), *Rule-based* (fixed rules) and *AI-generated* (written by the model).
- **AI wording:** the model writes the executive summary and one interpretation paragraph per section from the stored statements only. Each sentence must pass checks (numbers exist in the stored data, citations exist, no advice, predictions or guarantees). Failed sentences are dropped, and if too little survives the report stays rule-based and says why. Token use and cost are stored per report.
- An unavailable analysis gets a section that says so and why. The report states how many of the four analyses it covers.
- **Downloads:** PDF and Markdown, from the same stored report.

## 11. Module 9: Dashboard and research workspace
- **Dashboard:** saved stocks, preferences, market overview and the latest research tasks with their status.
- **Research workspace** (one page per task): overview with executive summary and PDF/Markdown download; price and indicator charts; fundamentals; news and sources; risk; and the full report. Each tab shows the stored result of that agent and says "unavailable" with the reason when an agent failed.
- Saved stocks, research history and previous reports are reachable from the same pages.

## 12. Module 10: Testing, integration and deployment
- **Tests:** automated pytest suite (calculations, independent references, agents, retries, AI checks, API), run in GitHub Actions. A Postman collection is provided.
- **Evaluation page:** calculation accuracy against independent formulas, citation coverage and correctness, completion rate, error recovery, response time, cost per task, report completeness and a re-check of every AI sentence. Results export to Markdown.
- **Deployment:** frontend on Vercel, backend and PostgreSQL on Render, with HTTPS, restricted CORS, request logging, security headers and keys only in environment variables. See `DEPLOYMENT.md`.

## 13. Limitations (state these openly)
See `LIMITATIONS_AND_FUTURE_WORK.md`. In short: the model only writes wording and cannot be proven right sentence by sentence; Yahoo may block cloud servers; official filings are US-only; the sentiment engine is a word list; risk thresholds are conventions; evaluation references are written by the same project.

## 14. Questions your mentor may ask
- **Why store Yahoo data in a database?** It gives a fallback when the API is down, an audit trail, and a base for later agents without refetching.
- **Why does an agent show "unavailable" instead of a number?** The project never invents data. A visible gap is more honest than a made-up value.
- **Why walk-forward testing in Module 4?** Shuffled testing would let the model see the future. Walk-forward keeps time order.
- **Is any of the text AI-generated?** The Supervisor's focus notes and the report's summary and interpretations can be, when a Gemini key is set. They are labelled, checked against the stored data and replaced by rule-based text on failure. The Module 4 probabilities come from machine-learning models. Everything else comes from rules and templates.
- **How do you stop the model inventing facts?** It only sees stored results, every number it writes must exist in them, citations must point to real sources, advice and predictions are rejected, and the Evaluation page re-checks every AI sentence.
- **What happens when two agents disagree?** The Risk agent and the report show the conflict side by side. They do not pick a winner.
- **What does LangGraph add?** A defined workflow with state, validation and retries, with a built-in runner as fallback.

## 15. Glossary
| Term | Meaning |
|---|---|
| NSE | National Stock Exchange of India |
| BSE | Bombay Stock Exchange (officially BSE Limited) |
| NASDAQ | National Association of Securities Dealers Automated Quotations |
| NYSE | New York Stock Exchange |
| SMA | Simple Moving Average |
| EMA | Exponential Moving Average |
| MACD | Moving Average Convergence Divergence |
| RSI | Relative Strength Index |
| OHLCV | Open, High, Low, Close, Volume |
| Bullish / Bearish / Neutral | An indicator suggests rising prices / falling prices / no clear direction |
| Drawdown | Fall from a previous peak |
| VaR | Value at Risk: the loss a day is not expected to exceed 95% of the time, based on history |
| JWT | JSON Web Token, used to keep a user logged in |
| EDGAR | The US SEC's public filing database |
