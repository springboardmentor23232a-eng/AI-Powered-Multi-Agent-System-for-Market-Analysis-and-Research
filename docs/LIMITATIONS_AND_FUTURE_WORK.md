# Limitations and future enhancements

## What the AI does and does not do
- A Gemini model (`gemini-helium` by default) writes (a) a short reading of the research request with focus notes for each agent and (b) the executive summary and the interpretation paragraph of each report section.
- It receives only results the agents already stored. It cannot add data, run agents, change their order or skip one.
- Every AI sentence must pass checks: its numbers must appear in the stored data, its citations must exist, and advice, predictions and guarantees are rejected. Sentences that fail are dropped. If the model is missing, unreachable or rejected, the report falls back to the rule-based text and says why.
- The checks cannot prove that a sentence's reasoning is right, so AI text is labelled "AI-generated interpretation" and sits beside the factual and calculated rows.
- Agents, ratios, indicators, risk measures and retries remain rule-based. The Supervisor is an orchestration workflow, not a free-roaming agent.
- The Gemini request format was written from the public API description. It has not been run against the live model from the development environment, so the first real call happens in Colab or on the server.

## Limitations
- **Data:** Yahoo Finance is unofficial and can refuse cloud servers. Stored data is shown as stored. Kaggle statement datasets are historical snapshots.
- **Official filings:** SEC EDGAR covers US-listed companies only. NSE and BSE companies have no official-announcement feed in this project.
- **Sentiment:** the default engine is a finance word list. It misses sarcasm and context, and its strength is not a probability. FinBERT is optional and untested.
- **Machine learning (Module 4):** most stocks show "no demonstrated edge", which is the honest result. The estimates are not predictions.
- **Risk:** thresholds and scenario rules are conventions. Scenarios replay the stock's own history and are not forecasts.
- **Evaluation:** reference formulas are written by the same project, so they catch coding slips but cannot prove a formula choice is right. Citation correctness checks structure (source type, link, hash, matching headline), not the web page's content, so a manual sample is advised. Results describe one user's tasks and are not a statistical guarantee.
- **One research task at a time** per user. Background tasks run in the backend process, so very large numbers of users would need a task queue.
- **Not investment advice.** Nothing in the project recommends buying or selling.

## Future enhancements
- A task queue (for example Celery or RQ) so the backend can scale and run on serverless hosting.
- Official announcement feeds for NSE and BSE.
- A stronger sentiment model, evaluated on the labelled Kaggle headlines, and reading the text of filings.
- Reading the cited page to check that a source really supports a claim (a stricter citation-correctness test).
- Portfolio-level risk across the watchlist, alerts when a new filing appears, and scheduled re-runs.
- A user-supplied model key and provider choice.
- Plotly charts if the mentor requires them (the project uses Recharts).
