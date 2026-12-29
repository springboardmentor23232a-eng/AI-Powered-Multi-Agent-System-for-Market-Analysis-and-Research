# Meeting guide - what to say and what to show

## 30-second opening
"This is a multi-agent stock research system. You type a company; a **Supervisor** (LangGraph) plans the work, four agents - Fundamental, Technical, News and Risk - run in order, every output is **validated**, failed steps are **retried**, and a **Report Generation Agent** writes one report where every statement is labelled *fact*, *calculated* or *interpretation* and linked to a source. The whole thing is tested (364 tests, 94 % coverage) and checks its own quality."

## Demo (about 6 minutes) - do this order
1. **Login** -> dashboard. (If Google login is not configured say: "Google/Apple buttons are built; they need my client ID, email login works".)
2. **Describe it in words**: type `analyse Reliance risk over 1 year` -> *Understand*. Show it fills ticker/market/period and says what it *assumed* (NSE, 1 Year). Then type `TCS vs INFY` -> it **refuses to guess** and asks for one company. Say: "This is rule-based on purpose - it never invents a stock."
3. **Start research** (AAPL, 1 Year). While it runs, open the run details: show the **Supervisor trace** - plan -> fetch -> run agent -> validate -> (retry) -> consolidate -> report.
4. **Report**: Executive summary + the line "executive summary written by the rule-based engine (no AI model)". Click the labels (FACT / CALCULATED / INTERPRETATION). Show Fundamental chart (revenue vs net income), Technical (price, SMA, RSI, support/resistance), News (sentiment + "why it may matter"), Risk (volatility, drawdown, VaR, conflicts).
5. **Downloads**: PDF (has charts), **ZIP with charts** (report.md + SVG charts + PDF), plain Markdown (sparklines + tables).
6. **Quality tab**: calculation accuracy (independent pandas recalculation), citation coverage/correctness, completeness, time per agent, cost. Press **Verify links now** -> it really opens each link; "blocked" = site refuses bots, not broken.
7. **History / saved stocks / dashboard** quickly.
8. Terminal (optional): `python -m pytest -q --cov=app` -> 364 passed, 94 %.

## Lines for each section of the spec
**Supervisor (LangGraph)** - "Understands the request, makes a plan, calls agents in order, validates each output, retries up to 2 times, detects conflicts between agents (e.g. price rising but profit falling), and withholds the report if both technical and fundamental fail - it would rather say 'not available' than guess."

**Report generation** - "One structured JSON report, exported to PDF, Markdown and ZIP. Every number is calculated by code, not by the language model. The optional AI summary is rejected if it adds a number or sounds like advice."

**Dashboard and history** - "Saved stocks, preferences, past reports, charts, per-user data isolation."

**Testing and evaluation** - "364 tests on SQLite and PostgreSQL; 81 failure-injection cases (timeout, 429, 500, bad JSON...) all end in a clear error, never a crash; every API endpoint is checked to never return 500 and to require login. The Quality tab measures accuracy, citations, completeness, response time and cost per task."

**Deployment** - "Dockerfile, docker-compose with Caddy HTTPS, render.yaml, GitHub Actions CI, and a **smoke-test script** that checks a live URL: HTTPS, HSTS, cookie flags, CSRF and the full research flow."

## Questions you may get - honest answers
- *Is the AI really writing the analysis?* "No. Numbers and interpretations are rule-based and traceable. An LLM can optionally rewrite only the executive summary from the structured facts; the report states who wrote it."
- *Can it understand any sentence?* "No - it parses ticker/company, market and period words. It is a keyword parser, not an LLM. It says what it assumed and never guesses."
- *Is it deployed?* "The deployment files and smoke test are ready and tested locally; I have run it on my laptop with PostgreSQL. Live cloud deployment is the next step." (Only say "deployed" if you really did it.)
- *Is the evaluation on real data?* "`docs/EVALUATION.md` was generated with demo data in my build sandbox. On my laptop with Yahoo data I run `python -m app.tools.evaluate --benchmark --markdown ../docs/EVALUATION.md` to produce real numbers." (Run it before the meeting if you can.)
- *Macro data?* "Only the volatility index (VIX / India VIX), as context."
- *Sentiment?* "Keyword/lexicon rules on headlines - cannot read sarcasm."
- *BSE announcements?* "BSE sometimes blocks automated requests; the report then says so."

## Before the meeting (10 minutes)
1. Start backend + frontend, do one AAPL run so the demo is warm.
2. Run `python -m app.tools.check_live` to know which live sources work today.
3. Run the benchmark command above if you want real evaluation numbers.
