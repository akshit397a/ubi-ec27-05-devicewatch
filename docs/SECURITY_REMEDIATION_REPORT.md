# DeviceWatch — Frontend Security Remediation & Database Role Preparation Report

> **Date:** 2026-12-29  
> **Workspace:** `D:\DeviceWatch`  
> **Git / CI Status:** Existing repository, branch (`main`), remote, history, and `.github/workflows/` untouched; no commits/pushes made  
> **Phase 4 Execution Status:** **STOPPED** — role script and Alembic prepared only; NO migrations, role creation, seed data, or FDA ingestion executed

---

## 1. Frontend Dependency Remediation Results

Upgraded **only** the two direct vulnerable packages to the smallest stable patched releases (zero `npm audit fix --force`, Recharts v2 preserved, React 18 preserved, existing `BrowserRouter`/`Routes`/`Route`/`NavLink`/`Link`/`Outlet` architecture unchanged):

| Package | Before | After | Status |
|---|---|---|---|
| `vite` | `5.4.21` | **`6.4.6`** | **PASS** — resolves all 9 Vite advisories (incl. critical `GHSA-p4f5-76q4-ffq7`) |
| `esbuild` | `0.21.5` | **`0.25.12`** | **PASS** — resolved via `vite@6.4.6` (`GHSA-67mh-4wv8-2f99`) |
| `react-router` | `6.30.6` | **`7.18.8`** | **PASS** — resolved via `react-router-dom@7.18.8` (incl. high `GHSA-x8j4-g9rr-8j87`) |
| `react-router-dom` | `6.30.6` | **`7.18.8`** | **PASS** — compatible with React `>=18`; no routing code changes needed |
| `recharts` | `2.15.4` | `2.15.4` | Preserved untouched |

- **Before:** `4 vulnerabilities (2 moderate, 1 high, 1 critical)`
- **After:** **`found 0 vulnerabilities`**

---

## 2. Database Role & Alembic Preparation

Prepared least-privilege separation between administration and FastAPI runtime without altering the running PostgreSQL container or deleting `pgdata`:

- **[docs/database/roles.sql](database/roles.sql)** *(new — NOT executed)*:
  - Creates/enforces `devicewatch_app` with `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`.
  - Contains **no hardcoded passwords** (set interactively with `\password devicewatch_app` in Phase 4).
  - Grants `CONNECT`, schema `USAGE` (revokes `CREATE` on `public`), explicit per-table grants, sequence `USAGE`/`SELECT`, and **strict `SELECT, INSERT` only** on `audit_logs` (`REVOKE UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER`).
  - Avoids blanket `ALTER DEFAULT PRIVILEGES ... ALL`.
- **[docs/database/DATABASE_ROLE_STRATEGY.md](database/DATABASE_ROLE_STRATEGY.md)** *(new)*: Full two-role architecture, credential separation, 4-layer `audit_logs` defense, and Phase 4 verification test matrix (all marked `NOT RUN`).
- **[backend/app/core/config.py](../backend/app/core/config.py)**: Added separated `admin_database_url` (Alembic/admin only) and `app_database_url` (FastAPI runtime), both safely URL-encoded via `sqlalchemy.engine.URL.create(...)`.
- **[backend/alembic.ini](../backend/alembic.ini)** & **[backend/alembic/env.py](../backend/alembic/env.py)** *(new — NO migrations generated/run)*: Configured to read `settings.admin_database_url` dynamically with `%` escaping for `configparser`.
- **[.env.example](../.env.example)** & **[docker-compose.yml](../docker-compose.yml)**: Documented `APP_DB_USER` / `APP_DB_PASSWORD` placeholders and passed them optionally to `backend` without disturbing existing local credentials or volumes.

---

## 3. Validation Results

| Check | Status | Actual Output |
|---|---|---|
| `npm --prefix frontend run typecheck` | **PASS** | `tsc --noEmit -p tsconfig.app.json` — `0` errors |
| `npm --prefix frontend run lint` | **PASS** | `eslint .` — `0` errors, `0` warnings |
| `npm --prefix frontend run build` | **PASS** | `vite v6.4.6` production build in `1.36s` |
| `npm --prefix frontend audit` | **PASS** | **`found 0 vulnerabilities`** |
| `.\.venv\Scripts\python.exe -m pip check` | **PASS** | `No broken requirements found.` |
| `.\.venv\Scripts\python.exe -m pytest backend\tests -v` | **PASS** | `5 passed, 1 warning` (tests both admin & app URL encoding + alias precedence) |
| `.\.venv\Scripts\ruff.exe check backend` | **PASS** | `All checks passed!` (after fixing `I001` in `alembic/env.py`) |
| `docker compose config --quiet` | **PASS** | Exit code `0` |
| `docker compose ps` | **PASS** | `db` healthy, `backend` healthy, `frontend` up (`pgdata` intact) |
| Role creation (`roles.sql`) | **NOT RUN** | Awaits explicit user approval & passwords (Phase 4) |
| Alembic migrations / `schema.sql` / `seed.sql` | **NOT RUN** | Awaits explicit user approval (Phase 4) |
| Phase 4 role/audit runtime tests | **NOT RUN** | Matrix prepared in `DATABASE_ROLE_STRATEGY.md` |

---

## 4. Remaining Risks & Actions Requiring User Approval

- **`frontend/Dockerfile` dev container:** Runs as `root` in local dev only (host bound to `127.0.0.1:5173`); harden to multi-stage non-root Nginx in Phase 11.
- **`frontend` container image:** Not rebuilt during this task (to avoid unnecessary rebuilds); run `docker compose build frontend` next time you restart the containerized frontend so it picks up Vite `6.4.6` and React Router `7.18.8`.
- **Existing local PostgreSQL bootstrap role:** The running Phase 3 `pgdata` volume uses `devicewatch_user` as its bootstrap superuser. In Phase 4, decide whether to keep `devicewatch_user` as the admin role or rename it to `devicewatch_admin`, set strong `POSTGRES_PASSWORD` and `APP_DB_PASSWORD` in `.env`, then approve execution of `schema.sql` (via Alembic), `seed.sql`, and `roles.sql`.
- **`pytest` warning:** 1 upstream `StarletteDeprecationWarning` (`httpx` → `httpx2`).
- **`ollama:latest`:** Optional profile; pin to a tested tag before production use.
