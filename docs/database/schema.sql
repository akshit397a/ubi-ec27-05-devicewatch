-- =============================================================================
-- DeviceWatch — Medical Device Surveillance Intelligence Platform
-- Phase 2 Database Schema Blueprint (PostgreSQL 16 + pgvector)
--
-- NOTE: Design artifact only. Do NOT run destructively in Phase 2.
--       Apply via Alembic migrations / Docker init script in Phase 4.
-- =============================================================================

-- Required extensions
CREATE EXTENSION IF NOT EXISTS vector;

-- -----------------------------------------------------------------------------
-- 1. devices — Reference catalog of tracked FDA product codes
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS devices (
    id                 SERIAL PRIMARY KEY,
    product_code       VARCHAR(10) NOT NULL UNIQUE,
    device_name        VARCHAR(255),
    medical_specialty  VARCHAR(120),
    device_class       VARCHAR(10),
    is_active          BOOLEAN NOT NULL DEFAULT TRUE,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_devices_product_code_upper
        CHECK (product_code = UPPER(product_code))
);

-- -----------------------------------------------------------------------------
-- 2. pipeline_runs — Lineage & incremental ingestion tracking
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pipeline_runs (
    id                   BIGSERIAL PRIMARY KEY,
    source_api           VARCHAR(30) NOT NULL,
    product_code         VARCHAR(10) REFERENCES devices(product_code),
    window_start         DATE NOT NULL,
    window_end           DATE NOT NULL,
    status               VARCHAR(20) NOT NULL,
    records_fetched      INTEGER NOT NULL DEFAULT 0,
    records_loaded       INTEGER NOT NULL DEFAULT 0,
    records_quarantined  INTEGER NOT NULL DEFAULT 0,
    error_message        TEXT,
    started_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at         TIMESTAMPTZ,
    CONSTRAINT chk_pipeline_source_api
        CHECK (source_api IN ('recall', 'event')),
    CONSTRAINT chk_pipeline_status
        CHECK (status IN ('running', 'completed', 'partial_success', 'failed')),
    CONSTRAINT chk_pipeline_window
        CHECK (window_end >= window_start),
    CONSTRAINT chk_pipeline_records_non_negative
        CHECK (
            records_fetched >= 0
            AND records_loaded >= 0
            AND records_quarantined >= 0
        )
);

-- -----------------------------------------------------------------------------
-- 2b. raw_fda_records — Bronze layer raw openFDA JSON payloads
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS raw_fda_records (
    id                BIGSERIAL PRIMARY KEY,
    source_api        VARCHAR(30) NOT NULL,
    source_record_id  VARCHAR(64) NOT NULL,
    product_code      VARCHAR(10) REFERENCES devices(product_code),
    payload           JSONB NOT NULL,
    payload_hash      CHAR(64) NOT NULL,
    ingestion_run_id  BIGINT REFERENCES pipeline_runs(id),
    fetched_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_raw_source_api
        CHECK (source_api IN ('recall', 'event')),
    CONSTRAINT chk_raw_product_code_upper
        CHECK (product_code IS NULL OR product_code = UPPER(product_code)),
    CONSTRAINT uq_raw_fda_record_hash
        UNIQUE (source_api, source_record_id, payload_hash)
);

-- -----------------------------------------------------------------------------
-- 3. adverse_events — One row per FDA Medical Device Report (MDR)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS adverse_events (
    id                    BIGSERIAL PRIMARY KEY,
    mdr_report_key        VARCHAR(64) NOT NULL UNIQUE,
    report_number         VARCHAR(64),
    primary_product_code  VARCHAR(10) NOT NULL REFERENCES devices(product_code),
    date_received         DATE NOT NULL,
    date_of_event         DATE,
    event_type            VARCHAR(100),
    manufacturer_name     VARCHAR(255),
    source_file           VARCHAR(500),
    record_hash           CHAR(64) NOT NULL,
    ingestion_run_id      BIGINT REFERENCES pipeline_runs(id),
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- -----------------------------------------------------------------------------
-- 4. adverse_event_devices — Normalized FDA device[] array entries
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS adverse_event_devices (
    id                 BIGSERIAL PRIMARY KEY,
    adverse_event_id   BIGINT NOT NULL REFERENCES adverse_events(id) ON DELETE CASCADE,
    device_sequence    INTEGER NOT NULL,
    product_code       VARCHAR(10),
    brand_name         VARCHAR(255),
    generic_name       VARCHAR(255),
    manufacturer_name  VARCHAR(255),
    model_number       VARCHAR(120),
    udi_di             VARCHAR(120),
    CONSTRAINT uq_event_device_seq
        UNIQUE (adverse_event_id, device_sequence),
    CONSTRAINT chk_ae_devices_seq_non_negative
        CHECK (device_sequence >= 0),
    CONSTRAINT chk_ae_devices_product_code_upper
        CHECK (product_code IS NULL OR product_code = UPPER(product_code))
);

-- -----------------------------------------------------------------------------
-- 5. event_narratives — Normalized FDA mdr_text[] entries
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS event_narratives (
    id                BIGSERIAL PRIMARY KEY,
    adverse_event_id  BIGINT NOT NULL REFERENCES adverse_events(id) ON DELETE CASCADE,
    text_type_code    VARCHAR(100),
    narrative_text    TEXT NOT NULL,
    text_hash         CHAR(64) NOT NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_event_narrative_hash
        UNIQUE NULLS NOT DISTINCT (adverse_event_id, text_type_code, text_hash)
);

-- -----------------------------------------------------------------------------
-- 6. recalls — FDA Device Recall records
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recalls (
    id                     BIGSERIAL PRIMARY KEY,
    cfres_id               VARCHAR(64) NOT NULL UNIQUE,
    product_res_number     VARCHAR(64),
    product_code           VARCHAR(10) NOT NULL REFERENCES devices(product_code),
    event_date_initiated   DATE NOT NULL,
    event_date_terminated  DATE,
    recall_status          VARCHAR(100),
    recalling_firm         VARCHAR(255),
    product_description    TEXT,
    reason_for_recall      TEXT,
    source_file            VARCHAR(500),
    record_hash            CHAR(64) NOT NULL,
    ingestion_run_id       BIGINT REFERENCES pipeline_runs(id),
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- -----------------------------------------------------------------------------
-- 7. failure_modes — Controlled taxonomy of failure modes
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS failure_modes (
    id           SERIAL PRIMARY KEY,
    code         VARCHAR(50) NOT NULL UNIQUE,
    name         VARCHAR(120) NOT NULL UNIQUE,
    description  TEXT NOT NULL,
    is_active    BOOLEAN NOT NULL DEFAULT TRUE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- -----------------------------------------------------------------------------
-- 8. roles — RBAC role definitions
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS roles (
    id           SERIAL PRIMARY KEY,
    name         VARCHAR(50) NOT NULL UNIQUE,
    description  TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_role_name
        CHECK (name IN ('analyst', 'reviewer', 'admin'))
);

-- -----------------------------------------------------------------------------
-- 9. users — Platform user accounts
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id             BIGSERIAL PRIMARY KEY,
    email          VARCHAR(255) NOT NULL UNIQUE,
    full_name      VARCHAR(150) NOT NULL,
    password_hash  VARCHAR(255) NOT NULL,
    role_id        INTEGER NOT NULL REFERENCES roles(id),
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    last_login_at  TIMESTAMPTZ,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Safe analyst-only user registration function (owned by admin/bootstrap role).
-- Prevents runtime role `devicewatch_app` from inserting arbitrary `role_id`
-- or `is_active` values during self-registration. Never logs/echoes passwords.
CREATE OR REPLACE FUNCTION public.register_analyst_user(
    p_email         VARCHAR(255),
    p_full_name     VARCHAR(150),
    p_password_hash VARCHAR(255)
)
RETURNS BIGINT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_email    VARCHAR(255);
    v_name     VARCHAR(150);
    v_role_id  INTEGER;
    v_user_id  BIGINT;
BEGIN
    v_email := pg_catalog.lower(pg_catalog.btrim(p_email));
    v_name  := pg_catalog.btrim(p_full_name);

    IF v_email IS NULL OR v_email = '' THEN
        RAISE EXCEPTION 'Email is required' USING ERRCODE = '22023';
    END IF;
    IF v_name IS NULL OR v_name = '' THEN
        RAISE EXCEPTION 'Full name is required' USING ERRCODE = '22023';
    END IF;
    IF p_password_hash IS NULL OR pg_catalog.btrim(p_password_hash) = '' THEN
        RAISE EXCEPTION 'Password hash is required' USING ERRCODE = '22023';
    END IF;

    SELECT r.id INTO v_role_id
    FROM public.roles AS r
    WHERE r.name = 'analyst';

    IF v_role_id IS NULL THEN
        RAISE EXCEPTION 'Required role "analyst" is not seeded in public.roles';
    END IF;

    BEGIN
        INSERT INTO public.users (email, full_name, password_hash, role_id, is_active)
        VALUES (v_email, v_name, p_password_hash, v_role_id, TRUE)
        RETURNING id INTO v_user_id;
    EXCEPTION
        WHEN unique_violation THEN
            -- Generic error message: never expose email details beyond conflict or any password data
            RAISE EXCEPTION 'Email address is already registered' USING ERRCODE = '23505';
    END;

    RETURN v_user_id;
END;
$$;

REVOKE ALL ON FUNCTION public.register_analyst_user(VARCHAR, VARCHAR, VARCHAR) FROM PUBLIC;

-- -----------------------------------------------------------------------------
-- 10. event_classifications — Rule-based, LLM-based & human-reviewed labels
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS event_classifications (
    id                        BIGSERIAL PRIMARY KEY,
    adverse_event_id          BIGINT NOT NULL REFERENCES adverse_events(id) ON DELETE CASCADE,
    failure_mode_id           INTEGER NOT NULL REFERENCES failure_modes(id),
    confidence_score          NUMERIC(5,4) NOT NULL,
    classification_method     VARCHAR(20) NOT NULL,
    model_or_ruleset_version  VARCHAR(100) NOT NULL,
    rationale                 TEXT,
    human_reviewed_mode_id    INTEGER REFERENCES failure_modes(id),
    reviewed_by_user_id       BIGINT REFERENCES users(id),
    reviewed_at               TIMESTAMPTZ,
    classified_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_classification_confidence
        CHECK (confidence_score >= 0.0000 AND confidence_score <= 1.0000),
    CONSTRAINT chk_classification_method
        CHECK (classification_method IN ('rule', 'llm', 'hybrid')),
    CONSTRAINT chk_clf_review_all_or_none
        CHECK (
            (human_reviewed_mode_id IS NULL AND reviewed_by_user_id IS NULL AND reviewed_at IS NULL)
            OR (human_reviewed_mode_id IS NOT NULL AND reviewed_by_user_id IS NOT NULL AND reviewed_at IS NOT NULL)
        )
);

-- -----------------------------------------------------------------------------
-- 11. document_embeddings — pgvector chunks for RAG semantic retrieval
--     Assumed model: all-MiniLM-L6-v2 (384 dimensions)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS document_embeddings (
    id                BIGSERIAL PRIMARY KEY,
    source_type       VARCHAR(30) NOT NULL,
    source_record_id  VARCHAR(64) NOT NULL,
    product_code      VARCHAR(10) NOT NULL REFERENCES devices(product_code),
    event_date        DATE,
    chunk_index       INTEGER NOT NULL,
    content_text      TEXT NOT NULL,
    text_hash         CHAR(64) NOT NULL,
    embedding         VECTOR(384) NOT NULL,
    embedding_model   VARCHAR(120) NOT NULL,
    metadata          JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_embedding_source_type
        CHECK (source_type IN ('adverse_event', 'recall')),
    CONSTRAINT chk_embeddings_chunk_non_negative
        CHECK (chunk_index >= 0),
    CONSTRAINT uq_embedding_chunk
        UNIQUE (source_type, source_record_id, chunk_index, embedding_model)
);

-- -----------------------------------------------------------------------------
-- 12. briefings — Agent-drafted briefings with mandatory human approval
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS briefings (
    id                     BIGSERIAL PRIMARY KEY,
    title                  VARCHAR(255) NOT NULL,
    product_code           VARCHAR(10) REFERENCES devices(product_code),
    analysis_window_start  DATE,
    analysis_window_end    DATE,
    summary_markdown       TEXT NOT NULL,
    source_citations       JSONB NOT NULL DEFAULT '[]'::jsonb,
    status                 VARCHAR(20) NOT NULL DEFAULT 'draft',
    generated_by_agent     BOOLEAN NOT NULL DEFAULT TRUE,
    agent_model_version    VARCHAR(100),
    created_by_user_id     BIGINT NOT NULL REFERENCES users(id),
    reviewed_by_user_id    BIGINT REFERENCES users(id),
    review_notes           TEXT,
    reviewed_at            TIMESTAMPTZ,
    published_at           TIMESTAMPTZ,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_briefing_status
        CHECK (status IN ('draft', 'pending_review', 'approved', 'rejected', 'published')),
    CONSTRAINT chk_briefing_window
        CHECK (
            analysis_window_start IS NULL
            OR analysis_window_end IS NULL
            OR analysis_window_end >= analysis_window_start
        ),
    CONSTRAINT chk_briefing_review_requires_actor
        CHECK (
            status NOT IN ('approved', 'rejected', 'published')
            OR (reviewed_by_user_id IS NOT NULL AND reviewed_at IS NOT NULL)
        ),
    CONSTRAINT chk_briefing_reject_requires_notes
        CHECK (
            status <> 'rejected'
            OR (review_notes IS NOT NULL AND LENGTH(TRIM(review_notes)) > 0)
        ),
    CONSTRAINT chk_briefing_publish_requires_review
        CHECK (
            status <> 'published'
            OR (reviewed_by_user_id IS NOT NULL AND reviewed_at IS NOT NULL AND published_at IS NOT NULL)
        )
);

-- -----------------------------------------------------------------------------
-- 13. audit_logs — Append-only trail of user, AI, approval & admin actions
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_logs (
    id           BIGSERIAL PRIMARY KEY,
    user_id      BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    action       VARCHAR(100) NOT NULL,
    entity_type  VARCHAR(50),
    entity_id    VARCHAR(64),
    ip_address   VARCHAR(45),
    details      JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Enforce append-only behavior on audit_logs at the database level.
-- Accountability policy:
--   - audit_logs.user_id uses ON DELETE RESTRICT to avoid conflicting with the
--     append-only trigger (ON DELETE SET NULL would attempt an internal UPDATE).
--   - User accounts must be soft-deleted (users.is_active = FALSE), never hard-deleted,
--     so audit_logs.user_id retains its original attribution.
--   - Application writers should also store actor_email / actor_role inside details JSONB.
-- Required runtime PostgreSQL privileges (apply in Phase 4 to the app DB role):
--   GRANT SELECT, INSERT ON audit_logs TO devicewatch_app;
--   GRANT USAGE, SELECT ON SEQUENCE audit_logs_id_seq TO devicewatch_app;
--   REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM devicewatch_app;
-- (Note: Triggers fire on UPDATE/DELETE, not TRUNCATE — REVOKE closes the TRUNCATE gap.)
CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = public, pg_temp
AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only; % operations are not permitted', TG_OP;
END;
$$;

REVOKE ALL ON FUNCTION public.prevent_audit_log_mutation() FROM PUBLIC;

DROP TRIGGER IF EXISTS trg_audit_logs_append_only ON audit_logs;
CREATE TRIGGER trg_audit_logs_append_only
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW
    EXECUTE FUNCTION prevent_audit_log_mutation();

-- =============================================================================
-- INDEXES (see docs/database/indexing_strategy.md for rationale)
-- =============================================================================

-- Adverse Events
CREATE INDEX IF NOT EXISTS idx_ae_product_date
    ON adverse_events (primary_product_code, date_received DESC);
CREATE INDEX IF NOT EXISTS idx_ae_date_received
    ON adverse_events (date_received DESC);
CREATE INDEX IF NOT EXISTS idx_ae_event_type
    ON adverse_events (event_type);
CREATE INDEX IF NOT EXISTS idx_ae_report_number
    ON adverse_events (report_number);

-- Child tables
CREATE INDEX IF NOT EXISTS idx_ae_devices_event
    ON adverse_event_devices (adverse_event_id);
CREATE INDEX IF NOT EXISTS idx_ae_devices_code
    ON adverse_event_devices (product_code);
CREATE INDEX IF NOT EXISTS idx_narratives_event
    ON event_narratives (adverse_event_id);

-- Recalls
CREATE INDEX IF NOT EXISTS idx_recalls_product_date
    ON recalls (product_code, event_date_initiated DESC);
CREATE INDEX IF NOT EXISTS idx_recalls_res_number
    ON recalls (product_res_number);
CREATE INDEX IF NOT EXISTS idx_recalls_status
    ON recalls (recall_status);

-- Classifications
CREATE INDEX IF NOT EXISTS idx_clf_event
    ON event_classifications (adverse_event_id);
CREATE INDEX IF NOT EXISTS idx_clf_mode_method
    ON event_classifications (failure_mode_id, classification_method);
CREATE INDEX IF NOT EXISTS idx_clf_human_reviewed
    ON event_classifications (human_reviewed_mode_id)
    WHERE human_reviewed_mode_id IS NOT NULL;

-- Briefings & Audit Logs
CREATE INDEX IF NOT EXISTS idx_briefings_status
    ON briefings (status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_briefings_product_code
    ON briefings (product_code);
CREATE INDEX IF NOT EXISTS idx_audit_action_created
    ON audit_logs (action, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_user_created
    ON audit_logs (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_entity
    ON audit_logs (entity_type, entity_id);

-- Pipeline Runs & Raw Bronze FDA Records
CREATE INDEX IF NOT EXISTS idx_pipeline_runs_lookup
    ON pipeline_runs (source_api, product_code, window_end DESC);
CREATE INDEX IF NOT EXISTS idx_raw_fda_product_fetched
    ON raw_fda_records (product_code, fetched_at DESC);
CREATE INDEX IF NOT EXISTS idx_raw_fda_run
    ON raw_fda_records (ingestion_run_id);
-- Note: A full GIN index on raw_fda_records.payload is intentionally omitted from
--       the default schema to avoid heavy write amplification and disk bloat during
--       380,989+ row ingestion. Add a targeted jsonb_path_ops GIN index only if
--       real JSONB containment queries require it (see indexing_strategy.md).

-- Document Embeddings (metadata + pgvector HNSW cosine index)
CREATE INDEX IF NOT EXISTS idx_embeddings_code_date
    ON document_embeddings (product_code, event_date DESC);
CREATE INDEX IF NOT EXISTS idx_embeddings_source
    ON document_embeddings (source_type, source_record_id);
CREATE INDEX IF NOT EXISTS idx_embeddings_metadata_gin
    ON document_embeddings USING gin (metadata);
CREATE INDEX IF NOT EXISTS idx_embeddings_hnsw_cosine
    ON document_embeddings USING hnsw (embedding vector_cosine_ops);
