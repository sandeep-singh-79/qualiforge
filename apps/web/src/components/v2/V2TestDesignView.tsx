"use client";
import React, { useState } from "react";
import { PipelineResult, TraceabilityData } from "../types";

export function V2TestDesignView({
  pipelineResult,
  traceability,
  onOpenRunCenter,
}: {
  pipelineResult: PipelineResult | null;
  traceability: TraceabilityData;
  onOpenRunCenter: () => void;
}) {
  const [priorityFilter, setPriorityFilter] = useState<string>("all");
  const [modal, setModal] = useState<"none" | "generate" | "approve" | "schema">("none");

  const riskItems = pipelineResult?.risk_plan?.items || [];
  const proposals = pipelineResult?.proposals || [];
  const manualCases = pipelineResult?.manual_cases || [];
  const persistedTests = traceability.tests || [];

  const allCases = [
    ...proposals.map((p) => ({
      id: p.ac_id,
      title: p.title,
      type: p.test_type.toUpperCase(),
      priority: p.priority,
      status: "ready",
      schemaOk: Boolean(p.target_file_path && p.code_diff),
    })),
    ...manualCases.map((m) => ({
      id: `${m.ac_id}-M`,
      title: m.title,
      type: "MANUAL",
      priority: m.priority,
      status: "draft",
      schemaOk: m.steps.length > 0,
    })),
    ...(proposals.length === 0 && manualCases.length === 0
      ? persistedTests.map((t) => ({
          id: t.id,
          title: t.title,
          type: t.test_type.toUpperCase(),
          priority: "P1",
          status: t.status,
          schemaOk: true,
        }))
      : []),
  ].filter((c) => priorityFilter === "all" || c.priority === priorityFilter);

  const highRiskUncovered = riskItems.filter((r) => r.risk_tier === "P0" && proposals.every((p) => p.ac_id !== r.ac_id)).length;

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>Risk Plan &amp; Test Cases</h1>
          <div className="v2-muted">Likelihood × Impact matrix paired with manual &amp; automated test proposals</div>
        </div>
        <div className="v2-actions">
          <button type="button" className="v2-btn" onClick={() => setModal("schema")}>Schema Validation</button>
          <button type="button" className="v2-btn" onClick={() => setModal("generate")}>Generate Cases</button>
          <button type="button" className="v2-btn primary" onClick={() => setModal("approve")}>Approve Plan</button>
        </div>
      </div>

      <div className="v2-kpi-grid">
        <div className="v2-card"><div className="v2-kpi-label">High Risk Uncovered</div><div className="v2-kpi-value">{highRiskUncovered}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Cases Drafted</div><div className="v2-kpi-value">{allCases.length}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Automation Ready</div><div className="v2-kpi-value">{proposals.length || persistedTests.length}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Risk Items</div><div className="v2-kpi-value">{riskItems.length}</div></div>
      </div>

      <div className="v2-grid-2">
        <div className="v2-card">
          <h3 className="v2-section-title">Risk Matrix</h3>
          {riskItems.length === 0 ? (
            <p className="v2-muted">Run a story in Run Center to populate its Risk-Based Test Plan.</p>
          ) : (
            <table className="v2-table">
              <thead>
                <tr><th>AC / Area</th><th>Likelihood</th><th>Impact</th><th>Priority</th></tr>
              </thead>
              <tbody>
                {riskItems.map((r) => (
                  <tr key={r.ac_id}>
                    <td><strong>{r.ac_id}</strong> {r.title}</td>
                    <td>{r.likelihood}</td>
                    <td>{r.impact}</td>
                    <td><span className={`v2-status ${r.risk_tier === "P0" ? "red" : r.risk_tier === "P1" ? "orange" : "blue"}`}>{r.risk_tier}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="v2-card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
            <h3 className="v2-section-title" style={{ margin: 0 }}>Test Case Table</h3>
            <select aria-label="Filter Test Priority" className="v2-input" value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value)}>
              <option value="all">All Priorities</option>
              <option value="P0">P0</option>
              <option value="P1">P1</option>
              <option value="P2">P2</option>
            </select>
          </div>
          {allCases.length === 0 ? (
            <p className="v2-muted">No test cases drafted yet.</p>
          ) : (
            <table className="v2-table">
              <thead>
                <tr><th>ID</th><th>Title</th><th>Type</th><th>Status</th></tr>
              </thead>
              <tbody>
                {allCases.slice(0, 12).map((c) => (
                  <tr key={c.id}>
                    <td><strong>{c.id}</strong></td>
                    <td>{c.title}</td>
                    <td>{c.type}</td>
                    <td><span className={`v2-status ${c.status === "ready" ? "green" : "orange"}`}>{c.status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {modal !== "none" && (
        <div className="v2-modal-backdrop" role="dialog" aria-modal="true">
          <div className="v2-modal">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <h3 className="v2-section-title" style={{ margin: 0 }}>
                {modal === "generate" ? "Generate Test Cases (19)" : modal === "approve" ? "Approve Risk Test Plan (20)" : "Test Case Schema Validation (44)"}
              </h3>
              <button type="button" className="v2-btn sm" onClick={() => setModal("none")}>Close</button>
            </div>
            {modal === "schema" ? (
              <p className="v2-muted">
                All {allCases.filter((c) => c.schemaOk).length}/{allCases.length} drafted cases pass `TestProposal` / `ManualTestCase` contract validation.
              </p>
            ) : (
              <>
                <p className="v2-muted">
                  {modal === "generate"
                    ? "Generate or regenerate test proposals by running the story in Run Center."
                    : "Approving the Risk Test Plan advances execution to 5x5 verification in Run Center."}
                </p>
                <button type="button" className="v2-btn primary" onClick={() => { setModal("none"); onOpenRunCenter(); }}>
                  Open Run Center →
                </button>
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}
