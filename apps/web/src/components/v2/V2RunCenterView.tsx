"use client";
import React, { useCallback, useEffect, useState } from "react";
import { ApiError, apiRequest } from "../apiClient";
import { EnvironmentProfile, JiraIssue, ProviderInfo, SubagentRunTrace } from "../types";
import { SwarmLabView } from "../SwarmLabView";

export function V2RunCenterView({
  apiBase,
  issues,
  environments,
  providers,
  latestTrace,
  onTraceUpdated,
  selectedKey,
  onSelectKey,
  selectedEnv,
  onSelectEnv,
  mode,
  onModeChange,
  autonomousWritesEnabled,
  onAutonomousWritesEnabledChange,
  includeNfr,
  onIncludeNfrChange,
  extraKeys,
  onExtraKeysChange,
  edgeCaseHint,
  onEdgeCaseHintChange,
  onStartRun,
  loading = false,
}: {
  apiBase: string;
  issues: JiraIssue[];
  environments: EnvironmentProfile[];
  providers: ProviderInfo[];
  latestTrace: SubagentRunTrace | null;
  onTraceUpdated: (t: SubagentRunTrace | null) => void;
  selectedKey: string;
  onSelectKey: (k: string) => void;
  selectedEnv: string;
  onSelectEnv: (e: string) => void;
  mode: "hitl" | "autonomous";
  onModeChange: (m: "hitl" | "autonomous") => void;
  autonomousWritesEnabled: boolean;
  onAutonomousWritesEnabledChange: (v: boolean) => void;
  includeNfr: boolean;
  onIncludeNfrChange: (v: boolean) => void;
  extraKeys: string;
  onExtraKeysChange: (v: string) => void;
  edgeCaseHint: string;
  onEdgeCaseHintChange: (v: string) => void;
  onStartRun: () => Promise<void> | void;
  loading?: boolean;
}) {
  const [modal, setModal] = useState<"none" | "preset" | "swarm">("none");
  const [presetName, setPresetName] = useState("regression-default");
  const [presetMsg, setPresetMsg] = useState("");
  const [probeBusy, setProbeBusy] = useState(false);
  const [probeError, setProbeError] = useState("");
  const [probeResult, setProbeResult] = useState<{
    health_discovered: boolean;
    health_path: string;
    openapi_url: string | null;
  } | null>(null);

  const activeEnv = environments.find((e) => e.name === selectedEnv) || environments[0];
  const configuredProviders = providers.filter((p) => p.configured).length;

  const runPreflightProbe = useCallback(async () => {
    if (!activeEnv?.base_url) return;
    setProbeBusy(true);
    setProbeError("");
    try {
      const res = await apiRequest<{
        health_discovered: boolean;
        health_path: string;
        openapi_url: string | null;
      }>(`${apiBase}/api/environments/discover`, {
        method: "POST",
        body: JSON.stringify({ target_url: activeEnv.base_url, timeout_s: 1.5 }),
      });
      setProbeResult(res);
    } catch (err) {
      setProbeResult(null);
      setProbeError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : "Preflight probe failed");
    } finally {
      setProbeBusy(false);
    }
  }, [activeEnv?.base_url, apiBase]);

  useEffect(() => {
    void runPreflightProbe();
  }, [runPreflightProbe]);

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>Launch a QA Run</h1>
          <div className="v2-muted">Configure target, mode &amp; steering, or open Swarm Lab (`POST /api/router/dry-run`)</div>
        </div>
        <div className="v2-actions">
          <button type="button" className="v2-btn" onClick={() => setModal("preset")}>Save Preset</button>
          <button type="button" className="v2-btn" onClick={() => setModal("swarm")}>Open Swarm Lab</button>
          <button type="button" className="v2-btn primary" onClick={() => void onStartRun()} disabled={loading}>
            {loading ? "Running..." : "Start Run"}
          </button>
        </div>
      </div>

      {presetMsg && (
        <div className="v2-card" style={{ marginBottom: 14, borderColor: "#b7ead2", background: "#edfbf4" }}>
          <span style={{ color: "var(--v2-success)", fontSize: 13 }}>✓ {presetMsg}</span>
        </div>
      )}

      <div className="v2-grid-2">
        <div className="v2-card">
          <h3 className="v2-section-title">Run Configuration</h3>
          <div style={{ display: "grid", gap: 12 }}>
            <label style={{ display: "grid", gap: 4, fontSize: 12 }}>
              Jira Story
              <select aria-label="v2 Run Jira Ticket" className="v2-input" value={selectedKey} onChange={(e) => onSelectKey(e.target.value)}>
                {issues.map((i) => (
                  <option key={i.key} value={i.key}>{i.key}: {i.summary}</option>
                ))}
              </select>
            </label>
            <label style={{ display: "grid", gap: 4, fontSize: 12 }}>
              Environment Profile
              <select aria-label="v2 Run Environment" className="v2-input" value={selectedEnv} onChange={(e) => onSelectEnv(e.target.value)}>
                {environments.map((env) => (
                  <option key={env.name} value={env.name}>
                    {env.name} ({env.base_url}){env.is_prod ? " [PROD-LOCKED]" : ""}
                  </option>
                ))}
              </select>
            </label>
            <label style={{ display: "grid", gap: 4, fontSize: 12 }}>
              Execution Mode
              <select className="v2-input" value={mode} onChange={(e) => onModeChange(e.target.value as "hitl" | "autonomous")}>
                <option value="hitl">HITL-Guided (Approve before external sync)</option>
                <option value="autonomous">Autonomous (release_lead / admin)</option>
              </select>
            </label>
            {mode === "autonomous" && (
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
                <input
                  type="checkbox"
                  checked={autonomousWritesEnabled}
                  onChange={(e) => onAutonomousWritesEnabledChange(e.target.checked)}
                />
                Enable autonomous external writes
              </label>
            )}
            <label style={{ display: "grid", gap: 4, fontSize: 12 }}>
              Extra Story IDs (comma-separated, optional)
              <input className="v2-input" value={extraKeys} onChange={(e) => onExtraKeysChange(e.target.value)} placeholder="e.g. SHOP-100" />
            </label>
            <label style={{ display: "grid", gap: 4, fontSize: 12 }}>
              Steer Edge Case (optional)
              <input className="v2-input" value={edgeCaseHint} onChange={(e) => onEdgeCaseHintChange(e.target.value)} placeholder="e.g. Negative cart quantity returns 422" />
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
              <input type="checkbox" checked={includeNfr} onChange={(e) => onIncludeNfrChange(e.target.checked)} />
              Include NFR Verification (Security, Performance, UX)
            </label>
          </div>
          <p className="v2-muted" style={{ marginTop: 12, marginBottom: 0 }}>
            Execution Engine: <strong>Pipeline (default)</strong>. Swarm is triggered through Swarm Lab (<code>/api/router/dry-run</code>), not as a third pipeline mode.
          </p>
        </div>

        <div className="v2-card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
            <h3 className="v2-section-title" style={{ margin: 0 }}>Preflight Checks</h3>
            <button type="button" className="v2-btn sm" onClick={() => void runPreflightProbe()} disabled={probeBusy}>
              {probeBusy ? "Probing..." : "Re-check Target"}
            </button>
          </div>
          {probeError && (
            <div role="alert" style={{ marginBottom: 10, padding: "8px 10px", borderRadius: 8, border: "1px solid #fecaca", background: "#fef2f2", color: "#b91c1c", fontSize: 12 }}>
              Preflight probe error: {probeError}
            </div>
          )}
          <ul className="v2-list">
            <li>
              <span>Live target health ({probeResult?.health_path || "/health"})</span>
              <span className={`v2-status ${probeBusy ? "blue" : probeResult?.health_discovered ? "green" : "orange"}`}>
                {probeBusy ? "probing" : probeResult?.health_discovered ? "pass" : "unreachable"}
              </span>
            </li>
            <li>
              <span>OpenAPI discovery</span>
              <span className={`v2-status ${probeResult?.openapi_url ? "green" : "orange"}`}>
                {probeResult?.openapi_url ? "discovered" : "unavailable"}
              </span>
            </li>
            <li>
              <span>Target allowlist &amp; prod guard</span>
              <span className={`v2-status ${activeEnv?.is_prod ? "red" : "green"}`}>
                {activeEnv?.is_prod ? "prod-locked (403)" : "pass"}
              </span>
            </li>
            <li>
              <span>LLM providers configured</span>
              <span className={`v2-status ${configuredProviders > 0 ? "green" : "blue"}`}>
                {configuredProviders > 0 ? `${configuredProviders} active` : "offline/deterministic"}
              </span>
            </li>
            <li>
              <span>Swarm Lab permission</span>
              <span className="v2-status blue">manage_admin</span>
            </li>
          </ul>
        </div>
      </div>

      {modal === "preset" && (
        <div className="v2-modal-backdrop" role="dialog" aria-modal="true">
          <div className="v2-modal">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <h3 className="v2-section-title" style={{ margin: 0 }}>Save Run Preset (23)</h3>
              <button type="button" className="v2-btn sm" onClick={() => setModal("none")}>Close</button>
            </div>
            <div style={{ display: "grid", gap: 10 }}>
              <input className="v2-input" value={presetName} onChange={(e) => setPresetName(e.target.value)} />
              <button
                type="button"
                className="v2-btn primary"
                onClick={() => {
                  setPresetMsg(`Saved preset "${presetName}" (${selectedKey} on ${selectedEnv}).`);
                  setModal("none");
                }}
              >
                Save Preset
              </button>
            </div>
          </div>
        </div>
      )}

      {modal === "swarm" && (
        <div className="v2-modal-backdrop" role="dialog" aria-modal="true">
          <div className="v2-modal" style={{ maxWidth: 920, background: "#0f1526", color: "#f8fafc" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <strong style={{ fontSize: 16 }}>Swarm Lab (38 / 47)</strong>
              <button type="button" className="v2-btn sm" onClick={() => setModal("none")}>Close</button>
            </div>
            <SwarmLabView apiBase={apiBase} latestTrace={latestTrace} onTraceUpdated={onTraceUpdated} />
          </div>
        </div>
      )}
    </>
  );
}
