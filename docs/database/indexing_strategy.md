# Database Indexing Strategy

> **Phase:** 2 — System Design & Architecture  
> **Target Engine:** PostgreSQL 16 + `pgvector`  
> **Related Docs:** [database_schema.md](database_schema.md) · [schema.sql](schema.sql)

---

## 1. Purpose (WHAT / HOW / WHY)

### WHAT
This document explains every index defined in [schema.sql](schema.sql), which query patterns each index accelerates, and what write/storage trade-offs we accept.

### HOW
We use three PostgreSQL index types:
1. **B-Tree** (default) for equality checks, date ranges, sorting, and foreign keys.
2. **GIN** for `JSONB` metadata filtering in `document_embeddings`.
3. **HNSW (`vector_cosine_ops`)** for fast approximate nearest-neighbor (ANN) vector search in `pgvector`.

### WHY
`adverse_events` holds **380,989 rows** (with `FPA` alone at **327,724**). Without composite indexes on `(product_code, date_received)`, dashboard filtering and explorer pagination would trigger slow sequential table scans.

---

## 2. Index Catalog & Query Mapping

| Table | Index Name | Type | Columns / Expression | Query Pattern Accelerated |
|---|---|---|---|---|
| `adverse_events` | `idx_ae_product_date` | B-Tree | `(primary_product_code, date_received DESC)` | Explorer pagination & trends filtered by product code + date |
| `adverse_events` | `idx_ae_date_received` | B-Tree | `(date_received DESC)` | Global "recent adverse events" across all 5 codes |
| `adverse_events` | `idx_ae_event_type` | B-Tree | `(event_type)` | Filtering by Injury / Malfunction / Death |
| `adverse_events` | `idx_ae_report_number` | B-Tree | `(report_number)` | Direct lookup by FDA report number |
| `adverse_event_devices` | `idx_ae_devices_event` | B-Tree | `(adverse_event_id)` | Joining device details onto an event page |
| `adverse_event_devices` | `idx_ae_devices_code` | B-Tree | `(product_code)` | Cross-device searches across nested devices |
| `event_narratives` | `idx_narratives_event` | B-Tree | `(adverse_event_id)` | Fetching narrative text for an event detail view |
| `recalls` | `idx_recalls_product_date` | B-Tree | `(product_code, event_date_initiated DESC)` | Recall Explorer & `get_recalls(code)` agent tool |
| `recalls` | `idx_recalls_res_number` | B-Tree | `(product_res_number)` | Lookup by FDA product RES number |
| `recalls` | `idx_recalls_status` | B-Tree | `(recall_status)` | Ongoing vs Terminated recall KPIs |
| `event_classifications` | `idx_clf_event` | B-Tree | `(adverse_event_id)` | Displaying predicted failure modes on an event |
| `event_classifications` | `idx_clf_mode_method` | B-Tree | `(failure_mode_id, classification_method)` | Failure Mode breakdown by rule vs LLM |
| `event_classifications` | `idx_clf_human_reviewed` | Partial B-Tree | `(human_reviewed_mode_id) WHERE NOT NULL` | Fast evaluation queries over manually reviewed samples |
| `briefings` | `idx_briefings_status` | B-Tree | `(status, created_at DESC)` | Approval Dashboard queue (`pending_review` / `draft`) |
| `briefings` | `idx_briefings_product_code` | B-Tree | `(product_code)` | Filtering briefings by device code |
| `audit_logs` | `idx_audit_action_created` | B-Tree | `(action, created_at DESC)` | Filtering audit logs by action type |
| `audit_logs` | `idx_audit_user_created` | B-Tree | `(user_id, created_at DESC)` | User activity inspection |
| `audit_logs` | `idx_audit_entity` | B-Tree | `(entity_type, entity_id)` | Full history for one briefing or user |
| `pipeline_runs` | `idx_pipeline_runs_lookup` | B-Tree | `(source_api, product_code, window_end DESC)` | Finding latest incremental ingestion watermark |
| `raw_fda_records` | `idx_raw_fda_product_fetched` | B-Tree | `(product_code, fetched_at DESC)` | Browsing raw Bronze records by product code & recency |
| `raw_fda_records` | `idx_raw_fda_run` | B-Tree | `(ingestion_run_id)` | Replaying or auditing all raw payloads from one ETL run |

*Why no default GIN index on `raw_fda_records.payload`?* Indexing every key and value inside 380,989+ large nested openFDA JSONB payloads creates substantial write amplification, slows bulk Phase 4 ingestion, and increases disk/RAM usage — while normal Silver replay and lookup queries only need `ingestion_run_id`, `(product_code, fetched_at)`, or `(source_api, source_record_id)`. If future ad-hoc JSONB containment queries (`@>`) become frequent and slow under `EXPLAIN ANALYZE`, add a targeted `USING gin (payload jsonb_path_ops)` index instead of a default GIN index.
| `document_embeddings` | `idx_embeddings_code_date` | B-Tree | `(product_code, event_date DESC)` | Metadata pre-filtering during RAG search |
| `document_embeddings` | `idx_embeddings_source` | B-Tree | `(source_type, source_record_id)` | Fetching or deleting all chunks for one FDA record |
| `document_embeddings` | `idx_embeddings_metadata_gin` | GIN | `(metadata)` | Flexible JSONB filtering in future RAG extensions |
| `document_embeddings` | `idx_embeddings_hnsw_cosine` | HNSW | `(embedding vector_cosine_ops)` | Semantic similarity search (`<=>` cosine distance) |

---

## 3. Why HNSW Over IVFFlat for `pgvector`?

| Factor | HNSW | IVFFlat |
|---|---|---|
| **Recall accuracy** | Higher out-of-the-box recall | Depends heavily on `lists` & `probes` tuning |
| **Empty-table creation** | Can be created safely in `schema.sql` before data loads | Should only be built after rows are inserted |
| **Memory & build time** | Uses more RAM and slower build on huge datasets | Lighter RAM, faster build |
| **Decision for DeviceWatch** | **Selected (`HNSW`)** because the initial Phase 8 RAG index is moderate in size and we want high retrieval quality with zero manual cluster retraining | Revisit only if chunk count exceeds millions |

*No benchmark has been run yet in Phase 2; query latency and recall will be measured in Phases 4 and 8 using `EXPLAIN ANALYZE`.*

---

## 4. Write-Performance & Maintenance Notes

- During initial **bulk ingestion** (Phase 4), temporarily load rows in batches of 500–1,000 using parameterized `INSERT ... ON CONFLICT`.
- Run `ANALYZE` after bulk loads so PostgreSQL's query planner has accurate statistics (crucial because `FPA` is 86% of rows while `JAK` is 0.17%).
- For the **RAG evaluation & dashboards**, monitor slow queries (`> 200ms`) and add targeted covering indexes only when backed by real `EXPLAIN ANALYZE` output.
- **Avoid over-indexing:** Do not add full-text `GIN` indexes to every text column until text search requirements exceed indexed lookups + pgvector semantic search.
