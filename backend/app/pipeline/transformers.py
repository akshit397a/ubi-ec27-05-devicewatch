"""Bronze hashing and Silver normalization/validation for openFDA records."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

PLACEHOLDER_VALUES = {"", "n/a", "na", "unknown", "none", "null", "*"}
_UPPER_CODE_RE = re.compile(r"^[A-Z0-9]{1,10}$")


class RecordValidationError(ValueError):
    """Raised when a raw FDA record fails mandatory Silver validation rules."""

    def __init__(self, rule_id: str, reason: str) -> None:
        self.rule_id = rule_id
        self.reason = reason
        super().__init__(f"[{rule_id}] {reason}")


@dataclass(frozen=True)
class BronzeRecord:
    source_api: str
    source_record_id: str
    product_code: str | None
    payload: dict[str, Any]
    payload_hash: str


@dataclass(frozen=True)
class RecallSilver:
    cfres_id: str
    product_res_number: str | None
    product_code: str
    event_date_initiated: date
    event_date_terminated: date | None
    recall_status: str | None
    recalling_firm: str | None
    product_description: str | None
    reason_for_recall: str | None
    source_file: str | None
    record_hash: str


@dataclass(frozen=True)
class EventDeviceSilver:
    device_sequence: int
    product_code: str | None
    brand_name: str | None
    generic_name: str | None
    manufacturer_name: str | None
    model_number: str | None
    udi_di: str | None


@dataclass(frozen=True)
class EventNarrativeSilver:
    text_type_code: str | None
    narrative_text: str
    text_hash: str


@dataclass(frozen=True)
class AdverseEventSilver:
    mdr_report_key: str
    report_number: str | None
    primary_product_code: str
    date_received: date
    date_of_event: date | None
    event_type: str | None
    manufacturer_name: str | None
    source_file: str | None
    record_hash: str
    devices: list[EventDeviceSilver]
    narratives: list[EventNarrativeSilver]


def canonical_json_hash(data: Any) -> str:
    """Deterministic SHA-256 hex digest of canonical JSON representation."""
    encoded = json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str
    )
    return hashlib.sha256(encoded.encode("utf-8", errors="replace")).hexdigest()


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def sanitize_text(
    value: Any, max_len: int | None = None, treat_placeholders_as_null: bool = True
) -> str | None:
    """Strip null bytes, trim whitespace, normalize placeholders to None, and enforce max_len."""
    if value is None:
        return None
    if isinstance(value, (list, dict)):
        return None
    cleaned = str(value).replace("\x00", "").strip()
    if treat_placeholders_as_null and cleaned.lower() in PLACEHOLDER_VALUES:
        return None
    if not cleaned:
        return None
    if max_len is not None and len(cleaned) > max_len:
        cleaned = cleaned[:max_len]
    return cleaned


def normalize_product_code(value: Any) -> str | None:
    """Trim and uppercase a product code if non-empty and valid format."""
    cleaned = sanitize_text(value, max_len=10)
    if cleaned is None:
        return None
    upper = cleaned.upper()
    return upper if _UPPER_CODE_RE.match(upper) else None


def parse_fda_date(value: Any) -> date | None:
    """Parse FDA date formats: YYYYMMDD or YYYY-MM-DD (or ISO datetime prefix)."""
    cleaned = sanitize_text(value)
    if cleaned is None:
        return None
    # Strip trailing time component if present
    token = cleaned.split("T", 1)[0].strip()
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(token, fmt).date()
        except ValueError:
            continue
    return None


def _first_str(value: Any, max_len: int | None = None) -> str | None:
    if isinstance(value, list):
        for item in value:
            s = sanitize_text(item, max_len=max_len)
            if s is not None:
                return s
        return None
    return sanitize_text(value, max_len=max_len)


def transform_recall(
    raw: dict[str, Any],
    tracked_codes: set[str],
    source_ref: str = "openfda://device/recall.json",
) -> tuple[BronzeRecord, RecallSilver]:
    """Validate and transform a raw openFDA recall payload into Bronze + Silver records."""
    if not isinstance(raw, dict):
        raise RecordValidationError("VAL-00", "Raw recall record is not a JSON object")

    cfres_id = sanitize_text(raw.get("cfres_id"), max_len=64)
    if not cfres_id:
        raise RecordValidationError("VAL-01", "Missing required cfres_id")

    product_code = normalize_product_code(raw.get("product_code"))
    if not product_code or product_code not in tracked_codes:
        raise RecordValidationError(
            "VAL-02", f"Product code {product_code!r} is not in tracked devices"
        )

    event_date_initiated = parse_fda_date(raw.get("event_date_initiated"))
    if event_date_initiated is None:
        raise RecordValidationError("VAL-03", "Missing or invalid event_date_initiated")

    event_date_terminated = parse_fda_date(raw.get("event_date_terminated"))
    product_res_number = sanitize_text(raw.get("product_res_number"), max_len=64)
    recall_status = sanitize_text(raw.get("recall_status"), max_len=100)
    recalling_firm = sanitize_text(raw.get("recalling_firm"), max_len=255)
    product_description = sanitize_text(raw.get("product_description"))
    reason_for_recall = sanitize_text(raw.get("reason_for_recall"))

    payload_hash = canonical_json_hash(raw)
    bronze = BronzeRecord(
        source_api="recall",
        source_record_id=cfres_id,
        product_code=product_code,
        payload=raw,
        payload_hash=payload_hash,
    )

    silver_body = {
        "cfres_id": cfres_id,
        "product_res_number": product_res_number,
        "product_code": product_code,
        "event_date_initiated": event_date_initiated.isoformat(),
        "event_date_terminated": event_date_terminated.isoformat()
        if event_date_terminated
        else None,
        "recall_status": recall_status,
        "recalling_firm": recalling_firm,
        "product_description": product_description,
        "reason_for_recall": reason_for_recall,
    }
    silver = RecallSilver(
        cfres_id=cfres_id,
        product_res_number=product_res_number,
        product_code=product_code,
        event_date_initiated=event_date_initiated,
        event_date_terminated=event_date_terminated,
        recall_status=recall_status,
        recalling_firm=recalling_firm,
        product_description=product_description,
        reason_for_recall=reason_for_recall,
        source_file=sanitize_text(source_ref, max_len=500),
        record_hash=canonical_json_hash(silver_body),
    )
    return bronze, silver


def transform_event(
    raw: dict[str, Any],
    tracked_codes: set[str],
    source_ref: str = "openfda://device/event.json",
) -> tuple[BronzeRecord, AdverseEventSilver]:
    """Validate and transform a raw openFDA adverse-event payload into Bronze + Silver records.

    Multi-product-code rule (Phase 2/4 specification):
      - Preserve ALL entries in `device[]` inside `adverse_event_devices`.
      - Deterministically select `primary_product_code` as the tracked product code
        appearing at the LOWEST `device_sequence` (FDA's primary device order).
    """
    if not isinstance(raw, dict):
        raise RecordValidationError("VAL-00", "Raw adverse-event record is not a JSON object")

    mdr_report_key = sanitize_text(raw.get("mdr_report_key"), max_len=64)
    if not mdr_report_key:
        raise RecordValidationError("VAL-04", "Missing required mdr_report_key")

    date_received = parse_fda_date(raw.get("date_received"))
    if date_received is None:
        raise RecordValidationError("VAL-05", "Missing or invalid date_received")

    raw_devices = raw.get("device")
    if not isinstance(raw_devices, list) or not raw_devices:
        raise RecordValidationError("VAL-06", "Missing or empty device[] array")

    devices: list[EventDeviceSilver] = []
    primary_product_code: str | None = None
    primary_manufacturer: str | None = None

    for seq_idx, item in enumerate(raw_devices):
        if not isinstance(item, dict):
            continue
        code = normalize_product_code(item.get("device_report_product_code"))
        mfr = sanitize_text(item.get("manufacturer_d_name"), max_len=255)
        devices.append(
            EventDeviceSilver(
                device_sequence=seq_idx,
                product_code=code,
                brand_name=sanitize_text(item.get("brand_name"), max_len=255),
                generic_name=sanitize_text(item.get("generic_name"), max_len=255),
                manufacturer_name=mfr,
                model_number=sanitize_text(item.get("model_number"), max_len=120),
                udi_di=sanitize_text(item.get("udi_di"), max_len=120),
            )
        )
        if primary_product_code is None and code is not None and code in tracked_codes:
            primary_product_code = code
            primary_manufacturer = mfr

    if primary_product_code is None:
        raise RecordValidationError("VAL-06", "No device[] entry matches a tracked product code")

    # Deduplicate mdr_text[] entries by (text_type_code, text_hash)
    narratives: list[EventNarrativeSilver] = []
    seen_narratives: set[tuple[str | None, str]] = set()
    raw_texts = raw.get("mdr_text")
    if isinstance(raw_texts, list):
        for entry in raw_texts:
            if not isinstance(entry, dict):
                continue
            body = sanitize_text(entry.get("text"), treat_placeholders_as_null=False)
            if not body:
                continue
            text_type = sanitize_text(entry.get("text_type_code"), max_len=100)
            t_hash = text_sha256(body)
            dedup_key = (text_type, t_hash)
            if dedup_key in seen_narratives:
                continue
            seen_narratives.add(dedup_key)
            narratives.append(
                EventNarrativeSilver(
                    text_type_code=text_type,
                    narrative_text=body,
                    text_hash=t_hash,
                )
            )

    report_number = sanitize_text(raw.get("report_number"), max_len=64)
    date_of_event = parse_fda_date(raw.get("date_of_event"))
    event_type = _first_str(raw.get("event_type"), max_len=100)

    payload_hash = canonical_json_hash(raw)
    bronze = BronzeRecord(
        source_api="event",
        source_record_id=mdr_report_key,
        product_code=primary_product_code,
        payload=raw,
        payload_hash=payload_hash,
    )

    silver_body = {
        "mdr_report_key": mdr_report_key,
        "report_number": report_number,
        "primary_product_code": primary_product_code,
        "date_received": date_received.isoformat(),
        "date_of_event": date_of_event.isoformat() if date_of_event else None,
        "event_type": event_type,
        "manufacturer_name": primary_manufacturer,
        "devices": [
            {
                "seq": d.device_sequence,
                "code": d.product_code,
                "brand": d.brand_name,
                "generic": d.generic_name,
                "mfr": d.manufacturer_name,
                "model": d.model_number,
                "udi": d.udi_di,
            }
            for d in devices
        ],
        "narratives": [(n.text_type_code, n.text_hash) for n in narratives],
    }
    silver = AdverseEventSilver(
        mdr_report_key=mdr_report_key,
        report_number=report_number,
        primary_product_code=primary_product_code,
        date_received=date_received,
        date_of_event=date_of_event,
        event_type=event_type,
        manufacturer_name=primary_manufacturer,
        source_file=sanitize_text(source_ref, max_len=500),
        record_hash=canonical_json_hash(silver_body),
        devices=devices,
        narratives=narratives,
    )
    return bronze, silver
