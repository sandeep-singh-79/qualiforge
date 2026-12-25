"use client";
import React, { useState } from "react";
import { DashboardActionItem } from "../types";

function severityBadgeClass(sev: string): "red" | "orange" | "blue" {
  const s = (sev || "").toLowerCase();
  if (s === "critical" || s === "high") return "red";
  if (s === "medium") return "orange";
  return "blue";
}

export function V2ActionCenterView({
  actions,
  loading,
  onRefresh,
  onNavigate,
}: {
  actions: DashboardActionItem[];
  loading: boolean;
  onRefresh: () => void;
  onNavigate: (classicTab: string) => void;
}) {
  const [categoryFilter, setCategoryFilter] = useState<"all" | "qa_workflow" | "operational_alert">("all");
  const [severityFilter, setSeverityFilter] = useState<"all" | "critical_high">("all");

  const filtered = actions.filter((item) => {
    if (categoryFilter !== "all" && item.category !== categoryFilter) return false;
    if (severityFilter === "critical_high" && item.severity !== "critical" && item.severity !== "high") return false;
    return true;
  });

  const qaCount = actions.filter((a) => a.category === "qa_workflow").length;
  const opsCount = actions.filter((a) => a.category === "operational_alert").length;

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>Operational &amp; QA Actions</h1>
          <div className="v2-muted">Prioritized Action Center queue — workflow blockers, spec gaps, and integration alerts</div>
        </div>
        <div className="v2-actions">
          <select
            aria-label="Filter Action Category"
            className="v2-input"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value as "all" | "qa_workflow" | "operational_alert")}
          >
            <option value="all">All Categories ({actions.length})</option>
            <option value="qa_workflow">QA Workflow ({qaCount})</option>
            <option value="operational_alert">Operational Alerts ({opsCount})</option>
          </select>
          <select
            aria-label="Filter Action Severity"
            className="v2-input"
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value as "all" | "critical_high")}
          >
            <option value="all">All Severities</option>
            <option value="critical_high">Critical &amp; High Only</option>
          </select>
          <button type="button" className="v2-btn" onClick={onRefresh} disabled={loading}>
            {loading ? "Refreshing..." : "Refresh"}
          </button>
        </div>
      </div>

      <div className="v2-kpi-grid" style={{ gridTemplateColumns: "repeat(3, minmax(0, 1fr))" }}>
        <div className="v2-card">
          <div className="v2-kpi-label">Total Open Actions</div>
          <div className="v2-kpi-value">{actions.length}</div>
        </div>
        <div className="v2-card">
          <div className="v2-kpi-label">QA Workflow Actions</div>
          <div className="v2-kpi-value">{qaCount}</div>
        </div>
        <div className="v2-card">
          <div className="v2-kpi-label">Operational Alerts</div>
          <div className="v2-kpi-value">{opsCount}</div>
        </div>
      </div>

      <div className="v2-card">
        <h3 className="v2-section-title">Prioritized Queue ({filtered.length})</h3>
        {filtered.length === 0 ? (
          <p className="v2-muted">No pending actions match the selected filters.</p>
        ) : (
          <table className="v2-table">
            <thead>
              <tr>
                <th>Priority</th>
                <th>Category</th>
                <th>Action</th>
                <th>Owner</th>
                <th>Source</th>
                <th>Go</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((item) => (
                <tr key={item.id}>
                  <td>
                    <span className={`v2-status ${severityBadgeClass(item.severity)}`}>{item.severity}</span>
                  </td>
                  <td>
                    <span className={`v2-status ${item.category === "operational_alert" ? "orange" : "blue"}`}>
                      {item.category === "operational_alert" ? "Ops Alert" : "QA Workflow"}
                    </span>
                  </td>
                  <td>
                    <strong>{item.title}</strong>
                    <div className="v2-muted">{item.recommended_action || item.description}</div>
                  </td>
                  <td>{item.owner || "qa-lead"}</td>
                  <td><code>{item.source}</code></td>
                  <td>
                    <button
                      type="button"
                      className="v2-btn sm primary"
                      onClick={() => onNavigate(item.target_tab)}
                    >
                      Open →
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}
