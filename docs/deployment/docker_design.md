# Docker Compose Service Design

> **Phase:** 2 — System Design & Architecture  
> **Target File (Phase 3):** `docker-compose.yml` (+ optional `docker-compose.prod.yml`)  
> **Related Docs:** [deployment_architecture.md](deployment_architecture.md) · [ci_cd_design.md](ci_cd_design.md)

---

## 1. Service Specification

| Service | Base Image (Planned) | Port(s) | Volume(s) | Health Check | Depends On |
|---|---|---|---|---|---|
| **`db`** | `pgvector/pgvector:pg16` | `5432` (dev localhost) | `pgdata:/var/lib/postgresql/data` | `pg_isready -U $POSTGRES_USER -d $POSTGRES_DB` | — |
| **`ollama`** *(optional profile `llm`)* | `ollama/ollama:latest` | `11434` | `ollama_models:/root/.ollama` | `ollama list` or HTTP check on `:11434` | — |
| **`backend`** | `python:3.11-slim` (custom `backend/Dockerfile`) | `8000` | `./data:/app/data` (Bronze/Silver/Gold) | `GET http://localhost:8000/health` | `db` (`service_healthy`) |
| **`frontend`** | `node:22-alpine` (dev) / `nginx:alpine` (prod) | `5173` (dev) / `80` (prod) | `./frontend:/app` (dev only) | HTTP `GET /` returns `200` | `backend` (`service_healthy`) |

*Note: Using `pgvector/pgvector:pg16` avoids manually compiling the `pgvector` C extension inside a generic Postgres image.*

---

## 2. Startup Ordering & Reliability

- `backend` waits until `db` passes `service_healthy` (`pg_isready`) — preventing startup crashes during initial DB initialization.
- `ollama` is placed under a Compose profile (`profiles: ["llm"]`) so developers who want to run only the DB, API, and dashboards on a low-RAM laptop can start the core stack cleanly without pulling multi-GB LLM weights.
- Restart policy: `unless-stopped` for `db`, `backend`, `frontend`, and `ollama`.

---

## 3. Logging Strategy

- All containers log to `stdout` / `stderr` so `docker compose logs -f <service>` works uniformly.
- Configure Docker `json-file` log rotation (`max-size: "10m"`, `max-file: "3"`) to prevent unbounded disk growth on long demos.

---

## 4. Security & Secrets Practices

- **Never** commit `.env` to Git (`.gitignore` excludes `.env`, `.env.*`, keeping only `.env.example`).
- Run `backend` container as a **non-root user** in the Dockerfile.
- Keep `db` bound to `127.0.0.1:5432` in development (not `0.0.0.0:5432`) and unexposed in production.

---

## 5. Local Machine Prerequisite Note

During Phase 2 repository inspection, `docker` was **not found in `PATH`**. Before Phase 3 container startup:
1. Install Docker Desktop for Windows (with WSL 2 backend).
2. Verify `docker --version` and `docker compose version`.
3. Optionally allocate ≥ 8 GB RAM in Docker settings if running Ollama locally.
