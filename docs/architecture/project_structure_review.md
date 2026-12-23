# Project Structure Review (Phase 1 → Phase 2)

> **Phase:** 2 — System Design & Architecture  
> **Repository Path:** `c:\Users\Akshit Agarwal\Downloads\UBI-EC27-05\DeviceWatch`  
> **Review Date:** 2026-12-24  
> **Status:** Complete

---

## 1. Purpose of This Review

### WHAT
This document captures the exact state of the **DeviceWatch** repository at the start of Phase 2, lists what Phase 1 research already established, records the local development environment, identifies missing components, and outlines the transition into Phase 3.

### HOW
We inspected the workspace directory (`Get-ChildItem -Recurse -Force`), checked Git status/history, and verified installed CLI runtimes (`python`, `node`, `npm`, `docker`, `git`). We also cross-checked the Phase 1 FDA field names against the official openFDA documentation.

### WHY
Good software engineering starts with facts, not assumptions. Recording the baseline state ensures we do not overwrite existing work, accidentally break Phase 1 research findings, or overlook missing tooling (like Docker) before implementation begins.

---

## 2. Existing Project Structure

At the start of Phase 2, the `DeviceWatch` folder is **empty**:

```text
DeviceWatch/
└── (no files or directories yet)
```

> [!NOTE]
> Running `git status` inside `DeviceWatch/` showed that Git walked up to the user's home directory (`C:\Users\Akshit Agarwal`), meaning **`DeviceWatch/` does not yet have its own `.git` repository initialized**. Initializing a dedicated Git repository inside `DeviceWatch/` is scheduled for Phase 3 (Repository Setup & Infrastructure).

A sibling folder (`../05_Akshit_Agarwal`) exists outside this workspace root; it was intentionally **not** inspected or modified so all Phase 2 work stays strictly inside `DeviceWatch`.

---

## 3. Local Development Environment

| Tool | Status | Version / Finding | Impact on Phase 3+ |
|---|---|---|---|
| **Python** | Installed | `3.11.3` | Ready for FastAPI, SQLAlchemy, LangChain, LangGraph, ingestion scripts |
| **Node.js** | Installed | `v22.14.0` | Ready for React + Vite frontend |
| **npm** | Installed | `11.2.0` | Ready for frontend dependency management |
| **Git** | Installed | `2.47.1.windows.2` | Ready; run `git init` inside `DeviceWatch/` in Phase 3 |
| **Docker** | **Not Found** | Not installed or not in `PATH` | **Action required in Phase 3:** Install Docker Desktop before running PostgreSQL + pgvector + Ollama containers locally |

---

## 4. Work Completed in Phase 1 (Research & Requirement Analysis)

Although no source files were present inside `DeviceWatch/`, the following verified Phase 1 research findings were provided as the authoritative baseline for Phase 2:

### 4.1 Data Sources
- **FDA Device Recall API:** `https://api.fda.gov/device/recall.json` ([docs](https://open.fda.gov/apis/device/recall/))
- **FDA Device Adverse Event API:** `https://api.fda.gov/device/event.json` ([docs](https://open.fda.gov/apis/device/event/))

### 4.2 Selected Product Codes & Record Counts

| Product Code | Recall Records | Adverse Events | Share of Total Adverse Events |
|---|---:|---:|---:|
| **FPA** | 179 | 327,724 | 86.02% |
| **LRO** | 239 | 15,567 | 4.09% |
| **JWH** | 40 | 27,689 | 7.27% |
| **JAK** | 96 | 635 | 0.17% |
| **DQY** | 23 | 9,374 | 2.46% |
| **TOTAL** | **577** | **380,989** | **100.00%** |

*Percentages above are derived directly from the Phase 1 counts (`count / 380,989`). Original Phase 1 counts are preserved unchanged.*

### 4.3 Analysis Window & Filtering Fields
- **Start Date:** 24 December 2023 (`2023-12-24`)
- **End Date:** 24 December 2026 (`2026-12-24`)
- **Recall API date field:** `event_date_initiated` (format verified as `YYYY-MM-DD`)
- **Adverse Event API date field:** `date_received` (format verified as `YYYYMMDD`)

### 4.4 Key Observation & Data Imbalance
`FPA` dominates the adverse-event dataset (**86.02%** of all 380,989 events), while `JAK` represents only **0.17%** (635 events). By contrast, `LRO` has the most recalls (239, or 41.4% of the 577 recalls). This severe class and volume imbalance must be explicitly handled in:
- Ingestion batching/pagination (FPA needs far more API requests than JAK)
- Failure-mode classification evaluation (macro-averaged F1 in addition to overall accuracy)
- Analytics visualizations (per-device normalization or log/rate views alongside raw counts)

### 4.5 FDA Field Name Verification Note
During Phase 2 design, we cross-checked key field names against openFDA documentation:
- In `device/recall.json`: `cfres_id`, `product_res_number`, `product_code`, and `event_date_initiated` (`YYYY-MM-DD`) are root-level searchable fields.
- In `device/event.json`: `mdr_report_key` and `date_received` (`YYYYMMDD`) are root-level fields, while the product code is nested inside the `device` array as **`device.device_report_product_code`**, and narrative text lives inside the `mdr_text` array (`mdr_text.text`, `mdr_text.text_type_code`).
- **Implication:** The ingestion pipeline cannot treat both APIs identically; it must normalize date formats and flatten nested arrays (`device`, `mdr_text`) into relational tables.

> [!IMPORTANT]
> No existing Phase 1 research files were modified or deleted because none existed in `DeviceWatch/`. All Phase 1 findings above remain unchanged.

---

## 5. Missing Components (To Build in Phases 3–11)

| Category | Missing Component | Target Phase |
|---|---|---|
| **Version Control** | Local `git init`, `.gitignore`, branch convention | Phase 3 |
| **Environment** | Docker Desktop, `docker-compose.yml`, `.env.example` | Phase 3 |
| **Project Scaffold** | `backend/`, `frontend/`, `pipeline/`, `tests/`, `.github/workflows/` | Phase 3 |
| **Database** | Running PostgreSQL + pgvector instance, Alembic migrations | Phase 4 |
| **Data Pipeline** | Bronze/Silver/Gold ingestion & cleaning scripts | Phases 4–5 |
| **Classification** | Keyword rule engine + LLM fallback classifier + 60-sample eval set | Phase 5 |
| **Backend API** | FastAPI application with auth, RBAC, CRUD, analytics, audit logs | Phase 6 |
| **Frontend UI** | React + Vite + Recharts dashboard and workflows | Phase 7 |
| **RAG Assistant** | LangChain + Sentence Transformers + pgvector + Ollama Q&A + 15-Q eval | Phase 8 |
| **LangGraph Agent** | Surveillance agent with 4 tools + draft-only save + HITL approval | Phase 9 |
| **Testing & CI/CD** | Automated unit/integration tests + GitHub Actions workflows | Phase 10 |
| **Deployment** | Production Compose config + final user/ops documentation | Phase 11 |

---

## 6. Proposed Target Repository Layout (Phase 3+)

```text
DeviceWatch/
├── docs/                       # Phase 2 design documentation (created now)
│   ├── README.md
│   ├── PHASE_2_COMPLETION_REPORT.md
│   ├── project_roadmap.md
│   ├── architecture/
│   ├── database/
│   ├── ai-ml/
│   ├── security/
│   ├── deployment/
│   └── adr/
├── backend/                    # Phase 3 & 6: FastAPI service
├── frontend/                   # Phase 3 & 7: React + Vite + Recharts app
├── pipeline/                   # Phase 4 & 5: Bronze/Silver/Gold ETL & classifier
├── data/                       # Git-ignored local Bronze/Silver/Gold data lake
│   ├── bronze/
│   ├── silver/
│   └── gold/
├── tests/                      # Phase 10: Cross-cutting & eval test suites
├── .github/workflows/          # Phase 3 & 10: CI/CD pipelines
├── docker-compose.yml          # Phase 3: Local multi-service orchestration
├── .env.example                # Phase 3: Environment variable template
└── .gitignore                  # Phase 3: Ignore secrets, data/, node_modules/, etc.
```

---

## 7. Next Steps

1. Complete the remaining Phase 2 architecture documents in `docs/`.
2. In **Phase 3**, install Docker Desktop (if running locally via containers), run `git init` inside `DeviceWatch/`, create `.gitignore` and `.env.example`, and scaffold the folders above.
