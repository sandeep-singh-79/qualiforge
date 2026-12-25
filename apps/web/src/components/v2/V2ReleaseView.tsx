"use client";
import React, { useState } from "react";
import { apiRequest } from "../apiClient";
import { CampaignDefinitionItem, ReleaseReport } from "../types";

export function V2ReleaseView({
  apiBase,
  releaseVersion,
  setReleaseVersion,
  releaseReport,
  setReleaseReport,
  campaigns,
}: {
  apiBase: string;
  releaseVersion: string;
  setReleaseVersion: (v: string) => void;
  releaseReport: ReleaseReport | null;
  setReleaseReport: (r: ReleaseReport | null) => void;
  campaigns: CampaignDefinitionItem[];
}) {
  const [waiverOpen, setWaiverOpen] = useState(false);
  const [waiverReason, setWaiverReason] = useState("");
  const [waiverMsg, setWaiverMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const decision = releaseReport?.decision || "Pending";
  const decisionClass = decision === "Go" ? "green" : decision === "No-Go" ? "red" : "orange";

  async function refreshCheck() {
    setBusy(true);
    try {
      const res = await apiRequest<ReleaseReport>(`${apiBase}/api/release/check?version=${encodeURIComponent(releaseVersion)}`);
      setReleaseReport(res);
    } finally {
      setBusy(false);
    }
  }

  async function submitWaiver() {
    if (!waiverReason.trim()) return;
    setBusy(true);
    try {
      await apiRequest(`${apiBase}/api/release/waive`, {
        method: "POST",
        body: JSON.stringify({
          release_version: releaseVersion,
          actor_id: "release-lead",
          reason: waiverReason.trim(),
        }),
      });
      setWaiverOpen(false);
      setWaiverReason("");
      setWaiverMsg("Release waiver recorded.");
      await refreshCheck();
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>Go / No-Go Control Room</h1>
          <div className="v2-muted">Release Readiness (Go / No-Go) — gate thresholds, blockers, and auditable sign-off</div>
        </div>
        <div className="v2-actions">
          <input
            aria-label="Release Version"
            className="v2-input"
            value={releaseVersion}
            onChange={(e) => setReleaseVersion(e.target.value)}
            style={{ width: 110 }}
          />
          <button type="button" className="v2-btn" onClick={() => void refreshCheck()} disabled={busy}>
            {busy ? "Checking..." : "Refresh"}
          </button>
          <button type="button" className="v2-btn primary" onClick={() => setWaiverOpen(true)}>
            Request Sign-off
          </button>
        </div>
      </div>

      {waiverMsg && (
        <div className="v2-card" style={{ marginBottom: 14, borderColor: "#b7ead2", background: "#edfbf4" }}>
          <span style={{ color: "var(--v2-success)", fontSize: 13 }}>✓ {waiverMsg}</span>
        </div>
      )}

      <div className="v2-card" style={{ marginBottom: 14, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div>
          <div className="v2-kpi-label">Decision:</div>
          <div style={{ fontSize: 22, fontWeight: 700 }}>{decision} ({releaseVersion})</div>
        </div>
        <span className={`v2-status ${decisionClass}`}>{decision}</span>
      </div>

      <div className="v2-grid-2">
        <div className="v2-card">
          <h3 className="v2-section-title">Gate Checklist</h3>
          {!releaseReport ? (
            <p className="v2-muted">Loading release gate checklist...</p>
          ) : (
            <ul className="v2-list">
              <li>
                <span>P0 Coverage</span>
                <span className={`v2-status ${releaseReport.p0_coverage_pct >= 95 ? "green" : "orange"}`}>
                  {Math.round(releaseReport.p0_coverage_pct)}%
                </span>
              </li>
              <li>
                <span>P0 Pass Rate</span>
                <span className={`v2-status ${releaseReport.p0_pass_rate >= 95 ? "green" : "orange"}`}>
                  {Math.round(releaseReport.p0_pass_rate)}%
                </span>
              </li>
              <li>
                <span>Open P0 / P1 Defects</span>
                <span className={`v2-status ${releaseReport.open_p0_defects === 0 ? "green" : "red"}`}>
                  {releaseReport.open_p0_defects} P0 / {releaseReport.open_p1_defects} P1
                </span>
              </li>
              <li>
                <span>Stale P0 Tests / A11y Violations</span>
                <span className={`v2-status ${releaseReport.stale_p0_tests === 0 && releaseReport.a11y_p0_violations === 0 ? "green" : "orange"}`}>
                  {releaseReport.stale_p0_tests} stale / {releaseReport.a11y_p0_violations} a11y
                </span>
              </li>
            </ul>
          )}
        </div>

        <div className="v2-card">
          <h3 className="v2-section-title">Blockers &amp; Campaign Verdicts ({campaigns.length})</h3>
          {(releaseReport?.blockers || []).length > 0 ? (
            <ul className="v2-list">
              {(releaseReport?.blockers || []).map((b, idx) => (
                <li key={idx}>
                  <span>{b}</span>
                  <span className="v2-status red">blocker</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="v2-muted">No release blockers reported.</p>
          )}
          {campaigns.length > 0 && (
            <ul className="v2-list" style={{ marginTop: 8 }}>
              {campaigns.slice(0, 5).map((c) => (
                <li key={c.id}>
                  <span>{c.name}</span>
                  <span className={`v2-status ${c.latest_run?.verdict === "go" ? "green" : "orange"}`}>
                    {c.latest_run?.verdict || "pending"}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {waiverOpen && (
        <div className="v2-modal-backdrop" role="dialog" aria-modal="true">
          <div className="v2-modal">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <h3 className="v2-section-title" style={{ margin: 0 }}>Sign Auditable Release Waiver</h3>
              <button type="button" className="v2-btn sm" onClick={() => setWaiverOpen(false)}>Close</button>
            </div>
            <div style={{ display: "grid", gap: 10 }}>
              <textarea
                className="v2-input"
                rows={3}
                value={waiverReason}
                onChange={(e) => setWaiverReason(e.target.value)}
                placeholder="Rationale for release waiver / sign-off..."
              />
              <div className="v2-actions" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="v2-btn primary" disabled={busy} onClick={() => void submitWaiver()}>
                  {busy ? "Signing..." : "Submit Sign-off"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
