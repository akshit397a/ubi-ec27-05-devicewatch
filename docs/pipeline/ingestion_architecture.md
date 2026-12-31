# Ingestion Pipeline Architecture (Phase 5)

> **Location:** `backend/app/pipeline/`  
> **Database Role:** `devicewatch_app` (least-privilege only — zero admin fallback)

## Components

1. **`windowing.py`:** Partitions `[start, end]` into contiguous, non-overlapping inclusive `DateWindow` ranges and formats `event_date_initiated` (`YYYY-MM-DD`, recalls) and `date_received` (`YYYYMMDD`, events) queries.
2. **`client.py` (`OpenFDAClient`):** Reusable `httpx` client with configurable timeout/retries, exponential backoff + jitter, HTTP `429` `Retry-After`, HTTP `5xx` retry, `404` empty-page handling, non-retried `4xx`, malformed JSON checks, and API-key redaction.
3. **`transformers.py`:** Canonical SHA-256 hashing, null-byte/placeholder sanitization, mandatory field validation (`VAL-00`–`VAL-06`), deterministic multi-product-code selection (lowest `device_sequence`), and narrative deduplication by `(text_type_code, text_hash)`.
4. **`repository.py`:** Parameterized SQLAlchemy Core persistence aligned strictly with `devicewatch_app` grants:
   - `raw_fda_records` (Bronze): append-only `ON CONFLICT (source_api, source_record_id, payload_hash) DO NOTHING`.
   - `recalls` & `adverse_events` (Silver): `COALESCE` + `record_hash IS DISTINCT FROM` upsert (prevents overwriting non-null data with `NULL` and skips unchanged rows).
   - `adverse_event_devices`: clean replace inside the batch transaction when parent event changes.
   - `event_narratives`: append-only `ON CONFLICT (adverse_event_id, text_type_code, text_hash) DO NOTHING`.
5. **`orchestrator.py`:** Adaptive window splitting when `total > 25,000` (`OPENFDA_MAX_SKIP`), bounded per-page commits, `pipeline_runs` tracking (JSON stats summary in `error_message`), 7-day incremental overlap, `resume_run`, and `retry_failed`.
6. **`__main__.py`:** Developer CLI (`ingest`, `resume`, `retry-failed`).
