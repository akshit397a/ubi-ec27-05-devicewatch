# Backend Architecture (FastAPI)

> **Phase:** 2 — System Design & Architecture  
> **Framework:** FastAPI (Python 3.11+) + SQLAlchemy 2.0 + Pydantic v2  
> **API Base Path:** `/api/v1`  
> **Related Docs:** [system_architecture.md](system_architecture.md) · [database_schema.md](../database/database_schema.md) · [security_architecture.md](../security/security_architecture.md) · [rbac_matrix.md](../security/rbac_matrix.md)

---

## 1. Overview (WHAT / HOW / WHY)

### WHAT
A modular **FastAPI** REST backend exposing versioned endpoints (`/api/v1/*`) for data exploration, analytics, failure-mode classification, RAG Q&A, LangGraph surveillance briefing generation, human approval workflow, RBAC user management, and audit logging.

### HOW
Organized as a **layered modular monolith** inside `backend/app/`:
- **Routers (`api/v1/`):** HTTP parsing, auth dependency checks, request/response validation.
- **Services (`services/`):** Business logic, state transitions, RBAC guards, audit emission.
- **Repositories (`repositories/`):** Parameterized SQLAlchemy queries against PostgreSQL + pgvector.
- **Schemas (`schemas/`):** Pydantic v2 request/response DTOs.
- **Models (`models/`):** SQLAlchemy ORM models matching [schema.sql](../database/schema.sql).

### WHY
Separating routers, services, and repositories keeps FastAPI routes tiny and readable for a student team, enables unit testing business logic (like approval state checks) without HTTP boilerplate, and avoids mixing raw SQL directly into endpoints.

---

## 2. Proposed Backend Module Structure

```text
backend/
├── app/
│   ├── main.py                     # FastAPI app factory, CORS, exception handlers
│   ├── core/
│   │   ├── config.py               # Pydantic BaseSettings (.env loader)
│   │   ├── database.py             # SQLAlchemy engine & session dependency
│   │   ├── security.py             # bcrypt hashing, JWT encode/decode
│   │   ├── permissions.py          # RBAC role-guard dependencies
│   │   └── logging.py              # Structured JSON logger + request ID
│   ├── models/                     # ORM models matching schema.sql
│   ├── schemas/                    # Pydantic v2 request/response schemas
│   ├── repositories/               # DB query layer
│   ├── services/
│   │   ├── auth_service.py         # Login, token refresh/logout, user checks
│   │   ├── device_service.py       # Device catalog & summary KPIs
│   │   ├── event_service.py        # Adverse events search & detail joins
│   │   ├── recall_service.py       # Recall search & detail
│   │   ├── analytics_service.py    # Gold trends & failure-mode aggregations
│   │   ├── classification_service.py # Rule/LLM classification & human review
│   │   ├── rag_service.py          # LangChain + pgvector + Ollama Q&A
│   │   ├── agent_service.py        # LangGraph surveillance agent runner
│   │   ├── briefing_service.py     # Draft CRUD + HITL approval/publish transitions
│   │   └── audit_service.py        # Append-only audit_logs writer/reader
│   └── api/
│       └── v1/
│           ├── router.py           # Aggregates all v1 routers
│           ├── auth.py
│           ├── users.py
│           ├── devices.py
│           ├── adverse_events.py
│           ├── recalls.py
│           ├── analytics.py
│           ├── classifications.py
│           ├── assistant.py
│           ├── agent.py
│           ├── briefings.py
│           └── audit_logs.py
├── tests/                          # pytest unit & integration tests
├── Dockerfile
└── requirements.txt
```

---

## 3. Request Lifecycle & Communication Flow

```mermaid
sequenceDiagram
    participant C as React Frontend
    participant M as Middleware<br/>(CORS / Request ID / Logs)
    participant A as Auth & RBAC<br/>Dependencies
    participant R as v1 Router
    participant S as Service Layer
    participant D as PostgreSQL / pgvector<br/>or AI Layer
    participant L as Audit Service

    C->>M: HTTP Request + Bearer JWT
    M->>A: Forward with X-Request-ID
    A->>A: Verify JWT signature & expiry
    A->>A: Check user.is_active & role permission
    alt Unauthorized or Forbidden
        A-->>C: 401 Unauthorized / 403 Forbidden
    else Authorized
        A->>R: Inject current_user + DB session
        R->>R: Pydantic v2 input validation
        R->>S: Call service method
        S->>D: Parameterized SQL / Vector Search / Ollama
        D-->>S: Domain data
        S->>L: Write audit log (if mutating/AI action)
        S-->>R: Result DTO
        R-->>C: JSON Response (200 / 201)
    end
```

---

## 4. API Modules & Responsibilities

| Module | Prefix | Responsibility |
|---|---|---|
| **Authentication** | `/api/v1/auth` | Login, current user profile (`/me`), logout audit event |
| **Users & Roles** | `/api/v1/users` | Admin-only user creation, role updates, activation/deactivation |
| **Devices** | `/api/v1/devices` | Tracked product codes (`FPA`, `LRO`, `JWH`, `JAK`, `DQY`) + summary counts |
| **Adverse Events** | `/api/v1/adverse-events` | Paginated search, filters, event detail with devices, narratives, classification |
| **Recalls** | `/api/v1/recalls` | Paginated recall explorer, filters by product code/status/date |
| **Analytics** | `/api/v1/analytics` | Gold monthly trends, imbalance metrics, failure-mode breakdowns |
| **Classifications** | `/api/v1/classifications` | Trigger classification, record human-reviewed ground-truth label |
| **AI Assistant (RAG)** | `/api/v1/assistant` | Cited Q&A powered by LangChain + pgvector + Ollama |
| **Agent Orchestration** | `/api/v1/agent` | Invoke LangGraph agent to generate draft surveillance briefings |
| **Briefings & Approval** | `/api/v1/briefings` | List/view briefings, submit for review, approve, reject, publish |
| **Audit Logging** | `/api/v1/audit-logs` | Read-only filterable audit trail for Reviewers/Admins |

---

## 5. Preliminary API Specification (Proposed `/api/v1` Endpoints)

*All endpoints below require a valid `Authorization: Bearer <jwt>` header except `POST /api/v1/auth/login` and `GET /health`.*

### 5.1 `GET /api/v1/devices`
- **Roles:** `analyst`, `reviewer`, `admin`
- **Response (`200 OK`):**
```json
{
  "items": [
    {
      "product_code": "FPA",
      "device_name": "Medical Device (FPA)",
      "recall_count": 179,
      "adverse_event_count": 327724,
      "event_share_pct": 86.02
    }
  ],
  "total": 5
}
```

### 5.2 `GET /api/v1/recalls`
- **Roles:** `analyst`, `reviewer`, `admin`
- **Query params:** `product_code`, `status`, `date_from`, `date_to`, `q`, `page` (default `1`), `page_size` (default `25`, max `100`)
- **Response (`200 OK`):**
```json
{
  "items": [
    {
      "cfres_id": "123456",
      "product_res_number": "Z-0001-2025",
      "product_code": "LRO",
      "event_date_initiated": "2025-03-10",
      "recall_status": "Ongoing",
      "recalling_firm": "Example Medical Inc.",
      "reason_for_recall": "Potential battery failure..."
    }
  ],
  "page": 1,
  "page_size": 25,
  "total": 239
}
```

### 5.3 `GET /api/v1/adverse-events`
- **Roles:** `analyst`, `reviewer`, `admin`
- **Query params:** `product_code`, `event_type`, `date_from`, `date_to`, `failure_mode`, `page`, `page_size`
- **Response (`200 OK`):** Paginated list containing `mdr_report_key`, `primary_product_code`, `date_received`, `event_type`, `manufacturer_name`, predicted `failure_mode`, and `confidence_score`.

### 5.4 `GET /api/v1/analytics/trends`
- **Roles:** `analyst`, `reviewer`, `admin`
- **Query params:** `product_code` (optional), `months` (default `12`, range `1–36`)
- **Response (`200 OK`):**
```json
{
  "product_code": "FPA",
  "window_months": 12,
  "series": [
    { "month": "2025-11", "adverse_events": 9120, "recalls": 4 }
  ]
}
```
*(Numeric example above is illustrative format only, not an actual monthly FDA output.)*

### 5.5 `GET /api/v1/analytics/failure-modes`
- **Roles:** `analyst`, `reviewer`, `admin`
- **Query params:** `product_code`, `date_from`, `date_to`, `method` (`rule` | `llm` | `hybrid`)
- **Response (`200 OK`):** Aggregated counts and shares per failure mode code, plus `method_breakdown`.

### 5.6 `POST /api/v1/assistant/chat`
- **Roles:** `analyst`, `reviewer`, `admin`
- **Request:**
```json
{
  "question": "What recurring failure modes appear in FPA adverse events in 2025?",
  "product_code": "FPA",
  "top_k": 5
}
```
- **Response (`200 OK`):**
```json
{
  "answer": "Based on the retrieved FDA narratives...",
  "grounded": true,
  "citations": [
    { "source_type": "adverse_event", "source_record_id": "19876543", "snippet": "..." }
  ],
  "model": "llama3.1:8b"
}
```

### 5.7 `POST /api/v1/agent/briefings`
- **Roles:** `analyst`, `reviewer`, `admin`
- **Request:**
```json
{
  "product_code": "LRO",
  "months": 12,
  "focus": "Recent recall activity and emerging failure trends"
}
```
- **Response (`201 Created`):**
```json
{
  "id": 42,
  "title": "LRO Surveillance Briefing (12 Months)",
  "status": "draft",
  "generated_by_agent": true,
  "source_citations": ["123456", "19876543"],
  "message": "Draft saved. Human reviewer approval is required before publication."
}
```

### 5.8 `POST /api/v1/briefings/{id}/approve`
- **Roles:** `reviewer`, `admin` (**`analyst` receives `403 Forbidden`**)
- **Request:** `{ "review_notes": "Verified cited MDR keys and recall count." }`
- **Response (`200 OK`):** Returns updated briefing with `status: "approved"`, `reviewed_by_user_id`, `reviewed_at`.

### 5.9 `POST /api/v1/briefings/{id}/reject`
- **Roles:** `reviewer`, `admin` (**`analyst` receives `403 Forbidden`**)
- **Request:** `{ "review_notes": "Missing citation for Q2 spike claim." }` (`review_notes` required on rejection)
- **Response (`200 OK`):** Returns updated briefing with `status: "rejected"`.

### 5.10 Additional Supporting Endpoints
- `POST /api/v1/auth/login` (public) & `GET /api/v1/auth/me`
- `GET /api/v1/briefings`, `GET /api/v1/briefings/{id}`, `POST /api/v1/briefings/{id}/submit` (draft → pending_review), `POST /api/v1/briefings/{id}/publish` (approved → published, `reviewer`/`admin` only)
- `POST /api/v1/classifications/{event_id}/review` (`reviewer`/`admin` only)
- `GET /api/v1/audit-logs` (`reviewer`/`admin` only — read-only)
- `GET/POST/PATCH /api/v1/users` (`admin` only)
- `GET /health` (public Docker health check)

---

## 6. Cross-Cutting Concerns

- **Error Handling:** Standard JSON error envelope `{ "error": { "code": "...", "message": "...", "request_id": "..." } }`. Never leak stack traces or SQL errors in production responses.
- **Validation:** Strict Pydantic v2 types, pagination bounds (`page_size <= 100`), allowed enum checks (`product_code`, `status`).
- **Logging:** Structured JSON logs per request (`method`, `path`, `status_code`, `duration_ms`, `user_id`, `request_id`). Never log passwords, API keys, or raw JWT tokens.
- **API Versioning:** All application endpoints live under `/api/v1` so breaking changes can later move to `/api/v2` without disrupting existing frontend builds.
