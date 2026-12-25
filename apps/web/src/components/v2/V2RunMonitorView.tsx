"use client";
import React, { useEffect, useState } from "react";
import { PipelineResult } from "../types";

const TERMINAL_SUCCESS_STATES = new Set(["completed", "done"]);

export function V2RunMonitorView({
  pipelineResult,
  planningSteps,
  liveStatus,
  lastPolledAt,
  lastPolledMs,
  monitorError,
  loading,
  onRefreshMonitor,
  onOpenResults,
}: {
  pipelineResult: PipelineResult | null;
  planningSteps: Array<{ step_id: string; title: string; state: string }>;
  liveStatus: string;
  lastPolledAt?: string;
  lastPolledMs?: number | null;
  monitorError?: string;
  loading: boolean;
  onRefreshMonitor: () => void;
  onOpenResults: () => void;
}) {
  const [showControlModal, setShowControlModal] = useState(false);
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    if (!lastPolledMs) return;
    const t = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(t);
  }, [lastPolledMs]);

  const isPollStale = Boolean(lastPolledMs && nowMs - lastPolledMs > 5000);

  const execResults = pipelineResult?.execution_results || [];
  const passedCount = execResults.filter((r) => r.passed_count === r.total_runs).length;
  const failedCount = execResults.length - passedCount;
  const completedSteps = planningSteps.filter((s) => TERMINAL_SUCCESS_STATES.has(s.state)).length;
  const progressPct = loading
    ? 55
    : planningSteps.length > 0
      ? Math.round((completedSteps / planningSteps.length) * 100)
      : pipelineResult
        ? 100
        : 0;

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>Run Progress &amp; Events</h1>
          <div className="v2-muted">{liveStatus || "Track active stage timeline, execution counts, and steering events"}</div>
        </div>
        <div className="v2-actions">
          <button type="button" className="v2-btn" onClick={onRefreshMonitor}>Refresh Stream</button>
          <button type="button" className="v2-btn" onClick={() => setShowControlModal(true)}>Run Control</button>
          <button type="button" className="v2-btn primary" onClick={onOpenResults}>
            View Results →
          </button>
        </div>
      </div>

      {monitorError && (
        <div className="v2-card" role="alert" style={{ marginBottom: 14, borderColor: "#fecaca", background: "#fef2f2" }}>
          <span style={{ color: "var(--v2-danger)", fontSize: 13 }}>Monitor poll error: {monitorError}</span>
        </div>
      )}

      <div className="v2-kpi-grid">
        <div className="v2-card">
          <div className="v2-kpi-label">Progress</div>
          <div className="v2-kpi-value">{progressPct}%</div>
          <div className="v2-progress"><span style={{ width: `${progressPct}%` }} /></div>
        </div>
        <div className="v2-card"><div className="v2-kpi-label">Pass / Fail</div><div className="v2-kpi-value">{passedCount} / {failedCount}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Defects Raised</div><div className="v2-kpi-value">{pipelineResult?.defect_drafts?.length ?? 0}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Heals Proposed</div><div className="v2-kpi-value">{pipelineResult?.heal_proposals?.length ?? 0}</div></div>
      </div>

      <div className="v2-grid-2">
        <div className="v2-card">
          <h3 className="v2-section-title">Stage Timeline</h3>
          {planningSteps.length === 0 ? (
            <p className="v2-muted">Start a run in Run Center to stream stage progress.</p>
          ) : (
            <ul className="v2-list">
              {planningSteps.map((s) => (
                <li key={s.step_id}>
                  <span>{s.title}</span>
                  <span className={`v2-status ${TERMINAL_SUCCESS_STATES.has(s.state) ? "green" : s.state === "running" ? "blue" : s.state === "failed" ? "red" : "orange"}`}>
                    {s.state}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="v2-card">
          <h3 className="v2-section-title">Live Event Stream</h3>
          <ul className="v2-list">
            <li><span>Status</span><span className="v2-status blue">{pipelineResult?.status || (loading ? "running" : "idle")}</span></li>
            {lastPolledAt && (
              <li>
                <span>Last Polled</span>
                <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <span className="v2-muted">{lastPolledAt}</span>
                  <span className={`v2-status ${isPollStale ? "orange" : "green"}`}>
                    {isPollStale ? "Poll stale" : "Fresh"}
                  </span>
                </span>
              </li>
            )}
            {pipelineResult?.run_id && <li><span>Run ID</span><code>{pipelineResult.run_id}</code></li>}
            {pipelineResult?.ambiguity_report && (
              <li><span>INVEST Score</span><span className="v2-status green">{pipelineResult.ambiguity_report.invest_score}/12</span></li>
            )}
            {pipelineResult?.nfr_report && (
              <li><span>NFR Suite</span><span className={`v2-status ${pipelineResult.nfr_report.overall_passed ? "green" : "red"}`}>{pipelineResult.nfr_report.overall_passed ? "passed" : "failed"}</span></li>
            )}
          </ul>
        </div>
      </div>

      {showControlModal && (
        <div className="v2-modal-backdrop" role="dialog" aria-modal="true">
          <div className="v2-modal">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <h3 className="v2-section-title" style={{ margin: 0 }}>Run Control (33)</h3>
              <button type="button" className="v2-btn sm" onClick={() => setShowControlModal(false)}>Close</button>
            </div>
            <p className="v2-muted">
              HITL runs pause automatically before external Jira/TestRail syncs (`awaiting_sync_hitl`) until you approve or reject in Results.
            </p>
          </div>
        </div>
      )}
    </>
  );
}
