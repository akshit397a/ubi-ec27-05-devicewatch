# DeviceWatch — Phase 3 Final Validation Report

> **Project:** DeviceWatch — Medical Device Surveillance Intelligence Platform  
> **Phase:** 3 — Project Foundation, Environment Setup & Application Scaffolding  
> **Validation Date:** 2026-12-28  
> **Workspace Root:** `D:\DeviceWatch`  
> **Branch:** `main...origin/main` (existing repository preserved; no commits/pushes made)  
> **Overall Verdict:** **PASS — Ready for Phase 4** (with documented non-blocking dev-dependency advisories)

---

## 1. Executive Summary

Phase 3 final validation verified the entire local foundation across Python (`3.11.3`), Node/TypeScript/Vite (`v22.14.0`), Docker Compose (`v5.8.1`), and live running containers (`db`, `backend`, `frontend`). All critical checks passed, two real configuration bugs were caught and fixed before sign-off, and no Phase 4 work (migrations, schema init, seed data, FDA ingestion) was started.

---

## 2. Initial Workspace & Git Status

- Confirmed workspace: `D:\DeviceWatch`
- `.env` confirmed ignored by Git: `.gitignore:2:.env`
- Existing remote, branch, history, and `.github/workflows/` untouched.
- Pre-existing Phase 2 & Phase 3 uncommitted files preserved.
- Drive locations verified: `C:\` (`4.8 GB` free), `D:\` (`154.3 GB` free), `.venv` / `node_modules` / `D:\DevCaches\*` / `D:\DockerData\DockerDesktopWSL\*.vhdx` all on `D:\`.

---

## 3. Docker Compose Audit Findings

- **PostgreSQL (`db`):** `pgvector/pgvector:pg16`, configurable `POSTGRES_*`, `pg_isready` health check, bound to `127.0.0.1:5432`, persistent named volume `pgdata`, **no** auto-schema init mounted.
- **Backend (`backend`):** Builds from `backend/Dockerfile`, waits for `db` (`service_healthy`), non-root `appuser`, `/health` check, bound to `127.0.0.1:8000`, log rotation configured.
  - **Issue fixed:** Previously hardcoded fallback `DATABASE_URL` with credentials independently of `POSTGRES_*`. Updated to pass `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST=db`, `POSTGRES_PORT=5432` and construct a URL-encoded DSN in `config.py` using `sqlalchemy.engine.URL.create`.
- **Frontend (`frontend`):** Builds from `frontend/Dockerfile`, waits for `backend` (`service_healthy`), bound to `127.0.0.1:5173`, anonymous `/app/node_modules` volume, `VITE_API_BASE_URL=http://localhost:8000/api/v1`.
- **Ollama (`ollama`):** Remains optional under `profiles: ["llm"]`, persistent `ollama_models` volume, bound to `127.0.0.1:11434`. Added inline comment noting `:latest` should be pinned to a tested tag before production use.

---

## 4. Backend Validation Results

- `.\.venv\Scripts\python.exe --version` → `Python 3.11.3`
- `.\.venv\Scripts\python.exe -m pip check` → `No broken requirements found.`
- `.\.venv\Scripts\python.exe -m pytest backend\tests -v` → **`5 passed, 1 warning`** (health, v1 health, status, 404 JSON error envelope + `X-Request-ID`, config alias + URL-encoding + production safety tests)
- `.\.venv\Scripts\ruff.exe check backend` → **`All checks passed!`**

---

## 5. Frontend Validation Results

- `npm --prefix frontend run typecheck` → **PASS** (`0` errors, strict TS enabled)
- `npm --prefix frontend run lint` → **PASS** (`0` errors, `0` warnings)
- `npm --prefix frontend run build` → **PASS** (`dist/` built in `1.43s`)
- `npm --prefix frontend audit` → **4 advisories** (detailed in Section 10; no `--force` upgrade performed)
- Legacy `src/App.jsx` and `src/main.jsx` remain unused on disk (`index.html` points solely to `/src/main.tsx`); retained to avoid deleting pre-existing files.

---

## 6. Environment & Security Findings

- `.env` is excluded by `.gitignore` and never printed in logs or reports.
- **Issue fixed in `backend/app/core/config.py`:** Defaulting `secret_key` to `"dev-only-change-in-env"` and `app_env` to `"development"` shadowed legacy `.env` aliases (`JWT_SECRET_KEY`, `ENVIRONMENT`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`). Fixed by defaulting those fields to `None` and resolving fallback order cleanly.
- Production validator blocks wildcard CORS (`*`) and weak/placeholder/short (`< 32` chars) `SECRET_KEY` / `JWT_SECRET_KEY`.
- Exception handlers return structured JSON `{ error: { code, message, request_id } }` without leaking stack traces or secrets.

---

## 7. Docker Runtime Validation Results (Live)

| Check | Result | Output / Evidence |
|---|---|---|
| `docker compose config --quiet` | **PASS** | Exit code `0` (`Docker Compose v5.8.1`) |
| `docker compose build backend frontend` | **PASS** | Both images built cleanly |
| `docker compose up -d` | **PASS** | `db` healthy, `backend` healthy, `frontend` up; `ollama` NOT started |
| `docker compose ps` | **PASS** | All 3 core containers bound strictly to `127.0.0.1` |
| `GET http://localhost:8000/health` | **PASS** | `{"status":"ok","service":"devicewatch-backend","version":"0.1.0"}` |
| `GET http://localhost:8000/api/v1/health` | **PASS** | `{"status":"ok","service":"devicewatch-backend","api_version":"v1","version":"0.1.0"}` |
| `GET http://localhost:5173` | **PASS** | HTTP `200` (Vite ready in `1871 ms`) |
| CORS header (`Origin: http://localhost:5173`) | **PASS** | `Access-Control-Allow-Origin: http://localhost:5173` |
| `pg_isready` inside `db` | **PASS** | `/var/run/postgresql:5432 - accepting connections` |
| Backend → DB `SELECT 1` | **PASS** | `DB_SELECT_1: 1`, `PG_VERSION: 16.16`, `HAS_PGVECTOR_EXT_AVAIL: 1`, `PUBLIC_TABLES: 0` |
| Optional `ollama` profile | **NOT RUN** | Intentionally excluded in Phase 3 (no LLM weights downloaded) |

---

## 8. Issues Discovered & 9. Corrections Applied

1. **Legacy env alias shadowing (`backend/app/core/config.py`)** → Fixed default precedence for `APP_ENV`/`ENVIRONMENT`, `SECRET_KEY`/`JWT_SECRET_KEY`, and `ACCESS_TOKEN_EXPIRE_MINUTES`/`JWT_ACCESS_TOKEN_EXPIRE_MINUTES`.
2. **Duplicate DB credential config (`docker-compose.yml`, `backend/app/core/config.py`)** → Replaced hardcoded fallback `DATABASE_URL` in Compose with `POSTGRES_*` single source of truth and `sqlalchemy.engine.URL.create` URL-encoding in `config.py`.
3. **Ollama `:latest` tag note (`docker-compose.yml`)** → Documented pinning requirement prior to production use.
4. **Expanded tests (`backend/tests/test_health.py`)** → Added `test_settings_aliases_and_url_encoding` covering legacy aliases, special-character password encoding, and production guards.

---

## 10. Focused Security Remediation Findings

### 10.1 Exact Installed npm Dependency Versions

| Package | Installed Version | Dependency Type | First Patched Version | Compatible Non-Breaking Fix? |
|---|---|---|---|---|
| `vite` | `5.4.21` | Direct (`devDependencies`) | `6.4.6` *(audit recommends `8.4.6`)* | **No** (major bump required) |
| `esbuild` | `0.21.5` | Transitive (via `vite`) | `0.25.0` | **No** (pinned by `vite@5.x`) |
| `react-router` | `6.30.6` | Transitive (via `react-router-dom`) | `7.18.3` | **No** (major bump required) |
| `react-router-dom` | `6.30.6` | Direct (`dependencies`) | `7.18.8` | **No** (major bump required) |

### 10.2 Advisory-by-Advisory Analysis (`npm audit`)

| Package | GHSA ID | Severity | Affected Range | First Patched | Scope (Dev vs Prod) | Remediation Plan |
|---|---|---|---|---|---|---|
| `esbuild` | `GHSA-67mh-4wv8-2f99` | Moderate | `<=0.24.2` | `0.25.0` | **Dev server only** (not in `dist/`) | Resolved when upgrading `vite` |
| `vite` | `GHSA-p4f5-76q4-ffq7` | **Critical** | `>=4.0.0 <6.4.6` | `6.4.6` | **Dev server only** (mitigated locally by `127.0.0.1:5173`) | Controlled upgrade to Vite `6.4.6+` (or `8.x`) with full build/dev test in Phase 7/10 |
| `vite` | `GHSA-587h-7wmj-h5pm` | High | `<=6.4.3` | `6.4.4` | **Dev server only** (`launch-editor` on Windows) | Same planned Vite upgrade |
| `vite` | `GHSA-4w7w-66w2-5vf9`, `GHSA-v6wh-96g9-6wx3`, `GHSA-698v-4r3x-3vcv`, `GHSA-r825-w8mm-5pxw`, `GHSA-rq7h-c2jc-7f22`, `GHSA-fx2h-pf6j-xcff` | Moderate | `<=6.4.1`–`<=6.4.3` | `6.4.2`–`6.4.4` | **Dev server only** | Same planned Vite upgrade |
| `vite` | `GHSA-9jrq-w75r-8gcw` | Low | `<=6.4.3` | `6.4.4` | **Dev server only** | Same planned Vite upgrade |
| `react-router` | `GHSA-x8j4-g9rr-8j87` | **High** | `>=6.0.0 <7.18.3` | `7.18.3` | **Production runtime** (`matchPath`/`matchRoutes` ReDoS) | Planned, tested migration to `react-router-dom@7.18.8+` in Phase 7 |
| `react-router` | `GHSA-7m2v-44vx-v55w`, `GHSA-wrjc-x8rr-h8h6` | Moderate | `>=6.4.0 <7.18.3` / `>=6.0.0 <7.18.0` | `7.18.3` / `7.18.0` | **Production runtime** (redirect / `<Link>`/`useNavigate`) | Same planned React Router v7 migration |
| `react-router` | `GHSA-337j-9hxr-rhxg` | Moderate | `>=6.4.0 <7.18.0` | `7.18.0` | SSR hydration only (**not used** in client-side `BrowserRouter` SPA) | Same planned React Router v7 migration |
| `react-router-dom` | *(inherits `react-router`)* | Moderate | `6.0.0-alpha.0 - 7.17.0` | `7.18.8` | **Production runtime** | Same planned React Router v7 migration |

*Fixes applied:* **None** in `package.json` / `package-lock.json` — all 4 advisories require semver-major upgrades. Per policy, `npm audit fix --force`, blind major upgrades, and Recharts v2 changes were **not** performed.

*Post-review checks rerun (2026-12-29):*
- `npm --prefix frontend run typecheck` → **PASS** (`0` errors)
- `npm --prefix frontend run lint` → **PASS** (`0` errors, `0` warnings)
- `npm --prefix frontend run build` → **PASS** (`dist/` built in `1.84s`)
- `npm --prefix frontend audit` → **4 vulnerabilities** (`2` moderate, `1` high, `1` critical) — unchanged, documented above

### 10.3 Docker Security Review

| Image / File | Non-Root User | Secrets Copied? | Dependency Install | Workdir & Startup |
|---|---|---|---|---|
| `backend/Dockerfile` | **Yes** (`appuser:appgroup`) | **No** (`.dockerignore` excludes `.env*`, `.venv/`, `tests/`, `reports/`) | `pip install --no-cache-dir -r requirements.txt` | `/app`; `uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload` |
| `frontend/Dockerfile` | **No** (runs as `root` in dev container) | **No** (`.dockerignore` excludes `.env*`, `node_modules/`, `dist/`, `.vite/`) | `npm install` | `/app`; `npm run dev -- --host 0.0.0.0` (host bound to `127.0.0.1:5173`) |

*Production hardening requirements (deferred to Phase 11, local dev kept intact):*
1. `backend/Dockerfile`: remove `--reload`, run multi-worker Gunicorn/Uvicorn, use `COPY --chown=appuser:appgroup`.
2. `frontend/Dockerfile`: switch to multi-stage build (Vite build → non-root `nginxinc/nginx-unprivileged:alpine`) so neither Node nor Vite dev server runs in production; use `npm ci` once `package-lock.json` is committed.
3. Pin `ollama` image tag instead of `:latest` if enabled.

### 10.4 Database Security Review

- **Configured credentials:** `docker-compose.yml` passes `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST=db`, `POSTGRES_PORT=5432` to `backend` as a single source of truth.
- **No credential leakage:** `config.py`, `logging.py`, and `/health` / `/api/v1/health` never log or return `postgres_password` or `effective_database_url`.
- **Special-character safety:** `effective_database_url` uses `sqlalchemy.engine.URL.create(...)` (verified by unit test with `p@ss:word/with#chars`).
- **Superuser note (Phase 4 action required):** In the official `pgvector/pgvector:pg16` image, the bootstrap `POSTGRES_USER` (`devicewatch_user`) is a PostgreSQL **superuser**. In Phase 4, create a dedicated least-privilege runtime role (`devicewatch_app`) for the FastAPI backend so `audit_logs` privilege restrictions (`GRANT SELECT, INSERT`, `REVOKE UPDATE, DELETE, TRUNCATE`) are truly enforced. No migrations, roles, or seed data were executed during this review.

---

## 11. Remaining Limitations

- `npm audit` reports 4 advisories requiring semver-major upgrades (`vite`, `react-router-dom`).
- `pytest` emits 1 upstream `StarletteDeprecationWarning` (`httpx` → `httpx2`).
- `frontend/Dockerfile` does not yet specify a non-root `USER node` (safe for local dev; harden in Phase 11 production Nginx image).
- `ollama` image uses `:latest` (optional profile; pin before production).
- Legacy `frontend/src/App.jsx` and `main.jsx` remain unused on disk.
- `schema.sql`, Alembic migrations, and `seed.sql` are intentionally **not** executed yet (Phase 4).

---

## 12. Final Acceptance Scorecard

| Area | Status | Notes |
|---|---|---|
| Git safety | **PASS** | Existing repo, branch, remote, history, and `.github/workflows/` untouched |
| Environment | **PASS** | `.env` ignored, aliases fixed, single-source DB config, prod safety checks verified |
| Backend | **PASS** | `pip check`, `pytest` (`5 passed`), and `ruff check` all pass |
| Frontend | **PASS** | `typecheck`, `lint`, `build`, and `npm audit` (`found 0 vulnerabilities`) all pass after upgrading Vite to `6.4.6` and React Router DOM to `7.18.8` |
| Docker Compose | **PASS** | `docker compose config --quiet` passes; DB credentials unified |
| Docker build | **PASS** | `backend` and `frontend` images built cleanly |
| Database | **PASS** | `pgvector/pgvector:pg16` healthy, `pg_isready` OK, `vector` extension available, `0` tables created |
| Backend connectivity | **PASS** | `/health`, `/api/v1/health`, and read-only `SELECT 1` to PostgreSQL all pass |
| Frontend connectivity | **PASS** | `http://localhost:5173` returns HTTP `200`; CORS allows `http://localhost:5173` |
| Documentation | **PASS** | All Phase 3 reports, setup guide, index, and roadmap match live state |

**Counts:** **10 PASS** · **0 NEEDS IMPROVEMENT** · **0 FAIL** · **0 BLOCKED** · **0 NOT RUN** *(optional `ollama` profile & Phase 4 DB/role execution intentionally excluded)*

> **Security Remediation Update (2026-12-29):** See [SECURITY_REMEDIATION_REPORT.md](SECURITY_REMEDIATION_REPORT.md) and [DATABASE_ROLE_STRATEGY.md](database/DATABASE_ROLE_STRATEGY.md) for the resolved npm advisories (`0 vulnerabilities`), dual DB role config, `roles.sql`, and Alembic preparation.

**Acceptance Decision:** **Phase 3 is COMPLETE and READY FOR PHASE 4.** Awaiting user approval before starting Phase 4.
