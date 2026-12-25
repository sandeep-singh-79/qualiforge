"use client";
import React, { useState } from "react";
import { apiRequest } from "../apiClient";
import { EnvironmentProfile, NfrSuiteReport, UsabilityUxDeepReport } from "../types";

export function V2NfrView({
  apiBase,
  environments,
  report,
  setReport,
  deepReport,
  setDeepReport,
}: {
  apiBase: string;
  environments: EnvironmentProfile[];
  report: NfrSuiteReport | null;
  setReport: (r: NfrSuiteReport | null) => void;
  deepReport: UsabilityUxDeepReport | null;
  setDeepReport: (r: UsabilityUxDeepReport | null) => void;
}) {
  const [selectedEnv, setSelectedEnv] = useState(environments[0]?.name || "local-sandbox");
  const [busy, setBusy] = useState(false);
  const [errMsg, setErrMsg] = useState("");

  async function runNfrSuite() {
    setBusy(true);
    setErrMsg("");
    try {
      const res = await apiRequest<NfrSuiteReport>(`${apiBase}/api/nfr/run`, {
        method: "POST",
        body: JSON.stringify({ env_name: selectedEnv }),
      });
      setReport(res);
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Failed to run NFR suite");
    } finally {
      setBusy(false);
    }
  }

  async function runDeepUx() {
    setBusy(true);
    setErrMsg("");
    try {
      const res = await apiRequest<UsabilityUxDeepReport>(`${apiBase}/api/nfr/usability/run`, {
        method: "POST",
        body: JSON.stringify({ env_name: selectedEnv }),
      });
      setDeepReport(res);
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Failed to run Deep UX audit");
    } finally {
      setBusy(false);
    }
  }

  const perfMetrics = report?.performance?.metrics || [];
  const secFindings = report?.security?.findings || [];

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>NFR Deep Analysis</h1>
          <div className="v2-muted">Performance (k6), Security (OWASP), Accessibility (axe), and Deep Usability specialists</div>
        </div>
        <div className="v2-actions">
          <select aria-label="NFR Environment" className="v2-input" value={selectedEnv} onChange={(e) => setSelectedEnv(e.target.value)}>
            {environments.map((env) => (
              <option key={env.name} value={env.name}>{env.name}</option>
            ))}
          </select>
          <button type="button" className="v2-btn" onClick={() => void runDeepUx()} disabled={busy}>
            Run Deep UX Audit
          </button>
          <button type="button" className="v2-btn primary" onClick={() => void runNfrSuite()} disabled={busy}>
            {busy ? "Running..." : "Run NFR Suite"}
          </button>
        </div>
      </div>

      {errMsg && (
        <div className="v2-card" role="alert" style={{ marginBottom: 14, borderColor: "#fecaca", background: "#fef2f2" }}>
          <span style={{ color: "var(--v2-danger)", fontSize: 13 }}>{errMsg}</span>
        </div>
      )}

      <div className="v2-grid-2">
        <div className="v2-card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
            <h3 className="v2-section-title" style={{ margin: 0 }}>Performance</h3>
            {report?.performance && (
              <span className={`v2-status ${report.performance.passed ? "green" : "red"}`}>
                {report.performance.passed ? "passed" : "failed"}
              </span>
            )}
          </div>
          {perfMetrics.length === 0 ? (
            <p className="v2-muted">Run NFR Suite to measure p50/p95/p99 latency and throughput.</p>
          ) : (
            <ul className="v2-list">
              {perfMetrics.slice(0, 6).map((m, idx) => (
                <li key={idx}>
                  <span><code>{m.endpoint}</code> ({m.requests} reqs)</span>
                  <span className={`v2-status ${m.p95_ms <= 500 ? "green" : "orange"}`}>
                    p95 {Math.round(m.p95_ms)}ms
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="v2-card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
            <h3 className="v2-section-title" style={{ margin: 0 }}>Security &amp; Accessibility</h3>
            {report && (
              <span className={`v2-status ${report.overall_passed ? "green" : "red"}`}>
                {report.overall_passed ? "overall pass" : "findings"}
              </span>
            )}
          </div>
          {!report ? (
            <p className="v2-muted">Run NFR Suite to evaluate OWASP security gates and WCAG accessibility checks.</p>
          ) : (
            <ul className="v2-list">
              <li>
                <span>Critical / High security findings</span>
                <span className={`v2-status ${(report.security?.critical_count || 0) === 0 ? "green" : "red"}`}>
                  {report.security?.critical_count ?? 0} crit / {report.security?.high_count ?? 0} high
                </span>
              </li>
              {secFindings.slice(0, 4).map((f) => (
                <li key={f.finding_id}>
                  <span>{f.summary}</span>
                  <span className={`v2-status ${f.passed ? "green" : "orange"}`}>{f.severity}</span>
                </li>
              ))}
              {deepReport && (
                <li>
                  <span>Deep UX / Axe Audit ({deepReport.flows.length} flows)</span>
                  <span className={`v2-status ${deepReport.overall_passed ? "green" : "orange"}`}>
                    {deepReport.axe_critical_count} crit / {deepReport.axe_serious_count} serious
                  </span>
                </li>
              )}
            </ul>
          )}
        </div>
      </div>
    </>
  );
}
