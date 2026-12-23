# ADR-003: Adopt Bronze–Silver–Gold Data Pipeline Architecture

- **Status:** Accepted (Phase 2)
- **Date:** 2026-12-24

## Context
DeviceWatch ingests data from two openFDA APIs (`device/recall.json` and `device/event.json`) with different date formats, nested arrays, and severe volume skew (`FPA` = 327,724 events).

## Problem
Directly overwriting database tables from raw API responses loses source evidence, makes cleaning bugs hard to recover from, and forces dashboards to scan raw records repeatedly.

## Options Considered
1. **Direct API → Operational DB** — simplest initially, fragile over time.
2. **Bronze–Silver–Gold (Medallion) architecture** — staged raw, cleaned, and aggregated layers.

## Decision
Adopt the **Bronze–Silver–Gold** architecture.

## Reasoning
Preserving untouched raw JSON in Bronze lets us re-run Silver cleaning and Gold aggregations whenever a bug is fixed or a new failure-mode rule is added — without re-fetching 380,989+ events from FDA rate-limited endpoints.

## Advantages
- Full traceability and reprocessing from raw source responses.
- Clean separation between ingestion, validation/deduplication, and analytics.
- Fast dashboard queries from pre-aggregated Gold summaries.

## Disadvantages
- Uses more local disk space (storing raw JSON alongside cleaned data).
- More pipeline stages to document and orchestrate.

## Consequences
- `data/bronze/`, `data/silver/`, and `data/gold/` directories are git-ignored.
- Every Silver record tracks `source_file` and `ingestion_run_id`.
