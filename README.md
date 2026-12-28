# DeviceWatch — Medical Device Surveillance Intelligence Platform

AI-powered platform for analyzing FDA medical-device recalls (`577`) and adverse-event reports (`380,989`) across product codes `FPA`, `LRO`, `JWH`, `JAK`, and `DQY` (`2023-12-24` to `2026-12-24`).

- **Documentation Hub:** [docs/README.md](docs/README.md)
- **Project Roadmap:** [docs/project_roadmap.md](docs/project_roadmap.md)
- **Phase 2 Completion Report:** [docs/PHASE_2_COMPLETION_REPORT.md](docs/PHASE_2_COMPLETION_REPORT.md)

## Repository Structure

```text
DeviceWatch/
├── backend/            # FastAPI backend (/api/v1)
├── frontend/           # React + Vite + Recharts SPA
├── pipeline/           # Bronze-Silver-Gold ingestion, cleaning & classification
├── data/               # Git-ignored local Bronze/Silver/Gold data lake
├── tests/              # Cross-cutting & AI evaluation tests
├── docs/               # Phase 2 architecture, DB, AI/ML, security, ADR docs
├── .github/workflows/  # GitHub Actions CI pipeline
├── docker-compose.yml  # Local multi-service stack
└── .env.example        # Environment variable template
```

## Quick Start (Once Docker Desktop + WSL 2 Are Installed)

1. Copy `.env.example` to `.env` and fill in strong local values.
2. Start the core stack (PostgreSQL + pgvector, FastAPI backend, React frontend):
   ```powershell
   docker compose up -d --build
   ```
3. To also start local Ollama LLM service:
   ```powershell
   docker compose --profile llm up -d
   ```
4. Access:
   - Frontend: `http://localhost:5173`
   - Backend API docs: `http://localhost:8000/docs`
   - Health check: `http://localhost:8000/health`
