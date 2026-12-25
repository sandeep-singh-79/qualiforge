"use client";
import React from "react";
import { DashboardData, SubagentRunTrace } from "../types";

function verdictBadgeClass(verdict: string): "green" | "orange" | "red" {
  const v = (verdict || "").toLowerCase();
  if (v === "go" || v === "passed" || v === "ready") return "green";
  if (v.includes("no") || v === "blocked" || v === "failed") return "red";
  return "orange";
}

function conditionStatusClass(status: string): "green" | "orange" | "red" {
  const s = (status || "").toLowerCase();
  if (s === "passed" || s === "done" || s === "completed") return "green";
  if (s === "blocked" || s === "failed") return "red";
  return "orange";
}

function severityBadgeClass(sev: string): "red" | "orange" | "blue" {
  const s = (sev || "").toLowerCase();
  if (s === "critical" || s === "blocker" || s === "high") return "red";
  if (s === "medium" || s === "warn") return "orange";
  return "blue";
}

export function V2DashboardView({
  dashboard,
  latestTrace,
  loading,
  errorMsg,
  onRefresh,
  onNewRun,
  onOpenActionCenter,
  onNavigate,
}: {
  dashboard: DashboardData | null;
  latestTrace: SubagentRunTrace | null;
  loading: boolean;
  errorMsg?: string;
  onRefresh: () => void;
  onNewRun: () => void;
  onOpenActionCenter: () => void;
  onNavigate: (classicTab: string) => void;
}) {
  const rh = dashboard?.release_health;
  const qm = dashboard?.quality_metrics;
  const sprint = dashboard?.active_sprint_readiness;
  const nextActions = dashboard?.next_best_actions || [];
  const topNextAction = nextActions[0];
  const pipeline = dashboard?.agentic_pipeline_progress;
  const actions = dashboard?.action_centre || [];
  const campaigns = dashboard?.regression_campaigns;
  const trace = latestTrace || dashboard?.observability?.latest_trace || null;
  const recentEvents = dashboard?.recent_activity || [];

  const verdictLabel = rh?.verdict || dashboard?.release?.decision || "Pending";
  const pendingGates = rh?.pending_gates ?? 0;
  const passRate = qm?.execution_pass_rate;
  const coverageCard = qm?.requirement_coverage;
  const defectsCard = qm?.critical_defects;
  const uncoveredCount = dashboard?.coverage?.not_tested ?? 0;

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>Executive Quality Dashboard</h1>
          <div className="v2-muted">
            {dashboard?.environment?.name || "local-sandbox"} • {dashboard?.environment?.status_label || "sandbox"}
            {dashboard?.last_updated ? ` • Updated ${new Date(dashboard.last_updated).toLocaleTimeString()}` : ""}
          </div>
        </div>
        <div className="v2-actions">
          <button type="button" className="v2-btn" onClick={onRefresh} disabled={loading}>
            {loading ? "Refreshing..." : "Refresh"}
          </button>
          <button type="button" className="v2-btn" onClick={onNewRun}>
            New QA Run
          </button>
          <button type="button" className="v2-btn primary" onClick={onOpenActionCenter}>
            Open Action Center
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="v2-card" role="alert" style={{ marginBottom: 14, borderColor: "#fecaca", background: "#fef2f2" }}>
          <span style={{ color: "var(--v2-danger)", fontSize: 13 }}>{errorMsg}</span>
        </div>
      )}

      {/* Top 4 KPI Cards */}
      <div className="v2-kpi-grid">
        <div className="v2-card">
          <div className="v2-kpi-label">Release Health</div>
          <div className="v2-kpi-value">{verdictLabel}</div>
          <div className="v2-kpi-trend" style={{ color: pendingGates > 0 ? "var(--v2-warning)" : "var(--v2-success)" }}>
            {pendingGates} pending gate{pendingGates === 1 ? "" : "s"}
          </div>
        </div>

        <div className="v2-card">
          <div className="v2-kpi-label">Execution Pass Rate</div>
          <div className="v2-kpi-value">{passRate ? `${Math.round(passRate.value)}%` : "—"}</div>
          <div className="v2-kpi-trend">
            {passRate ? `${passRate.numerator}/${passRate.denominator} runs` : "No runs recorded"}
          </div>
        </div>

        <div className="v2-card">
          <div className="v2-kpi-label">Requirement Coverage</div>
          <div className="v2-kpi-value">{coverageCard ? `${Math.round(coverageCard.value)}%` : "—"}</div>
          <div className="v2-kpi-trend" style={{ color: uncoveredCount > 0 ? "var(--v2-warning)" : "var(--v2-success)" }}>
            {uncoveredCount} stories uncovered
          </div>
        </div>

        <div className="v2-card">
          <div className="v2-kpi-label">Open P0/P1 Defects</div>
          <div className="v2-kpi-value">
            {defectsCard ? `${defectsCard.numerator} / ${defectsCard.denominator}` : "0 / 0"}
          </div>
          <div className="v2-kpi-trend" style={{ color: (defectsCard?.numerator ?? 0) > 0 ? "var(--v2-danger)" : "var(--v2-success)" }}>
            {defectsCard?.numerator ?? 0} open critical
          </div>
        </div>
      </div>

      {/* Row 1: A. Release Conditions | B. Active Sprint Readiness | C. Next Best Action */}
      <div className="v2-grid-3">
        <div className="v2-card">
          <h3 className="v2-section-title">A. Release Conditions</h3>
          {(rh?.conditions || []).length === 0 ? (
            <p className="v2-muted">No release conditions evaluated yet.</p>
          ) : (
            <ul className="v2-list">
              {(rh?.conditions || []).map((c, idx) => (
                <li key={idx}>
                  <span>{c.label}</span>
                  <span className={`v2-status ${conditionStatusClass(c.status)}`}>{c.status}</span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="v2-card">
          <h3 className="v2-section-title">B. Active Sprint Readiness</h3>
          {!sprint ? (
            <p className="v2-muted">No active sprint detected.</p>
          ) : (
            <ul className="v2-list">
              <li>
                <span>{sprint.sprint_name} verdict</span>
                <span className={`v2-status ${verdictBadgeClass(sprint.readiness_verdict)}`}>{sprint.readiness_verdict}</span>
              </li>
              <li>
                <span>Verified stories</span>
                <span className="v2-status green">{sprint.verified_stories}</span>
              </li>
              <li>
                <span>Blocked stories</span>
                <span className={`v2-status ${sprint.blocked_stories > 0 ? "red" : "green"}`}>{sprint.blocked_stories}</span>
              </li>
              <li>
                <span>Uncovered stories</span>
                <span className={`v2-status ${sprint.uncovered_stories > 0 ? "orange" : "green"}`}>{sprint.uncovered_stories}</span>
              </li>
            </ul>
          )}
        </div>

        <div className="v2-card">
          <h3 className="v2-section-title">C. Next Best Action</h3>
          {!topNextAction ? (
            <p className="v2-muted">All release gates are clear.</p>
          ) : (
            <ul className="v2-list">
              <li>
                <span>{topNextAction.title}</span>
                <span className={`v2-status ${severityBadgeClass(topNextAction.severity)}`}>{topNextAction.severity}</span>
              </li>
              <li>
                <span className="v2-muted">{topNextAction.action}</span>
                <button
                  type="button"
                  className="v2-btn sm"
                  onClick={() => onNavigate(topNextAction.target_tab)}
                >
                  Open →
                </button>
              </li>
            </ul>
          )}
        </div>
      </div>

      {/* Row 2: D. Agentic Pipeline Progress | E. Action Center */}
      <div className="v2-grid-2">
        <div className="v2-card">
          <h3 className="v2-section-title">D. Agentic Pipeline Progress</h3>
          {!pipeline || (pipeline.steps || []).length === 0 ? (
            <p className="v2-muted">No pipeline run executed yet. Launch a run from Run Center.</p>
          ) : (
            <ul className="v2-list">
              {pipeline.steps.map((step) => (
                <li key={step.step_id}>
                  <span>{step.title}</span>
                  <span className={`v2-status ${conditionStatusClass(step.state)}`}>{step.state}</span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="v2-card">
          <h3 className="v2-section-title">E. Action Center</h3>
          {actions.length === 0 ? (
            <p className="v2-muted">No pending actions or operational alerts.</p>
          ) : (
            <ul className="v2-list">
              {actions.slice(0, 5).map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => onNavigate(item.target_tab)}
                    style={{
                      background: "transparent",
                      border: "none",
                      padding: 0,
                      textAlign: "left",
                      cursor: "pointer",
                      color: "var(--v2-text)",
                      fontSize: 13,
                    }}
                  >
                    {item.title}
                  </button>
                  <span className={`v2-status ${severityBadgeClass(item.severity)}`}>{item.severity}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* Row 3: F. Campaigns Snapshot | G. Swarm / Router Trace | H. Recent Critical Events */}
      <div className="v2-grid-3">
        <div className="v2-card">
          <h3 className="v2-section-title">F. Campaigns Snapshot</h3>
          <ul className="v2-list">
            <li><span>Total campaigns</span><span className="v2-status blue">{campaigns?.total ?? 0}</span></li>
            <li><span>In progress</span><span className="v2-status orange">{campaigns?.in_progress ?? 0}</span></li>
            <li><span>Completed</span><span className="v2-status green">{campaigns?.completed ?? 0}</span></li>
            <li><span>Pending</span><span className="v2-status orange">{campaigns?.pending ?? 0}</span></li>
          </ul>
        </div>

        <div className="v2-card">
          <h3 className="v2-section-title">G. Swarm / Router Trace</h3>
          {!trace ? (
            <p className="v2-muted">No router trace recorded yet.</p>
          ) : (
            <ul className="v2-list">
              <li>
                <span>Latest verdict</span>
                <span className={`v2-status ${verdictBadgeClass(trace.final_verdict)}`}>{trace.final_verdict}</span>
              </li>
              <li><span>Handoff edges</span><span className="v2-status blue">{trace.handoff_edges?.length ?? 0}</span></li>
              <li><span>Deduped reports</span><span className="v2-status blue">{trace.deduped_count ?? 0}</span></li>
              <li><span>Fallback count</span><span className="v2-status green">{trace.fallback_count ?? 0}</span></li>
            </ul>
          )}
        </div>

        <div className="v2-card">
          <h3 className="v2-section-title">H. Recent Critical Events</h3>
          {recentEvents.length === 0 ? (
            <p className="v2-muted">No recent events in selected window.</p>
          ) : (
            <ul className="v2-list">
              {recentEvents.slice(0, 4).map((ev) => (
                <li key={ev.id}>
                  <span>{ev.title}</span>
                  <span className="v2-muted">{new Date(ev.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </>
  );
}
