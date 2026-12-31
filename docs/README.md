# DeviceWatch Documentation Index

Welcome to the **DeviceWatch — Medical Device Surveillance Intelligence Platform** documentation hub.  
This repository currently contains **Phase 2: System Design & Architecture** deliverables.

---

## Quick Navigation

### Phase 5 FDA Ingestion Pipeline
- [Phase 5 Implementation Report](PHASE_5_IMPLEMENTATION_REPORT.md) — Pipeline architecture, files created, and verdict
- [Phase 5 Test Report](PHASE_5_TEST_REPORT.md) — `19` pytest checks + controlled live openFDA smoke ingestion
- [Phase 5 Data Reconciliation Report](PHASE_5_DATA_RECONCILIATION_REPORT.md) — Baseline vs smoke-test counts
- [Ingestion Architecture](pipeline/ingestion_architecture.md) — Windowing, retry, Bronze/Silver transforms, least-privilege DB writes
- [Ingestion Execution Guide](pipeline/ingestion_execution_guide.md) — Windows PowerShell CLI commands

### Phase 4 Database & Security Validation
- [Phase 4 Preflight Report](PHASE_4_PREFLIGHT_REPORT.md) — Read-only PG16/pgvector/volume inspection
- [Phase 4 Implementation Report](PHASE_4_IMPLEMENTATION_REPORT.md) — Alembic migration, seed, roles, and remaining manual password step
- [Phase 4 Security Validation Report](PHASE_4_SECURITY_VALIDATION_REPORT.md) — Live privilege audit and DB-vs-backend enforcement boundary
- [Phase 4 Test Report](PHASE_4_TEST_REPORT.md) — 62 live executed PostgreSQL checks (all passing)
- [Live Role Permission Matrix](database/role_permission_matrix.md) — Verified `information_schema` grants for `devicewatch_app`
- [Deployment & Recovery Guide](database/deployment_and_recovery.md) — Reproducible deployment, backup, and restore commands

### Phase 3 Foundation & Verification
- [Security Remediation & DB Role Report](SECURITY_REMEDIATION_REPORT.md) — `0` npm vulnerabilities (`vite 6.4.6`, `react-router-dom 7.18.8`), dual DB roles, Alembic prep
- [Phase 3 Final Validation Report](PHASE_3_FINAL_VALIDATION_REPORT.md) — Live Docker runtime checks, security/config audit, and Phase 4 sign-off
- [Phase 3 Pre-Implementation Inspection Report](PHASE_3_INSPECTION_REPORT.md) — Workspace, toolchain, disk space, and Git preservation snapshot
- [Phase 3 Implementation Report](PHASE_3_IMPLEMENTATION_REPORT.md) — Backend/frontend/Docker scaffolding and acceptance checklist
- [Phase 3 Test Report](PHASE_3_TEST_REPORT.md) — Actual pytest, Ruff, TypeScript, ESLint, Vite build, and Compose validation results
- [Phase 3 Local Setup Guide](PHASE_3_SETUP_GUIDE.md) — Windows PowerShell setup and verification commands

### Phase 2 Overview & Status
- [Phase 2 Completion Report](PHASE_2_COMPLETION_REPORT.md) — Summary, architecture decisions, verification checklist, and Phase 3 handoff
- [Project Roadmap (Phases 1–11)](project_roadmap.md) — Full phased execution plan and acceptance criteria

### Architecture
- [Project Structure Review](architecture/project_structure_review.md) — Baseline repo inspection, Phase 1 findings, and tool availability
- [System Architecture](architecture/system_architecture.md) — Complete end-to-end Mermaid diagram and component responsibilities
- [Data Pipeline (Bronze–Silver–Gold)](architecture/data_pipeline.md) — Ingestion, validation, deduplication, lineage, and retry design
- [Backend Architecture (FastAPI)](architecture/backend_architecture.md) — Module layout, request flow, and `/api/v1` API specification
- [Frontend Architecture (React + Vite)](architecture/frontend_architecture.md) — 11 planned pages, component hierarchy, auth flow, and Recharts strategy

### Database (PostgreSQL 16 + pgvector)
- [Database Schema](database/database_schema.md) — Full table-by-table column, key, and constraint specification
- [Entity-Relationship Diagram (ERD)](database/erd.md) — Mermaid `erDiagram` of all 13 tables
- [PostgreSQL DDL (`schema.sql`)](database/schema.sql) — Executable SQL blueprint (design artifact; not run yet)
- [Reference Seed Data (`seed.sql`)](database/seed.sql) — Idempotent reference data + verification queries (not run yet)
- [Database Role Strategy](database/DATABASE_ROLE_STRATEGY.md) — `devicewatch_admin` vs least-privilege `devicewatch_app` and audit-log privilege matrix
- [Least-Privilege Role Script (`roles.sql`)](database/roles.sql) — Safe, password-free role setup script (not run yet)
- [Database Security Review](database/DATABASE_SECURITY_REVIEW.md) — Per-table privilege matrix, rationale, and verification SQL (not run yet)
- [Indexing Strategy](database/indexing_strategy.md) — B-Tree, GIN, partial, and HNSW `pgvector` index rationale

### AI/ML Intelligence Layer
- [AI/ML Architecture](ai-ml/ai_architecture.md) — Unified overview of classification, RAG, and LangGraph agent
- [Failure-Mode Classification Design](ai-ml/classification_design.md) — Taxonomy, hybrid rules + LLM workflow, imbalance handling
- [RAG Safety Assistant Design](ai-ml/rag_design.md) — LangChain + Sentence Transformers + pgvector + Ollama + citations
- [LangGraph Surveillance Agent Design](ai-ml/agent_design.md) — 4 scoped tools, `StateGraph`, draft-only safety boundary
- [AI/ML Evaluation Strategy](ai-ml/evaluation_strategy.md) — 60+ narrative classification plan, 15+ question RAG eval, agent tests

### Security, RBAC & Governance
- [Security Architecture](security/security_architecture.md) — bcrypt, JWT lifecycle, defense-in-depth, audit logging
- [RBAC Matrix](security/rbac_matrix.md) — `analyst`, `reviewer`, and `admin` permissions enforced on backend
- [Human Approval Workflow](security/approval_workflow.md) — Briefing state machine (`draft → approved → published`)

### Deployment & DevOps
- [Deployment Architecture](deployment/deployment_architecture.md) — Dev vs prod topology and environment variable template
- [Docker Compose Design](deployment/docker_design.md) — Services, health checks, volumes, profiles, and Docker prerequisite note
- [CI/CD Design (GitHub Actions)](deployment/ci_cd_design.md) — Python lint/pytest, frontend lint/build, and test reporting

### Architecture Decision Records (ADRs)
- [ADR-001: Why PostgreSQL](adr/ADR-001-postgresql.md)
- [ADR-002: Why pgvector](adr/ADR-002-pgvector.md)
- [ADR-003: Why Bronze–Silver–Gold](adr/ADR-003-bronze-silver-gold.md)
- [ADR-004: Why FastAPI](adr/ADR-004-fastapi.md)
- [ADR-005: Why React and Vite](adr/ADR-005-react-vite.md)
- [ADR-006: Why Hybrid Rule + LLM Classification](adr/ADR-006-hybrid-classification.md)
- [ADR-007: Why RAG](adr/ADR-007-rag.md)
- [ADR-008: Why LangGraph](adr/ADR-008-langgraph.md)
- [ADR-009: Why Human Approval Before Publishing](adr/ADR-009-human-approval.md)

---

## Authoritative Phase 1 Baseline

| Product Code | Recall Records | Adverse Events |
|---|---:|---:|
| `FPA` | 179 | 327,724 |
| `LRO` | 239 | 15,567 |
| `JWH` | 40 | 27,689 |
| `JAK` | 96 | 635 |
| `DQY` | 23 | 9,374 |
| **TOTAL** | **577** | **380,989** |

**Analysis Window:** `2023-12-24` to `2026-12-24` · **Recall filter:** `event_date_initiated` · **Event filter:** `date_received`
