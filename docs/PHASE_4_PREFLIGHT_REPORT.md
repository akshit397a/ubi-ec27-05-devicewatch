# Phase 4 Preflight Inspection Report

> **Date:** 2026-12-29  
> **Workspace:** `D:\DeviceWatch`  
> **Mode:** Read-only inspection (no database modifications made)

---

## 1. Environment & Container Status

| Item | Observed Value | Status |
|---|---|---|
| `devicewatch-db` | `pgvector/pgvector:pg16` — Up 23h (`healthy`), `127.0.0.1:5432->5432/tcp` | **PASS** |
| `devicewatch-backend` | `devicewatch-backend` — Up 23h (`healthy`), `127.0.0.1:8000->8000/tcp` | **PASS** |
| `devicewatch-frontend` | `devicewatch-frontend` — Up 23h, `127.0.0.1:5173->5173/tcp` | **PASS** |
| Mounted DB Volume | `volume:devicewatch_pgdata -> /var/lib/postgresql/data` | **PASS** |
| `C:\` Free Space | `13.8 GB` (`228.2 GB` total) | **PASS** |
| `D:\` Free Space | `146.5 GB` (`228.9 GB` total) | **PASS** |

---

## 2. Live PostgreSQL Inspection

| Check | Observed Value |
|---|---|
| PostgreSQL Version | `16.16 (Debian 16.16-1.pgdg13+1)` |
| Target Database | `devicewatch` |
| Database Owner | `devicewatch_user` (existing bootstrap superuser) |
| Custom Roles | `devicewatch_user` only (`devicewatch_app` not yet created) |
| Non-system Schemas | `public` (owner: `pg_database_owner` — default in PG 15/16) |
| Existing Tables in `public` | `0` |
| Existing Sequences in `public` | `0` |
| Existing Functions in `public` | `0` |
| Existing Triggers in `public` | `0` |
| Installed Extensions | `plpgsql 1.0` |
| `pgvector` Availability | `vector 1.0.0` (available) |
| Active Connections | `1` (preflight query only) |
| Alembic Migration History | None (`backend/alembic/versions/` did not yet exist) |

---

## 3. `.env` Key Check (Values Redacted)

Keys present: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_PORT`, `DATABASE_URL`, `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`, `CORS_ORIGINS`, `ENVIRONMENT`, `LOG_LEVEL`, `OPENFDA_API_KEY`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `EMBEDDING_MODEL`, `EMBEDDING_DIMENSION`, `VITE_API_BASE_URL`.

*Finding:* `APP_DB_USER` and `APP_DB_PASSWORD` are **not yet configured** in `.env`. Per safety rules, no secrets are printed or requested in chat.

---

## 4. Discrepancy Caught Before Deployment

- **Schema `public` owner is `pg_database_owner` (standard PostgreSQL 16 default),** not `devicewatch_user` directly.
- **Resolution:** Updated `docs/database/roles.sql` ownership preflight to allow `pg_database_owner` for schema `public` (since the database `devicewatch` itself is verified to be owned by `devicewatch_admin` or `devicewatch_user`).

---

## 5. Planned Controlled Phase 4 Operations

1. Create initial Alembic migration (`backend/alembic/versions/0001_initial_schema.py`) deploying `docs/database/schema.sql` as the single source of truth (reversible `downgrade` documented clearly as dropping tables in dependency order — **never** run automatically).
2. Run `alembic upgrade head` using the admin/bootstrap role (`devicewatch_user`).
3. Execute `docs/database/seed.sql` (and verify idempotency on rerun).
4. Execute `docs/database/roles.sql` to create `devicewatch_app` with strict least-privilege grants (no password hardcoded; leave password assignment for interactive `\password devicewatch_app` / local `.env` setup).
5. Run comprehensive admin positive, runtime positive, runtime negative (`42501`), and integrity tests inside `BEGIN ... ROLLBACK` (plus standalone `CREATE DATABASE`).
6. Produce all Phase 4 reports, permission matrix, and recovery guide.
