# Deployment Architecture

> **Phase:** 2 — System Design & Architecture  
> **Runtime:** Docker Compose (development & single-host production layout)  
> **CI/CD:** GitHub Actions  
> **Related Docs:** [docker_design.md](docker_design.md) · [ci_cd_design.md](ci_cd_design.md) · [system_architecture.md](../architecture/system_architecture.md)

---

## 1. Overview (WHAT / HOW / WHY)

### WHAT
A containerized, reproducible deployment topology using **Docker Compose** to run the React frontend, FastAPI backend, PostgreSQL 16 + `pgvector` database, and optional local Ollama LLM service on a single host, validated continuously by **GitHub Actions**.

### HOW
Services communicate over an isolated Docker bridge network (`devicewatch_net`). Persistent data lives in named Docker volumes (`pgdata`, `ollama_models`). Configuration and secrets are injected via `.env` (never baked into images).

### WHY
Docker Compose ensures every student, reviewer, and grader gets the **exact same database extension (`pgvector`), Python version, and service wiring** with one command (`docker compose up -d`), without needing Kubernetes overhead.

> [!NOTE]
> Per Phase 2 rules, **no external deployment is performed in this phase**. During repository inspection, **Docker was not found in `PATH`** on the local Windows machine — installing Docker Desktop is listed as a Phase 3 prerequisite.

---

## 2. Deployment Topology Diagram

```mermaid
flowchart TB
    USER["User Browser<br/>(Analyst / Reviewer / Admin)"]

    subgraph Host["Host Machine (Docker Compose)"]
        subgraph Net["Docker Bridge Network: devicewatch_net"]
            FE["frontend<br/>(Vite dev :5173 / Nginx :80)"]
            BE["backend<br/>(FastAPI / Uvicorn :8000)"]
            DB["db<br/>(PostgreSQL 16 + pgvector :5432)"]
            LLM["ollama<br/>(Local LLM :11434 — profile: llm)"]
        end

        subgraph Vol["Persistent Volumes & Bind Mounts"]
            V_PG[("pgdata<br/>(DB files)")]
            V_OL[("ollama_models<br/>(LLM weights)")]
            V_DATA[("./data<br/>Bronze / Silver / Gold")]
        end
    end

    FDA["External: openFDA APIs<br/>(api.fda.gov)"]

    USER -->|HTTP :5173 / :80| FE
    USER -->|API :8000/api/v1| BE
    FE -.->|proxies / calls| BE
    BE -->|:5432| DB
    BE -->|:11434| LLM
    DB --- V_PG
    LLM --- V_OL
    BE --- V_DATA
    BE -->|Ingestion jobs| FDA
```

---

## 3. Environment Separation (Development vs Production)

| Concern | Development (`docker-compose.yml`) | Production Override (`docker-compose.prod.yml`) |
|---|---|---|
| **Frontend** | Vite dev server with hot reload (`:5173`) | Built static assets served by Nginx (`:80` / `:443`) |
| **Backend** | `uvicorn --reload`, verbose debug logs | Multi-worker Gunicorn/Uvicorn, `DEBUG=false`, JSON logs |
| **Database port** | Exposed on `127.0.0.1:5432` for local inspection | Internal-only (not exposed publicly) |
| **Secrets** | Local `.env` (git-ignored, copied from `.env.example`) | Host/platform secret manager or injected CI/CD env vars |
| **CORS** | `http://localhost:5173` | Exact HTTPS production origin |
| **TLS / HTTPS** | Local HTTP | Reverse proxy (Nginx/Caddy) terminating HTTPS |

---

## 4. Environment Variables (Template Overview)

| Variable | Example / Default | Secret? | Purpose |
|---|---|---|---|
| `POSTGRES_DB` | `devicewatch` | No | Database name |
| `POSTGRES_USER` | `devicewatch_user` | No | DB user |
| `POSTGRES_PASSWORD` | `<set-in-.env>` | **Yes** | DB password |
| `DATABASE_URL` | `postgresql+psycopg://...` | **Yes** | SQLAlchemy connection string |
| `JWT_SECRET_KEY` | `<random-32+-bytes>` | **Yes** | Signing key for JWT access tokens |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | No | Token TTL |
| `OPENFDA_API_KEY` | *(optional)* | **Yes** | Higher openFDA daily rate limit |
| `OLLAMA_BASE_URL` | `http://ollama:11434` | No | Ollama API endpoint |
| `OLLAMA_MODEL` | `llama3.1:8b` | No | Configurable LLM model name |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | No | Sentence Transformers model |
| `VITE_API_BASE_URL` | `http://localhost:8000/api/v1` | No | Frontend backend URL |
| `CORS_ORIGINS` | `http://localhost:5173` | No | Allowed CORS origins |
