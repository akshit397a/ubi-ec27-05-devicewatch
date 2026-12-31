# Phase 5 Data Reconciliation Report

> **Date:** 2026-12-30  
> **Research Window:** `2023-12-24` to `2026-12-24`

## 1. Phase 1 Research Baseline vs Current Ingested State

| Product Code | Baseline Recalls | Ingested Recalls | Baseline Adverse Events | Ingested Adverse Events | Notes |
|---|---:|---:|---:|---:|---|
| `FPA` | 179 | 0 *(backfill pending)* | 327,724 | 0 *(backfill pending)* | Adaptive window splitting built for `> 25,000` skip ceiling |
| `LRO` | 239 | 0 *(backfill pending)* | 15,567 | 0 *(backfill pending)* | — |
| `JWH` | 40 | 0 *(backfill pending)* | 27,689 | 0 *(backfill pending)* | — |
| `JAK` | 96 | **5** *(2024 smoke test)* | 635 | **5** *(2024 smoke test)* | API reported `23` recalls & `212` events for CY 2024 |
| `DQY` | 23 | 0 *(backfill pending)* | 9,374 | 0 *(backfill pending)* | — |
| **TOTAL** | **577** | **5** | **380,989** | **5** | Smoke test only — full backfill **not** claimed |

## 2. Known Reconciliation Factors for Full Backfill

- openFDA continuously adds/updates historical records; exact live totals may differ slightly from the Phase 1 snapshot.
- Multi-product-code MDR reports are preserved at full fidelity in `adverse_event_devices`, while `adverse_events.primary_product_code` uses the lowest `device_sequence` tracked code.
- Setting an optional `OPENFDA_API_KEY` in `.env` raises daily limits from `1,000` to `120,000` requests/day before running the full `FPA` backfill.
