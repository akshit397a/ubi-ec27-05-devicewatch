-- =============================================================================
-- DeviceWatch — Least-Privilege Database Role Setup (PostgreSQL 16)
--
-- PURPOSE:
--   Creates/hardens the non-superuser runtime role `devicewatch_app` with the
--   strict minimum table and sequence privileges required by FastAPI and the
--   application data layer.
--
-- ASSUMPTIONS (verify before executing in Phase 4):
--   - Target database name: `devicewatch` (change GRANT CONNECT line if
--     POSTGRES_DB differs in your environment).
--   - Bootstrap/admin role: `devicewatch_admin` (or `devicewatch_user` on the
--     existing Phase 3 local Docker volume). This script does NOT alter or
--     rename the bootstrap role.
--   - Schema objects remain owned by the admin role, NEVER by `devicewatch_app`.
--   - Run AFTER `schema.sql` / Alembic initial migration.
--
-- SECURITY RULES:
--   - NO passwords are stored in this file.
--   - Safe to rerun: never resets an existing password on `devicewatch_app`.
--   - After first run as admin, set the password interactively inside psql:
--         \password devicewatch_app
--   - Do NOT execute automatically in Phase 3; awaits explicit approval.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Create or harden `devicewatch_app` (never resets existing password)
-- -----------------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'devicewatch_app') THEN
        CREATE ROLE devicewatch_app
            LOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOREPLICATION
            NOBYPASSRLS;
    ELSE
        -- Re-assert least-privilege flags without touching PASSWORD
        ALTER ROLE devicewatch_app
            LOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOREPLICATION
            NOBYPASSRLS;
    END IF;
END
$$;

-- Fail-fast preflight: abort if `devicewatch_app` has any direct OR nested inherited roles
DO $$
DECLARE
    v_roles TEXT;
BEGIN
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
    SELECT string_agg(DISTINCT r.rolname, ', ' ORDER BY r.rolname)
    INTO v_roles
    FROM role_tree rt
    JOIN pg_roles r ON r.oid = rt.roleid;

    IF v_roles IS NOT NULL THEN
        RAISE EXCEPTION 'ABORT: devicewatch_app inherits unexpected role(s): %', v_roles;
    END IF;
END
$$;

-- Fail-fast preflight: verify all 14 tables, all 14 sequences, audit-log trigger/function,
-- analyst registration function, and exact ownership by the expected admin/bootstrap role
-- (`devicewatch_admin` or existing local `devicewatch_user`).
DO $$
DECLARE
    v_expected_tables TEXT[] := ARRAY[
        'devices', 'roles', 'failure_modes', 'raw_fda_records', 'pipeline_runs',
        'adverse_events', 'adverse_event_devices', 'event_narratives', 'recalls',
        'users', 'event_classifications', 'document_embeddings', 'briefings', 'audit_logs'
    ];
    v_expected_seqs TEXT[] := ARRAY[
        'devices_id_seq', 'roles_id_seq', 'failure_modes_id_seq',
        'raw_fda_records_id_seq', 'pipeline_runs_id_seq', 'adverse_events_id_seq',
        'adverse_event_devices_id_seq', 'event_narratives_id_seq', 'recalls_id_seq',
        'users_id_seq', 'event_classifications_id_seq', 'document_embeddings_id_seq',
        'briefings_id_seq', 'audit_logs_id_seq'
    ];
    v_missing_tables TEXT;
    v_missing_seqs   TEXT;
    v_bad_owners     TEXT;
    v_fn_oid         OID;
    v_secdef         BOOLEAN;
    v_ret            TEXT;
    v_owner          TEXT;
    v_proconfig      TEXT[];
    v_trg_enabled    CHAR(1);
    v_trg_fn_oid     OID;
    v_trg_def        TEXT;
BEGIN
    -- Confirm script itself is running as an allowed admin/bootstrap role
    IF current_user NOT IN ('devicewatch_admin', 'devicewatch_user') THEN
        RAISE EXCEPTION 'ABORT: roles.sql must be executed as devicewatch_admin or devicewatch_user (current_user = %)', current_user;
    END IF;

    -- 1. Strict existence check: all 14 expected tables must exist in public
    SELECT string_agg(req_tbl, ', ' ORDER BY req_tbl)
    INTO v_missing_tables
    FROM unnest(v_expected_tables) AS req_tbl
    WHERE NOT EXISTS (
        SELECT 1 FROM information_schema.tables t
        WHERE t.table_schema = 'public' AND t.table_name = req_tbl
    );
    IF v_missing_tables IS NOT NULL THEN
        RAISE EXCEPTION 'ABORT: Missing required table(s) in schema public: %', v_missing_tables;
    END IF;

    -- 2. Strict existence check: all 14 expected sequences must exist in public
    SELECT string_agg(req_seq, ', ' ORDER BY req_seq)
    INTO v_missing_seqs
    FROM unnest(v_expected_seqs) AS req_seq
    WHERE NOT EXISTS (
        SELECT 1 FROM information_schema.sequences s
        WHERE s.sequence_schema = 'public' AND s.sequence_name = req_seq
    );
    IF v_missing_seqs IS NOT NULL THEN
        RAISE EXCEPTION 'ABORT: Missing required sequence(s) in schema public: %', v_missing_seqs;
    END IF;

    -- 3. Verify public.prevent_audit_log_mutation() exists, returns trigger, and is admin-owned
    SELECT p.oid, pg_get_function_result(p.oid), pg_get_userbyid(p.proowner)
    INTO v_fn_oid, v_ret, v_owner
    FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'public'
      AND p.proname = 'prevent_audit_log_mutation'
      AND pg_get_function_identity_arguments(p.oid) = '';

    IF v_fn_oid IS NULL THEN
        RAISE EXCEPTION 'ABORT: Required trigger function public.prevent_audit_log_mutation() is missing';
    END IF;
    IF v_ret <> 'trigger' THEN
        RAISE EXCEPTION 'ABORT: public.prevent_audit_log_mutation() must return trigger (got %)', v_ret;
    END IF;
    IF v_owner NOT IN ('devicewatch_admin', 'devicewatch_user') THEN
        RAISE EXCEPTION 'ABORT: public.prevent_audit_log_mutation() has unexpected owner "%"', v_owner;
    END IF;

    -- 4. Verify trg_audit_logs_append_only exists on public.audit_logs, is enabled, and calls the function
    SELECT t.tgenabled, t.tgfoid, pg_get_triggerdef(t.oid)
    INTO v_trg_enabled, v_trg_fn_oid, v_trg_def
    FROM pg_trigger t
    JOIN pg_class c ON c.oid = t.tgrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
      AND c.relname = 'audit_logs'
      AND t.tgname = 'trg_audit_logs_append_only'
      AND NOT t.tgisinternal;

    IF v_trg_fn_oid IS NULL THEN
        RAISE EXCEPTION 'ABORT: Required trigger trg_audit_logs_append_only is missing on public.audit_logs';
    END IF;
    IF v_trg_fn_oid <> v_fn_oid THEN
        RAISE EXCEPTION 'ABORT: Trigger trg_audit_logs_append_only does not invoke public.prevent_audit_log_mutation()';
    END IF;
    IF v_trg_enabled NOT IN ('O', 'A') THEN
        RAISE EXCEPTION 'ABORT: Trigger trg_audit_logs_append_only is not enabled (tgenabled = %)', v_trg_enabled;
    END IF;
    IF v_trg_def NOT ILIKE '%BEFORE%' OR v_trg_def NOT ILIKE '%UPDATE%' OR v_trg_def NOT ILIKE '%DELETE%' THEN
        RAISE EXCEPTION 'ABORT: Trigger trg_audit_logs_append_only has unexpected definition: %', v_trg_def;
    END IF;

    -- 5. Require public.register_analyst_user(VARCHAR, VARCHAR, VARCHAR) with exact definition, search_path & owner
    SELECT p.oid, p.prosecdef, pg_get_function_result(p.oid), pg_get_userbyid(p.proowner), p.proconfig
    INTO v_fn_oid, v_secdef, v_ret, v_owner, v_proconfig
    FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'public'
      AND p.proname = 'register_analyst_user'
      AND pg_get_function_identity_arguments(p.oid) = 'p_email character varying, p_full_name character varying, p_password_hash character varying';

    IF v_fn_oid IS NULL THEN
        RAISE EXCEPTION 'ABORT: Required function public.register_analyst_user(VARCHAR, VARCHAR, VARCHAR) is missing';
    END IF;
    IF NOT v_secdef OR v_ret <> 'bigint' THEN
        RAISE EXCEPTION 'ABORT: public.register_analyst_user must be SECURITY DEFINER returning bigint (secdef=%, ret=%)', v_secdef, v_ret;
    END IF;
    IF v_proconfig IS NULL OR NOT (v_proconfig @> ARRAY['search_path=public, pg_temp']) THEN
        RAISE EXCEPTION 'ABORT: public.register_analyst_user must set search_path = public, pg_temp (proconfig=%)', v_proconfig;
    END IF;
    IF v_owner NOT IN ('devicewatch_admin', 'devicewatch_user') THEN
        RAISE EXCEPTION 'ABORT: public.register_analyst_user has unexpected owner "%"', v_owner;
    END IF;

    -- 6. Verify ownership of database, public schema, all 14 tables, 14 sequences, and both security functions
    SELECT string_agg(obj, ', ' ORDER BY obj)
    INTO v_bad_owners
    FROM (
        SELECT 'database:' || d.datname || '=' || r.rolname AS obj
        FROM pg_database d
        JOIN pg_roles r ON r.oid = d.datdba
        WHERE d.datname = 'devicewatch'
          AND r.rolname NOT IN ('devicewatch_admin', 'devicewatch_user')

        UNION ALL

        SELECT 'schema:' || n.nspname || '=' || r.rolname
        FROM pg_namespace n
        JOIN pg_roles r ON r.oid = n.nspowner
        WHERE n.nspname = 'public'
          AND r.rolname NOT IN ('devicewatch_admin', 'devicewatch_user', 'pg_database_owner')

        UNION ALL

        SELECT 'relation:' || c.relname || '=' || r.rolname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_roles r ON r.oid = c.relowner
        WHERE n.nspname = 'public'
          AND r.rolname NOT IN ('devicewatch_admin', 'devicewatch_user')
          AND (c.relname = ANY (v_expected_tables) OR c.relname = ANY (v_expected_seqs))

        UNION ALL

        SELECT 'function:' || p.proname || '=' || r.rolname
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        JOIN pg_roles r ON r.oid = p.proowner
        WHERE n.nspname = 'public'
          AND r.rolname NOT IN ('devicewatch_admin', 'devicewatch_user')
          AND p.proname IN ('prevent_audit_log_mutation', 'register_analyst_user')
    ) bad_objects;

    IF v_bad_owners IS NOT NULL THEN
        RAISE EXCEPTION 'ABORT: Protected object(s) not owned by admin/bootstrap role: %', v_bad_owners;
    END IF;
END
$$;

-- -----------------------------------------------------------------------------
-- 2. Database & schema privileges (revoke broad PUBLIC and prior app defaults)
-- -----------------------------------------------------------------------------
REVOKE ALL PRIVILEGES ON DATABASE devicewatch FROM PUBLIC;
REVOKE ALL PRIVILEGES ON DATABASE devicewatch FROM devicewatch_app;
GRANT CONNECT ON DATABASE devicewatch TO devicewatch_app;

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM devicewatch_app;
REVOKE ALL ON SCHEMA public FROM devicewatch_app;
GRANT USAGE ON SCHEMA public TO devicewatch_app;

-- -----------------------------------------------------------------------------
-- 3. Explicit per-table least-privilege grants
--    All 14 tables were already verified to exist in preflight above — no silent
--    IF EXISTS skipping. Revoke prior privileges from PUBLIC and devicewatch_app
--    before re-granting cleanly.
-- -----------------------------------------------------------------------------
REVOKE ALL PRIVILEGES ON TABLE
    public.devices,
    public.roles,
    public.failure_modes,
    public.raw_fda_records,
    public.pipeline_runs,
    public.adverse_events,
    public.adverse_event_devices,
    public.event_narratives,
    public.recalls,
    public.users,
    public.event_classifications,
    public.document_embeddings,
    public.briefings,
    public.audit_logs
FROM PUBLIC, devicewatch_app;

-- 3A. Reference catalog tables (seeded/maintained by admin ONLY -> read-only)
GRANT SELECT ON TABLE
    public.devices,
    public.roles,
    public.failure_modes
TO devicewatch_app;

-- 3B. Immutable append-only tables (raw Bronze archive, deduplicated narratives, audit trail)
GRANT SELECT, INSERT ON TABLE
    public.raw_fda_records,
    public.event_narratives,
    public.audit_logs
TO devicewatch_app;

-- Belt-and-suspenders explicit revocation on `audit_logs`
REVOKE UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON TABLE public.audit_logs FROM devicewatch_app;

-- 3C. Mutable operational tables (no DELETE granted; explicit column-level limits on sensitive tables)
GRANT SELECT, INSERT, UPDATE ON TABLE
    public.pipeline_runs,
    public.adverse_events,
    public.recalls
TO devicewatch_app;

-- `users`: prevent runtime role from inserting arbitrary `role_id` values or
-- escalating `role_id` / toggling `is_active` directly via UPDATE.
GRANT SELECT ON TABLE public.users TO devicewatch_app;
GRANT UPDATE (full_name, password_hash, last_login_at, updated_at)
    ON TABLE public.users TO devicewatch_app;

REVOKE ALL ON FUNCTION public.register_analyst_user(VARCHAR, VARCHAR, VARCHAR) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.register_analyst_user(VARCHAR, VARCHAR, VARCHAR) TO devicewatch_app;

-- `event_classifications`: protect original AI prediction fields from modification;
-- allow UPDATE only on human-review metadata (all-or-none enforced by chk_clf_review_all_or_none).
GRANT SELECT, INSERT ON TABLE public.event_classifications TO devicewatch_app;
GRANT UPDATE (human_reviewed_mode_id, reviewed_by_user_id, reviewed_at)
    ON TABLE public.event_classifications TO devicewatch_app;

-- `briefings`: protect immutable provenance columns (`created_by_user_id`, `generated_by_agent`,
-- `agent_model_version`, `created_at`). Role-specific approval/publish authorization is enforced
-- in FastAPI RBAC + briefing state machine, backed by DB CHECK constraints.
GRANT SELECT, INSERT ON TABLE public.briefings TO devicewatch_app;
GRANT UPDATE (
    title,
    product_code,
    analysis_window_start,
    analysis_window_end,
    summary_markdown,
    source_citations,
    status,
    reviewed_by_user_id,
    review_notes,
    reviewed_at,
    published_at,
    updated_at
) ON TABLE public.briefings TO devicewatch_app;

-- 3D. Replaceable child/derived tables (DELETE needed only to replace entries cleanly on re-sync)
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    public.adverse_event_devices,
    public.document_embeddings
TO devicewatch_app;

-- -----------------------------------------------------------------------------
-- 4. Explicit sequence grants (all 14 sequences already verified in preflight above)
--    Omitted intentionally: devices_id_seq, roles_id_seq, failure_modes_id_seq
--    (admin-seeded read-only tables) AND users_id_seq (handled inside SECURITY
--    DEFINER function public.register_analyst_user).
-- -----------------------------------------------------------------------------
REVOKE ALL PRIVILEGES ON SEQUENCE
    public.devices_id_seq,
    public.roles_id_seq,
    public.failure_modes_id_seq,
    public.raw_fda_records_id_seq,
    public.pipeline_runs_id_seq,
    public.adverse_events_id_seq,
    public.adverse_event_devices_id_seq,
    public.event_narratives_id_seq,
    public.recalls_id_seq,
    public.users_id_seq,
    public.event_classifications_id_seq,
    public.document_embeddings_id_seq,
    public.briefings_id_seq,
    public.audit_logs_id_seq
FROM PUBLIC, devicewatch_app;

-- Grant USAGE, SELECT only on the 10 sequences required by direct INSERT-enabled tables
GRANT USAGE, SELECT ON SEQUENCE
    public.raw_fda_records_id_seq,
    public.pipeline_runs_id_seq,
    public.adverse_events_id_seq,
    public.adverse_event_devices_id_seq,
    public.event_narratives_id_seq,
    public.recalls_id_seq,
    public.event_classifications_id_seq,
    public.document_embeddings_id_seq,
    public.briefings_id_seq,
    public.audit_logs_id_seq
TO devicewatch_app;

-- Note on future tables & sequences:
--   We intentionally do NOT use `ALTER DEFAULT PRIVILEGES ... ALL`.
--   Each future Alembic migration must explicitly grant the minimum required
--   table and sequence privileges to `devicewatch_app`.
