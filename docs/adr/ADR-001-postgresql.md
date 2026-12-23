# ADR-001: Select PostgreSQL as the Primary Database

- **Status:** Accepted (Phase 2)
- **Date:** 2026-12-24

## Context
DeviceWatch stores structured FDA recalls (`577`), adverse events (`380,989`), nested device/narrative records, failure-mode classifications, users/roles, briefings, and immutable audit logs.

## Problem
We need a reliable database that enforces strong relational integrity (foreign keys, unique FDA identifiers, check constraints) while supporting analytical aggregations and future growth.

## Options Considered
1. **SQLite** — zero setup, file-based.
2. **MongoDB** — document store, flexible JSON.
3. **PostgreSQL 16** — mature open-source relational database with JSONB and extension ecosystem (`pgvector`).

## Decision
Use **PostgreSQL 16**.

## Reasoning
DeviceWatch requires strict constraints (`UNIQUE(mdr_report_key)`, `UNIQUE(cfres_id)`, `CHECK` constraint blocking unreviewed briefing publication), multi-table joins, concurrent API access, and native `pgvector` support. No comparative performance benchmark was run in Phase 2; the choice is driven by feature fit and reliability.

## Advantages
- ACID transactions and strong integrity constraints.
- Excellent JSONB support for flexible citation/audit metadata.
- First-class `pgvector` extension eliminates a separate vector database.
- Mature SQLAlchemy + Alembic ecosystem.

## Disadvantages
- Requires running a database service (via Docker) rather than a single local file like SQLite.
- Bulk loads of 380,989+ events require thoughtful indexing and batching.

## Consequences
- Docker Compose will use `pgvector/pgvector:pg16`.
- All schemas and migrations target PostgreSQL SQL syntax.
