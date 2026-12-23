# DeviceWatch System Architecture

> **Phase:** 2 — System Design & Architecture  
> **Scope:** End-to-end architecture covering ingestion, storage, backend API, frontend UI, AI/ML (classification, RAG, LangGraph agent), security, and deployment.  
> **Related Docs:** [data_pipeline.md](data_pipeline.md) · [database_schema.md](../database/database_schema.md) · [backend_architecture.md](backend_architecture.md) · [frontend_architecture.md](frontend_architecture.md) · [ai_architecture.md](../ai-ml/ai_architecture.md) · [security_architecture.md](../security/security_architecture.md) · [deployment_architecture.md](../deployment/deployment_architecture.md)

---

## 1. Architecture Summary

### WHAT
DeviceWatch uses a **modular monolith + lakehouse-style data pipeline** architecture:
- A **Bronze → Silver → Gold** ingestion pipeline pulls data from the openFDA Recall and Adverse Event APIs.
- **PostgreSQL 16 + pgvector** serves as the single operational and vector database.
- A **FastAPI** backend exposes versioned REST APIs (`/api/v1/*`), enforces JWT authentication and RBAC, and orchestrates AI workflows.
- A **React + Vite + Recharts** frontend provides dashboards, explorers, AI chat, briefing approval, and audit views.
- An **AI/ML Intelligence Layer** combines hybrid failure-mode classification, a LangChain RAG assistant (Sentence Transformers + pgvector + Ollama), and a LangGraph surveillance agent with mandatory human-in-the-loop (HITL) approval.
- **Docker Compose** runs the full stack locally; **GitHub Actions** handles CI/CD.

### HOW
Each subsystem communicates over well-defined boundaries: HTTP/JSON (REST) between browser and backend, SQLAlchemy/psycopg between backend and PostgreSQL, filesystem/object storage for Bronze–Silver–Gold layers, and local HTTP between the backend and Ollama for LLM inference.

### WHY
For a student team building a production-minded surveillance platform, **microservices would add unnecessary network, deployment, and debugging complexity**. A modular monolith backed by a single PostgreSQL + pgvector database gives us clean code separation, ACID transactions, easy local Docker deployment, and a clear path to split services later if traffic grows.

---

## 2. End-to-End Architecture Diagram

```mermaid
flowchart TB
    subgraph External["External Data Sources"]
        FDA_R["FDA Device Recall API<br/>(device/recall.json)"]
        FDA_E["FDA Device Event API<br/>(device/event.json)"]
    end

    subgraph Pipeline["Data Pipeline (Medallion Architecture)"]
        ING["Ingestion Service<br/>(Pagination, Retry, Rate Limit)"]
        BRZ["Bronze Layer<br/>(Raw JSON Responses)"]
        VAL["Validation & Deduplication<br/>(Schema, Nulls, Keys)"]
        SLV["Silver Layer<br/>(Cleaned & Normalized Parquet/JSONL)"]
        CLF["Failure-Mode Classifier<br/>(Keyword Rules + LLM Fallback)"]
        GLD["Gold Layer<br/>(Monthly Trends & Summaries)"]
    end

    subgraph Storage["Unified Database (PostgreSQL 16 + pgvector)"]
        PG["Relational Tables<br/>(devices, recalls, adverse_events,<br/>classifications, users, roles,<br/>briefings, audit_logs)"]
        VEC["pgvector Table<br/>(document_embeddings)"]
    end

    subgraph AI["AI/ML Intelligence Layer"]
        EMB["Sentence Transformers<br/>(Local Embeddings)"]
        RAG["RAG Pipeline<br/>(LangChain Retrieval + Citations)"]
        AGT["LangGraph Surveillance Agent<br/>(4 Scoped Tools, Draft-Only)"]
        LLM["Ollama<br/>(Local / Configurable LLM)"]
    end

    subgraph Backend["FastAPI Backend (/api/v1)"]
        AUTH["Auth & RBAC Middleware<br/>(JWT, bcrypt, Role Checks)"]
        API["REST API Modules<br/>(Devices, Recalls, Events,<br/>Analytics, Assistant, Briefings)"]
        HITL["Approval Workflow Engine<br/>(draft → approved/rejected → published)"]
        AUD["Audit Logger<br/>(Immutable Action Trail)"]
    end

    subgraph Frontend["React + Vite Frontend"]
        UI["11 Web Pages<br/>(Dashboards, Explorers, Chat,<br/>Briefings, Approvals, Audit, Users)"]
        CHT["Recharts Visualizations"]
    end

    subgraph Ops["DevOps & Infrastructure"]
        DC["Docker Compose<br/>(Volumes, Healthchecks, Env Vars)"]
        CI["GitHub Actions CI/CD<br/>(Lint, Test, Build, Report)"]
    end

    FDA_R --> ING
    FDA_E --> ING
    ING --> BRZ
    BRZ --> VAL
    VAL --> SLV
    SLV --> CLF
    SLV --> PG
    CLF --> PG
    SLV --> GLD
    GLD --> PG
    SLV --> EMB
    EMB --> VEC

    UI <-->|HTTPS / JSON + JWT| AUTH
    AUTH --> API
    UI --> CHT
    CHT --> UI
    API <--> PG
    API --> RAG
    API --> AGT
    API --> HITL
    API --> AUD
    HITL --> PG
    AUD --> PG

    RAG <--> VEC
    RAG <--> PG
    RAG <--> LLM
    AGT <-->|Tools: get_trend, get_recalls,<br/>search_narratives, save_briefing_draft| PG
    AGT <--> VEC
    AGT <--> LLM

    DC -.->|orchestrates| Storage
    DC -.->|orchestrates| Backend
    DC -.->|orchestrates| Frontend
    DC -.->|orchestrates| LLM
    CI -.->|validates| Backend
    CI -.->|validates| Frontend
```

---

## 3. Component Responsibilities & Communication

| # | Component | Responsibility | Communicates With | Protocol / Interface |
|---|---|---|---|---|
| 1 | **FDA Recall API** | Authoritative source of recall records (`577` in Phase 1 window) | Ingestion Service | HTTPS GET (`api.fda.gov/device/recall.json`) |
| 2 | **FDA Adverse Event API** | Authoritative source of MAUDE adverse events (`380,989` in window) | Ingestion Service | HTTPS GET (`api.fda.gov/device/event.json`) |
| 3 | **Data Ingestion Pipeline** | Fetches paginated FDA responses with retry, backoff, and checkpointing | FDA APIs, Bronze Layer | Python `httpx` / `requests` + local file write |
| 4 | **Bronze Data Layer** | Immutable archive of raw API JSON payloads + fetch metadata | Ingestion, Validation | Local disk (`data/bronze/`) in dev; object store ready |
| 5 | **Validation & Deduplication** | Checks required keys, date formats, nulls, and removes duplicates | Bronze, Silver | Python Pydantic schemas + key hashing |
| 6 | **Silver Data Layer** | Cleaned, normalized recalls, events, devices, and narratives | Validation, Classifier, Gold, PostgreSQL | Parquet/JSONL (`data/silver/`) + SQLAlchemy bulk upsert |
| 7 | **Failure-Mode Classifier** | Assigns failure mode labels using keyword rules first, LLM for ambiguous cases | Silver, Ollama, PostgreSQL | Python rules engine + HTTP to Ollama |
| 8 | **Gold Data Layer** | Pre-aggregated monthly trends, recall counts, and failure-mode distributions | Silver, PostgreSQL | SQL aggregations / materialized summary tables |
| 9 | **PostgreSQL 16** | Stores normalized operational, classification, user, briefing, and audit data | Backend, Pipeline, Agent | TCP `5432` via SQLAlchemy + `psycopg` |
| 10 | **pgvector Extension** | Stores dense vector embeddings and performs cosine similarity search | RAG, Embedding job | SQL inside PostgreSQL (`<=>` cosine operator) |
| 11 | **FastAPI Backend** | Versioned REST API, validation, error handling, business logic, AI orchestration | Frontend, DB, AI Layer | HTTP/JSON (`:8000/api/v1/*`) |
| 12 | **React + Vite Frontend** | Interactive SPA with 11 pages and Recharts dashboards | FastAPI Backend | HTTP/JSON + Bearer JWT (`:5173` dev / static build prod) |
| 13 | **Auth & Authorization** | Password hashing (`bcrypt`), JWT issuing/validation, RBAC enforcement | All protected API routes | FastAPI dependency injection |
| 14 | **RAG Pipeline (LangChain)** | Chunks narratives, embeds with Sentence Transformers, retrieves top-k, builds cited prompts | pgvector, PostgreSQL, Ollama | Python LangChain + SQL |
| 15 | **LLM Integration (Ollama)** | Serves local/configurable open-weights LLM for classification, RAG, and agent | Classifier, RAG, Agent | HTTP (`http://ollama:11434/api/*`) |
| 16 | **LangGraph Agent** | Stateful multi-step workflow that gathers evidence and drafts surveillance briefings | Backend, Agent Tools, LLM | Python LangGraph `StateGraph` |
| 17 | **Agent Tools** | 4 read/draft-only tools: `get_trend`, `search_narratives`, `get_recalls`, `save_briefing_draft` | PostgreSQL, pgvector | Typed Python tool functions |
| 18 | **Human Approval Workflow** | Enforces `draft → pending_review → approved/rejected → published` on backend | Briefings API, Audit Logger | SQL state transitions + RBAC guard |
| 19 | **Audit Logging** | Append-only record of logins, AI queries, drafts, approvals, rejections, admin actions | All mutating backend actions | PostgreSQL `audit_logs` table |
| 20 | **Docker Compose** | Reproducible container networking, persistent volumes, health checks, `.env` wiring | All runtime services | Docker Engine bridge network |
| 21 | **GitHub Actions CI/CD** | Runs Ruff/flake8 lint, pytest backend tests, ESLint frontend lint, Vite build | GitHub repository | YAML workflow runners |

---

## 4. Key Data Flows

### 4.1 Batch Surveillance Ingestion Flow
1. Ingestion script queries `device/recall.json` and `device/event.json` for product codes `FPA`, `LRO`, `JWH`, `JAK`, `DQY` between `2023-12-24` and `2026-12-24`.
2. Raw JSON pages are written verbatim to **Bronze** with timestamp and query metadata.
3. **Validation & Deduplication** parses fields (`event_date_initiated`, `date_received`, nested `device[]`, `mdr_text[]`), standardizes dates to ISO `YYYY-MM-DD`, drops/quarantines malformed rows, and deduplicates by `cfres_id` (recalls) and `mdr_report_key` (events).
4. Clean records land in **Silver** and are idempotently upserted into PostgreSQL.
5. **Failure-Mode Classifier** runs keyword rules first; narratives with low rule confidence or conflicts are optionally escalated to Ollama LLM classification.
6. **Gold** aggregations summarize monthly event counts, recall counts, and failure-mode distributions so dashboards load quickly without scanning 380,989+ rows on every click.
7. Narrative chunks are encoded with **Sentence Transformers** and stored in `document_embeddings` (**pgvector**).

### 4.2 Interactive Dashboard Flow
1. User signs in via `POST /api/v1/auth/login` and receives a signed JWT.
2. React dashboard calls `/api/v1/analytics/trends` and `/api/v1/analytics/failure-modes` with `Authorization: Bearer <token>`.
3. FastAPI verifies JWT and role, queries pre-aggregated Gold tables/views, and returns JSON for **Recharts**.

### 4.3 Cited RAG Assistant Flow
1. User submits a question on the AI Assistant page (`POST /api/v1/assistant/chat`).
2. Question is embedded using the same Sentence Transformers model used during indexing.
3. pgvector retrieves top-k relevant narrative/recall chunks (optionally filtered by `product_code` and date range).
4. LangChain constructs a grounded prompt containing only retrieved chunks plus their source IDs (`mdr_report_key` or `cfres_id`).
5. Ollama generates an answer with inline citations; if evidence is insufficient, the prompt instructs the model to abstain clearly.
6. Interaction is logged to `audit_logs`.

### 4.4 Surveillance Briefing & Human Approval Flow
1. Analyst requests a briefing (`POST /api/v1/agent/briefings`).
2. LangGraph agent runs `get_trend`, `get_recalls`, and `search_narratives`, synthesizes findings, and calls `save_briefing_draft`.
3. The briefing is saved with status `draft` (the agent has **no** tool or permission to set `approved` or `published`).
4. A **Reviewer** or **Administrator** inspects the draft and calls `POST /api/v1/briefings/{id}/approve` or `/reject`.
5. Only an **approved** briefing can transition to `published`, enforced inside FastAPI service logic and recorded in `audit_logs`.

---

## 5. Why This Architecture Was Selected

| Decision | Problem Solved | Alternative Rejected |
|---|---|---|
| **Modular Monolith** | Keeps deployment, debugging, and transactions simple for a student project | Microservices (high ops overhead, distributed failure modes) |
| **PostgreSQL + pgvector** | One DB for relational integrity, SQL analytics, *and* vector similarity search | Separate vector DB like Pinecone/Qdrant (extra infra + sync complexity) |
| **Medallion (Bronze–Silver–Gold)** | Preserves raw FDA data for reprocessing while keeping dashboards fast | Direct API-to-DB overwrite (loses raw audit trail & breaks reproducibility) |
| **FastAPI** | Async support, automatic OpenAPI docs, Pydantic validation, great AI ecosystem | Flask (manual validation/OpenAPI) or Django (heavier than needed for API-first SPA) |
| **React + Vite + Recharts** | Fast dev server, strong ecosystem, declarative React charts | Server-rendered Jinja templates (limited interactive filtering/chat UX) |
| **Local Ollama + Sentence Transformers** | Zero API cost, privacy-friendly, reproducible offline/campus demos | Paid cloud-only LLM APIs (cost, rate limits, API key exposure risk) |
| **LangGraph + HITL** | Explicit stateful graph and hard backend boundary preventing auto-publication | Unconstrained ReAct loop with direct publish permission (unsafe for medical surveillance) |

---

## 6. Future Scalability Considerations

- **Storage tiering:** Bronze/Silver files can move from local `data/` to S3-compatible object storage (e.g., MinIO or AWS S3) with no change to parsing logic.
- **Database scaling:** Partition `adverse_events` by `date_received` year/month if record count grows from ~381K into the millions; add read replicas for heavy analytics.
- **Async background jobs:** Move long-running ingestion, embedding, and LLM classification tasks into a task queue (e.g., Celery/Redis or Dramatiq) instead of synchronous HTTP requests.
- **LLM swapping:** Abstract Ollama behind a provider interface so cloud APIs or vLLM can be swapped in via environment variables.
- **Vector indexing:** Switch from IVFFlat to HNSW index tuning in pgvector as the number of embedded chunks increases (see [indexing_strategy.md](../database/indexing_strategy.md)).
