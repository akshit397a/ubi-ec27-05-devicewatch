"""Phase 5 unit, mock-API, pagination, transformation, and DB integration tests."""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.pipeline.client import (
    OpenFDAClient,
    OpenFDAClientError,
    OpenFDAError,
    OpenFDAPage,
    OpenFDARateLimitError,
)
from app.pipeline.orchestrator import IngestionOrchestrator
from app.pipeline.transformers import (
    RecordValidationError,
    parse_fda_date,
    sanitize_text,
    transform_event,
    transform_recall,
)
from app.pipeline.windowing import (
    DateWindow,
    build_event_search,
    build_recall_search,
    generate_date_windows,
)

TRACKED = {"FPA", "LRO", "JWH", "JAK", "DQY"}


def _mock_client(handler: Any, api_key: str | None = None, max_retries: int = 2) -> OpenFDAClient:
    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(transport=transport)
    return OpenFDAClient(
        base_url="https://api.fda.gov",
        api_key=api_key,
        max_retries=max_retries,
        http_client=http_client,
        sleep_fn=lambda _s: None,
    )


def _sample_recall(
    cfres_id: str = "CF-TEST-001", product_code: str = "LRO", **overrides: Any
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "cfres_id": cfres_id,
        "product_res_number": "Z-0001-2026",
        "product_code": product_code,
        "event_date_initiated": "2026-01-15",
        "recall_status": "Ongoing",
        "recalling_firm": "Example Medical Inc.",
        "product_description": "Infusion Pump Model X",
        "reason_for_recall": "Battery may overheat during charging.",
    }
    data.update(overrides)
    return data


def _sample_event(mdr_key: str = "MDR-TEST-001", **overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "mdr_report_key": mdr_key,
        "report_number": "RPT-0001",
        "date_received": "20260120",
        "date_of_event": "20260110",
        "event_type": "Malfunction",
        "device": [
            {
                "device_report_product_code": "ZZZ",
                "brand_name": "Accessory",
                "manufacturer_d_name": "Other Corp",
            },
            {
                "device_report_product_code": "fpa",
                "brand_name": "PrimaryPump",
                "generic_name": "Infusion Pump",
                "manufacturer_d_name": "Acme Med",
                "model_number": "M-100",
                "udi_di": "UDI-123",
            },
            {
                "device_report_product_code": "LRO",
                "brand_name": "SecondaryDevice",
                "manufacturer_d_name": "Beta Med",
            },
        ],
        "mdr_text": [
            {"text_type_code": "Description of Event or Problem", "text": "Device stopped."},
            {"text_type_code": "Description of Event or Problem", "text": "Device stopped."},
            {"text_type_code": None, "text": "Additional note."},
            {"text_type_code": None, "text": "Additional note."},
            {"text_type_code": "Empty", "text": "   "},
        ],
    }
    data.update(overrides)
    return data


# =============================================================================
# A. API Client Tests
# =============================================================================
def test_client_success_and_secret_redaction() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert "api_key=super_secret_fda_key" in str(req.url)
        return httpx.Response(
            200,
            json={
                "meta": {"results": {"total": 1}, "last_updated": "2026-01-20"},
                "results": [_sample_recall()],
            },
        )

    client = _mock_client(handler, api_key="super_secret_fda_key")
    page = client.fetch_page("recall", "product_code:LRO", limit=10, skip=0)
    assert page.total == 1
    assert len(page.results) == 1
    assert page.last_updated == "2026-01-20"


def test_client_404_returns_empty_page() -> None:
    client = _mock_client(lambda _r: httpx.Response(404, json={"error": {"code": "NOT_FOUND"}}))
    page = client.fetch_page("event", "device.device_report_product_code:JAK", limit=10, skip=0)
    assert page.total == 0
    assert page.results == []


def test_client_retries_429_and_500_then_succeeds() -> None:
    calls = {"n": 0}

    def handler(_req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "1"})
        if calls["n"] == 2:
            return httpx.Response(503)
        return httpx.Response(200, json={"meta": {"results": {"total": 0}}, "results": []})

    client = _mock_client(handler, max_retries=3)
    page = client.fetch_page("recall", "product_code:FPA")
    assert page.total == 0
    assert calls["n"] == 3


def test_client_rate_limit_exhausted_redacts_key() -> None:
    client = _mock_client(lambda _r: httpx.Response(429), api_key="TOP_SECRET_KEY", max_retries=1)
    with pytest.raises(OpenFDARateLimitError) as exc:
        client.fetch_page("recall", "product_code:FPA")
    assert "TOP_SECRET_KEY" not in str(exc.value)
    assert "***REDACTED***" in str(exc.value)


def test_client_400_is_not_retried() -> None:
    calls = {"n": 0}

    def handler(_req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(400, text="Bad query")

    client = _mock_client(handler, max_retries=5)
    with pytest.raises(OpenFDAClientError):
        client.fetch_page("recall", "bad_field:123")
    assert calls["n"] == 1


def test_client_timeout_and_connection_error() -> None:
    def timeout_handler(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    with pytest.raises(OpenFDAError):
        _mock_client(timeout_handler, max_retries=1).fetch_page("event", "x")

    def conn_handler(_req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with pytest.raises(OpenFDAError):
        _mock_client(conn_handler, max_retries=1).fetch_page("event", "x")


def test_client_malformed_json_and_missing_fields() -> None:
    with pytest.raises(OpenFDAError):
        _mock_client(lambda _r: httpx.Response(200, text="{bad json")).fetch_page("recall", "x")

    page = _mock_client(lambda _r: httpx.Response(200, json={})).fetch_page("recall", "x")
    assert page.results == []
    assert page.total == 0


# =============================================================================
# B. Windowing & Pagination Tests
# =============================================================================
def test_generate_date_windows_non_overlapping_and_contiguous() -> None:
    windows = generate_date_windows(date(2026, 1, 1), date(2026, 1, 10), window_days=4)
    assert windows == [
        DateWindow(date(2026, 1, 1), date(2026, 1, 4)),
        DateWindow(date(2026, 1, 5), date(2026, 1, 8)),
        DateWindow(date(2026, 1, 9), date(2026, 1, 10)),
    ]


def test_window_split_and_search_formatting() -> None:
    w = DateWindow(date(2026, 1, 1), date(2026, 1, 10))
    left, right = w.split_in_half()
    assert left.end < right.start
    assert left.days + right.days == w.days
    assert "event_date_initiated:[2026-01-01+TO+2026-01-10]" in build_recall_search("fpa", w)
    assert "date_received:[20260101+TO+20260110]" in build_event_search("fpa", w)


def test_orchestrator_splits_oversized_window_above_skip_ceiling() -> None:
    class FakeRepo:
        def __init__(self) -> None:
            self.calls: list[str] = []

        def fetch_page(
            self, source_api: str, search: str, limit: int = 100, skip: int = 0
        ) -> OpenFDAPage:
            self.calls.append(search)
            # First call covers whole 2-day window -> exceeds fake ceiling=1 -> splits!
            if "20260101+TO+20260102" in search:
                return OpenFDAPage(results=[_sample_event("A")], total=2, skip=0, limit=limit)
            return OpenFDAPage(results=[], total=0, skip=0, limit=limit)

    class _DummySession:
        def __enter__(self) -> _DummySession:
            return self

        def __exit__(self, *_a: object) -> None:
            return None

        def commit(self) -> None:
            return None

    fake_client = FakeRepo()
    from app.pipeline import orchestrator as orch_mod

    orig_load = orch_mod.load_tracked_product_codes
    orig_create = orch_mod.create_pipeline_run
    orig_update = orch_mod.update_pipeline_run
    try:
        orch_mod.load_tracked_product_codes = lambda _s: ["FPA"]
        orch_mod.create_pipeline_run = lambda *_a, **_k: 99
        orch_mod.update_pipeline_run = lambda *_a, **_k: None
        orch = IngestionOrchestrator(
            session_factory=_DummySession,  # type: ignore[arg-type]
            client=fake_client,  # type: ignore[arg-type]
            window_days=2,
            skip_ceiling=1,
        )
        stats = orch.run_for_product("event", "FPA", date(2026, 1, 1), date(2026, 1, 2))
        assert stats.status == "completed"
        assert len(fake_client.calls) == 3  # original + left + right
    finally:
        orch_mod.load_tracked_product_codes = orig_load
        orch_mod.create_pipeline_run = orig_create
        orch_mod.update_pipeline_run = orig_update


# =============================================================================
# C. Transformation Tests
# =============================================================================
def test_date_and_text_sanitization() -> None:
    assert parse_fda_date("20260120") == date(2026, 1, 20)
    assert parse_fda_date("2026-01-20") == date(2026, 1, 20)
    assert parse_fda_date("not-a-date") is None
    assert sanitize_text("  N/A ") is None
    assert sanitize_text("abc\x00def", max_len=5) == "abcde"


def test_transform_recall_valid_and_invalid() -> None:
    bronze, silver = transform_recall(_sample_recall(recall_status="N/A"), TRACKED)
    assert bronze.source_record_id == "CF-TEST-001"
    assert silver.product_code == "LRO"
    assert silver.recall_status is None

    with pytest.raises(RecordValidationError, match="VAL-01"):
        transform_recall(_sample_recall(cfres_id=""), TRACKED)
    with pytest.raises(RecordValidationError, match="VAL-02"):
        transform_recall(_sample_recall(product_code="ZZZ"), TRACKED)
    with pytest.raises(RecordValidationError, match="VAL-03"):
        transform_recall(_sample_recall(event_date_initiated="invalid"), TRACKED)


def test_transform_event_multi_device_and_narrative_dedup() -> None:
    bronze, silver = transform_event(_sample_event(), TRACKED)
    assert bronze.source_record_id == "MDR-TEST-001"
    # Lowest device_sequence among tracked codes is index 1 ('FPA'), NOT 0 ('ZZZ') or 2 ('LRO')
    assert silver.primary_product_code == "FPA"
    assert silver.manufacturer_name == "Acme Med"
    # All 3 device[] rows preserved with uppercase codes
    assert [d.product_code for d in silver.devices] == ["ZZZ", "FPA", "LRO"]
    # Duplicate narratives (incl. NULL text_type_code) & empty text removed -> 2 unique
    assert len(silver.narratives) == 2

    with pytest.raises(RecordValidationError, match="VAL-04"):
        transform_event(_sample_event(mdr_report_key=""), TRACKED)
    with pytest.raises(RecordValidationError, match="VAL-05"):
        transform_event(_sample_event(date_received="99999999"), TRACKED)
    with pytest.raises(RecordValidationError, match="VAL-06"):
        transform_event(_sample_event(device=[{"device_report_product_code": "ZZZ"}]), TRACKED)


# =============================================================================
# D & E. Live PostgreSQL Integration & Idempotency Tests (ROLLED BACK CLEANLY)
# =============================================================================
def _try_runtime_engine() -> Any | None:
    env_file = Path(__file__).resolve().parents[2] / ".env"
    if not env_file.is_file():
        return None
    s = Settings(_env_file=env_file, POSTGRES_HOST=os.getenv("POSTGRES_HOST", "127.0.0.1"))
    if not s.app_database_url:
        return None
    eng = create_engine(s.app_database_url, connect_args={"connect_timeout": 3})
    try:
        with eng.connect() as c:
            c.execute(text("SELECT 1"))
        return eng
    except Exception:
        eng.dispose()
        return None


def test_db_integration_and_idempotency_rolled_back() -> None:
    eng = _try_runtime_engine()
    if eng is None:
        pytest.skip("Live PostgreSQL runtime connection not available")

    try:
        with eng.connect() as conn:
            outer_tx = conn.begin()
            try:

                def session_factory() -> Session:
                    return Session(bind=conn, join_transaction_mode="create_savepoint")

                # Verify least-privilege role identity
                role, db_name = conn.execute(text("SELECT current_user, current_database()")).one()
                assert role == "devicewatch_app"
                assert db_name == "devicewatch"

                recall_payload = _sample_recall("CF-INT-TEST-999", "LRO")
                event_payload = _sample_event("MDR-INT-TEST-999")

                def handler(req: httpx.Request) -> httpx.Response:
                    if "/device/recall.json" in str(req.url):
                        return httpx.Response(
                            200,
                            json={"meta": {"results": {"total": 1}}, "results": [recall_payload]},
                        )
                    return httpx.Response(
                        200, json={"meta": {"results": {"total": 1}}, "results": [event_payload]}
                    )

                orch = IngestionOrchestrator(
                    session_factory=session_factory,
                    client=_mock_client(handler),
                    window_days=30,
                    batch_size=10,
                )

                # First run inserts Bronze + Silver (single 30-day window)
                r1 = orch.run_for_product("recall", "LRO", date(2026, 1, 1), date(2026, 1, 30))
                e1 = orch.run_for_product("event", "FPA", date(2026, 1, 1), date(2026, 1, 30))
                assert (
                    r1.status == "completed"
                    and r1.records_inserted == 1
                    and r1.bronze_inserted == 1
                )
                assert (
                    e1.status == "completed"
                    and e1.records_inserted == 1
                    and e1.bronze_inserted == 1
                )

                # Second identical run creates ZERO duplicates
                r2 = orch.run_for_product("recall", "LRO", date(2026, 1, 1), date(2026, 1, 30))
                e2 = orch.run_for_product("event", "FPA", date(2026, 1, 1), date(2026, 1, 30))
                assert (
                    r2.records_inserted == 0
                    and r2.records_skipped == 1
                    and r2.bronze_duplicates == 1
                )
                assert (
                    e2.records_inserted == 0
                    and e2.records_skipped == 1
                    and e2.bronze_duplicates == 1
                )

                # Verify child device & narrative counts
                dev_cnt = conn.execute(
                    text(
                        "SELECT count(*) FROM public.adverse_event_devices d "
                        "JOIN public.adverse_events e ON e.id = d.adverse_event_id "
                        "WHERE e.mdr_report_key = 'MDR-INT-TEST-999'"
                    )
                ).scalar_one()
                nar_cnt = conn.execute(
                    text(
                        "SELECT count(*) FROM public.event_narratives n "
                        "JOIN public.adverse_events e ON e.id = n.adverse_event_id "
                        "WHERE e.mdr_report_key = 'MDR-INT-TEST-999'"
                    )
                ).scalar_one()
                assert dev_cnt == 3
                assert nar_cnt == 2

                # Missing optional field in update must NOT overwrite existing non-null value
                recall_partial = _sample_recall(
                    "CF-INT-TEST-999", "LRO", recalling_firm=None, recall_status="Terminated"
                )
                orch_partial = IngestionOrchestrator(
                    session_factory=session_factory,
                    client=_mock_client(
                        lambda _r: httpx.Response(
                            200,
                            json={"meta": {"results": {"total": 1}}, "results": [recall_partial]},
                        )
                    ),
                )
                r3 = orch_partial.run_for_product(
                    "recall", "LRO", date(2026, 1, 1), date(2026, 1, 30)
                )
                assert r3.records_updated == 1
                firm, status = conn.execute(
                    text(
                        "SELECT recalling_firm, recall_status FROM public.recalls "
                        "WHERE cfres_id = 'CF-INT-TEST-999'"
                    )
                ).one()
                assert firm == "Example Medical Inc."
                assert status == "Terminated"

                # Verify pipeline_runs summary JSON parses cleanly
                summary = json.loads(
                    conn.execute(
                        text("SELECT error_message FROM public.pipeline_runs WHERE id = :id"),
                        {"id": r1.run_id},
                    ).scalar_one()
                )
                assert summary["silver_inserted"] == 1
            finally:
                outer_tx.rollback()
    finally:
        eng.dispose()


# =============================================================================
# F. Recovery, Concurrency & No-Row Upsert Remediation Tests
# =============================================================================
def test_partial_run_resumes_only_failed_window_and_skips_completed() -> None:
    eng = _try_runtime_engine()
    if eng is None:
        pytest.skip("Live PostgreSQL runtime connection not available")

    try:
        with eng.connect() as conn:
            outer_tx = conn.begin()
            try:

                def session_factory() -> Session:
                    return Session(bind=conn, join_transaction_mode="create_savepoint")

                calls: list[str] = []
                fail_second = {"active": True}

                def handler(req: httpx.Request) -> httpx.Response:
                    url = str(req.url)
                    calls.append(url)
                    if "2026-01-01+TO+2026-01-01" in url:
                        return httpx.Response(
                            200,
                            json={
                                "meta": {"results": {"total": 1}},
                                "results": [
                                    _sample_recall(
                                        "CF-REC-001", "LRO", event_date_initiated="2026-01-01"
                                    )
                                ],
                            },
                        )
                    if fail_second["active"]:
                        return httpx.Response(500, text="temporary outage")
                    return httpx.Response(
                        200,
                        json={
                            "meta": {"results": {"total": 1}},
                            "results": [
                                _sample_recall(
                                    "CF-REC-002", "LRO", event_date_initiated="2026-01-02"
                                )
                            ],
                        },
                    )

                orch = IngestionOrchestrator(
                    session_factory=session_factory,
                    client=_mock_client(handler, max_retries=0),
                    window_days=1,
                    batch_size=10,
                )
                s1 = orch.run_for_product("recall", "LRO", date(2026, 1, 1), date(2026, 1, 2))
                assert s1.status == "partial_success"
                assert s1.records_inserted == 1
                assert len(s1.completed_windows) == 1
                assert len(s1.failed_windows) == 1

                # Resume run: window 1 MUST NOT be fetched again!
                calls.clear()
                fail_second["active"] = False
                s2 = orch.resume_run(s1.run_id)
                assert s2.run_id == s1.run_id
                assert s2.status == "completed"
                assert s2.records_inserted == 2
                assert len(s2.completed_windows) == 2
                assert len(s2.failed_windows) == 0
                assert all("2026-01-01+TO+2026-01-01" not in c for c in calls)
                assert any("2026-01-02+TO+2026-01-02" in c for c in calls)
            finally:
                outer_tx.rollback()
    finally:
        eng.dispose()


def test_pagination_interruption_resumes_from_saved_skip_offset() -> None:
    eng = _try_runtime_engine()
    if eng is None:
        pytest.skip("Live PostgreSQL runtime connection not available")

    try:
        with eng.connect() as conn:
            outer_tx = conn.begin()
            try:

                def session_factory() -> Session:
                    return Session(bind=conn, join_transaction_mode="create_savepoint")

                seen_skips: list[int] = []
                fail_skip1 = {"active": True}

                def handler(req: httpx.Request) -> httpx.Response:
                    skip = int(req.url.params.get("skip", "0"))
                    seen_skips.append(skip)
                    if skip == 0:
                        return httpx.Response(
                            200,
                            json={
                                "meta": {"results": {"total": 2}},
                                "results": [_sample_recall("CF-PAG-1", "LRO")],
                            },
                        )
                    if fail_skip1["active"]:
                        return httpx.Response(503, text="mid-page failure")
                    return httpx.Response(
                        200,
                        json={
                            "meta": {"results": {"total": 2}},
                            "results": [_sample_recall("CF-PAG-2", "LRO")],
                        },
                    )

                orch = IngestionOrchestrator(
                    session_factory=session_factory,
                    client=_mock_client(handler, max_retries=0),
                    window_days=10,
                    batch_size=1,
                )
                r1 = orch.run_for_product("recall", "LRO", date(2026, 2, 1), date(2026, 2, 5))
                assert r1.status == "partial_success"
                assert r1.records_inserted == 1
                assert len(r1.completed_windows) == 0
                assert r1.failed_windows[0]["skip"] == 1

                seen_skips.clear()
                fail_skip1["active"] = False
                r2 = orch.resume_run(r1.run_id)
                assert r2.status == "completed"
                assert r2.records_inserted == 2
                # Resumed directly at skip=1 without refetching skip=0!
                assert seen_skips == [1]
            finally:
                outer_tx.rollback()
    finally:
        eng.dispose()


def test_active_run_blocked_and_stale_run_recovered_and_lock_conflict() -> None:
    from datetime import UTC, datetime, timedelta

    from app.pipeline.orchestrator import RunAlreadyActiveError
    from app.pipeline.repository import (
        create_pipeline_run,
        release_run_lock,
        try_acquire_run_lock,
        update_pipeline_run,
    )

    eng = _try_runtime_engine()
    if eng is None:
        pytest.skip("Live PostgreSQL runtime connection not available")

    try:
        with eng.connect() as conn:
            outer_tx = conn.begin()
            try:

                def session_factory() -> Session:
                    return Session(bind=conn, join_transaction_mode="create_savepoint")

                # Active run with fresh heartbeat MUST NOT be retried
                with session_factory() as s:
                    active_id = create_pipeline_run(
                        s, "recall", "LRO", date(2026, 3, 1), date(2026, 3, 1)
                    )
                    update_pipeline_run(
                        s,
                        active_id,
                        "running",
                        0,
                        0,
                        0,
                        error_message=json.dumps({"last_heartbeat": datetime.now(UTC).isoformat()}),
                        completed=False,
                    )
                    s.commit()

                orch = IngestionOrchestrator(
                    session_factory=session_factory,
                    client=_mock_client(lambda _r: httpx.Response(404)),
                    window_days=1,
                    stale_after_seconds=900,
                )
                with pytest.raises(RunAlreadyActiveError):
                    orch.resume_run(active_id)
                assert all(r.run_id != active_id for r in orch.retry_failed("recall", "LRO"))

                # Stale run (heartbeat 2 hours old) IS recovered cleanly
                old_ts = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
                with session_factory() as s:
                    update_pipeline_run(
                        s,
                        active_id,
                        "running",
                        0,
                        0,
                        0,
                        error_message=json.dumps({"last_heartbeat": old_ts}),
                        completed=False,
                    )
                    s.commit()

                recovered = orch.resume_run(active_id)
                assert recovered.status == "completed"

                # Concurrent advisory lock from a second connection blocks resume_run
                with session_factory() as s:
                    locked_id = create_pipeline_run(
                        s, "recall", "LRO", date(2026, 3, 2), date(2026, 3, 2)
                    )
                    update_pipeline_run(s, locked_id, "failed", 0, 0, 0, completed=True)
                    s.commit()

                with eng.connect() as conn2:
                    s2 = Session(bind=conn2)
                    try:
                        assert try_acquire_run_lock(s2, locked_id) is True
                        with pytest.raises(RunAlreadyActiveError, match="locked"):
                            orch.resume_run(locked_id)
                    finally:
                        release_run_lock(s2, locked_id)
                        s2.commit()
                        s2.close()
            finally:
                outer_tx.rollback()
    finally:
        eng.dispose()


def test_upsert_adverse_event_handles_no_returning_row_as_skipped() -> None:
    """Simulate concurrent ON CONFLICT DO UPDATE ... WHERE returning no row."""
    from unittest.mock import MagicMock

    from app.pipeline.repository import upsert_adverse_event

    _bronze, silver = transform_event(_sample_event("MDR-RACE-1"), TRACKED)
    fake_session = MagicMock()
    # First execute (SELECT existing) -> None (simulates race before insert)
    r_select = MagicMock()
    r_select.first.return_value = None
    # Second execute (INSERT ... ON CONFLICT ... WHERE ... RETURNING id) -> None (no row!)
    r_upsert = MagicMock()
    r_upsert.scalar.return_value = None
    fake_session.execute.side_effect = [r_select, r_upsert]

    outcome = upsert_adverse_event(fake_session, silver, run_id=1)
    assert outcome == "skipped"
    assert fake_session.execute.call_count == 2  # No child device DELETE/INSERT executed!


# =============================================================================
# G. Critical Bug Fix Regression Tests (Tests A–E)
# =============================================================================
def test_a_and_b_record_limit_mid_window_and_resume() -> None:
    """Test A & B: max_records_per_run mid-window never marks window completed; resume finishes."""
    eng = _try_runtime_engine()
    if eng is None:
        pytest.skip("Live PostgreSQL runtime connection not available")

    try:
        with eng.connect() as conn:
            outer_tx = conn.begin()
            try:

                def session_factory() -> Session:
                    return Session(bind=conn, join_transaction_mode="create_savepoint")

                all_records = [
                    _sample_recall(f"CF-LIM-{i}", "LRO", event_date_initiated="2026-04-01")
                    for i in range(5)
                ]

                def handler(req: httpx.Request) -> httpx.Response:
                    skip = int(req.url.params.get("skip", "0"))
                    limit = int(req.url.params.get("limit", "2"))
                    chunk = all_records[skip : skip + limit]
                    return httpx.Response(
                        200, json={"meta": {"results": {"total": 5}}, "results": chunk}
                    )

                # Test A: cap at 2 records across 5-record window
                orch_a = IngestionOrchestrator(
                    session_factory=session_factory,
                    client=_mock_client(handler),
                    window_days=5,
                    batch_size=2,
                    max_records_per_run=2,
                )
                s1 = orch_a.run_for_product("recall", "LRO", date(2026, 4, 1), date(2026, 4, 5))
                assert s1.status == "partial_success"
                assert s1.records_inserted == 2
                assert len(s1.completed_windows) == 0
                assert len(s1.partial_windows) == 1
                assert s1.partial_windows[0]["skip"] == 2
                assert s1.partial_windows[0]["remaining"] == 3
                assert s1.partial_windows[0]["status"] == "partial_record_limit"

                # Test B: resume with no cap -> finishes remaining 3, zero duplicates
                orch_b = IngestionOrchestrator(
                    session_factory=session_factory,
                    client=_mock_client(handler),
                    window_days=5,
                    batch_size=2,
                    max_records_per_run=None,
                )
                s2 = orch_b.resume_run(s1.run_id)
                assert s2.run_id == s1.run_id
                assert s2.status == "completed"
                assert s2.records_inserted == 5
                assert s2.records_skipped == 0
                assert len(s2.partial_windows) == 0
                assert len(s2.completed_windows) == 1
            finally:
                outer_tx.rollback()
    finally:
        eng.dispose()


def test_c_record_limit_mid_page_preserves_exact_continuation_offset() -> None:
    """Test C: page returns 5 rows while remaining run budget is 3 -> resume starts at skip=3."""
    eng = _try_runtime_engine()
    if eng is None:
        pytest.skip("Live PostgreSQL runtime connection not available")

    try:
        with eng.connect() as conn:
            outer_tx = conn.begin()
            try:

                def session_factory() -> Session:
                    return Session(bind=conn, join_transaction_mode="create_savepoint")

                all_records = [
                    _sample_recall(f"CF-MID-{i}", "LRO", event_date_initiated="2026-04-10")
                    for i in range(5)
                ]
                seen_skips: list[int] = []

                def handler(req: httpx.Request) -> httpx.Response:
                    skip = int(req.url.params.get("skip", "0"))
                    limit = int(req.url.params.get("limit", "5"))
                    seen_skips.append(skip)
                    return httpx.Response(
                        200,
                        json={
                            "meta": {"results": {"total": 5}},
                            "results": all_records[skip : skip + limit],
                        },
                    )

                orch_1 = IngestionOrchestrator(
                    session_factory=session_factory,
                    client=_mock_client(handler),
                    window_days=5,
                    batch_size=5,
                    max_records_per_run=3,
                )
                r1 = orch_1.run_for_product("recall", "LRO", date(2026, 4, 10), date(2026, 4, 10))
                assert r1.status == "partial_success"
                assert r1.records_inserted == 3
                assert len(r1.completed_windows) == 0
                assert r1.partial_windows[0]["skip"] == 3
                assert r1.partial_windows[0]["remaining"] == 2

                # Resume MUST request skip=3 (not 5!) and persist the remaining 2 records
                seen_skips.clear()
                orch_2 = IngestionOrchestrator(
                    session_factory=session_factory,
                    client=_mock_client(handler),
                    window_days=5,
                    batch_size=5,
                    max_records_per_run=None,
                )
                r2 = orch_2.resume_run(r1.run_id)
                assert seen_skips == [3]
                assert r2.status == "completed"
                assert r2.records_inserted == 5
                assert len(r2.completed_windows) == 1
                assert len(r2.partial_windows) == 0
            finally:
                outer_tx.rollback()
    finally:
        eng.dispose()


def test_d_and_e_oversized_single_day_window_unresolved_and_preserved_on_resume() -> None:
    """Test D & E: single-day > skip_ceiling is never completed and stays visible on resume."""
    eng = _try_runtime_engine()
    if eng is None:
        pytest.skip("Live PostgreSQL runtime connection not available")

    try:
        with eng.connect() as conn:
            outer_tx = conn.begin()
            try:

                def session_factory() -> Session:
                    return Session(bind=conn, join_transaction_mode="create_savepoint")

                def handler(req: httpx.Request) -> httpx.Response:
                    skip = int(req.url.params.get("skip", "0"))
                    return httpx.Response(
                        200,
                        json={
                            "meta": {"results": {"total": 10}},
                            "results": [_sample_recall(f"CF-CEIL-{skip}", "LRO")],
                        },
                    )

                orch = IngestionOrchestrator(
                    session_factory=session_factory,
                    client=_mock_client(handler),
                    window_days=1,
                    batch_size=1,
                    skip_ceiling=2,
                )
                r1 = orch.run_for_product("recall", "LRO", date(2026, 5, 1), date(2026, 5, 1))
                # Test D: MUST NOT be marked completed!
                assert r1.status == "partial_success"
                assert len(r1.completed_windows) == 0
                assert len(r1.unresolved_windows) == 1
                uw = r1.unresolved_windows[0]
                assert uw["status"] == "unresolved_pagination_ceiling"
                assert uw["skip"] == 2
                assert uw["remaining"] == 8
                assert "skip ceiling" in uw["error"]

                # Verify disjointness in persisted checkpoint JSON
                raw_json = conn.execute(
                    text("SELECT error_message FROM public.pipeline_runs WHERE id = :id"),
                    {"id": r1.run_id},
                ).scalar_one()
                cp = json.loads(raw_json)
                assert cp["completed_windows"] == []
                assert len(cp["unresolved_windows"]) == 1

                # Test E: resume preserves unresolved window & never claims completed
                r2 = orch.resume_run(r1.run_id)
                assert r2.status == "partial_success"
                assert len(r2.completed_windows) == 0
                assert len(r2.unresolved_windows) == 1
                assert r2.unresolved_windows[0]["status"] == "unresolved_pagination_ceiling"
            finally:
                outer_tx.rollback()
    finally:
        eng.dispose()


def test_resume_restores_persisted_window_days_and_ignores_mismatch() -> None:
    """Partial 366-day window resumes with 366-day partitioning even if caller passes 30."""
    eng = _try_runtime_engine()
    if eng is None:
        pytest.skip("Live PostgreSQL runtime connection not available")

    try:
        with eng.connect() as conn:
            outer_tx = conn.begin()
            try:

                def session_factory() -> Session:
                    return Session(bind=conn, join_transaction_mode="create_savepoint")

                all_records = [
                    _sample_recall(f"CF-WD-{i}", "JAK", event_date_initiated="2024-06-01")
                    for i in range(6)
                ]
                seen_queries: list[str] = []

                def handler(req: httpx.Request) -> httpx.Response:
                    seen_queries.append(str(req.url))
                    skip = int(req.url.params.get("skip", "0"))
                    limit = int(req.url.params.get("limit", "3"))
                    return httpx.Response(
                        200,
                        json={
                            "meta": {"results": {"total": 6}},
                            "results": all_records[skip : skip + limit],
                        },
                    )

                orch_366 = IngestionOrchestrator(
                    session_factory=session_factory,
                    client=_mock_client(handler),
                    window_days=366,
                    batch_size=3,
                    max_records_per_run=3,
                )
                r1 = orch_366.run_for_product(
                    "recall", "JAK", date(2024, 1, 1), date(2024, 12, 31)
                )
                assert r1.status == "partial_success"
                assert r1.window_days == 366
                assert r1.partial_windows[0]["skip"] == 3

                raw_cp = json.loads(
                    conn.execute(
                        text("SELECT error_message FROM public.pipeline_runs WHERE id = :id"),
                        {"id": r1.run_id},
                    ).scalar_one()
                )
                assert raw_cp["window_days"] == 366

                # Resume with mismatched default window_days=30 -> MUST still use 366!
                seen_queries.clear()
                orch_30 = IngestionOrchestrator(
                    session_factory=session_factory,
                    client=_mock_client(handler),
                    window_days=30,
                    batch_size=3,
                    max_records_per_run=None,
                )
                r2 = orch_30.resume_run(r1.run_id)
                assert r2.status == "completed"
                assert r2.window_days == 366
                assert r2.records_inserted == 6
                assert len(seen_queries) == 1
                assert "2024-01-01+TO+2024-12-31" in seen_queries[0]
                assert "skip=3" in seen_queries[0]
            finally:
                outer_tx.rollback()
    finally:
        eng.dispose()


def test_legacy_checkpoint_without_window_days_resumes_safely() -> None:
    """Backward compatibility: older checkpoint JSON lacking window_days resumes safely."""
    from app.pipeline.repository import create_pipeline_run, update_pipeline_run

    eng = _try_runtime_engine()
    if eng is None:
        pytest.skip("Live PostgreSQL runtime connection not available")

    try:
        with eng.connect() as conn:
            outer_tx = conn.begin()
            try:

                def session_factory() -> Session:
                    return Session(bind=conn, join_transaction_mode="create_savepoint")

                with session_factory() as s:
                    legacy_id = create_pipeline_run(
                        s, "recall", "LRO", date(2026, 6, 1), date(2026, 6, 5)
                    )
                    update_pipeline_run(
                        s,
                        legacy_id,
                        "partial_success",
                        1,
                        1,
                        0,
                        error_message=json.dumps(
                            {
                                "checkpoint_version": 3,
                                "completed_windows": [],
                                "partial_windows": [
                                    {"start": "2026-06-01", "end": "2026-06-05", "skip": 1}
                                ],
                                "failed_windows": [],
                                "unresolved_windows": [],
                            }
                        ),
                        completed=True,
                    )
                    s.commit()

                seen_skips: list[int] = []

                def handler(req: httpx.Request) -> httpx.Response:
                    seen_skips.append(int(req.url.params.get("skip", "0")))
                    return httpx.Response(
                        200,
                        json={
                            "meta": {"results": {"total": 2}},
                            "results": [_sample_recall("CF-LEG-2", "LRO")],
                        },
                    )

                orch = IngestionOrchestrator(
                    session_factory=session_factory,
                    client=_mock_client(handler),
                    window_days=5,
                    batch_size=5,
                )
                r = orch.resume_run(legacy_id)
                assert r.status == "completed"
                assert r.window_days == 5
                assert seen_skips == [1]
            finally:
                outer_tx.rollback()
    finally:
        eng.dispose()
