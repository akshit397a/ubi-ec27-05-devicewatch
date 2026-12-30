# Phase 4 Security Validation Report

> **Date:** 2026-12-29  
> **Engine Verified:** PostgreSQL `16.16` + `pgvector 1.0.0` (live container `devicewatch-db`)  
> **Verdict:** **PASS WITH CONDITIONS** *(all DB-level controls verified live; runtime TCP login as `devicewatch_app` awaits interactive password setup in `.env`)*

---

## 1. Live Role & Privilege Audit

- **`devicewatch_app` attributes:** `rolcanlogin=t`, `rolsuper=f`, `rolcreatedb=f`, `rolcreaterole=f`, `rolreplication=f`, `rolbypassrls=f`.
- **Recursive inherited roles (`pg_auth_members`):** **`0`**.
- **Explicit sequence grants:** **`10`** (`devices_id_seq`, `roles_id_seq`, `failure_modes_id_seq`, and `users_id_seq` excluded).
- **Protected functions:**
  - `public.prevent_audit_log_mutation()` — `EXECUTE` owned by `devicewatch_user` only (revoked from `PUBLIC` and `devicewatch_app`).
  - `public.register_analyst_user(VARCHAR, VARCHAR, VARCHAR)` — `SECURITY DEFINER`, `SET search_path = public, pg_temp`, `EXECUTE` granted only to `devicewatch_app` (+ owner `devicewatch_user`), revoked from `PUBLIC`.
- **Audit trigger:** `trg_audit_logs_append_only` exists on `public.audit_logs`, is enabled, invokes `public.prevent_audit_log_mutation()`, and blocks even admin `UPDATE` and `DELETE` (`raise_exception`).
- **Bootstrap volume & data:** `devicewatch_pgdata` preserved intact; `alembic_version = 0001_initial_schema`; `devices = 5`, `roles = 3`, `failure_modes = 10`, `users = 0`, `audit_logs = 0`, `adverse_events = 0`.

---

## 2. Database vs Application Enforcement Boundary

| Control | Enforced By |
|---|---|
| Non-superuser runtime role, no schema/DB/role creation | **PostgreSQL** (verified live) |
| `audit_logs` `SELECT, INSERT` only + trigger + `ON DELETE RESTRICT` | **PostgreSQL** (verified live) |
| Read-only `devices`, `roles`, `failure_modes` | **PostgreSQL** (verified live) |
| Immutable `raw_fda_records`, `event_narratives` | **PostgreSQL** (verified live) |
| No direct `INSERT`/`users_id_seq`; `register_analyst_user` assigns `'analyst'` | **PostgreSQL** (verified live) |
| Column-level `UPDATE` limits on `users`, `event_classifications`, `briefings` | **PostgreSQL** (verified live) |
| `analyst` vs `reviewer` vs `admin` HTTP authorization & briefing state machine | **FastAPI Backend RBAC** *(Phase 6)* |
| Mandatory human approval before publication | **3 layers:** Agent scoping (Phase 9) + FastAPI RBAC (Phase 6) + DB `CHECK` (verified live) |

---

## 3. Verification Layer Breakdown

| Layer | Evidence | Status |
|---|---|---|
| **Static review** | `schema.sql`, `roles.sql`, `config.py`, `database.py`, `alembic/env.py` | **PASS** |
| **Role simulation** | `SET LOCAL ROLE devicewatch_app` (`62/62` live PG tests, rolled back cleanly) | **PASS** |
| **Actual TCP auth (negative)** | Missing `APP_DB_PASSWORD` → `RuntimeError`; invalid password → `FATAL: password authentication failed for user "devicewatch_app"` (no admin fallback) | **PASS** |
| **Actual TCP auth (positive)** | Valid `devicewatch_app` login executing `SELECT current_user, current_database();` | **BLOCKED** — `APP_DB_USER` / `APP_DB_PASSWORD` not yet configured in local `.env` |
| **FastAPI DB readiness endpoint** | `/health` and `/api/v1/health` are liveness-only (no DB ping yet) | **Not implemented** (awaiting approval if desired) |

## 4. Remaining Risks & Follow-Ups

1. **Interactive `devicewatch_app` password not yet set:** `APP_DB_USER` and `APP_DB_PASSWORD` are not yet present in `.env`. Configure locally via `\password devicewatch_app`, add to `.env`, restart `backend`, and verify `SELECT current_user, current_database();` returns `devicewatch_app`, `devicewatch`.
2. **Backend admin fallback — RESOLVED:** [config.py](../backend/app/core/config.py) no longer falls back to `DATABASE_URL` or `admin_database_url`. [database.py](../backend/app/core/database.py) strictly calls `require_app_database_url()` and fails clearly without exposing credentials.
3. **Device metadata placeholders:** `seed.sql` uses placeholder `device_name` values (`Medical Device (<code>)`) — enrich in Phase 5 ingestion.
4. **Final live audit snapshot (2026-12-29):** `alembic_version = 0001_initial_schema`; `plpgsql 1.0`, `vector 1.0.0`; `devices=5`, `roles=3`, `failure_modes=10`, `users=0`, `audit_logs=0`; `devicewatch` owned by `devicewatch_user`; `public` owned by `pg_database_owner`; `prevent_audit_log_mutation` (`prosecdef=f`) & `register_analyst_user` (`prosecdef=t`) owned by `devicewatch_user`; `trg_audit_logs_append_only` enabled (`tgenabled=O`); `seq_grants=10`; `devicewatch_pgdata` volume intact.
