# CI/CD Pipeline Design (GitHub Actions)

> **Phase:** 2 — System Design & Architecture  
> **Target File (Phase 3/10):** `.github/workflows/ci.yml`  
> **Related Docs:** [deployment_architecture.md](deployment_architecture.md) · [docker_design.md](docker_design.md)

---

## 1. Overview (WHAT / HOW / WHY)

### WHAT
An automated **GitHub Actions** CI workflow that runs on every pull request and push to `main`, verifying code quality, backend tests, frontend linting, frontend production build, and test reporting.

### HOW
Two parallel job tracks (`backend-ci` and `frontend-ci`) run inside clean Ubuntu runners with dependency caching (pip/npm).

### WHY
Catching lint errors, broken imports, failing RBAC/approval tests, or Vite build breaks **before merging** keeps `main` always demo-ready and reduces manual debugging late in the semester.

---

## 2. CI Pipeline Diagram

```mermaid
flowchart LR
    TRIG["Trigger:<br/>push to main / pull_request"] --> BE_LINT["Backend Job:<br/>1. Setup Python 3.11<br/>2. Install deps"]
    TRIG --> FE_LINT["Frontend Job:<br/>1. Setup Node 22<br/>2. npm ci"]

    BE_LINT --> RUFF["Python Lint<br/>(ruff check .)<br/>+ Format check"]
    RUFF --> PYTEST["Backend Tests<br/>(pytest --junitxml=...)"]
    PYTEST --> REP1["Upload Test Report<br/>Artifact"]

    FE_LINT --> ESLINT["Frontend Lint<br/>(npm run lint)"]
    ESLINT --> BUILD["Frontend Build<br/>(npm run build)"]
    BUILD --> REP2["Upload dist/ Summary"]

    REP1 --> GATE["PR Merge Gate<br/>(All checks green)"]
    REP2 --> GATE
```

---

## 3. Planned Workflow Jobs

| Job | Steps | Failure Blocks Merge? |
|---|---|---|
| **`backend-ci`** | 1. Checkout code<br/>2. Setup Python `3.11` + pip cache<br/>3. Install `backend/requirements.txt` + dev tools<br/>4. Run `ruff check backend pipeline tests`<br/>5. Run `pytest --junitxml=reports/pytest.xml` (unit, RBAC, approval-workflow tests; optional `pgvector` service container for integration tests)<br/>6. Upload `reports/pytest.xml` artifact | **Yes** |
| **`frontend-ci`** | 1. Checkout code<br/>2. Setup Node `22` + npm cache<br/>3. `npm ci` inside `frontend/`<br/>4. `npm run lint` (ESLint)<br/>5. `npm run build` (Vite production bundle check) | **Yes** |

---

## 4. Test Reporting & Secrets Hygiene

- **Test Reports:** Upload `pytest` JUnit XML as a GitHub Actions artifact on every run (even on failure using `if: always()`) so students can inspect failing test details easily.
- **No Real Secrets Needed in CI:** Unit tests use test-only dummy env values (`JWT_SECRET_KEY=ci-test-secret-not-for-prod`) and mock external FDA/Ollama HTTP calls. Real `.env` values are never committed.
- **Future CD Extension (Phase 11):** Optionally add a `docker-build` job on `main` tags to verify `backend/Dockerfile` and `frontend/Dockerfile` build cleanly without deploying externally unless configured.
