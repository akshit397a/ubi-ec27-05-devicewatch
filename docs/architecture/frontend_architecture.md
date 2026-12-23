# Frontend Architecture (React + Vite + Recharts)

> **Phase:** 2 — System Design & Architecture  
> **Stack:** React 18+, Vite, React Router, Recharts  
> **Related Docs:** [backend_architecture.md](backend_architecture.md) · [rbac_matrix.md](../security/rbac_matrix.md) · [approval_workflow.md](../security/approval_workflow.md)

---

## 1. Overview (WHAT / HOW / WHY)

### WHAT
A responsive single-page application (SPA) with **11 dedicated pages** covering dashboards, FDA record explorers, failure-mode analytics, a cited AI assistant, surveillance briefing drafts, human approval queues, audit logs, and user administration.

### HOW
Built with **React + Vite**, organized by feature pages and shared UI components, communicating exclusively with FastAPI `/api/v1/*` via a centralized API client. **Recharts** renders all interactive charts and trend visualizations.

### WHY
- **Vite** provides near-instant startup and hot module reload (fast iteration for a student project).
- **Recharts** integrates cleanly with React state/props and supports responsive containers, tooltips, and legends without complex D3 boilerplate.
- Keeping all business logic and RBAC enforcement in FastAPI means the frontend stays simple, declarative, and focused on UX.

---

## 2. Planned Pages (11 Routes)

| # | Route | Page | Allowed Roles (UI Guard)* | Primary Purpose |
|---|---|---|---|---|
| 1 | `/login` | **Login** | Public | Email/password login form, error feedback, redirect after auth |
| 2 | `/` | **Main Dashboard** | All authenticated | High-level KPIs (577 recalls, 380,989 events), monthly trend chart, imbalance callout |
| 3 | `/devices` | **Device Overview** | All authenticated | Cards/table comparing `FPA`, `LRO`, `JWH`, `JAK`, `DQY` |
| 4 | `/adverse-events` | **Adverse Event Explorer** | All authenticated | Filterable table + detail drawer showing devices, narratives, predicted failure mode |
| 5 | `/recalls` | **Recall Explorer** | All authenticated | Filterable recall table (`cfres_id`, `product_res_number`, status, reason) |
| 6 | `/failure-modes` | **Failure Mode Analysis** | All authenticated | Distribution bars, rule vs LLM breakdown, monthly mode trends |
| 7 | `/assistant` | **AI Assistant** | All authenticated | Chat interface with clickable FDA citation badges (`mdr_report_key`, `cfres_id`) |
| 8 | `/briefings` | **Surveillance Briefings** | All authenticated | Generate draft via LangGraph agent, view drafts & published briefings |
| 9 | `/approvals` | **Approval Dashboard** | `reviewer`, `admin` | Queue of `draft`/`pending_review` briefings with Approve / Reject / Publish actions |
| 10 | `/audit-logs` | **Audit Logs** | `reviewer`, `admin` | Filterable read-only trail of actions, actors, and timestamps |
| 11 | `/users` | **User Management** | `admin` | Create users, assign roles, activate/deactivate accounts |

*\*Backend enforces RBAC on every API route. Frontend guards only improve UX by hiding inaccessible navigation links.*

---

## 3. Component Hierarchy & Folder Structure

```text
frontend/src/
├── main.jsx                    # App bootstrap
├── App.jsx                     # Router & AuthProvider wrapper
├── api/
│   └── client.js               # Fetch/Axios wrapper (baseURL, JWT header, 401 handler)
├── context/
│   └── AuthContext.jsx         # Current user, token state, login/logout helpers
├── components/
│   ├── layout/
│   │   ├── AppShell.jsx        # Sidebar + Topbar + Outlet
│   │   ├── Sidebar.jsx         # Role-aware navigation links
│   │   └── ProtectedRoute.jsx  # Auth & role check wrapper
│   ├── charts/
│   │   ├── TrendLineChart.jsx  # Recharts ComposedChart/LineChart
│   │   ├── FailureModeBar.jsx  # Recharts BarChart
│   │   └── ImbalancePie.jsx    # Share comparison chart (optional toggle)
│   └── common/
│       ├── DataTable.jsx       # Paginated reusable table
│       ├── FilterBar.jsx       # Product code & date range filters
│       ├── StatusBadge.jsx     # Briefing/recall status pills
│       ├── CitationChip.jsx    # Clickable FDA source ID badge
│       ├── LoadingSpinner.jsx
│       └── ErrorBanner.jsx
└── pages/
    ├── LoginPage.jsx
    ├── DashboardPage.jsx
    ├── DevicesPage.jsx
    ├── AdverseEventsPage.jsx
    ├── RecallsPage.jsx
    ├── FailureModesPage.jsx
    ├── AssistantPage.jsx
    ├── BriefingsPage.jsx
    ├── ApprovalsPage.jsx
    ├── AuditLogsPage.jsx
    └── UsersPage.jsx
```

---

## 4. State Management & API Integration

- **Authentication State:** React Context (`AuthContext`) holds `user`, `role`, `isAuthenticated`, `login()`, `logout()`. On page reload, it validates the stored token via `GET /api/v1/auth/me`.
- **Server Data State:** Keep state simple — per-page async hooks (or lightweight TanStack Query introduced in Phase 7 if caching/refetching grows) with explicit `{ data, loading, error }` states.
- **No Redux needed:** DeviceWatch does not have deeply tangled client-only global state.
- **Centralized API Client (`api/client.js`):**
  - Reads `VITE_API_BASE_URL` (e.g., `http://localhost:8000/api/v1`).
  - Automatically attaches `Authorization: Bearer <token>`.
  - Intercepts `401 Unauthorized` → clears session and redirects to `/login`.
  - Formats FastAPI `{ error: { message } }` payloads into user-friendly alerts.

---

## 5. Charting Strategy (Recharts)

Because **`FPA` accounts for 86.02% of all adverse events** while **`JAK` accounts for 0.17%**, raw stacked bar charts hide smaller devices. Our charting design handles this directly:
1. **Default Dashboard:** Dual/selectable metric toggle — **"Raw Volume"** vs **"Per-Device View"** (filter dropdown to zoom into `LRO`, `JWH`, `JAK`, `DQY`).
2. **All Charts Wrapped in `<ResponsiveContainer>`** so layouts resize cleanly from desktop monitors to tablets/laptops.
3. **Interactive Tooltips:** Show exact counts, month, and method breakdown (`rule` vs `llm`) on hover.
4. **Empty & Loading States:** Every chart renders a skeleton placeholder while loading and a clear `"No records match selected filters"` message when empty.

---

## 6. Authentication Flow (Frontend)

```mermaid
flowchart LR
    U[User visits /] --> C{Has valid JWT?}
    C -->|No| L[Redirect to /login]
    L --> P[POST /api/v1/auth/login]
    P -->|200 OK| S[Save session & load /auth/me]
    S --> D[Render role-aware AppShell]
    C -->|Yes| D
    D -->|401 from any API| L
```

---

## 7. Responsive Design, Loading & Error States

- **Responsive Breakpoints:** Collapsible sidebar on viewports `< 1024px`; horizontal scroll wrapper on dense data tables (`Adverse Event Explorer`, `Audit Logs`); stacked KPI cards on mobile/narrow screens.
- **Loading States:** Skeleton rows in tables, spinner inside submit/approve/generate buttons (preventing double-submission, especially for slower Ollama RAG/agent requests).
- **Error States:** Inline `ErrorBanner` with retry button on failed fetches; toast notifications for mutations (`Briefing approved`, `User created`).
- **Accessibility Basics:** High-contrast status pills (text + icon, not color alone), keyboard-accessible modals, and clear form labels.
