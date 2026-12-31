"""Least-privilege PostgreSQL persistence for the Phase 5 ingestion pipeline.

Uses ONLY parameterized SQLAlchemy Core statements compatible with the
`devicewatch_app` role grants documented in `docs/database/role_permission_matrix.md`:
  - `devices`: SELECT
  - `pipeline_runs`: SELECT, INSERT, UPDATE
  - `raw_fda_records`: SELECT, INSERT (append-only; ON CONFLICT DO NOTHING)
  - `recalls`: SELECT, INSERT, UPDATE (COALESCE + record_hash guard)
  - `adverse_events`: SELECT, INSERT, UPDATE (COALESCE + record_hash guard)
  - `adverse_event_devices`: SELECT, INSERT, UPDATE, DELETE (clean replace on change)
  - `event_narratives`: SELECT, INSERT (append-only; ON CONFLICT DO NOTHING)
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.pipeline.transformers import AdverseEventSilver, BronzeRecord, RecallSilver


def load_tracked_product_codes(session: Session) -> list[str]:
    rows = session.execute(
        text("SELECT product_code FROM public.devices WHERE is_active = TRUE ORDER BY product_code")
    ).scalars()
    return list(rows)


def create_pipeline_run(
    session: Session,
    source_api: str,
    product_code: str,
    window_start: date,
    window_end: date,
) -> int:
    run_id = session.execute(
        text(
            """
            INSERT INTO public.pipeline_runs (
                source_api, product_code, window_start, window_end, status, started_at
            ) VALUES (
                :source_api, :product_code, :window_start, :window_end, 'running', :started_at
            )
            RETURNING id
            """
        ),
        {
            "source_api": source_api,
            "product_code": product_code,
            "window_start": window_start,
            "window_end": window_end,
            "started_at": datetime.now(UTC),
        },
    ).scalar_one()
    return int(run_id)


def update_pipeline_run(
    session: Session,
    run_id: int,
    status: str,
    records_fetched: int,
    records_loaded: int,
    records_quarantined: int,
    error_message: str | None = None,
    completed: bool = True,
) -> None:
    session.execute(
        text(
            """
            UPDATE public.pipeline_runs
            SET status = :status,
                records_fetched = :records_fetched,
                records_loaded = :records_loaded,
                records_quarantined = :records_quarantined,
                error_message = :error_message,
                completed_at = CASE WHEN :completed THEN :now_ts ELSE completed_at END
            WHERE id = :run_id
            """
        ),
        {
            "run_id": run_id,
            "status": status,
            "records_fetched": max(0, records_fetched),
            "records_loaded": max(0, records_loaded),
            "records_quarantined": max(0, records_quarantined),
            "error_message": error_message,
            "completed": completed,
            "now_ts": datetime.now(UTC),
        },
    )


def get_pipeline_run(session: Session, run_id: int) -> dict[str, Any] | None:
    row = (
        session.execute(
            text(
                """
            SELECT id, source_api, product_code, window_start, window_end, status,
                   records_fetched, records_loaded, records_quarantined, error_message,
                   started_at, completed_at
            FROM public.pipeline_runs
            WHERE id = :run_id
            """
            ),
            {"run_id": run_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def get_latest_completed_window_end(
    session: Session,
    source_api: str,
    product_code: str,
) -> date | None:
    return session.execute(
        text(
            """
            SELECT MAX(window_end)
            FROM public.pipeline_runs
            WHERE source_api = :source_api
              AND product_code = :product_code
              AND status = 'completed'
            """
        ),
        {"source_api": source_api, "product_code": product_code},
    ).scalar()


def list_incomplete_runs(
    session: Session,
    source_api: str | None = None,
    product_code: str | None = None,
) -> list[dict[str, Any]]:
    clauses = ["status IN ('failed', 'partial_success', 'running')"]
    params: dict[str, Any] = {}
    if source_api:
        clauses.append("source_api = :source_api")
        params["source_api"] = source_api
    if product_code:
        clauses.append("product_code = :product_code")
        params["product_code"] = product_code.upper()
    where_sql = " AND ".join(clauses)
    rows = (
        session.execute(
            text(
                f"""
            SELECT id, source_api, product_code, window_start, window_end, status,
                   records_fetched, records_loaded, records_quarantined, error_message,
                   started_at, completed_at
            FROM public.pipeline_runs
            WHERE {where_sql}
            ORDER BY id ASC
            """
            ),
            params,
        )
        .mappings()
        .all()
    )
    return [dict(r) for r in rows]


def insert_raw_fda_record(session: Session, record: BronzeRecord, run_id: int) -> bool:
    """Append a Bronze raw JSON payload; returns True if newly inserted, False if duplicate."""
    row_id = session.execute(
        text(
            """
            INSERT INTO public.raw_fda_records (
                source_api, source_record_id, product_code, payload, payload_hash, ingestion_run_id
            ) VALUES (
                :source_api, :source_record_id, :product_code, CAST(:payload AS jsonb),
                :payload_hash, :ingestion_run_id
            )
            ON CONFLICT (source_api, source_record_id, payload_hash) DO NOTHING
            RETURNING id
            """
        ),
        {
            "source_api": record.source_api,
            "source_record_id": record.source_record_id,
            "product_code": record.product_code,
            "payload": json.dumps(record.payload, ensure_ascii=False, default=str),
            "payload_hash": record.payload_hash,
            "ingestion_run_id": run_id,
        },
    ).scalar()
    return row_id is not None


def upsert_recall(session: Session, record: RecallSilver, run_id: int) -> str:
    """Upsert a Silver recall record.

    Returns one of: 'inserted', 'updated', 'skipped'.
    Never overwrites existing non-null fields with NULL, and skips unchanged hashes.
    """
    existing = session.execute(
        text("SELECT id, record_hash FROM public.recalls WHERE cfres_id = :cfres_id"),
        {"cfres_id": record.cfres_id},
    ).first()

    if existing is not None and existing.record_hash == record.record_hash:
        return "skipped"

    session.execute(
        text(
            """
            INSERT INTO public.recalls (
                cfres_id, product_res_number, product_code, event_date_initiated,
                event_date_terminated, recall_status, recalling_firm, product_description,
                reason_for_recall, source_file, record_hash, ingestion_run_id, updated_at
            ) VALUES (
                :cfres_id, :product_res_number, :product_code, :event_date_initiated,
                :event_date_terminated, :recall_status, :recalling_firm, :product_description,
                :reason_for_recall, :source_file, :record_hash, :ingestion_run_id, :now_ts
            )
            ON CONFLICT (cfres_id) DO UPDATE SET
                product_res_number = COALESCE(
                    EXCLUDED.product_res_number, recalls.product_res_number
                ),
                product_code = EXCLUDED.product_code,
                event_date_initiated = EXCLUDED.event_date_initiated,
                event_date_terminated = COALESCE(
                    EXCLUDED.event_date_terminated, recalls.event_date_terminated
                ),
                recall_status = COALESCE(
                    EXCLUDED.recall_status, recalls.recall_status
                ),
                recalling_firm = COALESCE(
                    EXCLUDED.recalling_firm, recalls.recalling_firm
                ),
                product_description = COALESCE(
                    EXCLUDED.product_description, recalls.product_description
                ),
                reason_for_recall = COALESCE(
                    EXCLUDED.reason_for_recall, recalls.reason_for_recall
                ),
                source_file = COALESCE(EXCLUDED.source_file, recalls.source_file),
                record_hash = EXCLUDED.record_hash,
                ingestion_run_id = EXCLUDED.ingestion_run_id,
                updated_at = EXCLUDED.updated_at
            WHERE recalls.record_hash IS DISTINCT FROM EXCLUDED.record_hash
            """
        ),
        {
            "cfres_id": record.cfres_id,
            "product_res_number": record.product_res_number,
            "product_code": record.product_code,
            "event_date_initiated": record.event_date_initiated,
            "event_date_terminated": record.event_date_terminated,
            "recall_status": record.recall_status,
            "recalling_firm": record.recalling_firm,
            "product_description": record.product_description,
            "reason_for_recall": record.reason_for_recall,
            "source_file": record.source_file,
            "record_hash": record.record_hash,
            "ingestion_run_id": run_id,
            "now_ts": datetime.now(UTC),
        },
    )
    return "inserted" if existing is None else "updated"


def try_acquire_run_lock(session: Session, run_id: int) -> bool:
    """Acquire a non-blocking PostgreSQL advisory lock for `run_id`.

    Works cleanly under least-privilege `devicewatch_app` (no admin grants needed).
    Uses a fixed namespace prefix so run locks never collide with other locks.
    """
    lock_key = 710_000_000 + int(run_id)
    return bool(
        session.execute(
            text("SELECT pg_try_advisory_lock(:key)"),
            {"key": lock_key},
        ).scalar()
    )


def release_run_lock(session: Session, run_id: int) -> None:
    """Release a previously acquired PostgreSQL advisory lock for `run_id`."""
    lock_key = 710_000_000 + int(run_id)
    session.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": lock_key})


def upsert_adverse_event(session: Session, record: AdverseEventSilver, run_id: int) -> str:
    """Upsert a Silver adverse event plus normalized devices & narratives.

    Returns one of: 'inserted', 'updated', 'skipped'.
    Handles the concurrent race where ON CONFLICT DO UPDATE ... WHERE produces
    no RETURNING row cleanly (returns 'skipped' instead of raising NoResultFound).
    """
    existing = session.execute(
        text("SELECT id, record_hash FROM public.adverse_events WHERE mdr_report_key = :k"),
        {"k": record.mdr_report_key},
    ).first()

    if existing is not None and existing.record_hash == record.record_hash:
        return "skipped"

    event_id = session.execute(
        text(
            """
            INSERT INTO public.adverse_events (
                mdr_report_key, report_number, primary_product_code, date_received,
                date_of_event, event_type, manufacturer_name, source_file,
                record_hash, ingestion_run_id, updated_at
            ) VALUES (
                :mdr_report_key, :report_number, :primary_product_code, :date_received,
                :date_of_event, :event_type, :manufacturer_name, :source_file,
                :record_hash, :ingestion_run_id, :now_ts
            )
            ON CONFLICT (mdr_report_key) DO UPDATE SET
                report_number = COALESCE(
                    EXCLUDED.report_number, adverse_events.report_number
                ),
                primary_product_code = EXCLUDED.primary_product_code,
                date_received = EXCLUDED.date_received,
                date_of_event = COALESCE(
                    EXCLUDED.date_of_event, adverse_events.date_of_event
                ),
                event_type = COALESCE(EXCLUDED.event_type, adverse_events.event_type),
                manufacturer_name = COALESCE(
                    EXCLUDED.manufacturer_name, adverse_events.manufacturer_name
                ),
                source_file = COALESCE(
                    EXCLUDED.source_file, adverse_events.source_file
                ),
                record_hash = EXCLUDED.record_hash,
                ingestion_run_id = EXCLUDED.ingestion_run_id,
                updated_at = EXCLUDED.updated_at
            WHERE adverse_events.record_hash IS DISTINCT FROM EXCLUDED.record_hash
            RETURNING id
            """
        ),
        {
            "mdr_report_key": record.mdr_report_key,
            "report_number": record.report_number,
            "primary_product_code": record.primary_product_code,
            "date_received": record.date_received,
            "date_of_event": record.date_of_event,
            "event_type": record.event_type,
            "manufacturer_name": record.manufacturer_name,
            "source_file": record.source_file,
            "record_hash": record.record_hash,
            "ingestion_run_id": run_id,
            "now_ts": datetime.now(UTC),
        },
    ).scalar()

    # Concurrent worker already committed the same record_hash -> legitimate no-row RETURNING
    if event_id is None:
        return "skipped"

    # Replace child device[] rows cleanly inside the same transaction
    session.execute(
        text("DELETE FROM public.adverse_event_devices WHERE adverse_event_id = :eid"),
        {"eid": event_id},
    )
    for dev in record.devices:
        session.execute(
            text(
                """
                INSERT INTO public.adverse_event_devices (
                    adverse_event_id, device_sequence, product_code, brand_name,
                    generic_name, manufacturer_name, model_number, udi_di
                ) VALUES (
                    :eid, :seq, :product_code, :brand_name,
                    :generic_name, :manufacturer_name, :model_number, :udi_di
                )
                """
            ),
            {
                "eid": event_id,
                "seq": dev.device_sequence,
                "product_code": dev.product_code,
                "brand_name": dev.brand_name,
                "generic_name": dev.generic_name,
                "manufacturer_name": dev.manufacturer_name,
                "model_number": dev.model_number,
                "udi_di": dev.udi_di,
            },
        )

    # Append-only deduplicated narratives (ON CONFLICT DO NOTHING)
    for nar in record.narratives:
        session.execute(
            text(
                """
                INSERT INTO public.event_narratives (
                    adverse_event_id, text_type_code, narrative_text, text_hash
                ) VALUES (
                    :eid, :text_type_code, :narrative_text, :text_hash
                )
                ON CONFLICT (adverse_event_id, text_type_code, text_hash) DO NOTHING
                """
            ),
            {
                "eid": event_id,
                "text_type_code": nar.text_type_code,
                "narrative_text": nar.narrative_text,
                "text_hash": nar.text_hash,
            },
        )

    return "inserted" if existing is None else "updated"
