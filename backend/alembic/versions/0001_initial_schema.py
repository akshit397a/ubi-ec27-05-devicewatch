"""Initial DeviceWatch PostgreSQL 16 + pgvector schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-29

Single source of truth: executes `docs/database/schema.sql` directly inside
the Alembic migration transaction so there is no competing schema definition.

NOTE on downgrade():
  Downgrade drops all 14 tables and both security functions in reverse
  dependency order. This is a DESTRUCTIVE operation and is provided solely
  for isolated test-database rollback — never run against populated data.
"""

from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _resolve_schema_sql() -> Path:
    """Locate docs/database/schema.sql both on host and inside container."""
    candidates = [
        Path(__file__).resolve().parents[3] / "docs" / "database" / "schema.sql",
        Path("/app/docs/database/schema.sql"),
    ]
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError("Could not locate docs/database/schema.sql")


def upgrade() -> None:
    ddl = _resolve_schema_sql().read_text(encoding="utf-8")
    op.execute(ddl)


def downgrade() -> None:
    # Irreversible data loss if tables are populated; provided for isolated test DBs only.
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_append_only ON public.audit_logs;")
    op.execute("DROP FUNCTION IF EXISTS public.prevent_audit_log_mutation();")
    op.execute(
        "DROP FUNCTION IF EXISTS public.register_analyst_user(VARCHAR, VARCHAR, VARCHAR);"
    )
    for table in (
        "audit_logs",
        "briefings",
        "document_embeddings",
        "event_classifications",
        "users",
        "roles",
        "failure_modes",
        "recalls",
        "event_narratives",
        "adverse_event_devices",
        "adverse_events",
        "raw_fda_records",
        "pipeline_runs",
        "devices",
    ):
        op.execute(f"DROP TABLE IF EXISTS public.{table};")
