import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <section className="page-card">
      <h1>404 — Page Not Found</h1>
      <p className="muted">The requested route is not available in the Phase 3 scaffold.</p>
      <Link to="/" className="btn">
        Return to Dashboard
      </Link>
    </section>
  );
}
