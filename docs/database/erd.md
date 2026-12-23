# Entity-Relationship Diagram (ERD)

> **Phase:** 2 — System Design & Architecture  
> **Related Docs:** [database_schema.md](database_schema.md) · [schema.sql](schema.sql) · [indexing_strategy.md](indexing_strategy.md)

This Mermaid `erDiagram` visualizes every table, primary key (`PK`), foreign key (`FK`), unique key (`UK`), and relationship cardinality in DeviceWatch.

```mermaid
erDiagram
    DEVICES {
        serial id PK
        varchar product_code UK
        varchar device_name
        varchar medical_specialty
        varchar device_class
        boolean is_active
    }

    PIPELINE_RUNS {
        bigserial id PK
        varchar source_api
        varchar product_code FK
        date window_start
        date window_end
        varchar status
        int records_fetched
        int records_loaded
        int records_quarantined
    }

    ADVERSE_EVENTS {
        bigserial id PK
        varchar mdr_report_key UK
        varchar report_number
        varchar primary_product_code FK
        date date_received
        date date_of_event
        varchar event_type
        varchar manufacturer_name
        char record_hash
        bigint ingestion_run_id FK
    }

    ADVERSE_EVENT_DEVICES {
        bigserial id PK
        bigint adverse_event_id FK
        int device_sequence
        varchar product_code
        varchar brand_name
        varchar generic_name
        varchar manufacturer_name
        varchar udi_di
    }

    EVENT_NARRATIVES {
        bigserial id PK
        bigint adverse_event_id FK
        varchar text_type_code
        text narrative_text
        char text_hash
    }

    RECALLS {
        bigserial id PK
        varchar cfres_id UK
        varchar product_res_number
        varchar product_code FK
        date event_date_initiated
        date event_date_terminated
        varchar recall_status
        varchar recalling_firm
        text reason_for_recall
        char record_hash
        bigint ingestion_run_id FK
    }

    FAILURE_MODES {
        serial id PK
        varchar code UK
        varchar name UK
        text description
        boolean is_active
    }

    EVENT_CLASSIFICATIONS {
        bigserial id PK
        bigint adverse_event_id FK
        int failure_mode_id FK
        numeric confidence_score
        varchar classification_method
        varchar model_or_ruleset_version
        int human_reviewed_mode_id FK
        bigint reviewed_by_user_id FK
        timestamptz classified_at
    }

    DOCUMENT_EMBEDDINGS {
        bigserial id PK
        varchar source_type
        varchar source_record_id
        varchar product_code FK
        date event_date
        int chunk_index
        text content_text
        vector embedding
        varchar embedding_model
        jsonb metadata
    }

    ROLES {
        serial id PK
        varchar name UK
        text description
    }

    USERS {
        bigserial id PK
        varchar email UK
        varchar full_name
        varchar password_hash
        int role_id FK
        boolean is_active
    }

    BRIEFINGS {
        bigserial id PK
        varchar title
        varchar product_code FK
        text summary_markdown
        jsonb source_citations
        varchar status
        boolean generated_by_agent
        bigint created_by_user_id FK
        bigint reviewed_by_user_id FK
        timestamptz reviewed_at
        timestamptz published_at
    }

    AUDIT_LOGS {
        bigserial id PK
        bigint user_id FK
        varchar action
        varchar entity_type
        varchar entity_id
        varchar ip_address
        jsonb details
        timestamptz created_at
    }

    DEVICES ||--o{ PIPELINE_RUNS : "tracks"
    DEVICES ||--o{ ADVERSE_EVENTS : "categorizes"
    DEVICES ||--o{ RECALLS : "categorizes"
    DEVICES ||--o{ DOCUMENT_EMBEDDINGS : "tags"
    DEVICES ||--o{ BRIEFINGS : "focuses_on"

    PIPELINE_RUNS ||--o{ ADVERSE_EVENTS : "loads"
    PIPELINE_RUNS ||--o{ RECALLS : "loads"

    ADVERSE_EVENTS ||--o{ ADVERSE_EVENT_DEVICES : "contains"
    ADVERSE_EVENTS ||--o{ EVENT_NARRATIVES : "contains"
    ADVERSE_EVENTS ||--o{ EVENT_CLASSIFICATIONS : "classified_as"

    FAILURE_MODES ||--o{ EVENT_CLASSIFICATIONS : "predicted_mode"
    FAILURE_MODES ||--o{ EVENT_CLASSIFICATIONS : "human_reviewed_mode"

    ROLES ||--o{ USERS : "assigned_to"
    USERS ||--o{ BRIEFINGS : "creates"
    USERS ||--o{ BRIEFINGS : "reviews"
    USERS ||--o{ EVENT_CLASSIFICATIONS : "reviews_label"
    USERS ||--o{ AUDIT_LOGS : "triggers"
```

## Notes on Reading This Diagram

- **`||--o{`** means "one-to-zero-or-more" (e.g., one `ADVERSE_EVENTS` record can have zero, one, or many `EVENT_NARRATIVES`).
- `DOCUMENT_EMBEDDINGS` intentionally references `source_record_id` (`mdr_report_key` or `cfres_id`) polymorphically alongside `source_type` so a single vector table serves both adverse-event narratives and recall reasons.
- `BRIEFINGS` has two relationships to `USERS`: the **author/requester** (`created_by_user_id`) and the **human approver** (`reviewed_by_user_id`), enforcing separation of duties.
