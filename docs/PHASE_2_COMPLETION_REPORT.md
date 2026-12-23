# Phase 2 Completion Report — System Design & Architecture

> **Project:** DeviceWatch — Medical Device Surveillance Intelligence Platform  
> **Phase Completed:** Phase 2 — System Design & Architecture  
> **Date:** 2026-12-24  
> **Repository:** `c:\Users\Akshit Agarwal\Downloads\UBI-EC27-05\DeviceWatch`

---

## 1. Phase 2 Objectives

Produce a complete, consistent, beginner-friendly, and professionally documented system design for DeviceWatch covering architecture, data pipeline, PostgreSQL + pgvector schema, FastAPI backend, React + Vite frontend, hybrid AI/ML/RAG/LangGraph layer, RBAC & human approval governance, Docker Compose + GitHub Actions CI/CD, Architecture Decision Records (ADRs), and project roadmap — ready for implementation in Phase 3.

---

## 2. What Was Completed

All 11 Phase 2 tasks were completed inside `docs/`:
1. **Repository & Environment Review** — Inspected empty `DeviceWatch/` folder, verified installed tools (`Python 3.11.3`, `Node v22.14.0`, `npm 11.2.0`, `Git 2.47.1`), noted missing `docker` binary and uninitialized `.git` repo inside `DeviceWatch/`, and verified openFDA field names against official documentation.
2. **Overall System Architecture** — Designed modular monolith + Medallion pipeline with complete 21-component Mermaid diagram.
3. **Data Pipeline Design** — Designed Bronze–Silver–Gold layers, validation/quarantine rules, deduplication keys, incremental ingestion with windowed pagination for `FPA`, retry/backoff, and lineage.
4. **Database Schema Design** — Designed 10 core + 3 supporting PostgreSQL tables, Mermaid `erDiagram`, real executable `schema.sql` DDL, and B-Tree/GIN/HNSW indexing strategy.
5. **Backend Architecture** — Designed FastAPI `/api/v1` layered modules, sequence diagram, error/logging standards, and request/response specifications for all proposed endpoints.
6. **Frontend Architecture** — Planned all 11 React + Vite + Recharts pages, component tree, auth flow, imbalance-aware charting, and responsive/error/loading states.
7. **AI/ML Architecture** — Designed hybrid keyword + LLM failure-mode classification, LangChain + Sentence Transformers + pgvector + Ollama RAG assistant with citations & abstention, LangGraph surveillance agent with 4 scoped tools, and evaluation plan (60+ narratives ≥75% accuracy; 15+ RAG questions with ≥3 unanswerable).
8. **Security, RBAC & Approval Workflow** — Designed bcrypt/JWT auth, 3-role RBAC matrix (`analyst`, `reviewer`, `admin`), immutable `audit_logs`, and 3-layer HITL approval enforcement.
9. **Infrastructure & Deployment Design** — Designed Docker Compose topology (`db`, `backend`, `frontend`, optional `ollama` profile), dev vs prod overrides, and GitHub Actions CI pipeline.
10. **Architecture Decision Records** — Authored `ADR-001` through `ADR-009`.
11. **Project Roadmap, Index & Report** — Built full 11-phase roadmap, `docs/README.md`, and this report.

---

## 3. Files Created (32 Files)

### Architecture (`docs/architecture/`)
- `docs/architecture/project_structure_review.md`
- `docs/architecture/system_architecture.md`
- `docs/architecture/data_pipeline.md`
- `docs/architecture/backend_architecture.md`
- `docs/architecture/frontend_architecture.md`

### Database (`docs/database/`)
- `docs/database/database_schema.md`
- `docs/database/erd.md`
- `docs/database/schema.sql`
- `docs/database/indexing_strategy.md`

### AI/ML (`docs/ai-ml/`)
- `docs/ai-ml/ai_architecture.md`
- `docs/ai-ml/classification_design.md`
- `docs/ai-ml/rag_design.md`
- `docs/ai-ml/agent_design.md`
- `docs/ai-ml/evaluation_strategy.md`

### Security (`docs/security/`)
- `docs/security/security_architecture.md`
- `docs/security/rbac_matrix.md`
- `docs/security/approval_workflow.md`

### Deployment (`docs/deployment/`)
- `docs/deployment/deployment_architecture.md`
- `docs/deployment/docker_design.md`
- `docs/deployment/ci_cd_design.md`

### ADRs (`docs/adr/`)
- `docs/adr/ADR-001-postgresql.md`
- `docs/adr/ADR-002-pgvector.md`
- `docs/adr/ADR-003-bronze-silver-gold.md`
- `docs/adr/ADR-004-fastapi.md`
- `docs/adr/ADR-005-react-vite.md`
- `docs/adr/ADR-006-hybrid-classification.md`
- `docs/adr/ADR-007-rag.md`
- `docs/adr/ADR-008-langgraph.md`
- `docs/adr/ADR-009-human-approval.md`

### Top-Level Docs (`docs/`)
- `docs/README.md`
- `docs/project_roadmap.md`
- `docs/PHASE_2_COMPLETION_REPORT.md`

*(Total: **32** files — verified programmatically in final check.)*

---

## 4. Key Architecture Decisions Summary

- **Modular monolith + Bronze–Silver–Gold pipeline** (ADR-003) keeps complexity manageable while preserving raw FDA data for reprocessing.
- **PostgreSQL 16 + pgvector** (ADR-001, ADR-002) unifies relational integrity, SQL analytics, and HNSW semantic search in one database.
- **FastAPI** (ADR-004) + **React/Vite/Recharts** (ADR-005) provide typed REST APIs and responsive dashboards.
- **Hybrid rule + LLM classification** (ADR-006) balances speed across 380,989 events with accuracy on ambiguous narratives.
- **Grounded RAG** (ADR-007) requires `mdr_report_key` / `cfres_id` citations and abstains when evidence is missing.
- **LangGraph** (ADR-008) orchestrates 4 scoped tools (`get_trend`, `search_narratives`, `get_recalls`, `save_briefing_draft`) with **mandatory human approval** (ADR-009) enforced at agent, backend RBAC, and DB constraint layers.

---

## 5. Database Design Summary

- **10 core tables:** `devices`, `adverse_events`, `recalls`, `failure_modes`, `event_classifications`, `document_embeddings`, `users`, `roles`, `briefings`, `audit_logs`.
- **3 supporting tables:** `adverse_event_devices`, `event_narratives`, `pipeline_runs`.
- **Natural key protection:** `UNIQUE(mdr_report_key)`, `UNIQUE(cfres_id)`, `UNIQUE(product_code)`.
- **Nested FDA structures normalized:** `device[]` and `mdr_text[]` split into proper child tables.
- **Safety net:** `chk_briefing_publish_requires_review` prevents publishing without human reviewer metadata.

---

## 6. AI/ML Design Summary

- **Hybrid Classifier:** 10-category taxonomy; rules handle high-confidence cases (`>= 0.75`); Ollama handles ambiguous/conflicting cases; stratified 60+ narrative evaluation plan (target ≥ 75% accuracy + macro P/R/F1).
- **RAG Assistant:** `all-MiniLM-L6-v2` (384 dims) + `pgvector` HNSW cosine index + LangChain + Ollama; strict source citation & abstention rules; 15+ question eval plan (≥ 3 unanswerable).
- **LangGraph Agent:** Bounded 6-node `StateGraph` calling only 4 scoped tools and writing exclusively `status = 'draft'`.

---

## 7. Security Design Summary

- **Auth:** `bcrypt` password hashing + HS256 JWT tokens + backend `is_active` and role checks on every protected route.
- **RBAC:** 3 roles (`analyst`, `reviewer`, `admin`); approvals/rejections/publish/audit restricted to `reviewer`/`admin`; user management restricted to `admin`.
- **Auditability:** Append-only `audit_logs` with no update/delete endpoints.
- **Secrets:** Environment variables via git-ignored `.env`.

---

## 8. Infrastructure Design Summary

- **Docker Compose:** `db` (`pgvector/pgvector:pg16`), `backend` (FastAPI), `frontend` (Vite dev / Nginx prod), optional `ollama` (`profiles: ["llm"]`).
- **CI/CD:** GitHub Actions parallel tracks (`backend-ci`: ruff + pytest + JUnit XML report; `frontend-ci`: ESLint + Vite build).

---

## 9. What Remains Incomplete (Deferred to Phases 3–11)

- No application code (`backend/`, `frontend/`, `pipeline/`) was implemented (intentionally out of scope for Phase 2).
- No database server was started or migrated.
- No Docker containers or GitHub Actions workflows were created or deployed.
- No Git repository (`git init`) exists inside `DeviceWatch/` yet.
- No real ML/RAG/latency benchmarks have been executed yet.

---

## 10. Known Risks & Assumptions

| Risk / Assumption | Mitigation / Verification Phase |
|---|---|
| **Docker is not installed locally** | Install Docker Desktop before Phase 3 container startup |
| **No `.git` repo inside `DeviceWatch/` yet** | Run `git init` at the start of Phase 3 so commits do not walk up to home dir |
| **Severe `FPA` imbalance (86.02% of events)** | Windowed ingestion (avoid `skip` ceiling), stratified eval sampling, macro-F1 metrics, per-device UI filters |
| **`mdr_report_key` uniqueness assumption** | Documented as unique per openFDA; verify zero collisions during Phase 4 backfill |
| **Embedding model dimension (`VECTOR(384)`)** | Assumes `all-MiniLM-L6-v2`; adjust before Phase 8 backfill if changed |
| **Local LLM hardware limits (Ollama)** | Optional Compose profile + configurable `OLLAMA_MODEL` env var (e.g., smaller 3B/7B quantized model if RAM is tight) |
| **openFDA daily rate limit without API key** | Support optional `OPENFDA_API_KEY` env var in Phase 4 |

---

## 11. Recommended Next Steps (Phase 3)

1. Install Docker Desktop (WSL 2 backend) and confirm `docker compose version`.
2. Initialize Git inside `DeviceWatch/` (`git init`).
3. Create `.gitignore`, `.env.example`, `docker-compose.yml`, and folder scaffolds (`backend/`, `frontend/`, `pipeline/`, `data/`, `tests/`, `.github/workflows/`).
4. Commit all Phase 2 `docs/` as the initial baseline commit.

---

## 12. Phase 2 Acceptance Checklist

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Existing repository inspected & documented | **PASS** | `docs/architecture/project_structure_review.md` |
| 2 | Exact Phase 1 research counts preserved | **PASS** | 577 recalls / 380,989 events across 5 codes |
| 3 | System architecture + Mermaid diagram created | **PASS** | All 21 required components included |
| 4 | Bronze–Silver–Gold data pipeline documented | **PASS** | Validation, dedup, incremental, retry, lineage |
| 5 | PostgreSQL + pgvector schema, ERD, SQL DDL & indexing created | **PASS** | 13 tables, real PostgreSQL DDL, Mermaid `erDiagram` |
| 6 | FastAPI backend architecture & proposed `/api/v1` specs created | **PASS** | All 9 specified endpoints + supporting routes |
| 7 | React + Vite + Recharts frontend architecture created | **PASS** | All 11 required pages planned |
| 8 | AI/ML, hybrid classification, RAG, agent & eval docs created | **PASS** | 60+ eval plan, 15+ RAG eval (≥3 unanswerable), 4 tools |
| 9 | LangGraph agent cannot bypass human approval | **PASS** | Enforced across agent tools, RBAC API, and SQL `CHECK` |
| 10 | RBAC matrix & security architecture created | **PASS** | `analyst`, `reviewer`, `admin` enforced server-side |
| 11 | Docker Compose & GitHub Actions CI/CD design created | **PASS** | Local Docker missing noted as Phase 3 prerequisite |
| 12 | All 9 ADRs (`ADR-001` to `ADR-009`) created | **PASS** | Context, problem, options, decision, trade-offs |
| 13 | Complete 11-phase project roadmap created | **PASS** | Future phases clearly marked Pending |
| 14 | Documentation index (`docs/README.md`) & links verified | **PASS** | Verified in final check |
| 15 | No Phase 1 files overwritten or deleted | **PASS** | Repo was empty; no existing files modified |
| 16 | No full app code, DB migrations, or external deploys executed | **PASS** | Phase 2 stayed strictly design & documentation |
| 17 | All major decisions answer WHAT / HOW / WHY | **PASS** | Included across core design documents |
| 18 | Real-time openFDA API field names checked | **PASS** | Verified `event_date_initiated`, `date_received`, `device.device_report_product_code`, `mdr_text` |
