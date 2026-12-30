# Live PostgreSQL Role Permission Matrix (`devicewatch_app`)

> **Verified From:** `information_schema.role_table_grants`, `role_column_grants`, `role_usage_grants`, and `routine_privileges` on PostgreSQL `16.16` (2026-12-29)

## Table & Column Grants (`devicewatch_app`)

| Table | Table-Level Grants | Column-Level `UPDATE` Grants | Sequence Granted (`USAGE`) |
|---|---|---|---|
| `devices` | `SELECT` | — | *(none)* |
| `roles` | `SELECT` | — | *(none)* |
| `failure_modes` | `SELECT` | — | *(none)* |
| `raw_fda_records` | `SELECT, INSERT` | — | `raw_fda_records_id_seq` |
| `event_narratives` | `SELECT, INSERT` | — | `event_narratives_id_seq` |
| `audit_logs` | `SELECT, INSERT` | — | `audit_logs_id_seq` |
| `pipeline_runs` | `SELECT, INSERT, UPDATE` | *(all)* | `pipeline_runs_id_seq` |
| `adverse_events` | `SELECT, INSERT, UPDATE` | *(all)* | `adverse_events_id_seq` |
| `recalls` | `SELECT, INSERT, UPDATE` | *(all)* | `recalls_id_seq` |
| `users` | `SELECT` | `full_name`, `last_login_at`, `password_hash`, `updated_at` | *(none)* |
| `event_classifications` | `SELECT, INSERT` | `human_reviewed_mode_id`, `reviewed_at`, `reviewed_by_user_id` | `event_classifications_id_seq` |
| `briefings` | `SELECT, INSERT` | `analysis_window_end`, `analysis_window_start`, `product_code`, `published_at`, `review_notes`, `reviewed_at`, `reviewed_by_user_id`, `source_citations`, `status`, `summary_markdown`, `title`, `updated_at` | `briefings_id_seq` |
| `adverse_event_devices` | `SELECT, INSERT, UPDATE, DELETE` | *(all)* | `adverse_event_devices_id_seq` |
| `document_embeddings` | `SELECT, INSERT, UPDATE, DELETE` | *(all)* | `document_embeddings_id_seq` |

- **Total explicit sequence grants:** `10`
- **Function `EXECUTE` grants:** `public.register_analyst_user` → `devicewatch_app`, `devicewatch_user` (**not `PUBLIC`**); `public.prevent_audit_log_mutation` → `devicewatch_user` only (**not `PUBLIC`, not `devicewatch_app`**).
- **Inherited roles for `devicewatch_app`:** `0`.
