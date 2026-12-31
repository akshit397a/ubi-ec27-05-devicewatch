# DeviceWatch Project Roadmap

> **Current Status:** Phase 5 (FDA Data Ingestion Pipeline) — **PASS WITH CONDITIONS** *(pipeline & live smoke ingestion verified; full backfill pending)*  
> **Phases 1–3 Status:** Completed  
> **Phases 5–11 Status:** Not started (future work)

---

## Roadmap Overview

```mermaid
flowchart LR
    P1["Phase 1<br/>Research & Reqs<br/>(DONE)"] --> P2["Phase 2<br/>System Design<br/>(CURRENT)"]
    P2 --> P3["Phase 3<br/>Repo & Infra"]
    P3 --> P4["Phase 4<br/>DB & Ingestion"]
    P4 --> P5["Phase 5<br/>Cleaning & Clf"]
    P5 --> P6["Phase 6<br/>Backend API"]
    P6 --> P7["Phase 7<br/>Frontend UI"]
    P6 --> P8["Phase 8<br/>RAG Assistant"]
    P8 --> P9["Phase 9<br/>LangGraph Agent"]
    P7 --> P10["Phase 10<br/>Integration & Test"]
    P9 --> P10
    P10 --> P11["Phase 11<br/>Deploy & Docs"]
```

---

## Phase 1: Research and Requirement Analysis — **Completed**
- **Objectives:** Select FDA data sources, define product codes, establish analysis window, and measure baseline record counts.
- **Tasks Completed:** Investigated openFDA Device Recall and Adverse Event APIs; selected `FPA`, `LRO`, `JWH`, `JAK`, `DQY`; recorded counts (`577` recalls, `380,989` adverse events) for `2023-12-24` to `2026-12-24`; identified severe `FPA` imbalance (86.02%).
- **Deliverables:** Phase 1 research findings (incorporated into [project_structure_review.md](architecture/project_structure_review.md)).
- **Dependencies:** None.
- **Acceptance Criteria:** Verified API endpoints, counts, date fields, and target scope. *(Met)*

---

## Phase 2: System Design and Architecture — **Current Phase**
- **Objectives:** Produce complete, coherent, beginner-friendly architecture, database, API, UI, AI/ML, security, deployment, ADR, and roadmap documentation.
- **Tasks:** Repository inspection; system architecture & Mermaid diagrams; Bronze–Silver–Gold pipeline; PostgreSQL + pgvector DDL & ERD; FastAPI & React/Vite specs; hybrid classifier, RAG, and LangGraph designs; RBAC & HITL workflow; Docker & CI/CD design; 9 ADRs; documentation index & completion report.
- **Deliverables:** All markdown docs and `schema.sql` under `docs/` (see [README.md](README.md)).
- **Dependencies:** Phase 1.
- **Acceptance Criteria:** All Phase 2 checklist items in [PHASE_2_COMPLETION_REPORT.md](PHASE_2_COMPLETION_REPORT.md) marked PASS.

---

## Phase 3: Repository Setup and Infrastructure — **Completed**
- **Objectives:** Establish a runnable, verified local foundation for backend, frontend, environment config, and Docker Compose while preserving existing Git and Phase 2 docs.
- **Completed:** Pre-implementation inspection; `.gitignore` and `.env.example` hardening; FastAPI foundation (`PyJWT`, `bcrypt`, JSON logging, request IDs, centralized error handlers, `/health`, `/api/v1/health`, Ruff, pytest); React + TypeScript + Vite foundation (Router shell, placeholder dashboard, 404, typed API client, ESLint, production build); `docker-compose.yml` validated (auto-init schema mount deferred to Phase 4; `ollama` optional).
- **Deliverables:** See [PHASE_3_IMPLEMENTATION_REPORT.md](PHASE_3_IMPLEMENTATION_REPORT.md), [PHASE_3_TEST_REPORT.md](PHASE_3_TEST_REPORT.md), and [PHASE_3_SETUP_GUIDE.md](PHASE_3_SETUP_GUIDE.md).
- **Dependencies:** Phase 2.
- **Acceptance Criteria:** Backend `pytest` & Ruff pass; frontend `typecheck`, `lint`, & `build` pass; `docker compose config --quiet` passes. *(Met; container runtime start & PostgreSQL migrations intentionally deferred to Phase 4.)*

---

## Phase 4: Database and Data Ingestion — **PASS (DB Foundation Complete; Ingestion Pending)**
- **Completed:** Preflight report; initial Alembic migration `0001_initial_schema` deploying all 14 tables + `pgvector` HNSW + security functions/trigger; idempotent `seed.sql` (verified x2); `roles.sql` (verified x2) creating least-privilege `devicewatch_app` with `10` explicit sequences; admin DB fallback removed in `config.py`/`database.py`; **62 live PostgreSQL role-simulation tests + 5 pytest + 3 TCP auth checks passed** (including `current_user=devicewatch_app`, `current_database=devicewatch`).
- **Deliverables:** [PHASE_4_IMPLEMENTATION_REPORT.md](PHASE_4_IMPLEMENTATION_REPORT.md), [PHASE_4_SECURITY_VALIDATION_REPORT.md](PHASE_4_SECURITY_VALIDATION_REPORT.md), [PHASE_4_TEST_REPORT.md](PHASE_4_TEST_REPORT.md), [role_permission_matrix.md](database/role_permission_matrix.md).

---

## Phase 5: Data Ingestion Pipeline — **PASS WITH CONDITIONS**
- **Completed:** Reusable openFDA client (`OpenFDAClient`), non-overlapping adaptive date windowing (`> 25,000` skip ceiling protection), Bronze/Silver transformers (deterministic multi-device rule + narrative dedup), least-privilege `devicewatch_app` repository, resumable orchestrator, CLI (`python -m app.pipeline`), **19/19 pytest + Ruff pass**, and **controlled live `JAK` smoke ingestion (verified idempotent on rerun)**.
- **Condition:** Full 3-year historical backfill (`577` recalls / `380,989` events) intentionally deferred to explicit operator CLI run.
- **Deliverables:** [PHASE_5_IMPLEMENTATION_REPORT.md](PHASE_5_IMPLEMENTATION_REPORT.md), [PHASE_5_TEST_REPORT.md](PHASE_5_TEST_REPORT.md), [PHASE_5_DATA_RECONCILIATION_REPORT.md](PHASE_5_DATA_RECONCILIATION_REPORT.md).

## Phase 5b (Planned): Data Cleaning and Classification — **Pending**
- **Objectives:** Build Silver cleaning/deduplication, Gold summary views, and the hybrid failure-mode classifier.
- **Tasks:**
  1. Implement Silver validation, date standardization, nested `device[]`/`mdr_text[]` flattening, deduplication, and quarantine logging.
  2. Load Silver tables into PostgreSQL and verify counts against Phase 1 baseline.
  3. Create Gold materialized views (`gold_monthly_device_trends`, `gold_failure_mode_trends`, `gold_recall_summary`, `gold_device_overview`).
  4. Build keyword rules engine + Ollama LLM fallback classifier and store results in `event_classifications`.
  5. Manually label **≥ 60 stratified narratives** and evaluate accuracy (target **≥ 75%**) + macro precision/recall/F1.
- **Expected Deliverables:** Silver/Gold loader scripts, hybrid classifier, evaluation report CSV/markdown.
- **Dependencies:** Phase 4.
- **Acceptance Criteria:** Silver loads cleanly with zero silent drops; classifier achieves ≥ 75% accuracy on ≥ 60 stratified narratives.

---

## Phase 6: Backend Development — **Pending**
- **Objectives:** Build the complete FastAPI `/api/v1` service with JWT auth, RBAC, CRUD, analytics, approvals, and audit logs.
- **Tasks:**
  1. Implement core config, DB session, `bcrypt` hashing, JWT issuing/verification, RBAC dependencies.
  2. Build routers/services/repositories for auth, users, devices, adverse events, recalls, analytics, classifications, briefings, and audit logs.
  3. Enforce `draft → pending_review → approved/rejected → published` transitions strictly on the backend.
  4. Add structured JSON logging and error handlers.
- **Expected Deliverables:** Running FastAPI app with OpenAPI docs (`/docs`) and unit tests for RBAC/approval rules.
- **Dependencies:** Phase 5.
- **Acceptance Criteria:** All core REST endpoints pass pytest; unauthorized calls by `analyst` to `/approve`, `/reject`, `/publish`, `/users` return `403`.

---

## Phase 7: Frontend Development — **Pending**
- **Objectives:** Build all 11 React + Vite + Recharts pages wired to FastAPI `/api/v1`.
- **Tasks:**
  1. Implement `AuthContext`, `ProtectedRoute`, `AppShell`, `Sidebar`, and centralized API client.
  2. Build Login, Main Dashboard, Device Overview, Adverse Event Explorer, Recall Explorer, Failure Mode Analysis.
  3. Build AI Assistant (shell ready for Phase 8), Surveillance Briefings, Approval Dashboard, Audit Logs, User Management.
  4. Add loading, empty, error, and responsive states plus imbalance-aware chart toggles.
- **Expected Deliverables:** Complete React + Vite app building cleanly with `npm run build` and passing ESLint.
- **Dependencies:** Phase 6.
- **Acceptance Criteria:** All 11 routes render cleanly, authenticate via JWT, and show accurate database data in Recharts.

---

## Phase 8: RAG Assistant — **Pending**
- **Objectives:** Implement offline narrative/recall embedding and online cited Q&A via LangChain + pgvector + Ollama.
- **Tasks:**
  1. Implement chunking (`500` chars, `80` overlap) and `all-MiniLM-L6-v2` embedding loader into `document_embeddings`.
  2. Build LangChain retriever with `product_code`/date metadata filters and similarity threshold.
  3. Build grounded citation prompt with explicit abstention instructions.
  4. Wire `POST /api/v1/assistant/chat` to the frontend AI Assistant page with clickable `CitationChip` badges.
  5. Evaluate on **≥ 15 questions** including **≥ 3 unanswerable questions**.
- **Expected Deliverables:** Embedding pipeline, RAG API service, UI citation rendering, evaluation report.
- **Dependencies:** Phase 5, Phase 6 (and Phase 7 for UI).
- **Acceptance Criteria:** Cited IDs exist in PostgreSQL; unanswerable questions clearly abstain without fabricated IDs.

---

## Phase 9: LangGraph Agent — **Pending**
- **Objectives:** Implement the stateful LangGraph surveillance agent with 4 scoped tools and draft-only output.
- **Tasks:**
  1. Implement `get_trend`, `search_narratives`, `get_recalls`, and `save_briefing_draft`.
  2. Build `StateGraph` workflow with bounded retry check for required sections/citations.
  3. Wire `POST /api/v1/agent/briefings` to the Surveillance Briefings page.
  4. Verify end-to-end HITL flow: agent drafts → Reviewer approves → Reviewer publishes → Audit log captures all steps.
- **Expected Deliverables:** LangGraph agent service, tool tests, working HITL briefing demo.
- **Dependencies:** Phase 6, Phase 8.
- **Acceptance Criteria:** Agent never publishes directly; DB rejects `published` without reviewer fields; all citations verified.

---

## Phase 10: Integration and Testing — **Pending**
- **Objectives:** Verify the full system end-to-end with automated tests and CI checks.
- **Tasks:**
  1. Expand pytest coverage (unit, API, RBAC, approval state machine, agent safety).
  2. Run ESLint + Vite production build checks in GitHub Actions.
  3. Run full manual smoke test across all 3 roles (`analyst`, `reviewer`, `admin`).
  4. Fix any integration, performance, or UI defects found.
- **Expected Deliverables:** Green GitHub Actions CI run, test report artifact, smoke-test checklist.
- **Dependencies:** Phases 7, 8, 9.
- **Acceptance Criteria:** All automated CI jobs green; critical user journeys pass across all roles.

---

## Phase 11: Deployment and Documentation — **Pending**
- **Objectives:** Package DeviceWatch for clean local/demo deployment and finalize project documentation.
- **Tasks:**
  1. Create `docker-compose.prod.yml` (Nginx static frontend, non-root backend, internal-only DB).
  2. Write final root `README.md` with setup, seed credentials instructions (no real secrets), demo script, and troubleshooting.
  3. Capture screenshots/demo walkthrough for assignment submission.
- **Expected Deliverables:** Production-ready Compose config, complete final documentation, submission package.
- **Dependencies:** Phase 10.
- **Acceptance Criteria:** Fresh clone + `.env` setup launches cleanly and passes end-to-end demo checklist.
