# ADR-005: Select React and Vite for the Frontend

- **Status:** Accepted (Phase 2)
- **Date:** 2026-12-24

## Context
DeviceWatch requires 11 interactive pages including filterable FDA explorers, Recharts analytics dashboards, an AI chat assistant with clickable citations, and a briefing approval dashboard.

## Problem
Choose a modern frontend stack that is fast to develop, easy to learn for a CS student, and well suited for dashboards and REST API consumption.

## Options Considered
1. **Server-rendered templates (Jinja2)** — simple, limited interactivity for chat/charts/filtering.
2. **Next.js** — powerful SSR/full-stack framework, adds unnecessary complexity since FastAPI is already our backend.
3. **React + Vite** — clean client-side SPA with fast dev server and rich ecosystem.

## Decision
Use **React with Vite** (plus **Recharts** for data visualizations).

## Reasoning
DeviceWatch is an authenticated internal surveillance dashboard — it does not need SEO or server-side rendering. React + Vite pairs cleanly with FastAPI REST APIs and gives us instant hot reload during development.

## Advantages
- Very fast dev server startup and builds.
- Huge ecosystem and familiar component model for students.
- Clean static production bundle served by Nginx.

## Disadvantages
- Client-side SPA routing requires fallback config (`try_files`) in Nginx.
- Separate Node.js build step in CI/CD alongside Python backend.

## Consequences
- Frontend code resides in `frontend/` and communicates only via `/api/v1/*`.
