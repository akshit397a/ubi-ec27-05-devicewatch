# DeviceWatch Frontend (Phase 3 Foundation)

React + TypeScript + Vite SPA foundation for DeviceWatch.

## Local Setup (Windows PowerShell)

```powershell
cd frontend
npm install
npm run dev
```

## Available Scripts

- `npm run dev` — Start Vite dev server on `http://localhost:5173`
- `npm run typecheck` — Strict TypeScript check (`tsc --noEmit`)
- `npm run lint` — ESLint across JS/JSX/TS/TSX files
- `npm run build` — Type-check + Vite production build (`dist/`)

## Configuration

Set `VITE_API_BASE_URL` in root `.env` (defaults to `http://localhost:8000/api/v1`).

> Only the Phase 3 application shell, dashboard placeholder (no fabricated FDA statistics), backend health check, and 404 page are implemented. The full 11 planned pages belong to Phases 7–9.
