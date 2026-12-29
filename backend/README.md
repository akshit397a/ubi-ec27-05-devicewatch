# DeviceWatch Backend (Phase 3 Foundation)

FastAPI modular-monolith backend foundation for DeviceWatch.

## Local Setup (Windows PowerShell)

```powershell
# From repository root (D:\DeviceWatch)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt

# Run API locally
cd backend
uvicorn app.main:app --reload --port 8000
```

## Endpoints Available in Phase 3

- `GET /health` — Service liveness probe
- `GET /api/v1/health` — Versioned liveness probe
- `GET /api/v1/status` — Scaffold status check
- `GET /docs` — OpenAPI docs (disabled when `APP_ENV=production`)

> Database connectivity, authentication/RBAC, analytics, RAG, and LangGraph agent routes are intentionally deferred to Phases 4–9.

## Quality Checks

```powershell
cd backend
pytest
ruff check .
```
