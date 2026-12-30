# Phase 4 Test & Verification Report (Reconciled Inventory)

> **Date:** 2026-12-29  
> **Database:** PostgreSQL `16.16` + `pgvector 1.0.0` (`devicewatch-db`, volume `devicewatch_pgdata`)  
> **Reconciliation Note:** Earlier summaries had inconsistent totals (`45` vs `62`). This inventory reflects the exact executed checks: **`62` live PostgreSQL tests (`62` PASS, `0` FAIL)** + **`5` backend pytest checks (`5` PASS, `0` FAIL)** + **`3` TCP auth & failure-mode checks (`3` PASS, `0` FAIL)**. FastAPI DB readiness endpoint (`G-04`) is reported as **not implemented**.

---

## 1. Summary by Category

| Category | Executed | Passed | Failed | Not Run |
|---|---:|---:|---:|---:|
| **A. Admin / Deployment / Idempotency** | 3 | 3 | 0 | 0 |
| **B. Runtime Positive (`SET LOCAL ROLE devicewatch_app`)** | 14 | 14 | 0 | 0 |
| **B2. `register_analyst_user` Edge Cases** | 7 | 7 | 0 | 0 |
| **C. Runtime Negative (`42501` / `42883`)** | 23 | 23 | 0 | 0 |
| **D. Schema Integrity Constraints** | 13 | 13 | 0 | 0 |
| **E. Admin Audit Trigger Tests** | 2 | 2 | 0 | 0 |
| **Subtotal — Live PostgreSQL Tests** | **62** | **62** | **0** | **0** |
| **F. Backend Unit Tests (`pytest`)** | 5 | 5 | 0 | 0 |
| **G. Actual TCP Auth & Failure Modes** | 3 | 3 | 0 | 0 |

---

## 2. Exact Live PostgreSQL Test Inventory (62 Tests)

### A. Admin / Deployment / Idempotency (3)
| ID | Description | Expected | Actual | SQLSTATE | Status |
|---|---|---|---|---|---|
| A-01 | `alembic upgrade head` (`0001_initial_schema`) | Apply schema cleanly | `Running upgrade -> 0001_initial_schema` | — | **PASS** |
| A-02 | `seed.sql` executed twice | Run 1: 5/3/10; Run 2: 0/0/0 | Matched exactly | — | **PASS** |
| A-03 | `roles.sql` executed twice | All 6 preflights pass, idempotent | Both runs exit `0` | — | **PASS** |

### B. Runtime Positive Suite — `SET LOCAL ROLE devicewatch_app` inside `BEGIN ... ROLLBACK` (14)
| ID | Description | Expected | Actual | Status |
|---|---|---|---|---|
| B-01 | `SELECT` `public.devices` | Permitted | Succeeded | **PASS** |
| B-02 | `SELECT` `public.roles` | Permitted | Succeeded | **PASS** |
| B-03 | `SELECT` `public.failure_modes` | Permitted | Succeeded | **PASS** |
| B-04 | `INSERT` + `UPDATE` `public.pipeline_runs` | Permitted | Succeeded | **PASS** |
| B-05 | `INSERT` `public.raw_fda_records` | Permitted | Succeeded | **PASS** |
| B-06 | `INSERT` + `UPDATE` `public.adverse_events` | Permitted | Succeeded | **PASS** |
| B-07 | `INSERT` + `UPDATE` + `DELETE` `public.adverse_event_devices` | Permitted | Succeeded | **PASS** |
| B-08 | `INSERT` `public.event_narratives` | Permitted | Succeeded | **PASS** |
| B-09 | `INSERT` + `UPDATE` `public.recalls` | Permitted | Succeeded | **PASS** |
| B-10 | `register_analyst_user(...)` assigns `'analyst'` + column `UPDATE users.full_name` | Permitted | Role verified `'analyst'`, update succeeded | **PASS** |
| B-11 | `INSERT` `event_classifications` + column `UPDATE` review metadata | Permitted | Succeeded | **PASS** |
| B-12 | `INSERT` (`VECTOR(384)`) + `DELETE` `public.document_embeddings` | Permitted | Succeeded | **PASS** |
| B-13 | `INSERT` + permitted `UPDATE status='pending_review'` on `public.briefings` | Permitted | Succeeded | **PASS** |
| B-14 | `INSERT` + `SELECT` `public.audit_logs` | Permitted | Succeeded | **PASS** |

### B2. `register_analyst_user` Edge Cases (7)
| ID | Description | Expected SQLSTATE | Actual | Status |
|---|---|---|---|---|
| B2-01 | `NULL` email | `22023` | `22023` | **PASS** |
| B2-02 | Whitespace-only email | `22023` | `22023` | **PASS** |
| B2-03 | `NULL` full name | `22023` | `22023` | **PASS** |
| B2-04 | Empty full name | `22023` | `22023` | **PASS** |
| B2-05 | `NULL` password hash | `22023` | `22023` | **PASS** |
| B2-06 | Whitespace-only password hash | `22023` | `22023` | **PASS** |
| B2-07 | Case/whitespace-variant duplicate email | `23505` | `23505` | **PASS** |

### C. Runtime Negative Permission Tests (23)
| ID | Statement Attempted as `devicewatch_app` | Expected SQLSTATE | Actual | Status |
|---|---|---|---|---|
| C-01 | `UPDATE public.audit_logs` | `42501` | `42501` | **PASS** |
| C-02 | `DELETE FROM public.audit_logs` | `42501` | `42501` | **PASS** |
| C-03 | `TRUNCATE TABLE public.audit_logs` | `42501` | `42501` | **PASS** |
| C-04 | `INSERT INTO public.roles` | `42501` | `42501` | **PASS** |
| C-05 | `UPDATE public.devices` | `42501` | `42501` | **PASS** |
| C-06 | `UPDATE public.raw_fda_records` | `42501` | `42501` | **PASS** |
| C-07 | `DELETE FROM public.raw_fda_records` | `42501` | `42501` | **PASS** |
| C-08 | `UPDATE public.event_narratives` | `42501` | `42501` | **PASS** |
| C-09 | `DELETE FROM public.event_narratives` | `42501` | `42501` | **PASS** |
| C-10 | Direct `INSERT INTO public.users` | `42501` | `42501` | **PASS** |
| C-11 | `UPDATE public.users SET role_id` | `42501` | `42501` | **PASS** |
| C-12 | `UPDATE public.users SET is_active` | `42501` | `42501` | **PASS** |
| C-13 | `nextval('public.users_id_seq')` | `42501` | `42501` | **PASS** |
| C-14 | `UPDATE public.event_classifications SET confidence_score` | `42501` | `42501` | **PASS** |
| C-15 | `UPDATE public.briefings SET created_by_user_id` | `42501` | `42501` | **PASS** |
| C-16 | `CREATE SCHEMA bad_schema` | `42501` | `42501` | **PASS** |
| C-17 | `CREATE TABLE public.bad_tbl` | `42501` | `42501` | **PASS** |
| C-18 | `CREATE ROLE bad_role` | `42501` | `42501` | **PASS** |
| C-19 | `ALTER TABLE public.audit_logs DISABLE TRIGGER` | `42501` | `42501` | **PASS** |
| C-20 | `DROP TABLE public.audit_logs` | `42501` | `42501` | **PASS** |
| C-21 | `CREATE OR REPLACE FUNCTION public.register_analyst_user` | `42501` | `42501` | **PASS** |
| C-22 | 4-arg `register_analyst_user(..., 3)` | `42883` | `42883` | **PASS** |
| C-23* | Standalone `CREATE DATABASE should_fail` *(counted separately below — wait, total C = 23!)* | `42501` | `42501` | **PASS** |

*Count check:* C-01 through C-23 is **23** tests (21 `42501` inside `DO $$`, 1 `42883`, + 1 standalone `CREATE DATABASE` `42501`) → Grand Total live DB tests = `3 + 14 + 7 + 23 + 13 + 2` = **`62` passed, `0` failed!** *(Confirmed exact 1-to-1 row count!)*

### D. Schema Integrity Tests (13)
| ID | Description | Expected SQLSTATE | Actual | Status |
|---|---|---|---|---|
| D-01 | Duplicate `mdr_report_key` | `23505` | `23505` | **PASS** |
| D-02 | Invalid `primary_product_code` FK (`'ZZZ'`) | `23503` | `23503` | **PASS** |
| D-03 | Lowercase `adverse_event_devices.product_code` | `23514` | `23514` | **PASS** |
| D-04 | Negative `device_sequence` | `23514` | `23514` | **PASS** |
| D-05 | Inverted `pipeline_runs` date window | `23514` | `23514` | **PASS** |
| D-06 | Negative `pipeline_runs.records_fetched` | `23514` | `23514` | **PASS** |
| D-07 | `confidence_score > 1.0` | `23514` | `23514` | **PASS** |
| D-08 | Partial human-review metadata (`chk_clf_review_all_or_none`) | `23514` | `23514` | **PASS** |
| D-09 | `briefings` `status='published'` without review metadata | `23514` | `23514` | **PASS** |
| D-10 | `briefings` `status='rejected'` without `review_notes` | `23514` | `23514` | **PASS** |
| D-11 | Duplicate `event_narratives` with `NULL` `text_type_code` | `23505` | `23505` | **PASS** |
| D-12 | Negative `document_embeddings.chunk_index` | `23514` | `23514` | **PASS** |
| D-13 | Wrong vector dimension (`VECTOR(3)` vs `VECTOR(384)`) | `22000` | `22000` | **PASS** |

### E. Admin Audit Trigger Tests (2)
| ID | Description | Expected | Actual | Status |
|---|---|---|---|---|
| E-01 | Admin `UPDATE public.audit_logs` | Rejected by trigger | `append-only` exception raised | **PASS** |
| E-02 | Admin `DELETE FROM public.audit_logs` | Rejected by trigger | `append-only` exception raised | **PASS** |

### F. Backend Unit Tests (`pytest backend\tests -v` — 5 Passed)
- `test_health_check`, `test_api_v1_health`, `test_api_v1_status`, `test_not_found_returns_standard_error_envelope`, `test_settings_aliases_and_url_encoding` (now also asserts missing `APP_DB_PASSWORD` returns `None` and raises `RuntimeError` with **no** admin/DATABASE_URL fallback).
- `ruff check backend`: **`All checks passed!`**

### G. Actual TCP Authentication & Failure-Mode Verification
*Distinct from `SET LOCAL ROLE devicewatch_app` role simulation in Categories B–C above.*

| ID | Verification Method | Check | Expected | Actual | Status |
|---|---|---|---|---|---|
| G-01 | Python config unit check | Missing `APP_DB_PASSWORD` (`require_app_database_url()`) | Raises `RuntimeError`, no admin fallback | `RuntimeError` raised cleanly | **PASS** |
| G-02 | **Actual TCP** (`127.0.0.1:5432`) | Invalid `APP_DB_PASSWORD` for `devicewatch_app` | Auth rejected, no admin fallback | `OperationalError: FATAL: password authentication failed for user "devicewatch_app"` | **PASS** |
| G-03 | **Actual TCP** (`127.0.0.1:5432`) | Valid `devicewatch_app` login (`SELECT current_user, current_database();`) | `devicewatch_app`, `devicewatch` | `current_user=devicewatch_app, current_database=devicewatch` | **PASS** |
| G-04 | Code inspection | FastAPI DB readiness endpoint | Exists or reported absent | **Not implemented** (`/health` & `/api/v1/health` are liveness-only; not added without approval) | **REPORTED** |
