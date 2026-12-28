"use client";
import React, { useState } from "react";
import { PipelineResult } from "../types";
import { OptimizerView } from "../OptimizerView";

const REJECTION_TAGS = [
  "false_positive",
  "weak_assertion",
  "wrong_layer",
  "missing_edge_case",
  "other",
] as const;

export function V2RunResultsView({
  apiBase,
  pipelineResult,
  onDecideDefect,
  onDecideHeal,
}: {
  apiBase: string;
  pipelineResult: PipelineResult | null;
  onDecideDefect: (idemKey: string, decision: "approved" | "rejected", rejectionTag?: string, reason?: string) => Promise<void> | void;
  onDecideHeal: (testId: string, decision: "approved" | "rejected", rejectionTag?: string, reason?: string) => Promise<void> | void;
}) {
  const [rejectionTag, setRejectionTag] = useState<string>("false_positive");
  const [rejectionReason, setRejectionReason] = useState<string>("");
  const [modal, setModal] = useState<"none" | "artifacts" | "optimizer">("none");

  const execResults = pipelineResult?.execution_results || [];
  const passed = execResults.filter((r) => r.passed_count === r.total_runs).length;
  const passRate = execResults.length > 0 ? Math.round((passed / execResults.length) * 100) : 0;
  const drafts = pipelineResult?.defect_drafts || [];
  const heals = pipelineResult?.heal_proposals || [];

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>Execution Outcomes &amp; Triage</h1>
          <div className="v2-muted">Approve Jira defect drafts, review self-heal PRs, and feed Optimizer learning candidates</div>
        </div>
        <div className="v2-actions">
          <button type="button" className="v2-btn" onClick={() => setModal("artifacts")}>Download Artifacts</button>
          <button type="button" className="v2-btn primary" onClick={() => setModal("optimizer")}>Optimizer Proposals</button>
        </div>
      </div>

      <div className="v2-kpi-grid">
        <div className="v2-card"><div className="v2-kpi-label">Pass Rate</div><div className="v2-kpi-value">{passRate}%</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Defect Drafts</div><div className="v2-kpi-value">{drafts.length}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Heal Proposals</div><div className="v2-kpi-value">{heals.length}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Tests Executed</div><div className="v2-kpi-value">{execResults.length}</div></div>
      </div>
      {pipelineResult?.autonomous_write_guard?.mode === "autonomous" && !pipelineResult.autonomous_write_guard.external_writes_verified && (
        <div className="v2-card" role="status" aria-live="polite" tabIndex={0} style={{ marginBottom: 14, borderColor: "#f59e0b", background: "#fffbeb" }}>
          <span style={{ color: "#92400e", fontSize: 13 }}>
            Autonomous run completed with external writes blocked. No external systems were updated.
            {pipelineResult.autonomous_write_guard.reasons && pipelineResult.autonomous_write_guard.reasons.length > 0 && (
              <> Reasons: {pipelineResult.autonomous_write_guard.reasons.join(", ")}.</>
            )}
          </span>
        </div>
      )}

      <div className="v2-card" style={{ marginBottom: 14 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
          <h3 className="v2-section-title" style={{ margin: 0 }}>Defect Triage &amp; Jira Sync (30)</h3>
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <select aria-label="Rejection Tag" className="v2-input" value={rejectionTag} onChange={(e) => setRejectionTag(e.target.value)}>
              {REJECTION_TAGS.map((t) => (
                <option key={t} value={t}>Tag: {t}</option>
              ))}
            </select>
            <input
              aria-label="Rejection Reason"
              className="v2-input"
              placeholder="Rejection rationale (required for 'other')"
              value={rejectionReason}
              onChange={(e) => setRejectionReason(e.target.value)}
            />
          </div>
        </div>

        {drafts.length === 0 ? (
          <p className="v2-muted">No defect drafts in current run.</p>
        ) : (
          <table className="v2-table">
            <thead>
              <tr><th>Key</th><th>Summary</th><th>Status</th><th>Action</th></tr>
            </thead>
            <tbody>
              {drafts.map((d) => (
                <tr key={d.idempotency_key}>
                  <td><code>{d.idempotency_key}</code></td>
                  <td>{d.summary}</td>
                  <td>
                    <span className={`v2-status ${d.approval_status === "approved" ? "green" : d.approval_status === "rejected" ? "red" : "orange"}`}>
                      {d.approval_status}{d.external_bug_key ? ` (${d.external_bug_key})` : ""}
                    </span>
                  </td>
                  <td>
                    <div className="v2-actions">
                      <button type="button" className="v2-btn sm primary" onClick={() => void onDecideDefect(d.idempotency_key, "approved")}>
                        Promote to Jira
                      </button>
                      <button type="button" className="v2-btn sm" onClick={() => void onDecideDefect(d.idempotency_key, "rejected", rejectionTag, rejectionReason)}>
                        Reject
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="v2-card">
        <h3 className="v2-section-title">Self-Heal Proposals</h3>
        {heals.length === 0 ? (
          <p className="v2-muted">No self-heal proposals in current run.</p>
        ) : (
          <table className="v2-table">
            <thead>
              <tr><th>Test</th><th>Rationale</th><th>Status</th><th>Action</th></tr>
            </thead>
            <tbody>
              {heals.map((h) => (
                <tr key={h.test_id}>
                  <td><strong>{h.test_id}</strong></td>
                  <td>{h.rationale}</td>
                  <td><span className="v2-status blue">{h.approval_status || "pending"}</span></td>
                  <td>
                    <div className="v2-actions">
                      <button type="button" className="v2-btn sm primary" onClick={() => void onDecideHeal(h.test_id, "approved")}>Approve Heal PR</button>
                      <button type="button" className="v2-btn sm" onClick={() => void onDecideHeal(h.test_id, "rejected", rejectionTag, rejectionReason)}>Reject</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {modal === "artifacts" && (
        <div className="v2-modal-backdrop" role="dialog" aria-modal="true">
          <div className="v2-modal">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <h3 className="v2-section-title" style={{ margin: 0 }}>Download Artifacts (37)</h3>
              <button type="button" className="v2-btn sm" onClick={() => setModal("none")}>Close</button>
            </div>
            <p className="v2-muted">
              Run <code>{pipelineResult?.run_id || "none"}</code> artifacts are stored under <code>artifacts/{pipelineResult?.run_id || "..."}</code>.
            </p>
          </div>
        </div>
      )}

      {modal === "optimizer" && (
        <div className="v2-modal-backdrop" role="dialog" aria-modal="true">
          <div className="v2-modal" style={{ maxWidth: 920, background: "#0f1526", color: "#f8fafc" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <strong style={{ fontSize: 16 }}>Eval-Gated Optimizer Proposals (39 / 40)</strong>
              <button type="button" className="v2-btn sm" onClick={() => setModal("none")}>Close</button>
            </div>
            <OptimizerView apiBase={apiBase} />
          </div>
        </div>
      )}
    </>
  );
}
