# Phase 5 Implementation Report — FDA Data Ingestion & Pipeline Development

> **Date:** 2026-12-30  
> **Workspace:** `D:\DeviceWatch`  
> **Verdict:** **PASS WITH CONDITIONS** *(complete pipeline implemented, tested via unit/mock/DB-integration tests, and verified with a controlled live openFDA smoke ingestion using `devicewatch_app`; full 380,989-record historical backfill has NOT been executed yet)*  
> **Phase 6 Status:** Not started

---

## 1. Files Created & Modified

### Created (`backend/app/pipeline/` + tests + docs)
- [backend/app/pipeline/\_\_init\_\_.py](../backend/app/pipeline/__init__.py)
- [backend/app/pipeline/windowing.py](../backend/app/pipeline/windowing.py) — contiguous non-overlapping inclusive date windows & openFDA search builders (`event_date_initiated` for recalls, `date_received` for events)
- [backend/app/pipeline/client.py](../backend/app/pipeline/client.py) — `OpenFDAClient` with retry/exponential backoff, HTTP 429 `Retry-After`, 5xx handling, 404 empty results, malformed JSON checks, and API-key redaction
- [backend/app/pipeline/transformers.py](../backend/app/pipeline/transformers.py) — canonical SHA-256 hashing, validation (`VAL-00`–`VAL-06`), placeholder/null-byte sanitization, deterministic lowest-`device_sequence` multi-product-code rule, narrative deduplication
- [backend/app/pipeline/repository.py](../backend/app/pipeline/repository.py) — parameterized SQLAlchemy Core queries compatible with `devicewatch_app` least-privilege grants (`COALESCE` + `record_hash IS DISTINCT FROM` guards)
- [backend/app/pipeline/orchestrator.py](../backend/app/pipeline/orchestrator.py) — adaptive window splitting above `skip` ceiling (`25,000`), bounded per-page commits, `pipeline_runs` tracking, incremental 7-day overlap, `resume_run`, and `retry_failed`
- [backend/app/pipeline/\_\_main\_\_.py](../backend/app/pipeline/__main__.py) — developer CLI (`ingest`, `resume`, `retry-failed`)
- [backend/tests/test_pipeline.py](../backend/tests/test_pipeline.py) — 14 unit, mock-API, pagination, transformation, and rolled-back live-PostgreSQL integration tests
- [docs/pipeline/ingestion_architecture.md](pipeline/ingestion_architecture.md)
- [docs/pipeline/ingestion_execution_guide.md](pipeline/ingestion_execution_guide.md)
- [docs/PHASE_5_IMPLEMENTATION_REPORT.md](PHASE_5_IMPLEMENTATION_REPORT.md)
- [docs/PHASE_5_TEST_REPORT.md](PHASE_5_TEST_REPORT.md)
- [docs/PHASE_5_DATA_RECONCILIATION_REPORT.md](PHASE_5_DATA_RECONCILIATION_REPORT.md)

### Modified
- [backend/app/core/config.py](../backend/app/core/config.py) — added `OPENFDA_BASE_URL`, `OPENFDA_REQUEST_TIMEOUT`, `OPENFDA_MAX_RETRIES`, `OPENFDA_BATCH_SIZE`, `OPENFDA_DATE_WINDOW_DAYS`; resolved repo-root `.env` so CLI runs work from `backend/` or repo root
- [.env.example](../.env.example) — documented openFDA pipeline settings (no real keys)
- [docs/README.md](README.md) & [docs/project_roadmap.md](project_roadmap.md) — updated Phase 5 status & links

**Zero schema migrations were required**; all operations reuse the existing 14 Phase 4 tables and `devicewatch_app` least-privilege role strictly (no admin fallback).

---

## 2. Recovery & Concurrency Remediation (2026-12-30)

Zero schema migrations required; all fixes remain 100% compatible with `devicewatch_app`:
1. **Reliable failed-window & mid-pagination recovery (`orchestrator.py`):** Checkpoints `completed_windows`, `failed_windows` (with exact `skip` offset), `last_heartbeat`, and cumulative stats inside `pipeline_runs.error_message` (`TEXT`, parsed defensively with fallback to full range for non-JSON legacy text). `resume_run()` skips already-completed windows, resumes failed windows from saved `skip`, preserves `run_id`, and accumulates stats.
2. **Concurrent retry protection (`repository.py`, `orchestrator.py`):** Added non-blocking PostgreSQL advisory locks (`pg_try_advisory_lock(710_000_000 + run_id)` / `pg_advisory_unlock`) plus heartbeat-based stale detection (`DEFAULT_STALE_RUN_SECONDS = 900`). Actively running or locked runs raise `RunAlreadyActiveError` (and are skipped by `retry_failed()`).
3. **Adverse-event upsert no-row race fix (`repository.py`):** Replaced `.scalar_one()` with `.scalar()` on `upsert_adverse_event()`. A legitimate no-row `RETURNING` outcome (concurrent same-hash commit) returns `'skipped'` cleanly without replacing child devices.

## 3. Critical Bug Fixes: Pagination, Checkpoint & Resume (2026-12-30)

Zero schema migrations required; both critical bugs identified in review were fixed in [orchestrator.py](../backend/app/pipeline/orchestrator.py) (checkpoint schema `checkpoint_version: 3`):
1. **Bug 1 — `max_records_per_run` prematurely marking incomplete windows completed + mid-page skip advance:**
   - *Root cause:* `_persist_page()` stopped at `max_records_per_run`, but the caller incremented `skip += len(current_page.results)` instead of actual persisted rows and then added the partial window to `completed_windows` because `window_failed` was `False`.
   - *Fix:* `_persist_page(..., max_to_process=remaining_budget)` returns the exact `processed` count, `skip += processed` advances only past persisted records, and `partial_windows` records `{start, end, skip, total, remaining, status: "partial_record_limit", updated_at}`. Run status becomes `partial_success` (including when all capped records were duplicates/skipped, fixed after live Run 67), never `completed`, until all records in the window are ingested. On resume, budget applies per invocation so remaining records continue smoothly from the exact `skip` offset.
2. **Bug 2 — Oversized single-day windows falsely marked completed:**
   - *Root cause:* Single-day windows exceeding `skip_ceiling` (`25,000`) appended to `failed_windows` yet still entered `completed_windows` when pagination stopped at the ceiling without raising.
   - *Fix:* Added disjoint `unresolved_windows` (`status: "unresolved_pagination_ceiling"`, `skip`, `total`, `remaining`, `error`, `updated_at`) and `RunStats.mark_window_completed()`, which enforces the invariant that a window can **never** exist in both `completed_windows` and any incomplete bucket (`partial_windows`, `failed_windows`, `unresolved_windows`). Unresolved windows stay visible across resumes and are never silently skipped.

3. **Persisted `window_days` in checkpoint JSON (`checkpoint_version: 4`, `orchestrator.py`, `__main__.py`):**
   - *Root cause:* Resuming a run without re-passing `--window-days` fell back to the CLI default (`30` days), causing extra sub-window queries when resuming a `366`-day run (Run 67).
   - *Fix:* Serializes `"window_days": self.window_days` in checkpoint JSON. On `resume_run()`, `_build_resume_queue()` restores the persisted `window_days` and logs a warning if a caller supplies a mismatched value (never silently changing partitioning). Legacy checkpoints lacking `window_days` remain backward compatible via the caller's fallback value.

## 4. Final Verdict Justification

**`PASS WITH CONDITIONS`**:
- All Phase 5 architecture, client, adaptive windowing, Bronze/Silver transformers, least-privilege persistence, orchestrator, CLI, tests, and controlled live openFDA smoke ingestion (plus idempotent rerun) passed.
- Condition: **Full 3-year historical backfill (`~577` recalls / `~380,989` adverse events across all 5 codes) has intentionally NOT been executed** during development to stay bounded and respect API rate limits. Use the CLI commands in [ingestion_execution_guide.md](pipeline/ingestion_execution_guide.md) when ready.
