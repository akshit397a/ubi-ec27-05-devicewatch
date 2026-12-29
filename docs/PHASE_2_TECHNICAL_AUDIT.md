# Phase 2 Technical Audit — DeviceWatch

> **Project:** DeviceWatch — Medical Device Surveillance Intelligence Platform  
> **Audit Scope:** All Phase 2 deliverables in `docs/` (plus comparison against existing `docker-compose.yml` and `.github/workflows/ci.yml` where relevant to Item 11)  
> **Audit Date:** 2026-12-28  
> **Phase 3 Status:** Not started / untouched by this audit  

> [!IMPORTANT]
> **PostgreSQL Execution Disclaimer:** `docs/database/schema.sql` was **NOT executed or tested against a live PostgreSQL server** during this audit. `psql` and `postgres` are not installed on the local machine (`psql: None`, `postgres: None`), and no database container was started. All SQL findings below are based on **static review** of the DDL.

---

## 1. Executive Summary

Overall, the Phase 2 architecture and documentation are strong, internally coherent, and preserve the Phase 1 research baseline (`577` recalls, `380,989` adverse events across `FPA`, `LRO`, `JWH`, `JAK`, `DQY`).

This audit identified **one critical gap (originally FAIL)** — `audit_logs` lacked database-level append-only enforcement — along with **several NEEDS IMPROVEMENT items** in `schema.sql`, `erd.md`, `backend_architecture.md`, and Docker/CI/CD alignment.

Minimal, design-preserving corrections were applied to:
- [schema.sql](database/schema.sql) (append-only trigger on `audit_logs`, `NULLS NOT DISTINCT` on `event_narratives`, tightened `briefings` review/reject/window `CHECK` constraints)
- [erd.md](database/erd.md) (added all columns present in `schema.sql`)
- [database_schema.md](database/database_schema.md) (synced updated constraint and trigger notes)

---

## 2. Audit Scorecard (12 Checks)

| # | Audit Area | Baseline Status | Post-Fix Status | Key Finding |
|---|---|---|---|---|
| 1 | PostgreSQL `schema.sql` | **NEEDS IMPROVEMENT** | **NEEDS IMPROVEMENT** *(static only)* | Valid PG16 + pgvector syntax; fixed `NULLS NOT DISTINCT`, `briefings` checks, and `audit_logs` trigger. Minor redundant indexes remain (noted). Not executed against PostgreSQL. |
| 2 | ERD (`erd.md`) | **NEEDS IMPROVEMENT** | **PASS** | All 13 tables and relationships matched; 30+ real columns were missing from the diagram. **Fixed.** |
| 3 | Adverse-event normalization | **NEEDS IMPROVEMENT** | **PASS** | `device[]` and `mdr_text[]` properly normalized. Fixed `NULL` deduplication loophole in `uq_event_narrative_hash`. |
| 4 | FDA identifiers | **PASS** | **PASS** | `UNIQUE(mdr_report_key)`, `UNIQUE(cfres_id)`, non-unique indexed `product_res_number`, `record_hash` upsert strategy. Phase 4 verification properly noted. |
| 5 | Backend API specification | **NEEDS IMPROVEMENT** | **NEEDS IMPROVEMENT** | Core endpoints align with schema, but citation JSON shape differs between `/assistant/chat` and `/agent/briefings`, and detail/logout/revise routes are missing from Section 5.10. |
| 6 | RBAC (`analyst`, `reviewer`, `admin`) | **PASS** | **PASS** | 3-role matrix matches `roles` table `CHECK` constraint; backend-enforced `403` and per-request `is_active`/role lookup documented. |
| 7 | Human approval enforcement | **NEEDS IMPROVEMENT** | **PASS** | 3-layer defense existed, but DB `CHECK` did not cover `approved`/`rejected` reviewer metadata or `analysis_window` order. **Tightened.** |
| 8 | Audit logs append-only | **FAIL** | **PASS** *(static DDL)* | Originally enforced only by omitting API endpoints — no DB trigger or privilege restriction existed. **Trigger added**; runtime `REVOKE` remains for Phase 4. |
| 9 | RAG citation & abstention | **PASS** | **PASS** | Clear `mdr_report_key`/`cfres_id` source tagging, similarity threshold, and abstention rules. Minor wording inconsistency noted across two docs. |
| 10 | LangGraph draft-only agent | **PASS** | **PASS** | 4 scoped tools, no approve/publish/SQL tool, hardcoded `status = 'draft'`, bounded retry (`< 2`). Minor Gold view naming mismatch noted. |
| 11 | Docker & CI/CD designs | **NEEDS IMPROVEMENT** | **NEEDS IMPROVEMENT** | `ci_cd_design.md` and `.github/workflows/ci.yml` diverge (`npm ci` vs `npm install`, missing `ruff format --check` and `dist/` upload). Stale "Docker not found" note in Phase 2 docs. |
| 12 | Documentation links & Mermaid | **PASS** | **PASS** | **0 broken internal links**; **13 Mermaid blocks**, all balanced with valid diagram types. Minor cross-doc naming/path inconsistencies noted. |

---

## 3. Detailed Findings by Check

### Check 1 — PostgreSQL `schema.sql`
- **File:** [schema.sql](database/schema.sql)
- **Baseline Status:** **NEEDS IMPROVEMENT** → **Post-Fix:** **NEEDS IMPROVEMENT** *(static review only; not executed against PostgreSQL)*
- **What passed:**
  - Valid PostgreSQL 16 + `pgvector` DDL constructs (`CREATE EXTENSION IF NOT EXISTS vector`, `BIGSERIAL`/`SERIAL`, `TIMESTAMPTZ`, `JSONB`, `VECTOR(384)`, `USING gin`, `USING hnsw (embedding vector_cosine_ops)`, partial index `WHERE human_reviewed_mode_id IS NOT NULL`).
  - All 13 tables have explicit primary keys and appropriate foreign keys.
  - `adverse_event_devices.product_code` intentionally omits a FK to `devices(product_code)` — **good design**, because FDA `device[]` entries can list co-suspect devices outside the 5 tracked codes.
- **Issues found:**
  1. **Issue 1A (`event_narratives` unique constraint):** `UNIQUE (adverse_event_id, text_type_code, text_hash)` allows duplicate rows whenever `text_type_code IS NULL` (standard SQL treats `NULL != NULL`).
     - *Impact:* Repeated ingestion could insert duplicate narrative rows for events missing `text_type_code`.
     - *Fix applied:* Changed to `UNIQUE NULLS NOT DISTINCT (adverse_event_id, text_type_code, text_hash)` (supported in PostgreSQL 15/16).
  2. **Issue 1B (Briefings `CHECK` constraints):** `chk_briefing_publish_requires_review` only guarded `status = 'published'`, not `approved`, `rejected`, or inverted `analysis_window_start`/`analysis_window_end`.
     - *Impact:* Direct SQL or bugs could create `approved` briefings without reviewer metadata, `rejected` briefings without notes, or inverted date windows.
     - *Fix applied:* Added `chk_briefing_window`, `chk_briefing_review_requires_actor`, and `chk_briefing_reject_requires_notes`.
  3. **Issue 1C (Append-only `audit_logs`):** No trigger prevented `UPDATE`/`DELETE`.
     - *Fix applied:* See Check 8 below.
  4. **Issue 1D (Redundant indexes — left unchanged as minor optimization):**
     - `idx_ae_devices_event (adverse_event_id)` duplicates leftmost prefix of `uq_event_device_seq (adverse_event_id, device_sequence)`.
     - `idx_narratives_event (adverse_event_id)` duplicates leftmost prefix of `uq_event_narrative_hash`.
     - `idx_embeddings_source (source_type, source_record_id)` duplicates leftmost prefix of `uq_embedding_chunk`.
     - *Impact:* Minor extra write overhead and disk usage during bulk Phase 4 loads.
     - *Recommendation:* Optionally drop these three redundant indexes in Phase 4 migrations after verifying query plans with `EXPLAIN ANALYZE`.
  5. **Issue 1E (Unresolved minor constraints):**
     - `event_classifications` does not enforce via `CHECK` that `reviewed_by_user_id` and `reviewed_at` are set when `human_reviewed_mode_id IS NOT NULL`.
     - `adverse_event_devices.product_code` has no uppercase `CHECK` (unlike `devices.product_code`).
     - `pipeline_runs` counts (`records_fetched`, `records_loaded`, `records_quarantined`) have no `>= 0` `CHECK`.

### Check 2 — Entity-Relationship Diagram (ERD)
- **File:** [erd.md](database/erd.md)
- **Baseline Status:** **NEEDS IMPROVEMENT** → **Post-Fix:** **PASS**
- **Problem:** Although the document states it visualizes every table, key, and cardinality, programmatic comparison against `schema.sql` found missing columns in 12 of the 13 tables (`model_number`, `source_file`, `product_description`, `text_hash`, `rationale`, `reviewed_at`, `analysis_window_start`, `analysis_window_end`, `agent_model_version`, `review_notes`, `error_message`, `started_at`, `completed_at`, `last_login_at`, and `created_at`/`updated_at` timestamps).
- **Impact:** Developers generating SQLAlchemy models or Alembic migrations from the ERD instead of `schema.sql` would miss columns.
- **Fix applied:** Updated [erd.md](database/erd.md) so all 13 entities list every column defined in `schema.sql`. All 13 table names and relationships matched accurately.

### Check 3 — Adverse-Event Normalization
- **Files:** [schema.sql](database/schema.sql), [database_schema.md](database/database_schema.md), [data_pipeline.md](architecture/data_pipeline.md)
- **Baseline Status:** **NEEDS IMPROVEMENT** → **Post-Fix:** **PASS**
- **Assessment:** Multiple devices per MDR (`device[]`) are normalized into `adverse_event_devices` keyed by `(adverse_event_id, device_sequence)`. Multiple narratives (`mdr_text[]`) are normalized into `event_narratives`.
- **Issue found:** Nullable `text_type_code` broke uniqueness deduplication (fixed in Check 1A).
- **Unresolved edge case (documented):** If a single MDR lists two tracked product codes (e.g., both `FPA` and `LRO`), `adverse_event_devices` preserves both rows, while `adverse_events.primary_product_code` stores only one. Phase 5 Silver logic should define a deterministic rule for selecting `primary_product_code`.

### Check 4 — FDA Identifiers
- **Files:** [schema.sql](database/schema.sql), [database_schema.md](database/database_schema.md), [data_pipeline.md](architecture/data_pipeline.md)
- **Status:** **PASS**
- **Assessment:** `mdr_report_key` and `cfres_id` carry `UNIQUE NOT NULL` constraints with hash-guarded upsert (`record_hash`) for overlapping incremental windows. `product_res_number` is properly treated as nullable and non-unique until verified against real Phase 4 data.

### Check 5 — Backend API Specification
- **File:** [backend_architecture.md](architecture/backend_architecture.md)
- **Status:** **NEEDS IMPROVEMENT**
- **Issues found:**
  1. **Citation payload inconsistency:** `POST /api/v1/assistant/chat` returns `citations` as objects (`{ source_type, source_record_id, snippet }`), whereas `POST /api/v1/agent/briefings` returns `source_citations` as a flat string array (`["123456", "19876543"]`).
     - *Impact:* Frontend `CitationChip` rendering will need divergent parsing logic.
     - *Recommendation:* Standardize `briefings.source_citations` JSONB elements to `{ source_type, source_record_id }` in Phase 6/9.
  2. **Omitted detail/lifecycle endpoints in Section 5.10:**
     - `GET /api/v1/adverse-events/{id}` (referenced in Section 4 & frontend explorer)
     - `GET /api/v1/recalls/{id}` (referenced in Section 4)
     - `POST /api/v1/auth/logout` (referenced in Section 4 & `security_architecture.md`)
     - `POST /api/v1/briefings/{id}/revise` (needed for `rejected → draft` transition in `approval_workflow.md`)
     - *Impact:* Minor ambiguity during Phase 6 router implementation.
     - *Recommendation:* Add these four routes explicitly when implementing Phase 6 routers.

### Check 6 — RBAC (`analyst`, `reviewer`, `admin`)
- **Files:** [rbac_matrix.md](security/rbac_matrix.md), [security_architecture.md](security/security_architecture.md), [schema.sql](database/schema.sql)
- **Status:** **PASS**
- **Assessment:** Role names match `chk_role_name` (`analyst`, `reviewer`, `admin`). Permissions are clearly partitioned, approvals/rejections/publish/audit logs require `reviewer`/`admin`, and user management requires `admin`. Backend re-checks `is_active` and role from DB per request. No self-escalation path exists.

### Check 7 — Human Approval Workflow
- **Files:** [approval_workflow.md](security/approval_workflow.md), [security_architecture.md](security/security_architecture.md), [schema.sql](database/schema.sql)
- **Baseline Status:** **NEEDS IMPROVEMENT** → **Post-Fix:** **PASS**
- **Assessment:** 3-layer enforcement exists (LangGraph tool scoping, FastAPI RBAC + state machine, PostgreSQL `CHECK` constraints).
- **Correction applied:** Tightened `schema.sql` constraints so `approved`, `rejected`, and `published` all require reviewer actor/timestamp metadata, `rejected` requires non-empty `review_notes`, and `published` requires `published_at`.
- **Unresolved policy note:** Self-approval by a `reviewer` who created their own draft is explicitly documented in `rbac_matrix.md` as allowed for single-reviewer student demos; add `created_by_user_id <> reviewed_by_user_id` if strict separation of duties is later required.

### Check 8 — Audit Logs (Append-Only)
- **Files:** [schema.sql](database/schema.sql), [security_architecture.md](security/security_architecture.md)
- **Baseline Status:** **FAIL** → **Post-Fix:** **PASS** *(static DDL)*
- **Problem:** Both `schema.sql` and `security_architecture.md` claimed `audit_logs` is append-only/immutable, but **no database-level enforcement existed** — immutability relied solely on omitting `UPDATE`/`DELETE` REST endpoints.
- **Impact:** Direct SQL bugs, migrations, or compromised application code could silently alter or delete audit history.
- **Fix applied:** Added `prevent_audit_log_mutation()` trigger function and `trg_audit_logs_append_only` (`BEFORE UPDATE OR DELETE ON audit_logs`) in [schema.sql](database/schema.sql). Documented that Phase 4 must also `REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs` from the runtime DB role (since triggers do not fire on `TRUNCATE`).

### Check 9 — RAG Design (Citations & Abstention)
- **Files:** [rag_design.md](ai-ml/rag_design.md), [ai_architecture.md](ai-ml/ai_architecture.md), [evaluation_strategy.md](ai-ml/evaluation_strategy.md)
- **Status:** **PASS**
- **Assessment:** Source traceability uses `source_type` + `source_record_id` (`mdr_report_key`/`cfres_id`) metadata prefixes and structured citation output. Abstention uses similarity threshold (`< 0.35`) and explicit refusal message (`grounded: false`).
- **Minor unresolved notes:**
  - `document_embeddings.source_record_id` is polymorphic with no FK (intentional); Phase 8 RAG service must verify returned citation IDs exist in PostgreSQL before returning them.
  - Minor wording variance between `ai_architecture.md` (*"Insufficient evidence in retrieved FDA records"*) and `rag_design.md` (*"I do not have enough evidence in the available FDA records to answer this question."*). Standardize to one string in Phase 8.
  - Similarity threshold `0.35` is uncalibrated until Phase 8 evaluation.

### Check 10 — LangGraph Agent (Draft-Only)
- **File:** [agent_design.md](ai-ml/agent_design.md)
- **Status:** **PASS**
- **Assessment:** Bounded 6-node `StateGraph` exposes only 4 tools (`get_trend`, `search_narratives`, `get_recalls`, `save_briefing_draft`), with no approve, publish, or raw SQL tool. `save_briefing_draft` hardcodes `status = 'draft'`. Retry loop is capped (`retry_count < 2`).
- **Minor naming mismatch:** `agent_design.md` references `monthly_device_trends`, whereas `data_pipeline.md` calls the Gold view `gold_monthly_device_trends`.

### Check 11 — Docker & CI/CD Designs
- **Files:** [docker_design.md](deployment/docker_design.md), [ci_cd_design.md](deployment/ci_cd_design.md), [deployment_architecture.md](deployment/deployment_architecture.md), compared with `docker-compose.yml` and `.github/workflows/ci.yml`
- **Status:** **NEEDS IMPROVEMENT**
- **Issues found (not modified to avoid touching Phase 3 files):**
  1. **Stale local Docker note:** Phase 2 docs (`docker_design.md`, `PHASE_2_COMPLETION_REPORT.md`) state Docker was not found in `PATH` on `2026-12-24`. On the current machine, `docker.EXE` is present at `C:\Program Files\Docker\Docker\resources\bin\docker.EXE`.
  2. **`ci_cd_design.md` vs `.github/workflows/ci.yml` drift:**
     - Design calls for `npm ci` (requires committed `frontend/package-lock.json`); actual workflow uses `npm install` and no lockfile is present yet.
     - Design calls for `ruff format --check`; actual workflow only runs `ruff check`.
     - Design calls for uploading a `dist/ Summary` artifact in `frontend-ci`; actual workflow omits it.
  3. **Alembic vs init-script coordination:** `docker-compose.yml` mounts `schema.sql` into `/docker-entrypoint-initdb.d/01_schema.sql:ro`, so Phase 4 Alembic migrations must stamp/align with the initialized baseline rather than re-running conflicting `CREATE TABLE` statements.

### Check 12 — Documentation Links & Mermaid Diagrams
- **Scope:** All 32 Markdown files under `docs/`
- **Status:** **PASS**
- **Automated verification results:**
  - Broken internal markdown links: **0**
  - Mermaid diagram blocks: **13** (all properly fenced/balanced)
  - Diagram types verified: `flowchart LR`, `flowchart TB`, `flowchart TD`, `sequenceDiagram`, `erDiagram`, `stateDiagram-v2` (all supported types)
- **Minor cosmetic inconsistency:** [PHASE_2_COMPLETION_REPORT.md](PHASE_2_COMPLETION_REPORT.md) line 7 lists the historical path `c:\Users\Akshit Agarwal\Downloads\UBI-EC27-05\DeviceWatch` instead of `d:\DeviceWatch`.

---

## 4. Corrections Made During This Audit

| File | Change | Reason |
|---|---|---|
| [docs/database/schema.sql](database/schema.sql) | `UNIQUE (adverse_event_id, text_type_code, text_hash)` → `UNIQUE NULLS NOT DISTINCT (...)` | Prevent duplicate narrative rows when `text_type_code` is `NULL` |
| [docs/database/schema.sql](database/schema.sql) | Added `chk_briefing_window`, `chk_briefing_review_requires_actor`, `chk_briefing_reject_requires_notes` | Enforce briefing window order and reviewer/notes metadata at DB level for all terminal/review states |
| [docs/database/schema.sql](database/schema.sql) | Added `prevent_audit_log_mutation()` + `trg_audit_logs_append_only` | Genuinely enforce append-only `audit_logs` at the PostgreSQL level |
| [docs/database/erd.md](database/erd.md) | Added all missing columns from `schema.sql` across 12 entities | Bring ERD into full parity with actual SQL schema |
| [docs/database/database_schema.md](database/database_schema.md) | Updated `event_narratives`, `briefings`, and `audit_logs` notes | Keep textual spec synced with `schema.sql` fixes |

---

## 5. Unresolved Issues (Deferred to Later Phases)

| Issue | Target Phase | Notes |
|---|---|---|
| Live PostgreSQL execution test of `schema.sql` (incl. `pgvector` HNSW & append-only trigger) | Phase 4 | Not executed in this audit; `psql`/`postgres` unavailable locally |
| `REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs` from runtime DB role | Phase 4 | Trigger blocks `UPDATE`/`DELETE`, not `TRUNCATE` |
| Verify `mdr_report_key` uniqueness and `product_res_number` cardinality on real FDA data | Phase 4 | Documented assumption |
| Optionally drop 3 redundant leftmost-prefix B-Tree indexes (`idx_ae_devices_event`, `idx_narratives_event`, `idx_embeddings_source`) | Phase 4 | Verify with `EXPLAIN ANALYZE` |
| Define deterministic rule for `adverse_events.primary_product_code` when an MDR lists multiple tracked codes | Phase 5 | `adverse_event_devices` already preserves all entries |
| Standardize `source_citations` JSON shape and document missing detail/logout/revise routes in `backend_architecture.md` | Phase 6 | Minor API spec polish |
| Standardize abstention phrasing and verify citation IDs exist in DB before returning RAG responses | Phase 8 | Polymorphic `source_record_id` has no FK |
| Reconcile `monthly_device_trends` vs `gold_monthly_device_trends` naming | Phase 5 / 9 | Minor naming consistency |
| Reconcile `ci_cd_design.md` with `.github/workflows/ci.yml` (`package-lock.json`, `npm ci`, `ruff format --check`, `dist/` artifact) | Phase 10 | Did not modify CI/Phase 3 files during Phase 2 audit |
