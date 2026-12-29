# DeviceWatch — Database Schema Final Review Report

> **Date:** 2026-12-28  
> **Scope:** Final targeted corrections to `docs/database/schema.sql`, `docs/database/seed.sql`, and synchronized database docs  
> **Phase 3 Status:** Not started; no destructive commands executed  

> [!IMPORTANT]
> **PostgreSQL Execution Disclaimer:** Neither `schema.sql` nor `seed.sql` has been executed against a live PostgreSQL 16 + `pgvector` instance (`psql` and `postgres` are not installed locally). All verification results below are **static checks only**.

---

## 1. Corrections Applied (Final Pass)

| # | Area | Correction Applied | File(s) Updated |
|---|---|---|---|
| 1 | **`audit_logs.user_id` FK conflict** | Changed `ON DELETE SET NULL` to **`ON DELETE RESTRICT`** so the FK does not conflict with `trg_audit_logs_append_only` (`ON DELETE SET NULL` triggers an internal `UPDATE`). Documented mandatory user soft-deletion (`users.is_active = FALSE`). | [schema.sql](schema.sql), [database_schema.md](database_schema.md) |
| 2 | **`event_classifications` review consistency** | Replaced `chk_clf_review_requires_actor` and `chk_clf_review_pair` with a single constraint **`chk_clf_review_all_or_none`** ensuring `human_reviewed_mode_id`, `reviewed_by_user_id`, and `reviewed_at` are either **all `NULL`** or **all populated**. | [schema.sql](schema.sql), [database_schema.md](database_schema.md) |
| 3 | **Non-negative ordering/index checks** | Added `chk_ae_devices_seq_non_negative` (`device_sequence >= 0`) on `adverse_event_devices` and `chk_embeddings_chunk_non_negative` (`chunk_index >= 0`) on `document_embeddings`. | [schema.sql](schema.sql), [database_schema.md](database_schema.md) |
| 4 | **`raw_fda_records.payload` GIN index** | **Removed** `idx_raw_fda_payload_gin` from the default schema to avoid heavy write amplification, slower 380,989+ row ingestion, and disk/RAM bloat. Documented the trade-off and the targeted `jsonb_path_ops` alternative if future containment queries (`@>`) justify it. | [schema.sql](schema.sql), [database_schema.md](database_schema.md), [indexing_strategy.md](indexing_strategy.md) |

*Note on `erd.md`:* No tables or columns were added or removed in this final pass, so [erd.md](erd.md) remains 100% synchronized with `schema.sql` (14 tables, all columns and relationships matching).

---

## 2. Prior Improvements Retained

- `raw_fda_records` Bronze table (`source_api`, `source_record_id`, `product_code`, `payload JSONB`, `payload_hash`, `ingestion_run_id`, `fetched_at`) with `uq_raw_fda_record_hash`, `idx_raw_fda_product_fetched`, and `idx_raw_fda_run`.
- Idempotent reference seed script [seed.sql](seed.sql) (`devices`, `roles`, `failure_modes`).
- `UNIQUE NULLS NOT DISTINCT` on `event_narratives` (`uq_event_narrative_hash`).
- `chk_ae_devices_product_code_upper` on `adverse_event_devices` and `chk_pipeline_records_non_negative` on `pipeline_runs`.
- `chk_briefing_window`, `chk_briefing_review_requires_actor`, `chk_briefing_reject_requires_notes`, and `chk_briefing_publish_requires_review` on `briefings`.
- `prevent_audit_log_mutation()` + `trg_audit_logs_append_only` (`BEFORE UPDATE OR DELETE ON audit_logs`) and documented Phase 4 `GRANT`/`REVOKE` statements (`TRUNCATE` protection).
- Deterministic lowest-`device_sequence` multi-product-code rule documented in [database_schema.md](database_schema.md) and [data_pipeline.md](../architecture/data_pipeline.md).

---

## 3. Static Verification Summary

- **14 tables** (`10` core + `4` supporting) — all documented in `database_schema.md` and present in `erd.md`.
- **19 foreign keys** — `0` invalid references; `audit_logs.user_id` uses `ON DELETE RESTRICT` (compatible with append-only trigger).
- **24 named constraints** — `0` duplicates (single `chk_clf_review_all_or_none` replaces the previous two review constraints; two non-negative checks added).
- **25 indexes** — `0` duplicates (`idx_raw_fda_payload_gin` intentionally removed; 2 B-Tree indexes retained on `raw_fda_records`).
- **Live PostgreSQL 16 + `pgvector` execution:** **NOT RUN** (deferred to Phase 4).

---

## 4. Unresolved Items (Deferred to Phase 4+)

| Issue | Target Phase | Notes |
|---|---|---|
| Live execution test of `schema.sql` & `seed.sql` (twice for idempotency) | Phase 4 | Test trigger, `chk_clf_review_all_or_none`, `ON DELETE RESTRICT`, `NULLS NOT DISTINCT`, and HNSW index on PostgreSQL 16 + `pgvector`. |
| Apply runtime role privileges on `audit_logs` | Phase 4 | `GRANT SELECT, INSERT`, `REVOKE UPDATE, DELETE, TRUNCATE` on `audit_logs` for `devicewatch_app`. |
| Verify `mdr_report_key` uniqueness & `product_res_number` cardinality | Phase 4 | Confirm against full openFDA backfill. |
| Enrich placeholder `devices` names/metadata in `seed.sql` | Phase 4 | Populate `medical_specialty` and `device_class`. |
| Optionally evaluate 7 unindexed FKs & 3 redundant leftmost-prefix indexes | Phase 4 | Decide via `EXPLAIN ANALYZE` after bulk load. |
| Add `jsonb_path_ops` GIN index on `raw_fda_records.payload` only if needed | Phase 4+ | Only if real `@>` queries require it. |

---

## 5. ERD Cardinality & Seed Verification Pass

- **Date:** 2026-12-28 (documentation consistency pass; no schema or table changes)
- **`docs/database/erd.md`:**
  - Updated **10** nullable foreign-key relationships from mandatory-one (`||--o{`) to optional-one (`|o--o{`): `pipeline_runs.product_code`, `raw_fda_records.product_code`, `raw_fda_records.ingestion_run_id`, `adverse_events.ingestion_run_id`, `recalls.ingestion_run_id`, `briefings.product_code`, `briefings.reviewed_by_user_id`, `event_classifications.human_reviewed_mode_id`, `event_classifications.reviewed_by_user_id`, and `audit_logs.user_id`.
  - Preserved **9** mandatory-one (`||--o{`) relationships where the child foreign key is `NOT NULL`.
  - Verified all **14** current `schema.sql` tables (the original 13 plus `raw_fda_records`) and all columns remain represented in the ERD, and preserved the polymorphic `document_embeddings` explanation.
- **`docs/database/seed.sql`:**
  - Added 3 verification `SELECT` queries for `devices` (expected: 5), `roles` (expected: 3), and `failure_modes` (expected: 10).
- **Runtime testing:** Not performed (static documentation consistency check only).
