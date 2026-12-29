import { NavLink, Outlet } from "react-router-dom";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard (Placeholder)" },
];

export function AppLayout() {
  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Primary navigation">
        <div className="brand">
          <span className="brand-title">DeviceWatch</span>
          <span className="brand-badge">Phase 3 Foundation</span>
        </div>
        <nav className="nav-list">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end
              className={({ isActive }) => (isActive ? "nav-link active" : "nav-link")}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <p className="sidebar-note">
          Additional surveillance modules (Devices, Events, Recalls, Failure Modes, AI Assistant,
          Briefings, Approvals, Audit Logs, Users) will be built in Phases 7–9.
        </p>
      </aside>

      <div className="content-area">
        <header className="topbar">
          <span>Medical Device Surveillance Intelligence Platform</span>
        </header>
        <main className="main-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
