# Evidence and Claim Architecture

## 1. Core Model: Typed, Verifiable Claims
Every analytical statement in Veritas is classified into one of three strict types (`backend/app/schemas/claims.py`):
- **`FACT`:** Directly retrieved source data (prices, financial line items, news headlines) linked to a `SourceDocument` (`source_document_id`, `content_hash`, `source_url`, `quote`).
- **`CALCULATED` (`CALC`):** Deterministic Python computation via `backend/app/tools/registry.py`, storing `{function, inputs, result}` in `claim.evidence`.
- **`INTERPRETATION` (`AI`):** Model-generated summary or reasoning; must reference supporting `FACT` or `CALCULATED` claim IDs (`supports`). Cannot be promoted to `FACT` and cannot cite another `INTERPRETATION`.

---

## 2. Relational Persistence (PostgreSQL / SQLite)
Reuse existing tables in `backend/app/models/entities.py` rather than introducing a separate graph database:
- `source_documents`: `source_id`, `task_id`, `source_type`, `title`, `source_url`, `published_at`, `retrieved_at`, `content_hash`, `content_excerpt`.
- `claims`: `claim_id`, `task_id`, `agent_name`, `claim_type`, `ref`, `text`, `evidence` (JSON), `verified`, `verification_note`.
- `contradictions`: `contradiction_id`, `task_id`, `agent_a`, `agent_b`, `severity`, `description`.
- `research_reports`: Consolidated Markdown/JSON report linked to `task_id` and `evidence_score`.

---

## 3. Shared Verification Engine (`backend/app/services/verifier.py`)
`verify_claims(db, task_id, claims)` runs after all agents complete:
1. **`FACT` check:** Verifies `SourceDocument` exists for `task_id`, `content_hash` and `source_url` match, and `quote` appears verbatim in `content_excerpt`.
2. **`CALCULATED` check:** Re-executes `run_tool(function, inputs)` and verifies numerical agreement within `rel_tol=1e-9, abs_tol=1e-12`.
3. **`INTERPRETATION` check:** Verifies all `supports` IDs exist, are `FACT`/`CALCULATED`, and passed verification.
4. **Blocking:** Unverified claims are flagged (`verified=False`) and excluded from the final report (`backend/app/services/report.py`).

---

## 4. Implemented Stage 2–4 Extensions
- **Claim Schema v2.0 (`schemas/claims.py`):** `schema_version="2.0"`, `reporting_period`, `retrieved_at`, `methodology`, `unit`, and `limitations`.
- **Temporal Intelligence (`services/research_diff.py`):** Compares immutable `ResearchTask` snapshots across 7 statuses (`NEW`, `RESOLVED`, `PERSISTENT`, `IMPROVING`, `WORSENING`, `CHANGED`, `INCOMPARABLE`) with explicit period/currency/unavailable-data guards so missing data is never marked `RESOLVED`.
