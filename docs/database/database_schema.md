# Database Schema Design (PostgreSQL 16 + pgvector)

> **Phase:** 2 — System Design & Architecture  
> **Database Engine:** PostgreSQL 16 with `pgvector` extension  
> **Executable DDL:** [schema.sql](schema.sql)  
> **Seed Data:** [seed.sql](seed.sql)  
> **Visual ERD:** [erd.md](erd.md)  
> **Indexing Plan:** [indexing_strategy.md](indexing_strategy.md)

---

## 1. Design Philosophy (WHAT / HOW / WHY)

### WHAT
A normalized relational schema in **PostgreSQL 16** with **pgvector** supporting all DeviceWatch domains: FDA device metadata, adverse events (with nested devices and narratives), recalls, hybrid failure-mode classifications, semantic vector embeddings, users/roles (RBAC), surveillance briefings with human approval states, audit logging, and pipeline lineage.

### HOW
- **10 core tables:** `devices`, `adverse_events`, `recalls`, `failure_modes`, `event_classifications`, `document_embeddings`, `users`, `roles`, `briefings`, `audit_logs`.
- **4 supporting tables:** `adverse_event_devices`, `event_narratives`, `pipeline_runs`, and `raw_fda_records` (Bronze raw openFDA JSON payloads) to properly model FDA's nested arrays, track incremental ETL runs, and preserve immutable raw API records inside PostgreSQL.
- Surrogate `BIGSERIAL`/`SERIAL` primary keys for compact internal joins, paired with `UNIQUE` constraints on natural FDA source identifiers (`mdr_report_key`, `cfres_id`, `product_code`).

### WHY
1. **Normalization prevents duplication:** One adverse event report (`mdr_report_key`) can list multiple devices (`device[]`) and multiple narratives (`mdr_text[]`). Storing them in child tables avoids repeating parent metadata or stuffing unqueryable JSON blobs everywhere.
2. **Traceability:** Original FDA keys (`mdr_report_key`, `cfres_id`, `product_res_number`) are preserved and indexed so every chart, RAG citation, and briefing can link back to official records.
3. **Single DB simplicity:** Using `pgvector` inside PostgreSQL lets us run relational filters (`WHERE product_code = 'FPA' AND date_received >= ...`) **and** vector similarity search in a single SQL query with ACID consistency.

> [!NOTE]
> Per Phase 2 rules, **no database or destructive migration is executed in this phase**. `schema.sql` is the design blueprint that will be applied via Alembic/init scripts in Phase 4.

---

## 2. FDA Source Identifier Decisions

### Adverse Events (`mdr_report_key`)
- In openFDA `device/event.json`, `mdr_report_key` is documented as the unique identifier for each Medical Device Report (MDR).
- **Constraint:** `UNIQUE (mdr_report_key)` on `adverse_events`.
- **Safe upsert:** During overlapping incremental pulls, existing rows are updated only if `record_hash` changes.
- **Note for Phase 4 verification:** During the actual backfill of 380,989 records, the pipeline will verify zero collisions/nulls on `mdr_report_key` and log any exceptions to quarantine.

### Recalls (`cfres_id` and `product_res_number`)
- `cfres_id` is the primary unique recall entry identifier from FDA's Recall Enterprise System (RES).
- **Constraint:** `UNIQUE (cfres_id)` on `recalls`.
- `product_res_number` is also preserved (nullable/indexed because some recall records may share or vary in product-level formatting; treated as a non-unique indexed identifier unless Phase 4 data confirms 100% uniqueness).

### Embedding Vector Dimension (Assumption)
- `document_embeddings.embedding` is defined as `VECTOR(384)`, matching the default `all-MiniLM-L6-v2` Sentence Transformers model (384 dimensions).
- **Assumption note:** If a different embedding model (e.g., `BAAI/bge-base-en-v1.5`, 768 dims) is selected in Phase 8, update the column dimension before running the initial embedding backfill.

---

## 3. Table-by-Table Specification

### 3.1 `devices`
Reference catalog of tracked FDA product codes (`FPA`, `LRO`, `JWH`, `JAK`, `DQY`).

| Column | Type | Nullable | Constraints / Keys | Purpose |
|---|---|---|---|---|
| `id` | `SERIAL` | NO | `PK` | Internal key |
| `product_code` | `VARCHAR(10)` | NO | `UNIQUE` | 3-letter FDA product code (e.g., `FPA`) |
| `device_name` | `VARCHAR(255)` | YES | — | Human-readable generic category name |
| `medical_specialty` | `VARCHAR(120)` | YES | — | FDA specialty panel description |
| `device_class` | `VARCHAR(10)` | YES | — | FDA Class (`I`, `II`, `III`) if known |
| `is_active` | `BOOLEAN` | NO | `DEFAULT TRUE` | Whether actively ingested |
| `created_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Row creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Last update timestamp |

### 3.2 `pipeline_runs` *(Supporting)*
Tracks incremental ingestion runs for lineage and observability.

| Column | Type | Nullable | Constraints / Keys | Purpose |
|---|---|---|---|---|
| `id` | `BIGSERIAL` | NO | `PK` | Run ID |
| `source_api` | `VARCHAR(30)` | NO | `CHECK IN ('recall','event')` | FDA endpoint |
| `product_code` | `VARCHAR(10)` | YES | `FK → devices.product_code` | Target product code |
| `window_start` | `DATE` | NO | — | Filter start date |
| `window_end` | `DATE` | NO | — | Filter end date |
| `status` | `VARCHAR(20)` | NO | `CHECK IN ('running','completed','partial_success','failed')` | Run status |
| `records_fetched` | `INTEGER` | NO | `DEFAULT 0`, `CHECK (>= 0)` | Raw records pulled |
| `records_loaded` | `INTEGER` | NO | `DEFAULT 0`, `CHECK (>= 0)` | Silver rows upserted |
| `records_quarantined` | `INTEGER` | NO | `DEFAULT 0`, `CHECK (>= 0)` | Invalid rows quarantined |
| `error_message` | `TEXT` | YES | — | Failure detail if any |
| `started_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Start timestamp |
| `completed_at` | `TIMESTAMPTZ` | YES | — | End timestamp |

### 3.2b `raw_fda_records` *(Supporting — Bronze Layer)*
Preserves verbatim openFDA API JSON payloads in PostgreSQL so Silver transforms can be replayed or audited directly from the database alongside filesystem Bronze archives.

| Column | Type | Nullable | Constraints / Keys | Purpose |
|---|---|---|---|---|
| `id` | `BIGSERIAL` | NO | `PK` | Surrogate PK |
| `source_api` | `VARCHAR(30)` | NO | `CHECK IN ('recall','event')` | FDA endpoint |
| `source_record_id` | `VARCHAR(64)` | NO | `UNIQUE(source_api, source_record_id, payload_hash)` | FDA `cfres_id` or `mdr_report_key` |
| `product_code` | `VARCHAR(10)` | YES | `FK → devices.product_code`, `CHECK (NULL OR UPPER)` | Tracked product code if matched |
| `payload` | `JSONB` | NO | — (no default GIN index; see [indexing_strategy.md](indexing_strategy.md)) | Exact raw FDA JSON payload |
| `payload_hash` | `CHAR(64)` | NO | Part of `UNIQUE` key | SHA-256 hash of canonical JSON |
| `ingestion_run_id` | `BIGINT` | YES | `FK → pipeline_runs.id` | Run that fetched this payload |
| `fetched_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Fetch timestamp |

*Raw-to-Silver transformation flow:* For `source_api = 'event'`, the Silver loader parses `payload` into one `adverse_events` row (`mdr_report_key`), explodes `payload->'device'` into `adverse_event_devices`, and explodes `payload->'mdr_text'` into `event_narratives`. For `source_api = 'recall'`, `payload` maps directly into `recalls` (`cfres_id`). All transforms are idempotent via `record_hash` and `ON CONFLICT` upserts.

### 3.3 `adverse_events`
One row per unique FDA Medical Device Report (MDR).

| Column | Type | Nullable | Constraints / Keys | Purpose |
|---|---|---|---|---|
| `id` | `BIGSERIAL` | NO | `PK` | Surrogate PK for compact joins |
| `mdr_report_key` | `VARCHAR(64)` | NO | `UNIQUE` | Official FDA MDR report identifier |
| `report_number` | `VARCHAR(64)` | YES | Indexed | Optional FDA report number |
| `primary_product_code` | `VARCHAR(10)` | NO | `FK → devices.product_code` | Matched target product code for fast filtering (see multi-code rule below) |
| `date_received` | `DATE` | NO | Indexed | Standardized from FDA `YYYYMMDD` |
| `date_of_event` | `DATE` | YES | — | Optional event occurrence date |
| `event_type` | `VARCHAR(100)` | YES | Indexed | e.g., Malfunction, Injury, Death |
| `manufacturer_name` | `VARCHAR(255)` | YES | — | Normalized primary manufacturer |
| `source_file` | `VARCHAR(500)` | YES | — | Bronze JSON lineage path |
| `record_hash` | `CHAR(64)` | NO | — | SHA-256 hash for change detection |
| `ingestion_run_id` | `BIGINT` | YES | `FK → pipeline_runs.id` | Run that loaded/updated this row |
| `created_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | First loaded |
| `updated_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Last updated |

*Multi-product-code rule:* When one MDR `device[]` array contains multiple tracked product codes (e.g., both `FPA` and `LRO`), Silver logic preserves **every** device entry in `adverse_event_devices` and deterministically sets `adverse_events.primary_product_code` to the tracked code with the **lowest `device_sequence`** (FDA's primary device order). Queries requiring exact multi-device inclusion counts should join/filter `adverse_event_devices.product_code`.

### 3.4 `adverse_event_devices` *(Supporting)*
Handles the 1-to-many `device[]` array inside each FDA adverse event JSON.

| Column | Type | Nullable | Constraints / Keys | Purpose |
|---|---|---|---|---|
| `id` | `BIGSERIAL` | NO | `PK` | Surrogate PK |
| `adverse_event_id` | `BIGINT` | NO | `FK → adverse_events.id ON DELETE CASCADE` | Parent event |
| `device_sequence` | `INTEGER` | NO | `UNIQUE(adverse_event_id, device_sequence)`, `CHECK (>= 0)` | Position in `device[]` |
| `product_code` | `VARCHAR(10)` | YES | Indexed, `CHECK (NULL OR UPPER)` | `device_report_product_code` |
| `brand_name` | `VARCHAR(255)` | YES | — | Device brand/trade name |
| `generic_name` | `VARCHAR(255)` | YES | — | Device generic name |
| `manufacturer_name` | `VARCHAR(255)` | YES | — | `manufacturer_d_name` |
| `model_number` | `VARCHAR(120)` | YES | — | Optional model number |
| `udi_di` | `VARCHAR(120)` | YES | — | Unique Device Identifier (DI) |

### 3.5 `event_narratives` *(Supporting)*
Handles the 1-to-many `mdr_text[]` narrative entries inside each FDA adverse event JSON.

| Column | Type | Nullable | Constraints / Keys | Purpose |
|---|---|---|---|---|
| `id` | `BIGSERIAL` | NO | `PK` | Surrogate PK |
| `adverse_event_id` | `BIGINT` | NO | `FK → adverse_events.id ON DELETE CASCADE` | Parent event |
| `text_type_code` | `VARCHAR(100)` | YES | — | Narrative type (e.g., Description of Event) |
| `narrative_text` | `TEXT` | NO | — | Cleaned narrative text |
| `text_hash` | `CHAR(64)` | NO | `UNIQUE NULLS NOT DISTINCT(adverse_event_id, text_type_code, text_hash)` | Deduplicates repeated blocks (including when `text_type_code` is `NULL`) |
| `created_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Insert timestamp |

### 3.6 `recalls`
One row per unique FDA device recall entry (`cfres_id`).

| Column | Type | Nullable | Constraints / Keys | Purpose |
|---|---|---|---|---|
| `id` | `BIGSERIAL` | NO | `PK` | Surrogate PK |
| `cfres_id` | `VARCHAR(64)` | NO | `UNIQUE` | Primary FDA Recall Enterprise System ID |
| `product_res_number` | `VARCHAR(64)` | YES | Indexed | Product-specific RES number |
| `product_code` | `VARCHAR(10)` | NO | `FK → devices.product_code` | 3-letter FDA product code |
| `event_date_initiated` | `DATE` | NO | Indexed | Recall start date (`YYYY-MM-DD`) |
| `event_date_terminated` | `DATE` | YES | — | Optional termination date |
| `recall_status` | `VARCHAR(100)` | YES | Indexed | e.g., Ongoing, Terminated, Completed |
| `recalling_firm` | `VARCHAR(255)` | YES | — | Normalized firm name |
| `product_description` | `TEXT` | YES | — | Cleaned product description |
| `reason_for_recall` | `TEXT` | YES | — | Cleaned recall reason |
| `source_file` | `VARCHAR(500)` | YES | — | Bronze JSON lineage path |
| `record_hash` | `CHAR(64)` | NO | — | SHA-256 hash for change detection |
| `ingestion_run_id` | `BIGINT` | YES | `FK → pipeline_runs.id` | Run that loaded/updated this row |
| `created_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | First loaded |
| `updated_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Last updated |

### 3.7 `failure_modes`
Controlled taxonomy of standardized medical-device failure modes.

| Column | Type | Nullable | Constraints / Keys | Purpose |
|---|---|---|---|---|
| `id` | `SERIAL` | NO | `PK` | Taxonomy ID |
| `code` | `VARCHAR(50)` | NO | `UNIQUE` | Machine key (e.g., `POWER_BATTERY`) |
| `name` | `VARCHAR(120)` | NO | `UNIQUE` | Human label |
| `description` | `TEXT` | NO | — | Definition used by rules & LLM prompt |
| `is_active` | `BOOLEAN` | NO | `DEFAULT TRUE` | Active taxonomy flag |
| `created_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Creation timestamp |

### 3.8 `roles`
RBAC roles (`analyst`, `reviewer`, `admin`).

| Column | Type | Nullable | Constraints / Keys | Purpose |
|---|---|---|---|---|
| `id` | `SERIAL` | NO | `PK` | Role ID |
| `name` | `VARCHAR(50)` | NO | `UNIQUE` | Role code (`analyst`, `reviewer`, `admin`) |
| `description` | `TEXT` | YES | — | Summary of role permissions |
| `created_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Creation timestamp |

### 3.9 `users`
Registered DeviceWatch users.

| Column | Type | Nullable | Constraints / Keys | Purpose |
|---|---|---|---|---|
| `id` | `BIGSERIAL` | NO | `PK` | User ID |
| `email` | `VARCHAR(255)` | NO | `UNIQUE` | Login email |
| `full_name` | `VARCHAR(150)` | NO | — | Display name |
| `password_hash` | `VARCHAR(255)` | NO | — | `bcrypt` hash (never plaintext) |
| `role_id` | `INTEGER` | NO | `FK → roles.id` | Assigned RBAC role |
| `is_active` | `BOOLEAN` | NO | `DEFAULT TRUE` | Soft disable flag |
| `last_login_at` | `TIMESTAMPTZ` | YES | — | Audit convenience |
| `created_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Created at |
| `updated_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Updated at |

### 3.10 `event_classifications`
Stores rule-based, LLM-based, and human-reviewed failure-mode labels.

| Column | Type | Nullable | Constraints / Keys | Purpose |
|---|---|---|---|---|
| `id` | `BIGSERIAL` | NO | `PK` | Classification ID |
| `adverse_event_id` | `BIGINT` | NO | `FK → adverse_events.id ON DELETE CASCADE` | Classified event |
| `failure_mode_id` | `INTEGER` | NO | `FK → failure_modes.id` | Predicted failure mode |
| `confidence_score` | `NUMERIC(5,4)` | NO | `CHECK (0.0000–1.0000)` | Confidence `[0, 1]` |
| `classification_method` | `VARCHAR(20)` | NO | `CHECK IN ('rule','llm','hybrid')` | Method used |
| `model_or_ruleset_version` | `VARCHAR(100)` | NO | — | e.g., `rules-v1.0` or `llama3.1:8b-v1` |
| `rationale` | `TEXT` | YES | — | Matched keyword(s) or LLM explanation |
| `human_reviewed_mode_id` | `INTEGER` | YES | `FK → failure_modes.id` | Optional human ground-truth label |
| `reviewed_by_user_id` | `BIGINT` | YES | `FK → users.id` | Reviewer who verified |
| `reviewed_at` | `TIMESTAMPTZ` | YES | — | Review timestamp |
| `classified_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Prediction timestamp |

*Review consistency constraint:* `chk_clf_review_all_or_none` guarantees that `human_reviewed_mode_id`, `reviewed_by_user_id`, and `reviewed_at` are either **all `NULL`** or **all populated**.

### 3.11 `document_embeddings`
Vector store inside PostgreSQL using `pgvector` for RAG semantic search.

| Column | Type | Nullable | Constraints / Keys | Purpose |
|---|---|---|---|---|
| `id` | `BIGSERIAL` | NO | `PK` | Chunk ID |
| `source_type` | `VARCHAR(30)` | NO | `CHECK IN ('adverse_event','recall')` | Record origin |
| `source_record_id` | `VARCHAR(64)` | NO | Indexed | FDA `mdr_report_key` or `cfres_id` |
| `product_code` | `VARCHAR(10)` | NO | `FK → devices.product_code` | Fast metadata pre-filter |
| `event_date` | `DATE` | YES | Indexed | Date filter for RAG |
| `chunk_index` | `INTEGER` | NO | `CHECK (>= 0)`, `UNIQUE(source_type, source_record_id, chunk_index, embedding_model)` | Chunk order |
| `content_text` | `TEXT` | NO | — | Chunk text passed to LLM |
| `text_hash` | `CHAR(64)` | NO | — | Avoids redundant re-embedding |
| `embedding` | `VECTOR(384)` | NO | HNSW/IVFFlat index | Dense embedding vector |
| `embedding_model` | `VARCHAR(120)` | NO | — | e.g., `all-MiniLM-L6-v2` |
| `metadata` | `JSONB` | NO | `DEFAULT '{}'::jsonb` | Extra citation metadata |
| `created_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Indexed at |

### 3.12 `briefings`
Surveillance briefings generated by the LangGraph agent and governed by HITL approval.

| Column | Type | Nullable | Constraints / Keys | Purpose |
|---|---|---|---|---|
| `id` | `BIGSERIAL` | NO | `PK` | Briefing ID |
| `title` | `VARCHAR(255)` | NO | — | Briefing title |
| `product_code` | `VARCHAR(10)` | YES | `FK → devices.product_code` | Focus device (NULL = multi-device) |
| `analysis_window_start` | `DATE` | YES | — | Start of covered window |
| `analysis_window_end` | `DATE` | YES | — | End of covered window |
| `summary_markdown` | `TEXT` | NO | — | Structured briefing body |
| `source_citations` | `JSONB` | NO | `DEFAULT '[]'::jsonb` | List of cited `mdr_report_key`/`cfres_id` |
| `status` | `VARCHAR(20)` | NO | `CHECK IN ('draft','pending_review','approved','rejected','published')` | Workflow state |
| `generated_by_agent` | `BOOLEAN` | NO | `DEFAULT TRUE` | Distinguishes agent vs manual drafts |
| `agent_model_version` | `VARCHAR(100)` | YES | — | LLM used to draft |
| `created_by_user_id` | `BIGINT` | NO | `FK → users.id` | Analyst who requested it |
| `reviewed_by_user_id` | `BIGINT` | YES | `FK → users.id` | Reviewer/Admin who approved/rejected |
| `review_notes` | `TEXT` | YES | — | Rejection reason or review comment |
| `reviewed_at` | `TIMESTAMPTZ` | YES | — | Approval/rejection time |
| `published_at` | `TIMESTAMPTZ` | YES | — | Must be NULL unless `status='published'` |
| `created_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Created at |
| `updated_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Updated at |

*Database-level safety checks:* `chk_briefing_window`, `chk_briefing_review_requires_actor`, `chk_briefing_reject_requires_notes`, and `chk_briefing_publish_requires_review` guarantee that **not even a direct SQL bug** can mark a briefing `approved`, `rejected`, or `published` without the required reviewer metadata, rejection notes, or publish timestamp.

### 3.13 `audit_logs`
Append-only trail of security-sensitive and surveillance actions.

| Column | Type | Nullable | Constraints / Keys | Purpose |
|---|---|---|---|---|
| `id` | `BIGSERIAL` | NO | `PK` | Log ID |
| `user_id` | `BIGINT` | YES | `FK → users.id ON DELETE RESTRICT` | Actor (`NULL` allowed only for system/failed login events) |
| `action` | `VARCHAR(100)` | NO | Indexed | e.g., `BRIEFING_APPROVED`, `RAG_QUERY` |
| `entity_type` | `VARCHAR(50)` | YES | Indexed | e.g., `briefing`, `user`, `recall` |
| `entity_id` | `VARCHAR(64)` | YES | — | Affected record ID |
| `ip_address` | `VARCHAR(45)` | YES | — | Client IPv4/IPv6 |
| `details` | `JSONB` | NO | `DEFAULT '{}'::jsonb` | Structured context (never passwords/JWTs) |
| `created_at` | `TIMESTAMPTZ` | NO | `DEFAULT NOW()` | Immutable timestamp |

*Append-only & accountability policy:*
- `schema.sql` defines trigger `trg_audit_logs_append_only` (`BEFORE UPDATE OR DELETE ON audit_logs`) calling `prevent_audit_log_mutation()` to reject mutations at the database level.
- Because `BEFORE` triggers do **not** intercept `TRUNCATE`, Phase 4 must also restrict runtime DB role privileges:
  ```sql
  GRANT SELECT, INSERT ON audit_logs TO devicewatch_app;
  GRANT USAGE, SELECT ON SEQUENCE audit_logs_id_seq TO devicewatch_app;
  REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM devicewatch_app;
  ```
- `audit_logs.user_id` uses **`ON DELETE RESTRICT`** instead of `ON DELETE SET NULL` so the foreign key does not conflict with the append-only trigger (`ON DELETE SET NULL` would attempt an internal `UPDATE` on `audit_logs`).
- User accounts must be **soft-deleted** (`users.is_active = FALSE`), never hard-deleted, preserving actor attribution in `audit_logs.user_id`. Application writers should also store `actor_email` and `actor_role` inside `details` JSONB.

---

## 4. Relationship Summary

- `devices` 1 ── * `adverse_events` (via `product_code`)
- `devices` 1 ── * `recalls` (via `product_code`)
- `devices` 1 ── * `document_embeddings` (via `product_code`)
- `devices` 1 ── * `briefings` (via `product_code`, optional)
- `adverse_events` 1 ── * `adverse_event_devices`
- `adverse_events` 1 ── * `event_narratives`
- `adverse_events` 1 ── * `event_classifications`
- `failure_modes` 1 ── * `event_classifications` (predicted & human-reviewed)
- `roles` 1 ── * `users`
- `users` 1 ── * `briefings` (`created_by_user_id`, `reviewed_by_user_id`)
- `users` 1 ── * `event_classifications` (`reviewed_by_user_id`)
- `users` 1 ── * `audit_logs`
- `devices` 1 ── * `raw_fda_records` (via `product_code`, optional)
- `pipeline_runs` 1 ── * `raw_fda_records` (via `ingestion_run_id`)
- `pipeline_runs` 1 ── * `adverse_events` and `recalls`
