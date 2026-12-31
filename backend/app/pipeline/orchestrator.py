"""Resumable, windowed openFDA ingestion orchestrator (Bronze -> Silver).

Recovery & Concurrency Design (no schema migration required):
- Checkpoint state is serialized defensively as JSON inside `pipeline_runs.error_message`
  (TEXT column). Non-JSON text values fall back safely to replaying the full range.
- Maintains strict disjoint window collections:
  - `completed_windows`: fully ingested windows (zero remaining records).
  - `partial_windows`: windows paused mid-window/mid-page due to `max_records_per_run`.
  - `failed_windows`: windows that encountered transient/API errors (resumable from `skip`).
  - `unresolved_windows`: single-day windows exceeding openFDA's skip ceiling.
- A window can NEVER appear simultaneously in `completed_windows` and any incomplete list.
- Tracks `last_heartbeat` (UTC ISO-8601) and cumulative counters across retries.
- Uses non-blocking PostgreSQL advisory locks (`pg_try_advisory_lock`) compatible with
  least-privilege `devicewatch_app` to prevent two workers from resuming the same run.
- Actively running jobs (heartbeat newer than `stale_after_seconds`) are never retried.
"""

from __future__ import annotations

import json
import logging
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.pipeline.client import OpenFDAClient, OpenFDAError
from app.pipeline.repository import (
    create_pipeline_run,
    get_latest_completed_window_end,
    get_pipeline_run,
    insert_raw_fda_record,
    list_incomplete_runs,
    load_tracked_product_codes,
    release_run_lock,
    try_acquire_run_lock,
    update_pipeline_run,
    upsert_adverse_event,
    upsert_recall,
)
from app.pipeline.transformers import (
    RecordValidationError,
    transform_event,
    transform_recall,
)
from app.pipeline.windowing import (
    OPENFDA_MAX_SKIP,
    DateWindow,
    build_event_search,
    build_recall_search,
    generate_date_windows,
)

logger = logging.getLogger("devicewatch.pipeline.orchestrator")

DEFAULT_START_DATE = date(2023, 12, 24)
DEFAULT_END_DATE = date(2026, 12, 24)
DEFAULT_STALE_RUN_SECONDS = 900  # 15 minutes


class RunAlreadyActiveError(RuntimeError):
    """Raised when attempting to resume/retry an actively running or locked pipeline run."""


@dataclass
class RunStats:
    run_id: int
    source_api: str
    product_code: str
    window_start: date
    window_end: date
    status: str = "running"
    records_fetched: int = 0
    bronze_inserted: int = 0
    bronze_duplicates: int = 0
    records_inserted: int = 0
    records_updated: int = 0
    records_skipped: int = 0
    records_quarantined: int = 0
    api_total_reported: int = 0
    completed_windows: list[dict[str, str]] = field(default_factory=list)
    partial_windows: list[dict[str, Any]] = field(default_factory=list)
    failed_windows: list[dict[str, Any]] = field(default_factory=list)
    unresolved_windows: list[dict[str, Any]] = field(default_factory=list)
    window_days: int = 30
    last_heartbeat: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    @property
    def records_loaded(self) -> int:
        return self.records_inserted + self.records_updated

    def touch_heartbeat(self) -> None:
        self.last_heartbeat = datetime.now(UTC).isoformat()

    def _incomplete_keys(self) -> set[tuple[str, str]]:
        keys: set[tuple[str, str]] = set()
        for bucket in (self.partial_windows, self.failed_windows, self.unresolved_windows):
            for entry in bucket:
                s, e = entry.get("start"), entry.get("end")
                if s and e:
                    keys.add((str(s), str(e)))
        return keys

    def mark_window_completed(self, window: DateWindow) -> None:
        """Add window to `completed_windows` ONLY if absent from all incomplete buckets."""
        key = (window.start.isoformat(), window.end.isoformat())
        if key in self._incomplete_keys():
            return
        if any(w["start"] == key[0] and w["end"] == key[1] for w in self.completed_windows):
            return
        self.completed_windows.append({"start": key[0], "end": key[1]})

    def to_summary_json(self) -> str:
        self.touch_heartbeat()
        # Enforce disjointness invariant right before serialization
        incomplete = self._incomplete_keys()
        clean_completed = [
            w for w in self.completed_windows if (w["start"], w["end"]) not in incomplete
        ]
        self.completed_windows = clean_completed
        return json.dumps(
            {
                "checkpoint_version": 4,
                "window_days": self.window_days,
                "last_heartbeat": self.last_heartbeat,
                "bronze_inserted": self.bronze_inserted,
                "bronze_duplicates": self.bronze_duplicates,
                "silver_inserted": self.records_inserted,
                "silver_updated": self.records_updated,
                "silver_skipped": self.records_skipped,
                "api_total_reported": self.api_total_reported,
                "completed_windows": self.completed_windows,
                "partial_windows": self.partial_windows[:100],
                "failed_windows": self.failed_windows[:100],
                "unresolved_windows": self.unresolved_windows[:100],
            }
        )


def _parse_checkpoint(raw_text: str | None) -> dict[str, Any] | None:
    if not raw_text:
        return None
    try:
        data = json.loads(raw_text)
        return data if isinstance(data, dict) else None
    except ValueError:
        return None


def _is_run_stale(run_row: dict[str, Any], stale_after_seconds: int, now: datetime) -> bool:
    if run_row.get("status") != "running":
        return True
    checkpoint = _parse_checkpoint(run_row.get("error_message"))
    ref_ts: datetime | None = None
    if checkpoint and isinstance(checkpoint.get("last_heartbeat"), str):
        try:
            ref_ts = datetime.fromisoformat(checkpoint["last_heartbeat"])
        except ValueError:
            ref_ts = None
    if ref_ts is None and isinstance(run_row.get("started_at"), datetime):
        ref_ts = run_row["started_at"]
    if ref_ts is None:
        return False
    if ref_ts.tzinfo is None:
        ref_ts = ref_ts.replace(tzinfo=UTC)
    return (now - ref_ts).total_seconds() >= stale_after_seconds


def _normalize_source_api(source: str) -> list[str]:
    key = source.strip().lower()
    if key in ("recall", "recalls"):
        return ["recall"]
    if key in ("event", "events", "adverse_event", "adverse_events"):
        return ["event"]
    if key == "all":
        return ["recall", "event"]
    raise ValueError(f"Unsupported source: {source!r}")


class IngestionOrchestrator:
    """Coordinates windowed openFDA extraction and least-privilege DB persistence."""

    def __init__(
        self,
        session_factory: Callable[[], Session],
        client: OpenFDAClient,
        batch_size: int = 100,
        window_days: int = 30,
        max_records_per_run: int | None = None,
        skip_ceiling: int = OPENFDA_MAX_SKIP,
        stale_after_seconds: int = DEFAULT_STALE_RUN_SECONDS,
    ) -> None:
        self._session_factory = session_factory
        self._client = client
        self.batch_size = max(1, min(batch_size, 1000))
        self.window_days = max(1, window_days)
        self.max_records_per_run = max_records_per_run
        self.skip_ceiling = skip_ceiling
        self.stale_after_seconds = max(0, stale_after_seconds)

    def _get_tracked_codes(self) -> list[str]:
        with self._session_factory() as session:
            return load_tracked_product_codes(session)

    def _resolve_incremental_start(
        self,
        source_api: str,
        product_code: str,
        fallback_start: date,
        overlap_days: int = 7,
    ) -> date:
        with self._session_factory() as session:
            latest = get_latest_completed_window_end(session, source_api, product_code)
        if latest is None:
            return fallback_start
        candidate = latest - timedelta(days=overlap_days)
        return max(fallback_start, candidate)

    def _save_checkpoint(self, stats: RunStats, status: str, completed: bool) -> None:
        with self._session_factory() as session:
            update_pipeline_run(
                session=session,
                run_id=stats.run_id,
                status=status,
                records_fetched=stats.records_fetched,
                records_loaded=stats.records_loaded,
                records_quarantined=stats.records_quarantined,
                error_message=stats.to_summary_json(),
                completed=completed,
            )
            session.commit()

    def _build_resume_queue(
        self,
        effective_start: date,
        end_date: date,
        existing_row: dict[str, Any] | None,
        stats: RunStats,
    ) -> deque[tuple[DateWindow, int]]:
        """Build `(DateWindow, initial_skip)` queue skipping already-completed windows."""
        if existing_row is None:
            return deque(
                (w, 0) for w in generate_date_windows(effective_start, end_date, self.window_days)
            )

        checkpoint = _parse_checkpoint(existing_row.get("error_message"))
        if checkpoint is None:
            return deque(
                (w, 0)
                for w in generate_date_windows(effective_start, end_date, stats.window_days)
            )

        # Restore persisted window_days so resume never silently changes original partitioning
        saved_wd = checkpoint.get("window_days")
        if isinstance(saved_wd, int) and not isinstance(saved_wd, bool) and saved_wd >= 1:
            if stats.window_days != saved_wd:
                logger.warning(
                    "Ignoring mismatched resume window_days=%d for run %d; "
                    "using persisted window_days=%d",
                    stats.window_days,
                    stats.run_id,
                    saved_wd,
                )
            stats.window_days = saved_wd

        stats.records_fetched = int(existing_row.get("records_fetched") or 0)
        stats.records_quarantined = int(existing_row.get("records_quarantined") or 0)
        stats.bronze_inserted = int(checkpoint.get("bronze_inserted") or 0)
        stats.bronze_duplicates = int(checkpoint.get("bronze_duplicates") or 0)
        stats.records_inserted = int(checkpoint.get("silver_inserted") or 0)
        stats.records_updated = int(checkpoint.get("silver_updated") or 0)
        stats.records_skipped = int(checkpoint.get("silver_skipped") or 0)
        stats.api_total_reported = int(checkpoint.get("api_total_reported") or 0)

        # Restore incomplete buckets first so a contradictory legacy checkpoint never skips them
        incomplete_keys: set[tuple[str, str]] = set()
        queue: deque[tuple[DateWindow, int]] = deque()
        queued_keys: set[tuple[str, str]] = set()

        for bucket_name in ("partial_windows", "failed_windows", "unresolved_windows"):
            raw_bucket = checkpoint.get(bucket_name)
            if not isinstance(raw_bucket, list):
                continue
            for entry in raw_bucket:
                if not isinstance(entry, dict) or not entry.get("start") or not entry.get("end"):
                    continue
                key = (str(entry["start"]), str(entry["end"]))
                incomplete_keys.add(key)
                if bucket_name == "unresolved_windows":
                    # Preserve unresolved pagination-ceiling windows explicitly (never skip!)
                    stats.unresolved_windows.append(dict(entry))
                    continue
                if key in queued_keys:
                    continue
                try:
                    w = DateWindow(date.fromisoformat(key[0]), date.fromisoformat(key[1]))
                    start_skip = max(0, int(entry.get("skip") or 0))
                except (TypeError, ValueError):
                    continue
                queue.append((w, start_skip))
                queued_keys.add(key)

        done_keys: set[tuple[str, str]] = set()
        raw_completed = checkpoint.get("completed_windows")
        if isinstance(raw_completed, list):
            for entry in raw_completed:
                if isinstance(entry, dict) and entry.get("start") and entry.get("end"):
                    key = (str(entry["start"]), str(entry["end"]))
                    if key in incomplete_keys:
                        continue
                    stats.completed_windows.append({"start": key[0], "end": key[1]})
                    done_keys.add(key)

        for w in generate_date_windows(effective_start, end_date, stats.window_days):
            key = (w.start.isoformat(), w.end.isoformat())
            if key in done_keys or key in queued_keys or key in incomplete_keys:
                continue
            covered = any(
                date.fromisoformat(c["start"]) <= w.start and date.fromisoformat(c["end"]) >= w.end
                for c in stats.completed_windows
            )
            if not covered:
                queue.append((w, 0))
                queued_keys.add(key)

        return queue

    def run_for_product(
        self,
        source_api: str,
        product_code: str,
        start_date: date = DEFAULT_START_DATE,
        end_date: date = DEFAULT_END_DATE,
        incremental: bool = False,
        existing_run_id: int | None = None,
    ) -> RunStats:
        code = product_code.strip().upper()
        tracked = set(self._get_tracked_codes())
        if code not in tracked:
            raise ValueError(f"Product code {code!r} is not active in public.devices")

        effective_start = (
            self._resolve_incremental_start(source_api, code, start_date)
            if incremental and existing_run_id is None
            else start_date
        )
        if effective_start > end_date:
            effective_start = end_date

        existing_row: dict[str, Any] | None = None
        lock_session: Session | None = None
        lock_acquired = False

        try:
            if existing_run_id is None:
                with self._session_factory() as session:
                    run_id = create_pipeline_run(
                        session, source_api, code, effective_start, end_date
                    )
                    session.commit()
            else:
                run_id = existing_run_id
                lock_session = self._session_factory()
                lock_acquired = try_acquire_run_lock(lock_session, run_id)
                if not lock_acquired:
                    raise RunAlreadyActiveError(
                        f"pipeline_runs id={run_id} is currently locked by another worker"
                    )
                existing_row = get_pipeline_run(lock_session, run_id)
                if existing_row is None:
                    raise ValueError(f"pipeline_runs id={run_id} not found")
                if existing_row["status"] == "completed":
                    raise ValueError(f"pipeline_runs id={run_id} is already completed")
                if not _is_run_stale(existing_row, self.stale_after_seconds, datetime.now(UTC)):
                    raise RunAlreadyActiveError(
                        f"pipeline_runs id={run_id} is actively running (heartbeat not stale)"
                    )

            stats = RunStats(
                run_id=run_id,
                source_api=source_api,
                product_code=code,
                window_start=effective_start,
                window_end=end_date,
                window_days=self.window_days,
            )
            queue = self._build_resume_queue(effective_start, end_date, existing_row, stats)

            # Clear transient retry buckets for this attempt; unresolved ceiling items stay visible
            stats.partial_windows = []
            stats.failed_windows = []
            self._save_checkpoint(stats, "running", completed=False)

            run_fetched = 0
            limit_reached = False

            while queue and not limit_reached:
                window, start_skip = queue.popleft()
                search = (
                    build_recall_search(code, window)
                    if source_api == "recall"
                    else build_event_search(code, window)
                )
                try:
                    current_page = self._client.fetch_page(
                        source_api=source_api,
                        search=search,
                        limit=self.batch_size,
                        skip=start_skip,
                    )
                except OpenFDAError as exc:
                    logger.error(
                        "Window %s..%s (skip=%d) failed for %s/%s: %s",
                        window.start,
                        window.end,
                        start_skip,
                        source_api,
                        code,
                        exc,
                    )
                    stats.failed_windows.append(
                        {
                            "start": window.start.isoformat(),
                            "end": window.end.isoformat(),
                            "skip": start_skip,
                            "status": "failed",
                            "error": str(exc)[:300],
                            "updated_at": datetime.now(UTC).isoformat(),
                        }
                    )
                    self._save_checkpoint(stats, "running", completed=False)
                    continue

                if (
                    start_skip == 0
                    and current_page.total > self.skip_ceiling
                    and window.can_split()
                ):
                    left, right = window.split_in_half()
                    logger.info(
                        "Splitting oversized window %s..%s (total=%d > %d) for %s/%s",
                        window.start,
                        window.end,
                        current_page.total,
                        self.skip_ceiling,
                        source_api,
                        code,
                    )
                    queue.appendleft((right, 0))
                    queue.appendleft((left, 0))
                    continue

                if start_skip == 0 and (current_page.total == 0 or not current_page.results):
                    stats.mark_window_completed(window)
                    self._save_checkpoint(stats, "running", completed=False)
                    continue

                if start_skip == 0:
                    stats.api_total_reported += current_page.total

                window_total = current_page.total
                window_unresolved = False
                if current_page.total > self.skip_ceiling:
                    window_unresolved = True
                    stats.unresolved_windows.append(
                        {
                            "start": window.start.isoformat(),
                            "end": window.end.isoformat(),
                            "skip": self.skip_ceiling,
                            "total": current_page.total,
                            "remaining": max(0, current_page.total - self.skip_ceiling),
                            "status": "unresolved_pagination_ceiling",
                            "error": (
                                f"Single-day total ({current_page.total}) exceeds openFDA "
                                f"skip ceiling ({self.skip_ceiling}); alternative retrieval "
                                "strategy required for remaining records."
                            ),
                            "updated_at": datetime.now(UTC).isoformat(),
                        }
                    )
                    window_total = self.skip_ceiling

                skip = start_skip
                window_failed = False
                window_partial = False

                while current_page.results:
                    remaining_budget = (
                        None
                        if self.max_records_per_run is None
                        else max(0, self.max_records_per_run - run_fetched)
                    )
                    if remaining_budget == 0:
                        window_partial = True
                        limit_reached = True
                        break

                    processed = self._persist_page(
                        source_api,
                        code,
                        window,
                        current_page.results,
                        tracked,
                        stats,
                        max_to_process=remaining_budget,
                    )
                    skip += processed
                    run_fetched += processed

                    hit_budget = (
                        self.max_records_per_run is not None
                        and run_fetched >= self.max_records_per_run
                    )
                    has_more_in_window = skip < window_total and skip < self.skip_ceiling

                    if hit_budget and has_more_in_window:
                        window_partial = True
                        limit_reached = True
                        stats.partial_windows.append(
                            {
                                "start": window.start.isoformat(),
                                "end": window.end.isoformat(),
                                "skip": skip,
                                "total": current_page.total,
                                "remaining": max(0, current_page.total - skip),
                                "status": "partial_record_limit",
                                "updated_at": datetime.now(UTC).isoformat(),
                            }
                        )
                        self._save_checkpoint(stats, "running", completed=False)
                        break

                    self._save_checkpoint(stats, "running", completed=False)

                    if hit_budget:
                        limit_reached = True
                        break

                    if not has_more_in_window:
                        break

                    try:
                        current_page = self._client.fetch_page(
                            source_api=source_api,
                            search=search,
                            limit=self.batch_size,
                            skip=skip,
                        )
                    except OpenFDAError as exc:
                        logger.error(
                            "Pagination failed at skip=%d for %s/%s %s..%s: %s",
                            skip,
                            source_api,
                            code,
                            window.start,
                            window.end,
                            exc,
                        )
                        stats.failed_windows.append(
                            {
                                "start": window.start.isoformat(),
                                "end": window.end.isoformat(),
                                "skip": skip,
                                "total": current_page.total,
                                "remaining": max(0, current_page.total - skip),
                                "status": "failed",
                                "error": f"skip={skip}: {str(exc)[:250]}",
                                "updated_at": datetime.now(UTC).isoformat(),
                            }
                        )
                        window_failed = True
                        self._save_checkpoint(stats, "running", completed=False)
                        break

                if not window_failed and not window_partial and not window_unresolved:
                    stats.mark_window_completed(window)
                    self._save_checkpoint(stats, "running", completed=False)
                elif window_partial and queue:
                    # Save remaining untouched windows as partial/pending so resume sees them
                    self._save_checkpoint(stats, "running", completed=False)

            has_incomplete = bool(
                stats.failed_windows or stats.partial_windows or stats.unresolved_windows
            )
            if has_incomplete:
                made_progress = bool(
                    stats.completed_windows
                    or stats.records_loaded > 0
                    or stats.records_skipped > 0
                    or (stats.partial_windows and not stats.failed_windows)
                )
                stats.status = "partial_success" if made_progress else "failed"
            else:
                stats.status = "completed"

            self._save_checkpoint(stats, stats.status, completed=True)
            return stats
        finally:
            if lock_session is not None:
                try:
                    if lock_acquired:
                        release_run_lock(lock_session, existing_run_id)  # type: ignore[arg-type]
                        lock_session.commit()
                finally:
                    lock_session.close()

    def _persist_page(
        self,
        source_api: str,
        product_code: str,
        window: DateWindow,
        rows: list[dict[str, Any]],
        tracked: set[str],
        stats: RunStats,
        max_to_process: int | None = None,
    ) -> int:
        """Persist up to `max_to_process` rows from a fetched page; returns exact count."""
        source_ref = (
            f"openfda://device/{source_api}.json"
            f"?code={product_code}&window={window.start}_{window.end}"
        )
        processed = 0
        with self._session_factory() as session:
            for raw in rows:
                if max_to_process is not None and processed >= max_to_process:
                    break
                processed += 1
                stats.records_fetched += 1
                try:
                    if source_api == "recall":
                        bronze, silver = transform_recall(raw, tracked, source_ref=source_ref)
                        if insert_raw_fda_record(session, bronze, stats.run_id):
                            stats.bronze_inserted += 1
                        else:
                            stats.bronze_duplicates += 1
                        outcome = upsert_recall(session, silver, stats.run_id)
                    else:
                        bronze, silver = transform_event(raw, tracked, source_ref=source_ref)
                        if insert_raw_fda_record(session, bronze, stats.run_id):
                            stats.bronze_inserted += 1
                        else:
                            stats.bronze_duplicates += 1
                        outcome = upsert_adverse_event(session, silver, stats.run_id)

                    if outcome == "inserted":
                        stats.records_inserted += 1
                    elif outcome == "updated":
                        stats.records_updated += 1
                    else:
                        stats.records_skipped += 1
                except RecordValidationError as exc:
                    stats.records_quarantined += 1
                    logger.warning("Quarantined %s/%s record: %s", source_api, product_code, exc)
            session.commit()
        return processed

    def ingest(
        self,
        source: str = "all",
        product_code: str | None = None,
        all_product_codes: bool = False,
        start_date: date = DEFAULT_START_DATE,
        end_date: date = DEFAULT_END_DATE,
        incremental: bool = False,
    ) -> list[RunStats]:
        sources = _normalize_source_api(source)
        if all_product_codes:
            codes = self._get_tracked_codes()
        elif product_code:
            codes = [product_code.strip().upper()]
        else:
            raise ValueError("Specify either product_code or all_product_codes=True")

        results: list[RunStats] = []
        for src in sources:
            for code in codes:
                results.append(
                    self.run_for_product(
                        source_api=src,
                        product_code=code,
                        start_date=start_date,
                        end_date=end_date,
                        incremental=incremental,
                    )
                )
        return results

    def resume_run(self, run_id: int) -> RunStats:
        with self._session_factory() as session:
            run = get_pipeline_run(session, run_id)
        if run is None:
            raise ValueError(f"pipeline_runs id={run_id} not found")
        if run["status"] == "completed":
            raise ValueError(f"pipeline_runs id={run_id} is already completed")

        return self.run_for_product(
            source_api=run["source_api"],
            product_code=run["product_code"],
            start_date=run["window_start"],
            end_date=run["window_end"],
            incremental=False,
            existing_run_id=run_id,
        )

    def retry_failed(
        self,
        source: str | None = None,
        product_code: str | None = None,
    ) -> list[RunStats]:
        source_filter = _normalize_source_api(source)[0] if source and source != "all" else None
        with self._session_factory() as session:
            incomplete = list_incomplete_runs(
                session, source_api=source_filter, product_code=product_code
            )
        results: list[RunStats] = []
        now = datetime.now(UTC)
        for row in incomplete:
            if not _is_run_stale(row, self.stale_after_seconds, now):
                logger.info("Skipping actively running pipeline_runs id=%s", row["id"])
                continue
            try:
                results.append(self.resume_run(int(row["id"])))
            except RunAlreadyActiveError as exc:
                logger.info("Skipping locked run: %s", exc)
        return results
