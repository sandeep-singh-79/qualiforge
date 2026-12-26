"use client";
import React, { useState } from "react";
import { ApiError, apiRequest } from "../apiClient";
import { CodeGraphInspectorPanel } from "../CodeGraphInspectorPanel";
import { CircuitBreakers, EnvironmentProfile, IntegrationInfo, ProviderInfo } from "../types";

export function V2ConfigsView({
  apiBase,
  providers,
  setProviders,
  integrations,
  setIntegrations,
  breakers,
  setBreakers,
  environments,
  setEnvironments,
  onOpenOptimizer,
}: {
  apiBase: string;
  providers: ProviderInfo[];
  setProviders: (items: ProviderInfo[]) => void;
  integrations: IntegrationInfo[];
  setIntegrations: (items: IntegrationInfo[]) => void;
  breakers: CircuitBreakers;
  setBreakers: (b: CircuitBreakers) => void;
  environments: EnvironmentProfile[];
  setEnvironments: (items: EnvironmentProfile[]) => void;
  onOpenOptimizer: () => void;
}) {
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [providerName, setProviderName] = useState(providers[0]?.provider || "anthropic");
  const [providerKey, setProviderKey] = useState("");
  const [toolName, setToolName] = useState(integrations[0]?.tool || "jira");
  const [toolBaseUrl, setToolBaseUrl] = useState("");
  const [toolUser, setToolUser] = useState("");
  const [toolToken, setToolToken] = useState("");
  const [envName, setEnvName] = useState("");
  const [envBaseUrl, setEnvBaseUrl] = useState("http://localhost:8100");
  const [envOpenApiUrl, setEnvOpenApiUrl] = useState("");
  const [envHealthPath, setEnvHealthPath] = useState("/health");
  const [envPersona, setEnvPersona] = useState("standard_user");
  const [envFlagsInput, setEnvFlagsInput] = useState("promo_codes=true");
  const [envIsDefault, setEnvIsDefault] = useState(false);

  function parseFeatureFlags(input: string): Record<string, boolean> {
    const featureFlags: Record<string, boolean> = {};
    for (const pair of input.split(",").map((s) => s.trim()).filter(Boolean)) {
      const idx = pair.indexOf("=");
      if (idx <= 0) {
        throw new Error(`Invalid feature flag '${pair}'. Expected key=true or key=false.`);
      }
      const key = pair.slice(0, idx).trim();
      const value = pair.slice(idx + 1).trim().toLowerCase();
      if (["true", "1", "yes", "on"].includes(value)) featureFlags[key] = true;
      else if (["false", "0", "no", "off"].includes(value)) featureFlags[key] = false;
      else throw new Error(`Invalid boolean value '${value}' for flag '${key}'.`);
    }
    return featureFlags;
  }

  async function saveBreakers() {
    setBusyAction("save-breakers");
    setStatusMsg("");
    setErrorMsg("");
    try {
      const updated = await apiRequest<CircuitBreakers>(`${apiBase}/api/settings/circuit-breakers`, {
        method: "PUT",
        body: JSON.stringify(breakers),
      });
      setBreakers(updated);
      setStatusMsg("Circuit breakers & guardrails saved.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to save circuit breakers.");
    } finally {
      setBusyAction(null);
    }
  }

  async function saveProviderKey() {
    setBusyAction("save-provider");
    setStatusMsg("");
    setErrorMsg("");
    try {
      const data = await apiRequest<{ providers?: ProviderInfo[] }>(`${apiBase}/api/settings/providers`, {
        method: "POST",
        body: JSON.stringify({ provider: providerName, api_key: providerKey }),
      });
      if (data.providers) setProviders(data.providers);
      setProviderKey("");
      setStatusMsg(`Saved ${providerName} API key.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to save provider key.");
    } finally {
      setBusyAction(null);
    }
  }

  async function testProvider() {
    setBusyAction("test-provider");
    setStatusMsg("");
    setErrorMsg("");
    try {
      const data = await apiRequest<{ provider: string; ok: boolean; mode: string }>(
        `${apiBase}/api/settings/providers/test`,
        {
          method: "POST",
          body: JSON.stringify({ provider: providerName, api_key: providerKey }),
        }
      );
      setStatusMsg(
        `${data.provider} connection check: ${data.ok ? "OK" : "Missing key"} (${data.mode}).`
      );
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to test provider.");
    } finally {
      setBusyAction(null);
    }
  }

  async function saveIntegration() {
    setBusyAction("save-integration");
    setStatusMsg("");
    setErrorMsg("");
    try {
      const data = await apiRequest<{ integrations?: IntegrationInfo[] }>(`${apiBase}/api/settings/integrations`, {
        method: "POST",
        body: JSON.stringify({ tool: toolName, base_url: toolBaseUrl, username: toolUser, token: toolToken }),
      });
      if (data.integrations) setIntegrations(data.integrations);
      setToolToken("");
      setStatusMsg(`Saved ${toolName} integration credentials.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to save integration.");
    } finally {
      setBusyAction(null);
    }
  }

  async function saveEnvironment() {
    if (!envName.trim() || !envBaseUrl.trim()) {
      setErrorMsg("Environment name and base URL are required.");
      return;
    }
    setBusyAction("save-env");
    setStatusMsg("");
    setErrorMsg("");
    try {
      const featureFlags = parseFeatureFlags(envFlagsInput);
      const data = await apiRequest<{ environments?: EnvironmentProfile[] }>(`${apiBase}/api/settings/environments`, {
        method: "POST",
        body: JSON.stringify({
          name: envName.trim(),
          base_url: envBaseUrl.trim(),
          openapi_url: envOpenApiUrl.trim() || null,
          feature_flags: featureFlags,
          auth_persona: envPersona.trim() || "standard_user",
          health_path: envHealthPath.trim() || "/health",
          is_default: envIsDefault,
        }),
      });
      if (data.environments) setEnvironments(data.environments);
      setEnvName("");
      setEnvOpenApiUrl("");
      setEnvHealthPath("/health");
      setEnvPersona("standard_user");
      setEnvFlagsInput("promo_codes=true");
      setEnvIsDefault(false);
      setStatusMsg("Environment profile saved.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError || err instanceof Error ? err.message : "Failed to save environment.");
    } finally {
      setBusyAction(null);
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
          <button type="button" className="v2-btn primary" disabled={busyAction !== null} onClick={() => void saveBreakers()}>
            {busyAction === "save-breakers" ? "Saving..." : "Save Changes"}
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="v2-card" role="alert" style={{ marginBottom: 14, borderColor: "#fecaca", background: "#fef2f2" }}>
          <span style={{ color: "var(--v2-danger)", fontSize: 13 }}>{errorMsg}</span>
        </div>
      )}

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

      <div className="v2-grid-2">
        <div className="v2-card">
          <h3 className="v2-section-title">Provider Key Editor</h3>
          <div style={{ display: "grid", gap: 8 }}>
            <select className="v2-input" value={providerName} onChange={(e) => setProviderName(e.target.value)}>
              {providers.map((p) => (
                <option key={p.provider} value={p.provider}>
                  {p.provider}
                </option>
              ))}
            </select>
            <input
              type="password"
              className="v2-input"
              placeholder="Paste API key (encrypted at rest)"
              value={providerKey}
              onChange={(e) => setProviderKey(e.target.value)}
            />
            <div className="v2-actions" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="v2-btn" onClick={() => void testProvider()} disabled={busyAction !== null}>
                {busyAction === "test-provider" ? "Testing..." : "Test"}
              </button>
              <button type="button" className="v2-btn primary" onClick={() => void saveProviderKey()} disabled={busyAction !== null}>
                {busyAction === "save-provider" ? "Saving..." : "Save Key"}
              </button>
            </div>
          </div>
        </div>

        <div className="v2-card">
          <h3 className="v2-section-title">Connector Credential Editor</h3>
          <div style={{ display: "grid", gap: 8 }}>
            <select className="v2-input" value={toolName} onChange={(e) => setToolName(e.target.value)}>
              {integrations.map((i) => (
                <option key={i.tool} value={i.tool}>
                  {i.tool}
                </option>
              ))}
            </select>
            <input className="v2-input" placeholder="Base URL" value={toolBaseUrl} onChange={(e) => setToolBaseUrl(e.target.value)} />
            <input className="v2-input" placeholder="Username / Email" value={toolUser} onChange={(e) => setToolUser(e.target.value)} />
            <input type="password" className="v2-input" placeholder="Token / API key" value={toolToken} onChange={(e) => setToolToken(e.target.value)} />
            <div className="v2-actions" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="v2-btn primary" onClick={() => void saveIntegration()} disabled={busyAction !== null}>
                {busyAction === "save-integration" ? "Saving..." : "Save Connector"}
              </button>
            </div>
          </div>
        </div>
      </div>

      <div className="v2-card">
        <h3 className="v2-section-title">Environment Profile Editor</h3>
        <div style={{ display: "grid", gap: 8 }}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 8 }}>
            <input className="v2-input" placeholder="Environment name (required)" value={envName} onChange={(e) => setEnvName(e.target.value)} />
            <input className="v2-input" placeholder="Base URL (required)" value={envBaseUrl} onChange={(e) => setEnvBaseUrl(e.target.value)} />
            <input className="v2-input" placeholder="OpenAPI URL (optional)" value={envOpenApiUrl} onChange={(e) => setEnvOpenApiUrl(e.target.value)} />
            <input className="v2-input" placeholder="Health path" value={envHealthPath} onChange={(e) => setEnvHealthPath(e.target.value)} />
            <input className="v2-input" placeholder="Auth persona" value={envPersona} onChange={(e) => setEnvPersona(e.target.value)} />
            <input className="v2-input" placeholder="feature=true, other=false" value={envFlagsInput} onChange={(e) => setEnvFlagsInput(e.target.value)} />
          </div>
          <label style={{ fontSize: 12, color: "#64748b", display: "flex", alignItems: "center", gap: 6 }}>
            <input type="checkbox" checked={envIsDefault} onChange={(e) => setEnvIsDefault(e.target.checked)} />
            Set as default environment
          </label>
          <div className="v2-actions" style={{ justifyContent: "flex-end" }}>
            <button type="button" className="v2-btn primary" onClick={() => void saveEnvironment()} disabled={busyAction !== null}>
              {busyAction === "save-env" ? "Saving..." : "Save Environment"}
            </button>
          </div>
        </div>
      </div>

      <CodeGraphInspectorPanel apiBase={apiBase} variant="v2" title="Code DAG Navigator (Graphify-first)" />
    </>
  );
}
