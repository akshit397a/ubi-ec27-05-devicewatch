# Human-in-the-Loop (HITL) Approval Workflow

> **Phase:** 2 — System Design & Architecture  
> **Entity:** `briefings` table  
> **Related Docs:** [agent_design.md](../ai-ml/agent_design.md) · [rbac_matrix.md](rbac_matrix.md) · [security_architecture.md](security_architecture.md)

---

## 1. Overview (WHAT / HOW / WHY)

### WHAT
A strict state-machine workflow governing every surveillance briefing from AI generation (`draft`) through human review (`approved` / `rejected`) to publication (`published`).

### HOW
Implemented inside `backend/app/services/briefing_service.py` as an explicit **allowed-transitions map**, guarded by FastAPI RBAC checks, logged to `audit_logs`, and backed by a PostgreSQL `CHECK` constraint.

### WHY
LLM-generated surveillance summaries can misread trends or miss important nuance. Requiring an explicit human `approve` step before `publish` guarantees accountability and prevents unreviewed AI outputs from presenting as official safety briefings.

---

## 2. Briefing State Machine Diagram

```mermaid
stateDiagram-v2
    [*] --> draft : Agent saves draft\n(save_briefing_draft)\nor Analyst creates draft
    draft --> pending_review : Analyst / Reviewer / Admin\nPOST /briefings/{id}/submit
    pending_review --> approved : Reviewer / Admin\nPOST /briefings/{id}/approve
    pending_review --> rejected : Reviewer / Admin\nPOST /briefings/{id}/reject\n(review_notes required)
    draft --> approved : Reviewer / Admin\nPOST /briefings/{id}/approve\n(direct review allowed)
    draft --> rejected : Reviewer / Admin\nPOST /briefings/{id}/reject\n(review_notes required)
    approved --> published : Reviewer / Admin\nPOST /briefings/{id}/publish
    rejected --> draft : Author revises & resets\nfor re-submission
    published --> [*] : Immutable published record
```

---

## 3. Allowed Transitions Table

| Current State | Action | Next State | Allowed Roles | Required Data | Audit Event |
|---|---|---|---|---|---|
| *(none)* | Generate / Create | `draft` | `analyst`, `reviewer`, `admin` | Title, summary, citations | `BRIEFING_DRAFT_CREATED` |
| `draft` | Submit | `pending_review` | `analyst`, `reviewer`, `admin` | — | `BRIEFING_SUBMITTED` |
| `draft` or `pending_review` | Approve | `approved` | `reviewer`, `admin` | Optional `review_notes` | `BRIEFING_APPROVED` |
| `draft` or `pending_review` | Reject | `rejected` | `reviewer`, `admin` | **Required** `review_notes` | `BRIEFING_REJECTED` |
| `approved` | Publish | `published` | `reviewer`, `admin` | `reviewed_by_user_id` already set | `BRIEFING_PUBLISHED` |
| `rejected` | Revise to Draft | `draft` | `analyst`, `reviewer`, `admin` | Updated summary | `BRIEFING_DRAFT_CREATED` |

**Blocked transitions (always return `409 Conflict`):**
- `draft` → `published` (**cannot skip human approval!**)
- `pending_review` → `published` (**must be explicitly approved first!**)
- `rejected` → `published` (**rejected briefings cannot be published!**)
- Any mutation to an already `published` briefing (**published briefings are immutable!**)

---

## 4. Database Safety Net

In [schema.sql](../database/schema.sql), PostgreSQL enforces:
```sql
CONSTRAINT chk_briefing_publish_requires_review
    CHECK (
        status <> 'published'
        OR (
            reviewed_by_user_id IS NOT NULL
            AND reviewed_at IS NOT NULL
            AND published_at IS NOT NULL
        )
    )
```
Even if a developer accidentally writes a bug bypassing service logic, PostgreSQL itself refuses to save a `published` briefing without a recorded human reviewer and timestamps.
