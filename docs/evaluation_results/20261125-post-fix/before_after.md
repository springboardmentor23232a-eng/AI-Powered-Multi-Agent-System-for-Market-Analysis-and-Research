# Before / After Evaluation Comparison (20 NSE Tickers)

Baseline: `docs/evaluation_results/20261110-baseline/` (2026-11-05)  
Post-fix: `docs/evaluation_results/20261125-post-fix/` (2026-11-25, after Phase B, C, M2, M3, M4)

| Metric | Baseline (2026-11-05) | Post-fix (2026-11-25) | Notes |
|---|---|---|---|
| **Calculation agreement** | 100.0% (325/325) | 100.0% (1,085/1,085) | Expanded with M3 ratios & M4 12 conditions (`max_abs_error = 1.33e-15`) |
| **Claims verified by Verifier** | 100.0% (620/620) | 100.0% (1,645/1,645) | 281 FACT, 1,085 CALC, 279 AI |
| **Citation coverage (FACT w/ source)** | 100.0% (167/167) | 100.0% (281/281) | Automated self-consistency check |
| **Source-URL coverage** | 0% on price/financial rows | 100.0% (147/147 docs) | Fixed via canonical Yahoo URLs (Fix #3) |
| **Task completion rate (all 4 agents)** | 100.0% (20/20) | 85.0% (17 completed, 3 partial) | 3 tickers had `news=unavailable` after Fix #1 non-article filtering / RSS availability |
| **Usable report rate** | 100.0% (20/20) | 100.0% (20/20) | All 20 tasks produced usable reports |
| **Report completeness** | 100.0% (20/20) | 100.0% (20/20) | All 9 required sections present |
| **Failure drills** | 5/5 PASS | 5/5 PASS | Unchanged |
| **Latency p50 / p95** | 1,805 ms / 2,703 ms | 3,564 ms / 10,414 ms | Includes peer-comparison & extended M3/M4 checks |
| **Replay calibration (30d technical)** | 43.5% hit rate (23 calls) | 55.0% hit rate (20 calls, 95% CI 34.2–74.2%) | Base rate: 41.7% |
| **Cost per report (real LLM)** | Not measured (0 tokens) | Not measured (0 tokens) | `TemplateLLM` used; `LLM_API_KEY` not set |
| **Manual citation audit** | Pending user's 6 CSV notes | Fresh 40-row sample in `backend/eval_output_postfix/citation_audit_sample.csv` | Requires human labelling |

