# Phase 3 Test & Verification Report

> **Last Validated:** 2026-12-28  
> **Workspace:** `D:\DeviceWatch`  
> **All results below were actually executed during this session.**

---

## 1. Local & Container Test Summary

| Area | Command | Result | Details |
|---|---|---|---|
| **Python version** | `.\.venv\Scripts\python.exe --version` | **PASS** | `Python 3.11.3` |
| **Backend deps** | `.\.venv\Scripts\python.exe -m pip check` | **PASS** | `No broken requirements found.` |
| **Backend tests** | `.\.venv\Scripts\python.exe -m pytest backend\tests -v` | **PASS** | `5 passed, 1 warning in 2.13s` (`/health`, `/api/v1/health`, `/api/v1/status`, 404 JSON envelope, legacy env aliases + URL-encoded DSN + prod safety) |
| **Backend lint** | `.\.venv\Scripts\ruff.exe check backend` | **PASS** | `All checks passed!` |
| **Frontend types** | `npm --prefix frontend run typecheck` | **PASS** | `tsc --noEmit -p tsconfig.app.json` — 0 errors |
| **Frontend lint** | `npm --prefix frontend run lint` | **PASS** | `eslint .` — 0 errors, 0 warnings |
| **Frontend build** | `npm --prefix frontend run build` | **PASS** | `tsc -b && vite build` (`vite v6.4.6`) — built in `1.36s` |
| **Frontend audit** | `npm --prefix frontend audit` | **PASS** | **`found 0 vulnerabilities`** *(after upgrading `vite` `5.4.21→6.4.6`, `esbuild` `0.21.5→0.25.12`, `react-router(-dom)` `6.30.6→7.18.8`)* |
| **Docker Compose syntax** | `docker compose -f docker-compose.yml config --quiet` | **PASS** | Exit code `0` (`Docker Compose v5.8.1`) |
| **Docker image builds** | `docker compose build backend frontend` | **PASS** | Both images built cleanly |
| **Docker stack start** | `docker compose up -d` | **PASS** | `db` healthy, `backend` healthy, `frontend` up; `ollama` NOT started |
| **Health probes** | `Invoke-RestMethod http://localhost:8000/health` & `/api/v1/health` | **PASS** | Both return `status: "ok"` |
| **Frontend HTTP + CORS** | `http://localhost:5173` + CORS header check | **PASS** | HTTP `200`; `Access-Control-Allow-Origin: http://localhost:5173` |
| **PostgreSQL readiness** | `pg_isready` inside `db` | **PASS** | `/var/run/postgresql:5432 - accepting connections` |
| **Backend → DB `SELECT 1`** | Read-only SQLAlchemy query inside `backend` | **PASS** | `DB_SELECT_1: 1`, `PG_VERSION: 16.16`, `HAS_PGVECTOR_EXT_AVAIL: 1`, `PUBLIC_TABLES: 0` |
| **Schema / seed execution** | — | **NOT RUN** | Intentionally deferred to Phase 4 |
| **Optional `ollama` profile** | — | **NOT RUN** | Intentionally excluded in Phase 3 |

---

## 2. Issues Caught & Fixed

1. **Starlette 404 handler mismatch** → Updated [error_handler.py](../backend/app/middleware/error_handler.py) to catch `starlette.exceptions.HTTPException`.
2. **Ruff `UP017`** → Updated [logging.py](../backend/app/core/logging.py) to use `datetime.now(UTC)`.
3. **Legacy env alias shadowing** → Updated [config.py](../backend/app/core/config.py) so `ENVIRONMENT`, `JWT_SECRET_KEY`, and `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` are honored when Phase 3 names are unset.
4. **Single-source DB URL & password encoding** → Updated [docker-compose.yml](../docker-compose.yml) to pass `POSTGRES_*` to `backend` and [config.py](../backend/app/core/config.py) to build `effective_database_url` via `sqlalchemy.engine.URL.create`.

---

## 3. Non-Blocking Warnings

- `pytest`: 1 `StarletteDeprecationWarning` (`httpx` → `httpx2` upstream).
- `npm`: 4 advisories documented in [PHASE_3_FINAL_VALIDATION_REPORT.md](PHASE_3_FINAL_VALIDATION_REPORT.md) (no `--force` upgrade performed).
- Disk space: `C:\` has `~4.8 GB` free; `D:\` has `~154.3 GB` free (Docker WSL 2 disks and dev caches verified on `D:\`).
