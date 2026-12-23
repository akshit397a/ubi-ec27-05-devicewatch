# Security Architecture

> **Phase:** 2 — System Design & Architecture  
> **Scope:** Authentication · Password Security · JWT Lifecycle · RBAC Enforcement · Audit Logging · Secrets  
> **Related Docs:** [rbac_matrix.md](rbac_matrix.md) · [approval_workflow.md](approval_workflow.md) · [backend_architecture.md](../architecture/backend_architecture.md)

---

## 1. Overview (WHAT / HOW / WHY)

### WHAT
A defense-in-depth security architecture protecting DeviceWatch data, AI tools, surveillance briefing approvals, and user accounts using **bcrypt password hashing**, **signed JWT authentication**, **backend-enforced RBAC**, and **append-only audit logging**.

### HOW
Every protected request passes through FastAPI dependency injection that validates the JWT, checks `user.is_active`, verifies role permissions on the server, and records mutating/sensitive events in `audit_logs`.

### WHY
Medical-device surveillance platforms carry reputational and safety risks: an unauthorized user or AI agent must never be able to modify FDA source records, approve its own draft briefing, or publish unreviewed safety alerts.

---

## 2. Authentication & Password Security

| Control | Design Decision |
|---|---|
| **Password Hashing** | `bcrypt` (via `passlib` / `bcrypt` library) with per-user random salt and appropriate work factor (default cost `12`). Plaintext passwords are **never** stored, returned, or logged. |
| **Login Endpoint** | `POST /api/v1/auth/login` verifies email + password against `users.password_hash` and checks `is_active = TRUE`. |
| **Generic Failure Message** | Invalid email or wrong password both return `401 Unauthorized` with `"Invalid email or password"` (prevents user enumeration). |
| **Secrets Management** | `JWT_SECRET_KEY`, `POSTGRES_PASSWORD`, and optional `OPENFDA_API_KEY` live strictly in `.env` (git-ignored) and environment variables — **never hardcoded in source code**. |

---

## 3. JWT Lifecycle

| Property | Proposed Setting | Rationale |
|---|---|---|
| **Signing Algorithm** | `HS256` (symmetric secret from `JWT_SECRET_KEY`) | Simple and standard for a single FastAPI backend |
| **Access Token TTL** | `60` minutes (configurable via `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`) | Limits blast radius if a token leaks |
| **Claims Included** | `sub` (user ID), `email`, `role`, `iat`, `exp`, `jti` | Minimal payload — never include passwords or sensitive data |
| **Backend Re-check** | On every protected request, FastAPI loads the user from DB (or verifies `is_active` + current `role`) | Ensures deactivated users or demoted roles lose access immediately |
| **Logout** | Client discards token; backend logs `USER_LOGOUT` in `audit_logs` | Simple stateless logout; token denylist can be added later if needed |

---

## 4. Defense-in-Depth Against Unauthorized Publication

Unauthorized publication of a briefing is blocked at **three independent layers**:
1. **AI Agent Layer:** The LangGraph agent only has `save_briefing_draft(...)` — no approve/publish tool exists.
2. **FastAPI Backend Layer:** `POST /api/v1/briefings/{id}/approve`, `/reject`, and `/publish` require `role IN ('reviewer', 'admin')` and validate state transitions (`draft`/`pending_review` → `approved` → `published`). Frontend hiding is only UX; direct `curl` calls by an `analyst` return `403 Forbidden`.
3. **PostgreSQL Constraint Layer:** `chk_briefing_publish_requires_review` in [schema.sql](../database/schema.sql) prevents setting `status = 'published'` unless `reviewed_by_user_id`, `reviewed_at`, and `published_at` are all populated.

---

## 5. Audit Logging Design

All security-relevant and workflow events write an immutable row to `audit_logs`:
- `AUTH_LOGIN_SUCCESS`, `AUTH_LOGIN_FAILED`, `USER_LOGOUT`
- `USER_CREATED`, `USER_ROLE_CHANGED`, `USER_DEACTIVATED`
- `RAG_QUERY_EXECUTED`
- `AGENT_BRIEFING_REQUESTED`, `BRIEFING_DRAFT_CREATED`
- `BRIEFING_SUBMITTED`, `BRIEFING_APPROVED`, `BRIEFING_REJECTED`, `BRIEFING_PUBLISHED`
- `CLASSIFICATION_HUMAN_REVIEWED`

*Rule:* `audit_logs` has **no** `UPDATE` or `DELETE` API endpoints; only `GET /api/v1/audit-logs` (`reviewer`, `admin`).

---

## 6. Additional Baseline Protections

- **SQL Injection:** 100% parameterized SQLAlchemy ORM/bound queries — never string-concatenate user input into SQL.
- **CORS:** Explicit allowlist of frontend origins (`CORS_ORIGINS` env var), never wildcard `*` with credentials in production.
- **Input Validation:** Strict Pydantic v2 schemas and bounded pagination (`page_size <= 100`).
- **Error Sanitization:** Return generic error envelopes; log full tracebacks only server-side.
