# ADR-009: Require Mandatory Human Approval Before Publishing Briefings

- **Status:** Accepted (Phase 2)
- **Date:** 2026-12-24

## Context
DeviceWatch's LangGraph agent drafts medical-device safety briefings summarizing adverse-event spikes and recall signals.

## Problem
LLMs can occasionally misinterpret statistical spikes, overstate risk, or omit critical clinical context. Automatically publishing unreviewed AI-generated safety briefings would create unacceptable misinformation risk.

## Options Considered
1. **Auto-publish agent output** — zero reviewer effort, high safety/accuracy risk.
2. **Frontend-only warning badge** — easy to bypass via API or mistaken clicks.
3. **Backend- and DB-enforced Human-in-the-Loop (HITL) approval** — agent saves `draft` only; `reviewer`/`admin` must approve before publishing.

## Decision
Mandate **human approval before publishing**, enforced at **three layers**: agent tools, FastAPI RBAC/state machine, and PostgreSQL `CHECK` constraint.

## Reasoning
Medical-device surveillance requires human accountability. Enforcing approval strictly on the backend and database ensures neither a UI bug nor an agent prompt injection can publish an unreviewed briefing.

## Advantages
- Clear audit trail showing who drafted, reviewed, approved/rejected, and published every briefing.
- Protects against AI hallucination reaching end users as official output.
- Demonstrates real-world governance engineering in a student assignment.

## Disadvantages
- Adds a manual step before briefings become `published`.
- Requires seeding at least one `reviewer` or `admin` account for demos.

## Consequences
- Implemented via [approval_workflow.md](../security/approval_workflow.md) and `chk_briefing_publish_requires_review` in [schema.sql](../database/schema.sql).
