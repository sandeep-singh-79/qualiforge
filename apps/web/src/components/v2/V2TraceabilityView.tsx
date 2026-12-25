"use client";
import React, { useState } from "react";
import { CodeGraphInspectorPanel } from "../CodeGraphInspectorPanel";
import { TraceabilityData } from "../types";

export function V2TraceabilityView({
  apiBase,
  traceability,
  errorMsg,
  onRetry,
}: {
  apiBase: string;
  traceability: TraceabilityData;
  errorMsg?: string;
  onRetry: () => void;
}) {
  const [gapsOnly, setGapsOnly] = useState(false);

  const reqs = traceability.requirements || [];
  const tests = traceability.tests || [];
  const runs = traceability.runs || [];
  const defects = traceability.defects || [];

  const filteredReqs = gapsOnly
    ? reqs.filter((r) => r.status === "needs_po_clarification" || tests.length === 0)
    : reqs;

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>Requirement-to-Evidence Matrix</h1>
          <div className="v2-muted">End-to-end linkage across requirements, test cases, execution runs, and defects</div>
        </div>
        <div className="v2-actions">
          <button type="button" className="v2-btn" onClick={onRetry}>Refresh</button>
          <button
            type="button"
            className={`v2-btn ${gapsOnly ? "primary" : ""}`}
            onClick={() => setGapsOnly((v) => !v)}
          >
            {gapsOnly ? "Show All" : "Find Gaps"}
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="v2-card" role="alert" style={{ marginBottom: 14, borderColor: "#fecaca", background: "#fef2f2" }}>
          <span style={{ color: "var(--v2-danger)", fontSize: 13 }}>{errorMsg}</span>
        </div>
      )}

      <div className="v2-kpi-grid">
        <div className="v2-card"><div className="v2-kpi-label">Requirements</div><div className="v2-kpi-value">{reqs.length}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Linked Tests</div><div className="v2-kpi-value">{tests.length}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Execution Runs</div><div className="v2-kpi-value">{runs.length}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Defects</div><div className="v2-kpi-value">{defects.length}</div></div>
      </div>

      <div className="v2-card">
        <h3 className="v2-section-title">Trace Matrix ({filteredReqs.length})</h3>
        {filteredReqs.length === 0 ? (
          <p className="v2-muted">No requirements match the current filter.</p>
        ) : (
          <table className="v2-table">
            <thead>
              <tr>
                <th>Requirement</th>
                <th>Title</th>
                <th>INVEST</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {filteredReqs.map((r) => {
                const isGap = r.status === "needs_po_clarification";
                return (
                  <tr key={r.id}>
                    <td><strong>{r.jira_key}</strong></td>
                    <td>{r.title}</td>
                    <td>{r.invest_score}/12</td>
                    <td>
                      <span className={`v2-status ${isGap ? "orange" : "green"}`}>
                        {isGap ? "gap" : r.status}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      <CodeGraphInspectorPanel apiBase={apiBase} variant="v2" />
    </>
  );
}
