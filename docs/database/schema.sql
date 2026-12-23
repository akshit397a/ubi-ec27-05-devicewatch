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
        CHECK (window_end >= window_start)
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
        UNIQUE (adverse_event_id, device_sequence)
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
        UNIQUE (adverse_event_id, text_type_code, text_hash)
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
        CHECK (classification_method IN ('rule', 'llm', 'hybrid'))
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
    user_id      BIGINT REFERENCES users(id) ON DELETE SET NULL,
    action       VARCHAR(100) NOT NULL,
    entity_type  VARCHAR(50),
    entity_id    VARCHAR(64),
    ip_address   VARCHAR(45),
    details      JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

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

-- Pipeline Runs
CREATE INDEX IF NOT EXISTS idx_pipeline_runs_lookup
    ON pipeline_runs (source_api, product_code, window_end DESC);

-- Document Embeddings (metadata + pgvector HNSW cosine index)
CREATE INDEX IF NOT EXISTS idx_embeddings_code_date
    ON document_embeddings (product_code, event_date DESC);
CREATE INDEX IF NOT EXISTS idx_embeddings_source
    ON document_embeddings (source_type, source_record_id);
CREATE INDEX IF NOT EXISTS idx_embeddings_metadata_gin
    ON document_embeddings USING gin (metadata);
CREATE INDEX IF NOT EXISTS idx_embeddings_hnsw_cosine
    ON document_embeddings USING hnsw (embedding vector_cosine_ops);
