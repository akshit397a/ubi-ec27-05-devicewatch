# ADR-004: Select FastAPI for the Backend API

- **Status:** Accepted (Phase 2)
- **Date:** 2026-12-24

## Context
DeviceWatch needs a Python backend to serve REST APIs, enforce JWT/RBAC, query PostgreSQL/pgvector, and integrate natively with LangChain, LangGraph, and Sentence Transformers.

## Problem
Choose a Python web framework that balances simplicity, validation safety, async capability, and automatic API documentation.

## Options Considered
1. **Flask** — lightweight, requires extra extensions for validation and OpenAPI docs.
2. **Django / DRF** — batteries included, heavier structure for an API-first SPA + AI backend.
3. **FastAPI** — modern async-ready framework with Pydantic v2 validation and built-in Swagger/OpenAPI.

## Decision
Use **FastAPI**.

## Reasoning
Python is the natural language for our data pipeline and AI stack, and FastAPI provides built-in Pydantic validation, clean dependency injection for RBAC checks, and automatic interactive `/docs` that makes student demos and testing straightforward. No throughput benchmark was performed.

## Advantages
- Automatic OpenAPI/Swagger documentation.
- Strong type safety via Pydantic v2.
- Clean dependency injection for auth/RBAC/DB sessions.

## Disadvantages
- Fewer built-in admin UIs than Django (we build custom React pages instead).
- Requires disciplined folder layering so routes do not become bloated.

## Consequences
- Backend lives in `backend/app/` using router → service → repository layering under `/api/v1`.
