# Role-Based Access Control (RBAC) Matrix

> **Phase:** 2 — System Design & Architecture  
> **Roles:** `analyst` · `reviewer` · `admin`  
> **Enforcement Layer:** FastAPI backend dependencies (`backend/app/core/permissions.py`)  
> **Related Docs:** [security_architecture.md](security_architecture.md) · [approval_workflow.md](approval_workflow.md)

---

## 1. Role Definitions

| Role | Code | Summary |
|---|---|---|
| **Analyst** | `analyst` | Explores FDA data, asks RAG questions, triggers LangGraph draft briefings, submits drafts for review. **Cannot** approve, reject, publish, or manage users. |
| **Reviewer** | `reviewer` | Has all Analyst permissions plus authority to review failure-mode labels, inspect audit logs, and **approve, reject, or publish** briefings. |
| **Administrator** | `admin` | Has all Reviewer permissions plus **user and role management** (create users, change roles, activate/deactivate accounts). |

---

## 2. Full Permission Matrix

| Action / Capability | API Endpoint Example | `analyst` | `reviewer` | `admin` |
|---|---| :---: | :---: | :---: |
| **View dashboard & KPIs** | `GET /api/v1/devices`, `/analytics/trends` | ✅ | ✅ | ✅ |
| **Search adverse events & recalls** | `GET /api/v1/adverse-events`, `/recalls` | ✅ | ✅ | ✅ |
| **View failure-mode analytics** | `GET /api/v1/analytics/failure-modes` | ✅ | ✅ | ✅ |
| **Ask AI Assistant (RAG)** | `POST /api/v1/assistant/chat` | ✅ | ✅ | ✅ |
| **Generate draft briefing (Agent)** | `POST /api/v1/agent/briefings` | ✅ | ✅ | ✅ |
| **View briefings (drafts & published)** | `GET /api/v1/briefings` | ✅ | ✅ | ✅ |
| **Submit draft for review** | `POST /api/v1/briefings/{id}/submit` | ✅ | ✅ | ✅ |
| **Review human classification label** | `POST /api/v1/classifications/{event_id}/review` | ❌ (`403`) | ✅ | ✅ |
| **Approve briefing** | `POST /api/v1/briefings/{id}/approve` | ❌ (`403`) | ✅ | ✅ |
| **Reject briefing** | `POST /api/v1/briefings/{id}/reject` | ❌ (`403`) | ✅ | ✅ |
| **Publish approved briefing** | `POST /api/v1/briefings/{id}/publish` | ❌ (`403`) | ✅ | ✅ |
| **View audit logs (read-only)** | `GET /api/v1/audit-logs` | ❌ (`403`) | ✅ | ✅ |
| **Manage users & roles** | `POST/PATCH /api/v1/users` | ❌ (`403`) | ❌ (`403`) | ✅ |

---

## 3. Separation-of-Duties Note

- **Backend enforcement only:** Every route tagged `❌` returns HTTP **`403 Forbidden`** at the FastAPI dependency layer — hiding buttons in React is strictly for UX convenience.
- **No self-escalation:** A user cannot change their own `role_id` via a profile endpoint; only an `admin` calling `PATCH /api/v1/users/{id}` can update roles, and every role change is logged in `audit_logs`.
- **Optional stricter rule (future enhancement):** Prevent a `reviewer` from approving a briefing where `created_by_user_id == current_user.id` when multiple reviewers are active. (Not mandatory for single-reviewer student demos, so documented as a configurable Phase 11 option.)
