import { useState } from "react";
import { API_BASE_URL, type ApiHealthResponse, fetchApiHealth } from "../api/client";

export function DashboardPlaceholderPage() {
  const [health, setHealth] = useState<ApiHealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleCheckBackend() {
    setLoading(true);
    setError(null);
    try {
      const result = await fetchApiHealth();
      setHealth(result);
    } catch (err) {
      setHealth(null);
      setError(err instanceof Error ? err.message : "Unable to reach backend API.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="page-card">
      <h1>Dashboard Placeholder</h1>
      <p className="muted">
        <strong>Phase 3 Scaffold:</strong> No FDA adverse-event or recall statistics are displayed
        yet. Live data ingestion and dashboard charts are scheduled for Phases 4–7.
      </p>

      <div className="info-box">
        <h2>Backend Connectivity Check</h2>
        <p>
          Target API: <code>{API_BASE_URL}/health</code>
        </p>
        <button type="button" onClick={handleCheckBackend} disabled={loading} className="btn">
          {loading ? "Checking..." : "Check Backend Health"}
        </button>

        {health && (
          <p className="status-ok">
            Backend reachable: <strong>{health.service}</strong> ({health.api_version}, v
            {health.version}) — status: <strong>{health.status}</strong>
          </p>
        )}

        {error && <p className="status-error">Check failed: {error}</p>}
      </div>
    </section>
  );
}
