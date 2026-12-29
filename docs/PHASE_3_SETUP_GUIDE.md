# DeviceWatch — Phase 3 Local Setup Guide

> **Platform:** Windows (PowerShell 5.1 / 7+)  
> **Phase:** 3 — Project Foundation & Environment Setup

---

## 1. Prerequisites

| Tool | Verified Version | Purpose |
|---|---|---|
| Python | `3.11.3` | FastAPI backend, pytest, Ruff |
| Node.js | `v22.14.0` | React + TypeScript + Vite frontend |
| npm | `11.2.0` | Frontend dependencies |
| Git | `2.47.1.windows.2` | Version control (existing repo on `main`) |
| Docker / Compose | `29.10.2` / `v5.8.1` | Optional containerized local stack (PostgreSQL 16 + pgvector) |

> **Disk Space Tip:** Keep virtual environments, caches, and Docker WSL 2 disks on `D:\` (154+ GB free) rather than `C:\` (~4.8 GB free). Verified setup: `D:\DevCaches\{pip,npm,hf,ollama}` and `D:\DockerData\DockerDesktopWSL\`.

---

## 2. Environment Configuration

Copy the template if `.env` does not already exist:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit `.env` locally to set strong values for `SECRET_KEY` / `JWT_SECRET_KEY` and `POSTGRES_PASSWORD`. **Never commit `.env` to Git.**

| Variable | Required in Phase 3? | Notes |
|---|---|---|
| `APP_ENV`, `APP_NAME`, `APP_VERSION`, `LOG_LEVEL` | Optional (defaults provided) | Controls FastAPI metadata & JSON logging |
| `CORS_ORIGINS` | Optional (`http://localhost:5173`) | Comma-separated origins; no `*` in production |
| `SECRET_KEY` / `JWT_SECRET_KEY` | Required in production | Must be ≥ 32 random chars in production |
| `DATABASE_URL` | Optional in Phase 3 | Used starting Phase 4 (PostgreSQL 16 + pgvector); prefer separated `POSTGRES_*` (admin/Alembic) and `APP_DB_USER`/`APP_DB_PASSWORD` (FastAPI runtime) — see [DATABASE_ROLE_STRATEGY.md](database/DATABASE_ROLE_STRATEGY.md) |
| `OPENFDA_API_KEY` | Optional (Phase 4+) | Raises openFDA daily rate limit |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Optional (Phase 5/8/9) | Only needed when running Ollama profile |
| `EMBEDDING_MODEL` | Optional (Phase 8) | Defaults to `all-MiniLM-L6-v2` |
| `VITE_API_BASE_URL` | Optional | Defaults to `http://localhost:8000/api/v1` |

---

## 3. Running Backend Locally (Without Docker)

```powershell
# From D:\DeviceWatch
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --no-cache-dir -r backend\requirements.txt

cd backend
uvicorn app.main:app --reload --port 8000
```

Verify:
- `http://localhost:8000/health` → `{"status":"ok","service":"devicewatch-backend","version":"0.1.0"}`
- `http://localhost:8000/api/v1/health` → `{"status":"ok","service":"devicewatch-backend","api_version":"v1","version":"0.1.0"}`
- `http://localhost:8000/docs` → FastAPI interactive OpenAPI UI

Run checks:

```powershell
cd backend
pytest
ruff check .
```

---

## 4. Running Frontend Locally (Without Docker)

```powershell
cd D:\DeviceWatch\frontend
npm install
npm run dev
```

Open `http://localhost:5173` and click **Check Backend Health** to confirm browser → FastAPI connectivity.

Run checks:

```powershell
cd D:\DeviceWatch\frontend
npm run typecheck
npm run lint
npm run build
```

---

## 5. Docker Compose Verification (Optional in Phase 3)

Validate Compose configuration without starting containers:

```powershell
docker compose -f D:\DeviceWatch\docker-compose.yml config --quiet
```

When ready to run containers in Phase 4+ (with Docker Desktop running):

```powershell
# Core stack (db, backend, frontend) — Ollama remains optional
docker compose up -d --build

# Check PostgreSQL health
docker compose ps

# Optional: start Ollama only when needed (requires >= 8 GB RAM recommended)
docker compose --profile llm up -d
```

> Do **not** run `docker compose down -v` routinely — `-v` deletes persistent named volumes (`pgdata`, `ollama_models`).
> Schema initialization and Alembic migrations are intentionally **not** auto-run in Phase 3.
