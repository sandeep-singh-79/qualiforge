"use client";
import React, { useState } from "react";
import { ApiError, apiRequest } from "./apiClient";
import { EnvironmentProfile, NfrSuiteReport, UsabilityUxDeepReport, cardStyle, inputStyle } from "./types";

const SAMPLE_K6 = JSON.stringify(
  {
    metrics: {
      http_req_duration: { values: { med: 14.2, "p(95)": 48.6, "p(99)": 82.1 } },
      http_req_failed: { values: { rate: 0.0 } },
      http_reqs: { values: { count: 250 } },
    },
  },
  null,
  2
);

const SAMPLE_JMETER = `timeStamp,elapsed,label,responseCode,success
1700000001000,24,GET /api/catalog,200,true
1700000001100,31,GET /api/catalog,200,true
1700000001200,88,POST /api/checkout,200,true
1700000001300,115,POST /api/checkout,200,true`;

const SAMPLE_SARIF = JSON.stringify(
  {
    version: "2.1.0",
    runs: [
      {
        tool: { driver: { name: "OWASP-ZAP" } },
        results: [
          {
            ruleId: "ZAP-10038",
            level: "warning",
            message: { text: "Content Security Policy (CSP) header not set" },
            properties: { severity: "medium", owasp: "A05:2021 Security Misconfiguration" },
            locations: [{ physicalLocation: { artifactLocation: { uri: "/api/catalog" } } }],
          },
        ],
      },
    ],
  },
  null,
  2
);

type NfrSubTab = "security" | "performance" | "ux";

export function NfrView({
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
  setReport: (r: NfrSuiteReport) => void;
  deepReport?: UsabilityUxDeepReport | null;
  setDeepReport?: (r: UsabilityUxDeepReport) => void;
}) {
  const defaultEnv = environments.find((e) => e.is_default) ?? environments[0];
  const [activeTab, setActiveTab] = useState<NfrSubTab>("security");
  const [envName, setEnvName] = useState(defaultEnv?.name || "local-sandbox");
  const [perfProfile, setPerfProfile] = useState<"smoke" | "load" | "stress" | "soak">("smoke");
  const [soakDurationMin, setSoakDurationMin] = useState(120);
  const [p50Budget, setP50Budget] = useState(0);
  const [p90Budget, setP90Budget] = useState(0);
  const [p95Budget, setP95Budget] = useState(250);
  const [p99Budget, setP99Budget] = useState(500);
  const [maxErrorPct, setMaxErrorPct] = useState(1.0);
  const [minRps, setMinRps] = useState(0);
  const [runSec, setRunSec] = useState(true);
  const [runPerf, setRunPerf] = useState(true);
  const [runUx, setRunUx] = useState(true);
  const [running, setRunning] = useState(false);
  const [runningDeep, setRunningDeep] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [showK6Script, setShowK6Script] = useState(false);
  const [showLocustScript, setShowLocustScript] = useState(false);
  const [importFormat, setImportFormat] = useState<"k6_json" | "jmeter" | "sarif">("k6_json");
  const [importPayload, setImportPayload] = useState("");
  const [importing, setImporting] = useState(false);

  const secCounts = report?.security
    ? {
        critical: report.security.findings.filter((f) => !f.passed && f.severity === "critical").length,
        high: report.security.findings.filter((f) => !f.passed && f.severity === "high").length,
        medium: report.security.findings.filter((f) => !f.passed && f.severity === "medium").length,
        low: report.security.findings.filter((f) => !f.passed && f.severity === "low").length,
      }
    : null;

  async function triggerNfr() {
    if (running) return;
    const workers: string[] = [];
    if (runSec) workers.push("security");
    if (runPerf) workers.push("performance");
    if (runUx) workers.push("usability");
    if (workers.length === 0) {
      setErrorMsg("Select at least one NFR specialist worker.");
      return;
    }
    setRunning(true);
    setErrorMsg("");
    try {
      const data = await apiRequest<NfrSuiteReport>(`${apiBase}/api/nfr/run`, {
        method: "POST",
        timeoutMs: 30000,
        body: JSON.stringify({
          env_name: envName,
          workers,
          perf_profile: perfProfile,
          soak_duration_minutes: soakDurationMin,
          p50_budget_ms: p50Budget > 0 ? p50Budget : null,
          p90_budget_ms: p90Budget > 0 ? p90Budget : null,
          p95_budget_ms: p95Budget,
          p99_budget_ms: p99Budget > 0 ? p99Budget : null,
          max_error_rate_pct: maxErrorPct,
          min_rps: minRps,
        }),
      });
      setReport(data);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to run NFR suite");
    } finally {
      setRunning(false);
    }
  }

  async function triggerDeepUx() {
    if (runningDeep) return;
    setRunningDeep(true);
    setErrorMsg("");
    try {
      const data = await apiRequest<UsabilityUxDeepReport>(`${apiBase}/api/nfr/ux-deep/run`, {
        method: "POST",
        timeoutMs: 45000,
        body: JSON.stringify({ env_name: envName, flows: ["/"], run_axe: true }),
      });
      setDeepReport?.(data);
      setActiveTab("ux");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to run deep UX runtime audit");
    } finally {
      setRunningDeep(false);
    }
  }

  async function importResults() {
    if (importing || !importPayload.trim()) {
      setErrorMsg("Paste k6 JSON, JMeter (statistics.json / .jtl CSV), or SARIF 2.1.0 JSON before importing.");
      return;
    }
    let parsed: Record<string, unknown> | null = null;
    let rawText: string | null = null;
    try {
      parsed = JSON.parse(importPayload) as Record<string, unknown>;
    } catch {
      if (importFormat === "jmeter") {
        rawText = importPayload;
      } else {
        setErrorMsg("Invalid JSON payload.");
        return;
      }
    }
    setImporting(true);
    setErrorMsg("");
    try {
      const data = await apiRequest<NfrSuiteReport>(`${apiBase}/api/nfr/import`, {
        method: "POST",
        body: JSON.stringify({
          format: importFormat,
          env_name: envName,
          perf_profile: perfProfile,
          p50_budget_ms: p50Budget > 0 ? p50Budget : null,
          p90_budget_ms: p90Budget > 0 ? p90Budget : null,
          p95_budget_ms: p95Budget,
          p99_budget_ms: p99Budget > 0 ? p99Budget : null,
          max_error_rate_pct: maxErrorPct,
          min_rps: minRps,
          payload: parsed,
          raw_text: rawText,
        }),
      });
      setReport(data);
      if (importFormat === "sarif") setActiveTab("security");
      if (importFormat !== "sarif") setActiveTab("performance");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to import external NFR results");
    } finally {
      setImporting(false);
    }
  }

  return (
    <>
      <header style={{ marginBottom: 20 }}>
        <h1 style={{ margin: 0, fontSize: 24 }}>NFR Specialists (Security | Performance | UX & Accessibility)</h1>
        <p style={{ margin: "4px 0 0", color: "#94a3b8", fontSize: 14 }}>
          Shared target/run controls with dedicated specialist result tabs.
        </p>
      </header>

      {errorMsg && (
        <div role="alert" style={{ ...cardStyle, borderColor: "#ef4444", background: "#261217", padding: "12px 16px" }}>
          <span style={{ color: "#fca5a5", fontSize: 14 }}>✕ {errorMsg}</span>
        </div>
      )}

      <section style={cardStyle}>
        <h2 style={{ marginTop: 0, fontSize: 18 }}>Shared Target & Run Header</h2>
        <div className="grid-two" style={{ marginBottom: 12 }}>
          <label style={{ fontSize: 13 }}>
            Target Environment
            <select aria-label="NFR Target Environment" value={envName} onChange={(e) => setEnvName(e.target.value)} style={{ ...inputStyle, width: "100%", marginTop: 4 }}>
              {environments.length === 0 ? (
                <option value="local-sandbox">local-sandbox (http://localhost:8100)</option>
              ) : (
                environments.map((env) => (
                  <option key={env.name} value={env.name}>
                    {env.name} ({env.base_url})
                  </option>
                ))
              )}
            </select>
          </label>
          <label style={{ fontSize: 13 }}>
            Performance Profile
            <select aria-label="Performance Profile" value={perfProfile} onChange={(e) => setPerfProfile(e.target.value as "smoke" | "load" | "stress" | "soak")} style={{ ...inputStyle, width: "100%", marginTop: 4 }}>
              <option value="smoke">Smoke (5 VUs • Quick Probe)</option>
              <option value="load">Load (25–50 VUs • Peak SLA)</option>
              <option value="stress">Stress (50–200 VUs • Breaking Point)</option>
              <option value="soak">Soak (30 VUs • Endurance/Leaks)</option>
            </select>
          </label>
          {perfProfile === "soak" && (
            <label style={{ fontSize: 13 }}>
              Soak Duration (minutes)
              <input type="number" min={5} max={1440} aria-label="Soak Duration Minutes" value={soakDurationMin} onChange={(e) => setSoakDurationMin(Number(e.target.value))} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
            </label>
          )}
          <label style={{ fontSize: 13 }}>
            p50 / p90 Budget (ms, 0=off)
            <div style={{ display: "flex", gap: 6, marginTop: 4 }}>
              <input type="number" min={0} max={5000} aria-label="p50 Budget (ms)" placeholder="p50" value={p50Budget} onChange={(e) => setP50Budget(Number(e.target.value))} style={{ ...inputStyle, width: "50%" }} />
              <input type="number" min={0} max={5000} aria-label="p90 Budget (ms)" placeholder="p90" value={p90Budget} onChange={(e) => setP90Budget(Number(e.target.value))} style={{ ...inputStyle, width: "50%" }} />
            </div>
          </label>
          <label style={{ fontSize: 13 }}>
            p95 / p99 Budget (ms)
            <div style={{ display: "flex", gap: 6, marginTop: 4 }}>
              <input type="number" min={10} max={5000} aria-label="p95 Budget (ms)" value={p95Budget} onChange={(e) => setP95Budget(Number(e.target.value))} style={{ ...inputStyle, width: "50%" }} />
              <input type="number" min={0} max={10000} aria-label="p99 Budget (ms)" value={p99Budget} onChange={(e) => setP99Budget(Number(e.target.value))} style={{ ...inputStyle, width: "50%" }} />
            </div>
          </label>
          <label style={{ fontSize: 13 }}>
            Max Error % / Min RPS
            <div style={{ display: "flex", gap: 6, marginTop: 4 }}>
              <input type="number" step="0.5" min={0} max={100} aria-label="Max Error Rate %" value={maxErrorPct} onChange={(e) => setMaxErrorPct(Number(e.target.value))} style={{ ...inputStyle, width: "50%" }} />
              <input type="number" min={0} aria-label="Min RPS" value={minRps} onChange={(e) => setMinRps(Number(e.target.value))} style={{ ...inputStyle, width: "50%" }} />
            </div>
          </label>
        </div>
        <div style={{ display: "flex", gap: 14, flexWrap: "wrap", marginBottom: 14, fontSize: 13 }}>
          <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <input type="checkbox" checked={runSec} onChange={(e) => setRunSec(e.target.checked)} />
            Security
          </label>
          <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <input type="checkbox" checked={runPerf} onChange={(e) => setRunPerf(e.target.checked)} />
            Performance
          </label>
          <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <input type="checkbox" checked={runUx} onChange={(e) => setRunUx(e.target.checked)} />
            UX & Accessibility
          </label>
        </div>
        <button
          onClick={() => void triggerNfr()}
          disabled={running}
          aria-busy={running}
          style={{ padding: "10px 18px", borderRadius: 8, background: "#2563eb", color: "#fff", fontWeight: 600, border: "none", marginRight: 8 }}
        >
          {running ? "Running NFR Workers..." : "Run NFR Specialists"}
        </button>
        <button
          onClick={() => void triggerDeepUx()}
          disabled={runningDeep}
          aria-busy={runningDeep}
          style={{ padding: "10px 14px", borderRadius: 8, background: "#312e81", color: "#e0e7ff", fontWeight: 600, border: "1px solid #4338ca" }}
        >
          {runningDeep ? "Running Deep UX..." : "Run Deep UX & Axe"}
        </button>
        {report && (
          <div style={{ marginTop: 12, fontSize: 13 }}>
            <strong>Run:</strong> <code>{report.run_id}</code> • <strong>Env:</strong> {report.env_name} ({report.target_url}) •{" "}
            <strong style={{ color: report.overall_passed ? "#4ade80" : "#f87171" }}>{report.overall_passed ? "✓ PASS" : "✕ FAILED"}</strong>
          </div>
        )}
      </section>

      <section style={cardStyle}>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
          {[
            ["security", "Security"],
            ["performance", "Performance"],
            ["ux", "UX & Accessibility"],
          ].map(([value, label]) => (
            <button
              key={value}
              onClick={() => setActiveTab(value as NfrSubTab)}
              style={{
                padding: "7px 12px",
                borderRadius: 999,
                border: `1px solid ${activeTab === value ? "#2563eb" : "#334155"}`,
                color: activeTab === value ? "#bfdbfe" : "#cbd5e1",
                background: activeTab === value ? "#1e3a8a" : "#0f172a",
                fontSize: 12,
              }}
            >
              {label}
            </button>
          ))}
        </div>

        {activeTab === "security" && (
          <>
            <h2 style={{ marginTop: 0, fontSize: 18 }}>Security Specialist</h2>
            <p style={{ marginTop: 0, color: "#94a3b8", fontSize: 13 }}>
              Includes OWASP checks, SEC-FUZZ probes, Schemathesis-style OpenAPI fuzzing, and ZAP baseline hook output.
            </p>
            {report?.security && secCounts ? (
              <>
                <div style={{ display: "flex", gap: 8, fontSize: 12, marginBottom: 10 }}>
                  <span style={{ padding: "3px 8px", borderRadius: 6, background: "#450a0a", color: "#fca5a5" }}>Critical: {secCounts.critical}</span>
                  <span style={{ padding: "3px 8px", borderRadius: 6, background: "#431407", color: "#fdba74" }}>High: {secCounts.high}</span>
                  <span style={{ padding: "3px 8px", borderRadius: 6, background: "#422006", color: "#fde047" }}>Medium: {secCounts.medium}</span>
                  <span style={{ padding: "3px 8px", borderRadius: 6, background: "#172554", color: "#93c5fd" }}>Low: {secCounts.low}</span>
                </div>
                <div style={{ display: "grid", gap: 8 }}>
                  {report.security.findings.map((f, idx) => (
                    <div key={`${f.finding_id}-${idx}`} style={{ padding: 10, background: "#0b1020", border: "1px solid #1e293b", borderRadius: 6, fontSize: 13 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 6 }}>
                        <strong>{f.passed ? "✓" : "✕"} [{f.severity.toUpperCase()}] {f.endpoint}</strong>
                        {f.owasp_category && <span style={{ fontSize: 11, color: "#38bdf8" }}>{f.owasp_category}</span>}
                      </div>
                      <div style={{ marginTop: 4 }}>{f.summary}</div>
                      <div style={{ color: "#94a3b8", fontSize: 12, marginTop: 2 }}>ID: {f.finding_id} • Evidence: {f.evidence}</div>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <p style={{ margin: 0, color: "#94a3b8" }}>Run the suite with Security enabled to view findings.</p>
            )}
          </>
        )}

        {activeTab === "performance" && (
          <>
            <h2 style={{ marginTop: 0, fontSize: 18 }}>Performance Specialist</h2>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 10 }}>
              <select aria-label="Import Format" value={importFormat} onChange={(e) => setImportFormat(e.target.value as "k6_json" | "jmeter" | "sarif")} style={inputStyle}>
                <option value="k6_json">k6 Summary JSON (--summary-export)</option>
                <option value="jmeter">JMeter (statistics.json or .jtl CSV)</option>
                <option value="sarif">SARIF 2.1.0 (ZAP / Nuclei / Trivy)</option>
              </select>
              <button onClick={() => setImportPayload(importFormat === "k6_json" ? SAMPLE_K6 : importFormat === "jmeter" ? SAMPLE_JMETER : SAMPLE_SARIF)} style={{ padding: "6px 10px", borderRadius: 6, background: "#334155", color: "#e2e8f0", border: "none", fontSize: 12 }}>
                Load Sample
              </button>
            </div>
            <textarea aria-label="External NFR JSON Payload" rows={4} placeholder="Paste k6 JSON, JMeter statistics.json/.jtl CSV, or SARIF 2.1.0 JSON..." value={importPayload} onChange={(e) => setImportPayload(e.target.value)} style={{ ...inputStyle, width: "100%", fontFamily: "monospace", fontSize: 12, marginBottom: 10 }} />
            <button onClick={() => void importResults()} disabled={importing} aria-busy={importing} style={{ padding: "8px 16px", borderRadius: 8, background: "#0f766e", color: "#fff", fontWeight: 600, border: "none", marginBottom: 12 }}>
              {importing ? "Importing..." : "Import External Results"}
            </button>
            {report?.performance ? (
              <>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 10 }}>
                  {!!report.performance.k6_script_content && (
                    <button onClick={() => setShowK6Script(!showK6Script)} style={{ padding: "6px 10px", borderRadius: 6, background: "#1e293b", color: "#93c5fd", border: "1px solid #334155", fontSize: 12 }}>
                      {showK6Script ? "Hide k6 Script" : "View k6 Script"}
                    </button>
                  )}
                  {!!report.performance.locust_script_content && (
                    <button onClick={() => setShowLocustScript(!showLocustScript)} style={{ padding: "6px 10px", borderRadius: 6, background: "#14532d", color: "#bbf7d0", border: "1px solid #166534", fontSize: 12 }}>
                      {showLocustScript ? "Hide Locust Script" : "View Locust Script"}
                    </button>
                  )}
                </div>
                {showK6Script && <pre style={{ background: "#0b1020", border: "1px solid #1e293b", borderRadius: 8, padding: 12, fontSize: 12, overflowX: "auto", marginBottom: 12 }}>{report.performance.k6_script_content}</pre>}
                {showLocustScript && <pre style={{ background: "#0b1020", border: "1px solid #1e293b", borderRadius: 8, padding: 12, fontSize: 12, overflowX: "auto", marginBottom: 12 }}>{report.performance.locust_script_content}</pre>}
                <div className="table-wrap">
                  <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                    <thead>
                      <tr style={{ textAlign: "left", borderBottom: "1px solid #334155", color: "#94a3b8" }}>
                        <th style={{ padding: "6px 8px" }}>Endpoint</th>
                        <th style={{ padding: "6px 8px" }}>p95</th>
                        <th style={{ padding: "6px 8px" }}>p99</th>
                        <th style={{ padding: "6px 8px" }}>Baseline p95</th>
                        <th style={{ padding: "6px 8px" }}>Δ p95</th>
                        <th style={{ padding: "6px 8px" }}>Δ p99</th>
                        <th style={{ padding: "6px 8px" }}>RPS</th>
                        <th style={{ padding: "6px 8px" }}>Errors</th>
                        <th style={{ padding: "6px 8px" }}>Gate</th>
                      </tr>
                    </thead>
                    <tbody>
                      {report.performance.metrics.map((m) => (
                        <tr key={m.endpoint} style={{ borderBottom: "1px solid #1e293b" }}>
                          <td style={{ padding: "8px" }}><code>{m.endpoint}</code></td>
                          <td style={{ padding: "8px" }}>{m.p95_ms}</td>
                          <td style={{ padding: "8px" }}>{m.p99_ms}</td>
                          <td style={{ padding: "8px" }}>{m.baseline_p95_ms ?? m.budget_p95_ms ?? "N/A"}</td>
                          <td style={{ padding: "8px", color: (m.delta_p95_pct ?? 0) > 0 ? "#f87171" : "#4ade80" }}>{m.delta_p95_pct ?? m.regression_pct ?? 0}%</td>
                          <td style={{ padding: "8px", color: (m.delta_p99_pct ?? 0) > 0 ? "#f87171" : "#4ade80" }}>{m.delta_p99_pct ?? 0}%</td>
                          <td style={{ padding: "8px" }}>{m.rps ?? "N/A"}</td>
                          <td style={{ padding: "8px" }}>{m.error_rate_pct}%</td>
                          <td style={{ padding: "8px", color: m.passed ? "#4ade80" : "#f87171" }}>{m.passed ? "✓ PASS" : "✕ FAIL"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            ) : (
              <p style={{ margin: 0, color: "#94a3b8" }}>Run the suite with Performance enabled or import k6/JMeter results.</p>
            )}
          </>
        )}

        {activeTab === "ux" && (
          <>
            <h2 style={{ marginTop: 0, fontSize: 18 }}>UX & Accessibility Specialist</h2>
            {report?.usability ? (
              <div style={{ display: "grid", gap: 8, marginBottom: 12 }}>
                {report.usability.items.map((item, idx) => (
                  <div key={idx} style={{ padding: 10, background: "#0b1020", border: "1px solid #1e293b", borderRadius: 6, fontSize: 13 }}>
                    <strong>{item.passed ? "✓" : "✕"} [{item.viewport}] {item.check_name}</strong>
                    <div style={{ color: "#94a3b8", fontSize: 12 }}>{item.detail}</div>
                  </div>
                ))}
              </div>
            ) : (
              <p style={{ marginTop: 0, color: "#94a3b8" }}>Run the suite with UX enabled to view static heuristics.</p>
            )}
            {deepReport && (
              <div style={{ display: "grid", gap: 8 }}>
                {deepReport.flows.map((f, idx) => (
                  <div key={`${f.flow}-${f.viewport}-${idx}`} style={{ padding: 10, background: "#0b1020", border: "1px solid #1e293b", borderRadius: 6, fontSize: 13 }}>
                    <strong>{f.passed ? "✓" : "✕"} [{f.viewport}] {f.flow}</strong> — Tab: {f.keyboard_steps} • Focus: {f.focus_visible_passed ? "✓" : "✕"} • Labels: {f.accessible_names_passed ? "✓" : "✕"}
                    <div style={{ fontSize: 12, color: "#93c5fd", marginTop: 4 }}>
                      Visual diff: {f.visual_diff_pct ?? 0}% • Layout diff: {f.layout_diff_pct ?? 0}% • Axe violations: {f.axe_violations.length}
                    </div>
                    {f.vision_rubric_summary && <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 2 }}>{f.vision_rubric_summary}</div>}
                    {f.screenshot_path && <div style={{ fontSize: 11, color: "#64748b", marginTop: 2 }}>Screenshot: {f.screenshot_path}</div>}
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </section>
    </>
  );
}
