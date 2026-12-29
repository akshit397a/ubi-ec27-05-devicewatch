# Data Pipeline Design (Bronze–Silver–Gold)

> **Phase:** 2 — System Design & Architecture  
> **Data Sources:** openFDA Device Recall API & Device Adverse Event API  
> **Analysis Window:** `2023-12-24` to `2026-12-24` (`577` recalls, `380,989` adverse events)  
> **Related Docs:** [system_architecture.md](system_architecture.md) · [database_schema.md](../database/database_schema.md) · [classification_design.md](../ai-ml/classification_design.md)

---

## 1. Overview (WHAT / HOW / WHY)

### WHAT
DeviceWatch implements a three-layer **Medallion data pipeline**:
1. **Bronze (Raw):** Exact, unmodified JSON responses from openFDA APIs.
2. **Silver (Cleaned & Normalized):** Validated, deduplicated, standardized records ready for relational storage, classification, and RAG indexing.
3. **Gold (Analytics-Ready):** Pre-aggregated monthly trends, recall rates, and failure-mode distributions powering dashboards and agent tools.

### HOW
Python ingestion scripts fetch paginated data per product code (`FPA`, `LRO`, `JWH`, `JAK`, `DQY`), write raw pages to `data/bronze/`, transform and validate them into `data/silver/`, upsert relational entities into PostgreSQL, and build Gold summary tables/materialized views.

### WHY
Medical-device safety data must be **traceable and reproducible**. If a cleaning rule or failure-mode taxonomy changes next month, we can re-run Silver and Gold transforms directly from Bronze **without re-downloading 380,989+ events from FDA APIs**.

---

## 2. Pipeline Architecture Diagram

```mermaid
flowchart LR
    subgraph Sources["FDA openFDA APIs"]
        RAPI["device/recall.json<br/>filter: event_date_initiated<br/>577 records"]
        EAPI["device/event.json<br/>filter: date_received<br/>380,989 records"]
    end

    subgraph Bronze["Bronze Layer (Raw Archive)"]
        B_REC["data/bronze/recalls/<br/>product_code=XXX/<br/>page_0001.json + _meta.json"]
        B_EVT["data/bronze/events/<br/>product_code=XXX/<br/>window=YYYY-MM/page_NNNN.json"]
        CHK["Ingestion Checkpoint<br/>(last_run_at, cursor, status)"]
    end

    subgraph Silver["Silver Layer (Cleaned & Normalized)"]
        VAL["Schema & Business<br/>Validation"]
        DEDUP["Deduplication<br/>(cfres_id / mdr_report_key)"]
        QUAR["Quarantine<br/>(data/silver/quarantine/)"]
        S_TAB["Normalized Entities:<br/>devices, recalls,<br/>adverse_events, narratives"]
    end

    subgraph Enrich["Enrichment"]
        CLF["Hybrid Failure-Mode<br/>Classifier"]
        EMB["Embedding Generator<br/>(Sentence Transformers)"]
    end

    subgraph Gold["Gold Layer (Analytics-Ready)"]
        G_MON["monthly_device_metrics<br/>(code, month, events, recalls)"]
        G_FM["failure_mode_summary<br/>(code, month, mode, count)"]
        G_REC["recall_severity_summary<br/>(code, status, count)"]
    end

    RAPI -->|HTTP GET + Retry| B_REC
    EAPI -->|HTTP GET + Windowed| B_EVT
    B_REC --- CHK
    B_EVT --- CHK

    B_REC --> VAL
    B_EVT --> VAL
    VAL -->|invalid rows| QUAR
    VAL -->|valid rows| DEDUP
    DEDUP --> S_TAB

    S_TAB --> CLF
    S_TAB --> EMB
    S_TAB --> G_MON
    S_TAB --> G_REC
    CLF --> G_FM
```

---

## 3. Layer-by-Layer Specification

### 3.1 Bronze Layer — Raw Data Archive

**Purpose:** Preserve the exact source truth returned by openFDA.

**Storage path convention:**
```text
data/bronze/
├── recalls/
│   └── product_code=LRO/
│       └── run_date=2026-12-24/
│           ├── page_0001.json       # Raw API response payload
│           └── _manifest.json       # Request URL, HTTP status, record count, SHA-256 checksum
└── events/
    └── product_code=FPA/
        └── month=2025-06/
            └── run_date=2026-12-24/
                ├── page_0001.json
                └── _manifest.json
```

**Why partition `FPA` events by month?**  
openFDA pagination (`skip` + `limit`) has a practical limit (`skip` up to 25,000 per query, `limit` up to 1,000 per page). Since `FPA` alone has **327,724 adverse events**, querying the entire 3-year window with `skip` would fail past 25,000 records. Splitting requests by **date windows** (monthly or weekly for high-volume `FPA`) ensures complete extraction without hitting the `skip` ceiling.

**What is stored:** Complete untouched JSON (`meta` + `results[]`) on disk **and** per-record raw JSONB payloads in PostgreSQL table `raw_fda_records` (`source_api`, `source_record_id`, `product_code`, `payload`, `payload_hash`, `ingestion_run_id`, `fetched_at`). Identical re-fetches are deduplicated via `UNIQUE(source_api, source_record_id, payload_hash)`, while changed FDA payloads are preserved as new versioned Bronze rows.

**Raw-to-Silver Transformation Flow:**
1. Query `raw_fda_records` for a given `ingestion_run_id` (or replay window).
2. Validate required keys and standardize dates/strings (`VAL-01` to `VAL-08`), quarantining invalid payloads to `data/silver/quarantine/`.
3. For `source_api = 'event'`: upsert parent row into `adverse_events` (`mdr_report_key`), explode `payload->'device'` into `adverse_event_devices` (preserving all tracked and non-tracked device codes with `device_sequence`), and explode `payload->'mdr_text'` into `event_narratives` (deduplicated via `UNIQUE NULLS NOT DISTINCT`).
4. For `source_api = 'recall'`: upsert into `recalls` (`cfres_id`).
5. **Deterministic multi-product-code rule:** If an MDR's `device[]` array contains multiple tracked codes (e.g., `FPA` and `LRO`), keep **every** device row in `adverse_event_devices` and assign `adverse_events.primary_product_code` to the tracked code appearing at the **lowest `device_sequence`** (FDA's primary device order). Exact per-device inclusion analytics should query `adverse_event_devices.product_code`.

---

### 3.2 Silver Layer — Cleaned, Validated & Normalized Data

**Purpose:** Produce trustworthy, consistent relational records ready for PostgreSQL, ML classification, and RAG chunking.

| Transformation Step | Recall API (`device/recall.json`) | Adverse Event API (`device/event.json`) |
|---|---|---|
| **Date standardization** | Parse `event_date_initiated` (`YYYY-MM-DD`) → ISO `DATE` | Parse `date_received` (`YYYYMMDD`) → ISO `DATE` |
| **Product code normalization** | Uppercase & trim `product_code` (must be in `{FPA, LRO, JWH, JAK, DQY}`) | Extract from `device[].device_report_product_code`, uppercase & trim |
| **Device & manufacturer cleanup** | Trim whitespace, normalize common suffixes (e.g., `INC.` / `Inc`) | Normalize `device[].brand_name`, `generic_name`, `manufacturer_d_name` |
| **Narrative extraction** | Combine `reason_for_recall` + `product_description` (trimmed, HTML stripped) | Extract entries from `mdr_text[]`, preserving `text_type_code` & stripping control chars |
| **Missing values** | Convert `""`, `"N/A"`, `"UNKNOWN"`, `"*"` placeholders → SQL `NULL` | Same normalization; keep row if key + date are valid |
| **Nested arrays** | Usually flat per recall entry | Explode `device[]` and `mdr_text[]` into child records (`adverse_event_devices`, `event_narratives`) |
| **Source lineage** | Attach `bronze_file_path` + `ingested_at` | Attach `bronze_file_path` + `ingested_at` |

---

### 3.3 Gold Layer — Analytics-Ready Aggregates

**Purpose:** Make dashboards, trend charts, and LangGraph agent tools return in **milliseconds** instead of scanning 380,989+ raw rows.

| Gold View / Table | Grain | Key Metrics | Consumer |
|---|---|---|---|
| `gold_monthly_device_trends` | `(product_code, month)` | `event_count`, `recall_count`, `unique_manufacturers`, `event_pct_change_mom` | Main Dashboard, `get_trend(code, months)` |
| `gold_failure_mode_trends` | `(product_code, month, failure_mode_id)` | `classification_count`, `rule_count`, `llm_count`, `avg_confidence` | Failure Mode Analysis page |
| `gold_recall_summary` | `(product_code, recall_status)` | `recall_count`, `latest_event_date` | Recall Explorer & Device Overview |
| `gold_device_overview` | `(product_code)` | Total events, total recalls, top 3 failure modes, imbalance share % | Device Overview KPIs |

*Implementation note:* In Phase 4/5, Gold tables will be implemented as PostgreSQL **materialized views** (refreshed after each pipeline run with `REFRESH MATERIALIZED VIEW CONCURRENTLY`) so they stay inside the same database with zero extra infrastructure.

---

## 4. Validation Rules & Quarantine Strategy

| Rule ID | Applies To | Rule | Failure Action |
|---|---|---|---|
| `VAL-01` | Recalls | `cfres_id` is present and non-empty | Quarantine row |
| `VAL-02` | Recalls | `product_code` matches 3 uppercase letters in target list | Log warning / Quarantine |
| `VAL-03` | Recalls | `event_date_initiated` parses cleanly as `DATE` within window | Quarantine row |
| `VAL-04` | Events | `mdr_report_key` is present and non-empty | Quarantine row |
| `VAL-05` | Events | `date_received` parses cleanly from `YYYYMMDD` as `DATE` | Quarantine row |
| `VAL-06` | Events | At least one `device` object matches target product code list | Log & skip non-target |
| `VAL-07` | Narratives | Text length > 0 after trimming whitespace | Skip empty narrative (keep parent event) |
| `VAL-08` | All | UTF-8 safe, null bytes (`\x00`) stripped | Sanitize before Postgres insert |

Quarantined rows are written to `data/silver/quarantine/<entity>_<run_date>.jsonl` with `{rule_id, reason, raw_record}` so nothing is silently lost.

---

## 5. Deduplication Strategy

| Entity | Natural / Source Key | Deduplication Rule |
|---|---|---|
| **Recalls** | `cfres_id` | Keep latest ingestion record per `cfres_id` using `ON CONFLICT (cfres_id) DO UPDATE`. Track `product_res_number` as an additional indexed identifier. |
| **Adverse Events** | `mdr_report_key` | Unique constraint on `mdr_report_key`. If the same MDR report appears in two overlapping windows or re-runs, upsert with `ON CONFLICT (mdr_report_key) DO UPDATE` only if the incoming `record_hash` changed. |
| **Event Devices** | `(adverse_event_id, device_sequence)` | Replace child device rows cleanly inside the parent event transaction on update. |
| **Event Narratives** | `(adverse_event_id, text_type_code, text_hash)` | Deduplicate identical narrative blocks by SHA-256 `text_hash`. |
| **Document Embeddings** | `(source_type, source_id, chunk_index, embedding_model)` | Only re-embed when source `text_hash` or `embedding_model` changes (saves compute). |

---

## 6. Incremental Ingestion, Retry & Error Handling

### 6.1 Incremental Ingestion Strategy
- A `pipeline_runs` metadata table tracks `(source, product_code, window_start, window_end, status, records_fetched, records_loaded, started_at, completed_at)`.
- **Initial backfill:** Pull the full window `2023-12-24` → `2026-12-24` using chunked date windows (monthly for `LRO`, `JWH`, `JAK`, `DQY`; weekly/bi-weekly for `FPA` to stay safely under openFDA's `skip` limit).
- **Subsequent runs:** Start from `max(window_end) - 7 days` (7-day overlap buffer handles late FDA postings). Deduplication safely prevents duplicate DB rows.

### 6.2 Rate Limiting & Retry Strategy
openFDA enforces rate limits (without an API key: 240 req/min and 1,000 req/day; with a free API key: 240 req/min and 120,000 req/day).
- Support an optional `OPENFDA_API_KEY` environment variable (never hardcoded).
- **HTTP `429` (Rate Limit) & `5xx` (Server Error):** Exponential backoff with jitter (`wait = min(60, 2^attempt + random(0, 1))`), max `5` retries.
- **HTTP `404` (No matches for window):** Valid empty window — record `0` rows fetched and continue.
- **Fatal `400` (Malformed query):** Fail that window, log exact URL (redacting API key), continue other windows, mark run `partial_success`.

### 6.3 Logging & Data Lineage
- Structured JSON logs (`timestamp`, `level`, `run_id`, `stage`, `source`, `product_code`, `window`, `records_in`, `records_out`, `quarantined`, `duration_ms`).
- Every Silver record carries `source_file` (Bronze path), `ingestion_run_id`, and `ingested_at` so any chart number or RAG citation can be traced back to the exact raw FDA JSON file.
