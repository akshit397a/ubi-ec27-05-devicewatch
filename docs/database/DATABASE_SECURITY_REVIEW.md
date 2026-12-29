# Database Security Review — Least-Privilege Roles & Grants

> **Date:** 2026-12-29  
> **Files Reviewed:** [roles.sql](roles.sql) · [DATABASE_ROLE_STRATEGY.md](DATABASE_ROLE_STRATEGY.md) · [schema.sql](schema.sql)  
> **Execution Status:** Static review only — **NO SQL executed against PostgreSQL**

---

## 1. Per-Table Permission Matrix & Rationale

| Table | `SELECT` | `INSERT` | `UPDATE` | `DELETE` | Sequence (`USAGE, SELECT`) | Rationale |
|---|:---:|:---:|:---:|:---:|---|---|
| `devices` | ✅ | ❌ | ❌ | ❌ | *(none)* | Admin-seeded FDA product code catalog; runtime reads only. |
| `roles` | ✅ | ❌ | ❌ | ❌ | *(none)* | Admin-seeded RBAC role definitions; prevents runtime role tampering. |
| `failure_modes` | ✅ | ❌ | ❌ | ❌ | *(none)* | Admin-seeded controlled taxonomy; runtime reads only. |
| `raw_fda_records` | ✅ | ✅ | ❌ | ❌ | `raw_fda_records_id_seq` | Immutable Bronze raw JSON archive; changed payloads create a new versioned row via `payload_hash`. |
| `event_narratives` | ✅ | ✅ | ❌ | ❌ | `event_narratives_id_seq` | Deduplicated narrative blocks (`UNIQUE NULLS NOT DISTINCT`); no update/delete needed. |
| `audit_logs` | ✅ | ✅ | ❌ | ❌ | `audit_logs_id_seq` | **Strict append-only** security trail. Paired with `trg_audit_logs_append_only` and explicit `REVOKE UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER`. |
| `pipeline_runs` | ✅ | ✅ | ✅ | ❌ | `pipeline_runs_id_seq` | Created as `running` and updated with counts/status on completion; historical lineage retained. |
| `adverse_events` | ✅ | ✅ | ✅ | ❌ | `adverse_events_id_seq` | Upserted idempotently when `record_hash` changes; never hard-deleted by app. |
| `recalls` | ✅ | ✅ | ✅ | ❌ | `recalls_id_seq` | Upserted idempotently when `record_hash` changes; never hard-deleted by app. |
| `users` | ✅ | **Via fn** | **Column-only** | ❌ | *(none)* | No direct `INSERT` or `users_id_seq` access (prevents arbitrary `role_id`). Analyst signup uses `SECURITY DEFINER` `public.register_analyst_user(...)` (`SET search_path = public, pg_temp`, owned by admin/bootstrap role). `UPDATE` restricted to `(full_name, password_hash, last_login_at, updated_at)`. |
| `event_classifications` | ✅ | ✅ | **Column-only** | ❌ | `event_classifications_id_seq` | `UPDATE` restricted to `(human_reviewed_mode_id, reviewed_by_user_id, reviewed_at)` — AI prediction columns (`failure_mode_id`, `confidence_score`, `classification_method`, `model_or_ruleset_version`, `rationale`) are immutable. `chk_clf_review_all_or_none` enforces all-or-none review metadata. |
| `briefings` | ✅ | ✅ | **Column-only** | ❌ | `briefings_id_seq` | `UPDATE` excludes immutable provenance (`created_by_user_id`, `generated_by_agent`, `agent_model_version`, `created_at`). DB `CHECK` constraints enforce review/reject/publish metadata. **Role-specific approval/publish authorization relies on FastAPI RBAC.** |
| `adverse_event_devices` | ✅ | ✅ | ✅ | ✅ | `adverse_event_devices_id_seq` | Normalized child `device[]` rows replaced cleanly inside parent event transaction when an MDR updates. |
| `document_embeddings` | ✅ | ✅ | ✅ | ✅ | `document_embeddings_id_seq` | Derived RAG vector chunks replaced when source `text_hash` or `embedding_model` changes. |

**Enforcement Boundary (Database vs Backend):**
- **Enforced by PostgreSQL:** `devicewatch_app` non-superuser/non-owner attributes; `audit_logs` `SELECT, INSERT` only + `trg_audit_logs_append_only`; read-only `devices`/`roles`/`failure_modes`; no `UPDATE` on `raw_fda_records`/`event_narratives`; column-level `UPDATE` limits on `users`, `event_classifications`, and `briefings`; `CHECK` constraints (`chk_clf_review_all_or_none`, `chk_briefing_review_requires_actor`, `chk_briefing_reject_requires_notes`, `chk_briefing_publish_requires_review`, `chk_briefing_window`, `chk_devices_product_code_upper`, `chk_ae_devices_product_code_upper`, `chk_ae_devices_seq_non_negative`, `chk_embeddings_chunk_non_negative`, `chk_pipeline_records_non_negative`); `ON DELETE RESTRICT` on `audit_logs.user_id`; **10 explicit sequence grants** (`users_id_seq` excluded).
- **Enforced by FastAPI backend RBAC / service layer (NOT PostgreSQL table grants):** Distinguishing JWT roles (`analyst` vs `reviewer` vs `admin`) on `/briefings/{id}/approve`, `/reject`, `/publish`, `/classifications/{event_id}/review`, and `/users` admin endpoints; preventing self-escalation; enforcing `briefings` allowed state transitions (`409 Conflict`).

**Key reductions compared to the initial draft of `roles.sql`:**
- Removed `INSERT`/`UPDATE` on `devices`, `roles`, `failure_modes`.
- Removed `UPDATE` on `raw_fda_records` and `event_narratives`.
- Restricted `UPDATE` on `users`, `event_classifications`, and `briefings` to explicit **column-level grants**.
- Replaced `GRANT USAGE, SELECT ON ALL SEQUENCES` with **10 explicit sequence grants** (omitting `devices_id_seq`, `roles_id_seq`, `failure_modes_id_seq`, and `users_id_seq`).
- Added explicit `REVOKE ALL` from `PUBLIC` and `devicewatch_app` before re-granting so reruns strip any stray prior grants.
- Added fail-fast `WITH RECURSIVE` preflight check on `pg_auth_members` (direct **and nested** inherited roles) and fail-fast ownership preflight check (database, `public` schema, all 14 tables, all 14 sequences, and security functions).
- Explicitly revoked database-level privileges from `devicewatch_app` before granting `CONNECT`.
- Replaced direct `INSERT` on `users` with `SECURITY DEFINER` function `public.register_analyst_user(...)` (always assigns `analyst` role).

---

## 2. Phase 4 Verification Commands *(NOT RUN YET)*

Run these **only after** explicit approval and Phase 4 schema/seed/role execution:

```sql
-- 1. Confirm role attributes (expect: rolsuper=f, rolcreatedb=f, rolcreaterole=f, rolreplication=f, rolbypassrls=f)
SELECT rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls
FROM pg_roles
WHERE rolname = 'devicewatch_app';

-- 2. Confirm no direct OR nested inherited roles (expect: 0 rows)
WITH RECURSIVE role_tree AS (
    SELECT m.roleid, m.member
    FROM pg_auth_members m
    JOIN pg_roles u ON u.oid = m.member
    WHERE u.rolname = 'devicewatch_app'
    UNION
    SELECT m.roleid, m.member
    FROM pg_auth_members m
    JOIN role_tree rt ON m.member = rt.roleid
)
SELECT DISTINCT r.rolname AS inherited_role
FROM role_tree rt
JOIN pg_roles r ON r.oid = rt.roleid;

-- 3. Confirm audit_logs owner is NOT devicewatch_app
SELECT tablename, tableowner
FROM pg_tables
WHERE schemaname = 'public' AND tablename = 'audit_logs';

-- 4. Inspect exact grants on audit_logs (expect: SELECT, INSERT only)
SELECT grantee, privilege_type
FROM information_schema.role_table_grants
WHERE table_schema = 'public' AND table_name = 'audit_logs'
ORDER BY grantee, privilege_type;

-- 5. Confirm sequence grants (expect: 10 sequences, NO devices/roles/failure_modes/users sequences)
SELECT object_name, grantee, privilege_type
FROM information_schema.role_usage_grants
WHERE object_schema = 'public' AND grantee = 'devicewatch_app'
ORDER BY object_name;
```

### Independent Negative Tests *(Run as `devicewatch_app` — each must raise SQLSTATE `42501` `insufficient_privilege`)*

```sql
-- Each statement runs in its own isolated DO block and verifies SQLSTATE 42501 specifically.
DO $$ BEGIN
    UPDATE audit_logs SET action = 'TAMPERED' WHERE FALSE;
    RAISE EXCEPTION 'FAIL: UPDATE audit_logs unexpectedly succeeded';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'PASS: UPDATE audit_logs denied (42501)';
END $$;

DO $$ BEGIN
    DELETE FROM audit_logs WHERE FALSE;
    RAISE EXCEPTION 'FAIL: DELETE audit_logs unexpectedly succeeded';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'PASS: DELETE audit_logs denied (42501)';
END $$;

DO $$ BEGIN
    TRUNCATE TABLE audit_logs;
    RAISE EXCEPTION 'FAIL: TRUNCATE audit_logs unexpectedly succeeded';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'PASS: TRUNCATE audit_logs denied (42501)';
END $$;

DO $$ BEGIN
    INSERT INTO roles (name) VALUES ('hacker');
    RAISE EXCEPTION 'FAIL: INSERT roles unexpectedly succeeded';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'PASS: INSERT roles denied (42501)';
END $$;

DO $$ BEGIN
    UPDATE users SET role_id = 1 WHERE FALSE;
    RAISE EXCEPTION 'FAIL: UPDATE users.role_id unexpectedly succeeded';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'PASS: UPDATE users.role_id denied (42501)';
END $$;

DO $$ BEGIN
    UPDATE event_classifications SET confidence_score = 0.9900 WHERE FALSE;
    RAISE EXCEPTION 'FAIL: UPDATE event_classifications.confidence_score unexpectedly succeeded';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'PASS: UPDATE event_classifications.confidence_score denied (42501)';
END $$;

DO $$ BEGIN
    UPDATE briefings SET created_by_user_id = 1 WHERE FALSE;
    RAISE EXCEPTION 'FAIL: UPDATE briefings.created_by_user_id unexpectedly succeeded';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'PASS: UPDATE briefings.created_by_user_id denied (42501)';
END $$;

DO $$ BEGIN
    ALTER TABLE audit_logs DISABLE TRIGGER trg_audit_logs_append_only;
    RAISE EXCEPTION 'FAIL: ALTER TABLE audit_logs unexpectedly succeeded';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'PASS: ALTER TABLE audit_logs denied (42501)';
END $$;

DO $$ BEGIN
    CREATE ROLE should_fail;
    RAISE EXCEPTION 'FAIL: CREATE ROLE unexpectedly succeeded';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'PASS: CREATE ROLE denied (42501)';
END $$;

DO $$ BEGIN
    INSERT INTO users (email, full_name, password_hash, role_id)
    VALUES ('bad@example.com', 'Bad Actor', 'hash', 3);
    RAISE EXCEPTION 'FAIL: direct INSERT users unexpectedly succeeded';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'PASS: direct INSERT users denied (42501)';
END $$;

DO $$ BEGIN
    PERFORM nextval('public.users_id_seq');
    RAISE EXCEPTION 'FAIL: direct nextval(users_id_seq) unexpectedly succeeded';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'PASS: direct nextval(users_id_seq) denied (42501)';
END $$;

DO $$ BEGIN
    CREATE OR REPLACE FUNCTION public.register_analyst_user(
        p_email VARCHAR(255), p_full_name VARCHAR(150), p_password_hash VARCHAR(255)
    ) RETURNS BIGINT LANGUAGE sql AS 'SELECT 1::bigint';
    RAISE EXCEPTION 'FAIL: replacing register_analyst_user unexpectedly succeeded';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'PASS: replacing register_analyst_user denied (42501)';
END $$;

DO $$ BEGIN
    PERFORM public.register_analyst_user('x@example.com', 'X', 'hash', 3);
    RAISE EXCEPTION 'FAIL: 4-arg privileged signup unexpectedly succeeded';
EXCEPTION WHEN undefined_function THEN
    RAISE NOTICE 'PASS: privileged 4-arg signature does not exist (42883)';
END $$;
```

**`CREATE DATABASE` negative test (MUST run OUTSIDE any transaction / `DO` block):**

In PostgreSQL, `CREATE DATABASE` cannot execute inside a transaction block (`DO $$ ... $$` raises `25001 active_sql_transaction` instead of `42501`). Run it as a standalone top-level statement in `psql` connected as `devicewatch_app`:

```sql
\set VERBOSITY verbose
\set ON_ERROR_STOP off
CREATE DATABASE should_fail;
-- Expected output: ERROR:  42501: permission denied to create database
```

### Positive Tests *(Run as `devicewatch_app` inside `BEGIN ... ROLLBACK` so zero test data persists)*

```sql
BEGIN;
    -- Read reference catalogs
    SELECT COUNT(*) FROM devices;
    SELECT COUNT(*) FROM roles;
    SELECT COUNT(*) FROM failure_modes;

    -- Append an audit log record (rolls back cleanly)
    INSERT INTO audit_logs (action, entity_type, entity_id, details)
    VALUES ('PHASE4_ROLE_TEST', 'system', '0', '{"test": true}'::jsonb);

    -- Create and update a pipeline run
    INSERT INTO pipeline_runs (source_api, product_code, window_start, window_end, status)
    VALUES ('recall', 'FPA', '2026-01-01', '2026-01-02', 'running');

    -- Register an analyst safely (rolls back cleanly)
    PERFORM public.register_analyst_user('test_analyst@example.com', 'Test Analyst', '$2b$12$placeholderhashonly');
    PERFORM 1 FROM public.users u JOIN public.roles r ON r.id = u.role_id
        WHERE u.email = 'test_analyst@example.com' AND r.name = 'analyst' AND u.is_active = TRUE;

    -- Verify duplicate email is rejected cleanly with 23505 (no password leaked)
    BEGIN
        PERFORM public.register_analyst_user('test_analyst@example.com', 'Dup Analyst', '$2b$12$placeholderhashonly');
        RAISE EXCEPTION 'FAIL: duplicate registration unexpectedly succeeded';
    EXCEPTION WHEN unique_violation THEN
        RAISE NOTICE 'PASS: duplicate email rejected cleanly (23505)';
    END;
ROLLBACK;
```

---

## 3. Final Verification Checklist

| Item | Category | Status |
|---|---|---|
| `devicewatch_app` has `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOREPLICATION`, `NOBYPASSRLS` | Verified statically (`roles.sql`) | **PASS** (static) |
| Broad `PUBLIC` grants & `ALL SEQUENCES` removed; **10** explicit sequences only (`users_id_seq` excluded) | Verified statically (`roles.sql`) | **PASS** (static) |
| Column-level `UPDATE` restrictions on `users`, `event_classifications`, `briefings` | Verified statically (`roles.sql`) | **PASS** (static) |
| `audit_logs` `SELECT, INSERT` only + explicit `REVOKE` + trigger + `ON DELETE RESTRICT` | Verified statically (`roles.sql`, `schema.sql`) | **PASS** (static) |
| Test statements match actual `schema.sql` columns & isolate SQLSTATE `42501` | Verified statically | **PASS** (static) |
| Zero hardcoded passwords in SQL files | Verified statically (`roles.sql`) | **PASS** (static) |
| Live `pg_roles`, `pg_auth_members`, ownership, and `42501` negative tests | Requires live PostgreSQL | **NOT RUN** (Phase 4) |
| Live `BEGIN ... ROLLBACK` positive tests & interactive `\password devicewatch_app` | Requires live PostgreSQL | **NOT RUN** (Phase 4) |
| Role-specific JWT workflow checks (`analyst` → `403` on approve/publish/review/users) | Requires application-level enforcement | **Pending** (Phase 6) |
| Admin-only `users.role_id` / `users.is_active` mutation path (admin role or `SECURITY DEFINER`) | Requires application-level + Phase 4 design | **Pending** (Phase 4/6) |

---

## 3. Remaining Assumptions & Items Requiring Manual Approval

1. **Database name:** Assumes `POSTGRES_DB=devicewatch`. Adjust `GRANT CONNECT` / `REVOKE ALL` lines in `roles.sql` if using a different name.
2. **Existing local bootstrap role:** Current Phase 3 `pgdata` volume uses `devicewatch_user` (superuser). Confirm whether to keep `devicewatch_user` as the local admin role or perform a planned migration to `devicewatch_admin`.
3. **Interactive password setup:** `roles.sql` sets no password. Admin must run `\password devicewatch_app` in `psql` (or supply via secret manager) and store the matching value in local `.env`.
4. **No auto-grants on future tables:** Every future Alembic migration must explicitly grant only the minimum required table and sequence privileges to `devicewatch_app`.
5. **Pre-existing `PUBLIC` grants:** `REVOKE ALL PRIVILEGES ON DATABASE devicewatch FROM PUBLIC` and `REVOKE CREATE ON SCHEMA public FROM PUBLIC` tighten defaults; confirm no external monitoring/helper tool expects `PUBLIC` access.
6. **Execution approval:** Do **not** execute `schema.sql`, `seed.sql`, `roles.sql`, or Alembic migrations until explicitly approved for Phase 4.
