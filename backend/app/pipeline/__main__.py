"""Developer CLI for DeviceWatch Phase 5 openFDA ingestion pipeline.

Usage examples (run from `backend/` with runtime `APP_DB_*` env configured):
    python -m app.pipeline ingest --source recalls --product-code FPA
    python -m app.pipeline ingest --source adverse_events --product-code FPA --max-records 10
    python -m app.pipeline ingest --source all --all-product-codes
    python -m app.pipeline resume --run-id 1
    python -m app.pipeline retry-failed --source recalls
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.database import get_runtime_engine
from app.core.logging import configure_logging
from app.pipeline.client import OpenFDAClient
from app.pipeline.orchestrator import (
    DEFAULT_END_DATE,
    DEFAULT_START_DATE,
    IngestionOrchestrator,
)


def _parse_date(value: str) -> date:
    return date.fromisoformat(value)


def _build_session_factory() -> sessionmaker[Session]:
    engine = get_runtime_engine()
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.pipeline", description="DeviceWatch openFDA ingestion CLI"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="Run openFDA Bronze/Silver ingestion")
    ingest.add_argument(
        "--source",
        choices=["recall", "recalls", "event", "events", "adverse_events", "all"],
        required=True,
    )
    target = ingest.add_mutually_exclusive_group(required=True)
    target.add_argument(
        "--product-code", type=str, help="Single tracked FDA product code (e.g., FPA)"
    )
    target.add_argument(
        "--all-product-codes", action="store_true", help="Ingest all active product codes"
    )
    ingest.add_argument("--start", type=_parse_date, default=DEFAULT_START_DATE)
    ingest.add_argument("--end", type=_parse_date, default=DEFAULT_END_DATE)
    ingest.add_argument("--window-days", type=int, default=settings.openfda_date_window_days)
    ingest.add_argument("--batch-size", type=int, default=settings.openfda_batch_size)
    ingest.add_argument(
        "--incremental", action="store_true", help="Resume from latest completed window - 7 days"
    )
    ingest.add_argument(
        "--max-records", type=int, default=None, help="Optional cap for controlled smoke tests"
    )

    resume = sub.add_parser("resume", help="Resume an incomplete pipeline_runs record")
    resume.add_argument("--run-id", type=int, required=True)
    resume.add_argument(
        "--window-days",
        type=int,
        default=None,
        help="Fallback window size for legacy checkpoints without persisted window_days",
    )
    resume.add_argument("--batch-size", type=int, default=settings.openfda_batch_size)
    resume.add_argument("--max-records", type=int, default=None)

    retry = sub.add_parser("retry-failed", help="Retry all failed/partial_success/running runs")
    retry.add_argument(
        "--source",
        choices=["recall", "recalls", "event", "events", "adverse_events", "all"],
        default="all",
    )
    retry.add_argument("--product-code", type=str, default=None)
    retry.add_argument("--window-days", type=int, default=settings.openfda_date_window_days)
    retry.add_argument("--batch-size", type=int, default=settings.openfda_batch_size)
    retry.add_argument("--max-records", type=int, default=None)

    return parser


def main(argv: list[str] | None = None) -> int:
    configure_logging(settings.log_level)
    args = _build_parser().parse_args(argv)

    session_factory = _build_session_factory()
    with OpenFDAClient(
        base_url=settings.openfda_base_url,
        api_key=settings.openfda_api_key,
        timeout=settings.openfda_request_timeout,
        max_retries=settings.openfda_max_retries,
    ) as client:
        orchestrator = IngestionOrchestrator(
            session_factory=session_factory,
            client=client,
            batch_size=args.batch_size,
            window_days=(
                args.window_days
                if args.window_days is not None
                else settings.openfda_date_window_days
            ),
            max_records_per_run=args.max_records,
        )

        if args.command == "ingest":
            results = orchestrator.ingest(
                source=args.source,
                product_code=args.product_code,
                all_product_codes=args.all_product_codes,
                start_date=args.start,
                end_date=args.end,
                incremental=args.incremental,
            )
        elif args.command == "resume":
            results = [orchestrator.resume_run(args.run_id)]
        else:
            results = orchestrator.retry_failed(source=args.source, product_code=args.product_code)

    summary = [
        {
            "run_id": r.run_id,
            "source_api": r.source_api,
            "product_code": r.product_code,
            "status": r.status,
            "records_fetched": r.records_fetched,
            "bronze_inserted": r.bronze_inserted,
            "bronze_duplicates": r.bronze_duplicates,
            "silver_inserted": r.records_inserted,
            "silver_updated": r.records_updated,
            "silver_skipped": r.records_skipped,
            "records_quarantined": r.records_quarantined,
            "api_total_reported": r.api_total_reported,
            "failed_windows_count": len(r.failed_windows),
        }
        for r in results
    ]
    print(json.dumps(summary, indent=2))
    return 0 if all(r.status == "completed" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
