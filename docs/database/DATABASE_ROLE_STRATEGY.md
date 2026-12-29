# Database Role & Security Strategy (PostgreSQL 16 + pgvector)

> **Phase:** 3 Security Refinement / Phase 4 Preparation  
> **Role Script:** [roles.sql](roles.sql) *(prepared only — NOT yet executed)*  
> **Security Review:** [DATABASE_SECURITY_REVIEW.md](DATABASE_SECURITY_REVIEW.md)  
> **Schema DDL:** [schema.sql](schema.sql) *(NOT yet executed)*

---

## 1. Two-Role Architecture

| Role | Purpose | Attributes | Used By |
|---|---|---|---|
| **Admin role** (`devicewatch_admin`, or `devicewatch_user` on existing local Docker volume) | Schema creation, Alembic migrations, role/grant management, seeding reference tables, maintenance | Database owner / bootstrap superuser | Alembic CLI & controlled admin sessions only |
| **`devicewatch_app`** | Normal FastAPI API queries, auth, RAG retrieval, briefing drafts, audit insertion | `LOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOREPLICATION`, `NOBYPASSRLS` | FastAPI backend runtime |

> **Why separate roles?** PostgreSQL `BEFORE UPDATE OR DELETE` triggers do **not** intercept `TRUNCATE`, and a **superuser or table owner** can drop or disable triggers at any time. Running FastAPI as a non-superuser, non-owner role (`devicewatch_app`) enforces real `audit_logs` immutability.

---

## 2. Actual Database-Name & Bootstrap-Role Assumptions

- **Target database name:** `devicewatch` (configured via `POSTGRES_DB` in `.env` / `docker-compose.yml`).
- **Existing local Docker volume (`pgdata`):** Initialized during Phase 3 with bootstrap superuser `devicewatch_user`. `roles.sql` does **not** alter, rename, or drop the bootstrap role and never deletes `pgdata`.
- **Target production/Phase 4 admin name:** `devicewatch_admin` (if adopted later, do so intentionally via a planned migration — do not reset the volume unexpectedly).
- **Schema ownership:** All tables, triggers, functions, and sequences in `public` must remain owned by the admin role, never by `devicewatch_app`.

---

## 3. Environment Variable & Connection Separation

```env
# Shared PostgreSQL target
POSTGRES_DB=devicewatch
POSTGRES_HOST=db
POSTGRES_PORT=5432

# Admin role (Alembic migrations & maintenance ONLY — never exposed to frontend)
POSTGRES_USER=devicewatch_admin
POSTGRES_PASSWORD=<set-strong-admin-password-in-.env>

# Least-privilege runtime role (FastAPI application)
APP_DB_USER=devicewatch_app
APP_DB_PASSWORD=<set-strong-app-password-in-.env>
```

- **Admin DSN (`settings.admin_database_url`):** Used exclusively by Alembic (`backend/alembic/env.py`) and admin scripts.
- **Runtime DSN (`settings.app_database_url`):** Used by FastAPI runtime once `devicewatch_app` is created in Phase 4.
- Both DSNs are built using `sqlalchemy.engine.URL.create(...)` so special characters in passwords are safely URL-encoded.

---

## 4. Per-Table & Sequence Least-Privilege Summary

| Category | Tables | Granted Table Privileges | Sequences Granted (`USAGE, SELECT`) |
|---|---|---|---|
| **Read-only reference** | `devices`, `roles`, `failure_modes` | `SELECT` only | **None** (admin-seeded only) |
| **Immutable append-only** | `raw_fda_records`, `event_narratives`, `audit_logs` | `SELECT, INSERT` only *(no `UPDATE`, `DELETE`, `TRUNCATE`, `REFERENCES`, `TRIGGER`)* | `raw_fda_records_id_seq`, `event_narratives_id_seq`, `audit_logs_id_seq` |
| **Mutable operational (full `UPDATE`)** | `pipeline_runs`, `adverse_events`, `recalls` | `SELECT, INSERT, UPDATE` *(no `DELETE`)* | `pipeline_runs_id_seq`, `adverse_events_id_seq`, `recalls_id_seq` |
| **Column-restricted operational** | `users` | `SELECT` only + `EXECUTE` on `public.register_analyst_user(...)`; **`UPDATE` only `(full_name, password_hash, last_login_at, updated_at)`** *(no direct `INSERT`; `role_id` & `is_active` protected)* | **None** (`users_id_seq` used inside `SECURITY DEFINER` function owner context) |
| **Column-restricted operational** | `event_classifications` | `SELECT, INSERT`; **`UPDATE` only `(human_reviewed_mode_id, reviewed_by_user_id, reviewed_at)`** *(AI prediction fields immutable)* | `event_classifications_id_seq` |
| **Column-restricted operational** | `briefings` | `SELECT, INSERT`; **`UPDATE` excludes immutable provenance** (`created_by_user_id`, `generated_by_agent`, `agent_model_version`, `created_at`) | `briefings_id_seq` |
| **Replaceable child/derived** | `adverse_event_devices`, `document_embeddings` | `SELECT, INSERT, UPDATE, DELETE` *(clean replace on event/embedding re-sync)* | `adverse_event_devices_id_seq`, `document_embeddings_id_seq` |

> **PostgreSQL vs Backend Enforcement Boundary:** PostgreSQL column-level grants and `CHECK` constraints enforce data integrity and protect sensitive columns (`users.role_id`, `users.is_active`, AI prediction fields on `event_classifications`, provenance on `briefings`, and append-only `audit_logs`). Because a single `devicewatch_app` connection serves all authenticated FastAPI users, **role-specific HTTP workflows** (e.g., blocking an `analyst` from approving/publishing a briefing or reviewing a failure-mode label) are enforced by **FastAPI backend RBAC (`403 Forbidden`) and service-layer state machines**, not by table-level PostgreSQL grants.

For the full table-by-table security rationale and verification commands, see [DATABASE_SECURITY_REVIEW.md](DATABASE_SECURITY_REVIEW.md).

---

## 5. Audit Log Security Model (`audit_logs`)

Defense-in-depth combines **4 independent controls**:
1. **Non-superuser, non-owner runtime role:** `devicewatch_app` cannot drop triggers, disable rules, or `ALTER TABLE`.
2. **Explicit PostgreSQL privileges (`roles.sql`):** Revokes all privileges from `PUBLIC` and `devicewatch_app`, then grants `SELECT, INSERT` only (explicitly revoking `UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER`).
3. **Database trigger (`schema.sql`):** `trg_audit_logs_append_only` (`BEFORE UPDATE OR DELETE`) rejects accidental mutations even from admin sessions unless explicitly altered.
4. **Application & FK policy:** `audit_logs.user_id` uses `ON DELETE RESTRICT` (no trigger conflict), users are **soft-deleted** (`users.is_active = FALSE`), and no `UPDATE`/`DELETE` REST endpoints exist.

*Future tables:* `roles.sql` intentionally avoids blanket `ALTER DEFAULT PRIVILEGES ... ALL`. Every future Alembic migration must explicitly grant only the minimum required table and sequence privileges.

---

## 6. Safe Reruns & Password Assignment (Phase 4 — Do Not Run Yet)

- `roles.sql` contains **no passwords** and **never resets an existing password** when rerun.
- In Phase 4, after explicit approval:
  1. Run `roles.sql` as the admin user.
  2. Set the password interactively in `psql`:
     ```sql
     \password devicewatch_app
     ```
  3. Store the matching password only in local git-ignored `.env` (`APP_DB_PASSWORD=...`).

---

## 7. Phase 4 Verification Test Matrix *(All Currently NOT RUN)*

| Test | Expected Result | Status |
|---|---|---|
| App role connection (`devicewatch_app`) | PASS | **NOT RUN** |
| Admin role connection | PASS | **NOT RUN** |
| App role is not superuser (`rolsuper = false`) | PASS | **NOT RUN** |
| App role has no unexpected inherited roles | PASS | **NOT RUN** |
| App role cannot create roles (`CREATE ROLE`) | DENIED | **NOT RUN** |
| App role cannot create databases (`CREATE DATABASE`) | DENIED | **NOT RUN** |
| App role cannot modify reference tables (`devices`, `roles`, `failure_modes`) | DENIED | **NOT RUN** |
| App role can `SELECT` authorized records | PASS | **NOT RUN** |
| App role can `INSERT` authorized records | PASS | **NOT RUN** |
| App role cannot `UPDATE audit_logs` | DENIED | **NOT RUN** |
| App role cannot `DELETE FROM audit_logs` | DENIED | **NOT RUN** |
| App role cannot `TRUNCATE audit_logs` | DENIED | **NOT RUN** |
| App role does not own `audit_logs` | PASS | **NOT RUN** |
| Admin role can execute Alembic migrations | PASS | **NOT RUN** |
