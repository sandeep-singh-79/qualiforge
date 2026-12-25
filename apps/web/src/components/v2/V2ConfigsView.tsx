"use client";
import React, { useState } from "react";
import { apiRequest } from "../apiClient";
import { CodeGraphInspectorPanel } from "../CodeGraphInspectorPanel";
import { CircuitBreakers, EnvironmentProfile, IntegrationInfo, ProviderInfo } from "../types";

export function V2ConfigsView({
  apiBase,
  providers,
  integrations,
  breakers,
  setBreakers,
  environments,
  onOpenOptimizer,
}: {
  apiBase: string;
  providers: ProviderInfo[];
  integrations: IntegrationInfo[];
  breakers: CircuitBreakers;
  setBreakers: (b: CircuitBreakers) => void;
  environments: EnvironmentProfile[];
  onOpenOptimizer: () => void;
}) {
  const [statusMsg, setStatusMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function saveBreakers() {
    setBusy(true);
    setStatusMsg("");
    try {
      await apiRequest(`${apiBase}/api/config/breakers`, {
        method: "POST",
        body: JSON.stringify(breakers),
      });
      setStatusMsg("Circuit breakers & guardrails saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>Platform Configuration</h1>
          <div className="v2-muted">Connectors, LLM providers, environment profiles, and safety circuit breakers</div>
        </div>
        <div className="v2-actions">
          <button type="button" className="v2-btn" onClick={onOpenOptimizer}>
            Review Optimizer Proposals
          </button>
          <button type="button" className="v2-btn primary" disabled={busy} onClick={() => void saveBreakers()}>
            {busy ? "Saving..." : "Save Changes"}
          </button>
        </div>
      </div>

      {statusMsg && (
        <div className="v2-card" style={{ marginBottom: 14, borderColor: "#b7ead2", background: "#edfbf4" }}>
          <span style={{ color: "var(--v2-success)", fontSize: 13 }}>✓ {statusMsg}</span>
        </div>
      )}

      <div className="v2-grid-2">
        <div className="v2-card">
          <h3 className="v2-section-title">Connectors &amp; Providers</h3>
          <table className="v2-table">
            <thead>
              <tr>
                <th>Integration / Provider</th>
                <th>Mode / Kind</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {integrations.map((integ) => (
                <tr key={integ.tool}>
                  <td><strong>{integ.tool}</strong></td>
                  <td>{integ.base_url || "Connector"}</td>
                  <td>
                    <span className={`v2-status ${integ.configured ? "green" : "orange"}`}>
                      {integ.configured ? "healthy" : "unconfigured"}
                    </span>
                  </td>
                </tr>
              ))}
              {providers.map((p) => (
                <tr key={p.provider}>
                  <td><strong>{p.provider}</strong></td>
                  <td>LLM Provider</td>
                  <td>
                    <span className={`v2-status ${p.configured ? "green" : "orange"}`}>
                      {p.configured ? "configured" : "missing key"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="v2-card">
          <h3 className="v2-section-title">Policies &amp; Circuit Breakers</h3>
          <ul className="v2-list">
            <li>
              <span>Production fail-closed allowlist</span>
              <input
                type="checkbox"
                checked={breakers.enforce_target_allowlist}
                onChange={(e) => setBreakers({ ...breakers, enforce_target_allowlist: e.target.checked })}
              />
            </li>
            <li>
              <span>Require HITL on external sync</span>
              <input
                type="checkbox"
                checked={breakers.require_hitl_on_sync}
                onChange={(e) => setBreakers({ ...breakers, require_hitl_on_sync: e.target.checked })}
              />
            </li>
            <li>
              <span>Max cost per run (USD)</span>
              <input
                type="number"
                step="0.5"
                className="v2-input"
                style={{ width: 90 }}
                value={breakers.max_cost_usd_per_run}
                onChange={(e) => setBreakers({ ...breakers, max_cost_usd_per_run: Number(e.target.value) })}
              />
            </li>
            <li>
              <span>Registered environments</span>
              <span className="v2-status blue">{environments.length} profiles</span>
            </li>
          </ul>
        </div>
      </div>

      <CodeGraphInspectorPanel apiBase={apiBase} variant="v2" title="Code DAG Navigator (Graphify-first)" />
    </>
  );
}
