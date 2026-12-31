# Phase 5 Test & Verification Report

> **Date:** 2026-12-30  
> **Workspace:** `D:\DeviceWatch`  
> **All results below were actually executed.**

---

## 1. Automated Test Suite (`pytest` & `ruff`)

| Command | Result | Details |
|---|---|---|
| `.\.venv\Scripts\ruff.exe check backend` | **PASS** | `All checks passed!` |
| `.\.venv\Scripts\python.exe -m pytest backend\tests -v` | **PASS** | **`28 passed, 1 warning in 6.91s`** |

### Breakdown of 28 Automated Tests
- **Phase 3 & 4 regression (`backend/tests/test_health.py`):** **5 passed** (health, v1 health, status, 404 JSON envelope, settings aliases/URL-encoding/no admin fallback)
- **Unit & mock-API tests (`backend/tests/test_pipeline.py`):** **14 passed** (API client retry/429/5xx/400/timeout/JSON/redaction, windowing/skip-ceiling split, recall/event validation/multi-device/narrative dedup, plus `test_upsert_adverse_event_handles_no_returning_row_as_skipped`)
- **Live PostgreSQL integration, recovery, concurrency & regression tests (`backend/tests/test_pipeline.py`):** **9 passed** (all executed as `devicewatch_app` inside outer rolled-back transactions, zero rows retained):
  1. `test_db_integration_and_idempotency_rolled_back`
  2. `test_partial_run_resumes_only_failed_window_and_skips_completed`
  3. `test_pagination_interruption_resumes_from_saved_skip_offset`
  4. `test_active_run_blocked_and_stale_run_recovered_and_lock_conflict`
  5. `test_a_and_b_record_limit_mid_window_and_resume`
  6. `test_c_record_limit_mid_page_preserves_exact_continuation_offset`
  7. `test_d_and_e_oversized_single_day_window_unresolved_and_preserved_on_resume`
  8. **New:** `test_resume_restores_persisted_window_days_and_ignores_mismatch` *(proves 366-day resume makes exactly 1 request at `skip=3` even when caller passes `window_days=30`)*
  9. **New:** `test_legacy_checkpoint_without_window_days_resumes_safely` *(backward compatibility with v3 checkpoints)*

---

## 2. Historical Pre-Fix Smoke Ingestion *(Runs 18–21 — Pre-v3 Checkpoint)*

Executed prior to the `checkpoint_version: 3` bug fixes (`--start 2024-01-01 --end 2024-12-31 --batch-size 5 --max-records 5`). Retained as historical evidence (these runs were marked `completed` under the old bug even though openFDA reported `23` recalls / `212` events):

| Run ID | Source | Product Code | Pass | Status *(pre-fix)* | Fetched | Bronze New / Dup | Silver New / Skip | Quarantined | API Total Reported | Failed Windows |
|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|
| 18 | `recall` | `JAK` | Run 1 | `completed` | 5 | 5 / 0 | 5 / 0 | 0 | 23 | 0 |
| 19 | `event` | `JAK` | Run 1 | `completed` | 5 | 5 / 0 | 5 / 0 | 0 | 212 | 0 |
| 20 | `recall` | `JAK` | Run 2 (idempotency) | `completed` | 5 | 0 / 5 | 0 / 5 | 0 | 23 | 0 |
| 21 | `event` | `JAK` | Run 2 (idempotency) | `completed` | 5 | 0 / 5 | 0 / 5 | 0 | 212 | 0 |

---

## 3. Post-Fix Live openFDA Validation *(Run 67 — `checkpoint_version: 3`)*

| Step | Command | Run ID | Status | Fetched | Bronze New / Dup | Silver New / Skip | Checkpoint Evidence |
|---|---|---:|---|---:|---:|---:|---|
| 1. Capped ingest | `ingest --source recalls --product-code JAK --start 2024-01-01 --end 2024-12-31 --window-days 366 --batch-size 5 --max-records 5` | 67 | `failed` *(caught & fixed → now `partial_success` when `silver_skipped > 0`)* | 5 | 0 / 5 | 0 / 5 | `completed_windows: []`, `partial_windows: [{start: "2024-01-01", end: "2024-12-31", skip: 5, total: 23, remaining: 18, status: "partial_record_limit"}]` |
| 2. Resume run | `resume --run-id 67 --batch-size 10` | 67 | **`completed`** | 46 *(cumulative)* | **18** / 28 | **18** / 28 | All 18 remaining recalls ingested; zero duplicates in DB |

- **Live DB verification after Run 67:**
  - `public.recalls`: **`23`** (exact match to openFDA's reported `23` for `JAK` CY 2024)
  - `public.raw_fda_records` (`source_api = 'recall'`): **`23`**
  - `public.raw_fda_records` (`source_api = 'event'`): **`5`** (from Run 19)
- **Observation / minor limitation caught during live resume:** Running `resume --run-id 67` without passing `--window-days 366` defaulted to `--window-days 30`, so `_build_resume_queue()` processed the saved `2024-01-01..2024-12-31` window from `skip=5` **and** re-queried the uncovered 30-day sub-windows (safely deduplicated by `ON CONFLICT`, resulting in `silver_skipped: 28` and zero duplicate rows). Future polish: persist `window_days` in checkpoint JSON so `resume` reuses the original window size automatically.
- **Oversized single-day window validation:** Verified by automated test `test_d_and_e_oversized_single_day_window_unresolved_and_preserved_on_resume` (`status: "partial_success"`, `completed_windows: []`, `unresolved_windows: [{status: "unresolved_pagination_ceiling", skip: 2, remaining: 8}]`).

### Full Historical Backfill Status
- **NOT RUN** — intentionally deferred to explicit operator execution via CLI.
