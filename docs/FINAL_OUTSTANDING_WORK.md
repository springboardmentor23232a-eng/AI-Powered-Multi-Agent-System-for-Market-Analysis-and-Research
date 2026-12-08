# Final Outstanding Work

Items below are separated into required pre-production actions, external data limitations, and optional future work.

## 1. Actionable Before Production Deployment
1. **Production Host Deploy & Browser Smoke Test:** Bring up `docker-compose.prod.yml` on target host with `DOMAIN`, `POSTGRES_PASSWORD`, and `JWT_SECRET`, and verify Caddy CSP + Plotly rendering in a live browser.

## 2. Remaining Human Evaluation Work
1. **Manual Citation Audit (`docs/evaluation_results/20261125-all-markets/CITATION_REVIEW_WORKSHEET.md` & `citation_audit_sample.csv`):** Complete human review of the 40 sampled citations and run `python -m app.evaluation.run --score-audit ...`.
2. **Live LLM Cost Benchmark:** Set `LLM_API_KEY` and run a sample evaluation to record real token usage and USD cost per report.

## 3. External Data & Architectural Limitations (Blocked Without New Feeds)
1. **NSE/BSE Official Announcements (`M5 C4`):** Blocked upstream (BSE HTTP `403`, NSE connection reset); requires written authorization or a licensed Indian corporate-filings feed.
2. **BSE `.BO` Historical OHLCV Quality:** `14/20` BSE tickers had null OHLC rows on Yahoo Finance; full BSE technical/risk reliability requires an alternative Indian market-data provider.
3. **Point-in-Time Fundamental Replay:** `yfinance` exposes recent annual columns without historical filing dates.
4. **Horizontal Scaling:** Single Uvicorn worker + in-process rate limiter; scaling beyond 1 worker requires Redis + a background task queue.

