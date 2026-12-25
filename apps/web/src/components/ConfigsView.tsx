"use client";
import React, { useEffect, useState } from "react";
import { ApiError, apiRequest } from "./apiClient";
import { CodeGraphInspectorPanel } from "./CodeGraphInspectorPanel";
import { CircuitBreakers, EnvironmentProfile, HardeningStatus, IntegrationInfo, ProviderInfo, cardStyle, inputStyle } from "./types";

export function ConfigsView({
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
  setProviders: (p: ProviderInfo[]) => void;
  integrations: IntegrationInfo[];
  setIntegrations: (i: IntegrationInfo[]) => void;
  breakers: CircuitBreakers;
  setBreakers: (b: CircuitBreakers) => void;
  environments: EnvironmentProfile[];
  setEnvironments: (e: EnvironmentProfile[]) => void;
  onOpenOptimizer?: () => void;
}) {
  const [providerName, setProviderName] = useState("anthropic");
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [toolName, setToolName] = useState("jira");
  const [toolBaseUrl, setToolBaseUrl] = useState("");
  const [toolUser, setToolUser] = useState("");
  const [toolToken, setToolToken] = useState("");
  const [configMsg, setConfigMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [envName, setEnvName] = useState("");
  const [envBaseUrl, setEnvBaseUrl] = useState("http://localhost:8100");
  const [envOpenApiUrl, setEnvOpenApiUrl] = useState("");
  const [envHealthPath, setEnvHealthPath] = useState("/health");
  const [envPersona, setEnvPersona] = useState("standard_user");
  const [envFlagsInput, setEnvFlagsInput] = useState("promo_codes=true");
  const [envIsDefault, setEnvIsDefault] = useState(false);
  const [hardening, setHardening] = useState<HardeningStatus | null>(null);
  const [hardeningDlpProfile, setHardeningDlpProfile] = useState<"basic" | "presidio">("basic");
  const [hardeningSqlCipher, setHardeningSqlCipher] = useState(false);
  const [hardeningTtlDays, setHardeningTtlDays] = useState(30);
  const canSaveEnvironment = !!envName.trim() && !!envBaseUrl.trim() && busyAction === null;

  useEffect(() => {
    void loadHardeningStatus();
  }, []);

  async function saveProviderKey() {
    setBusyAction("save-provider");
    setErrorMsg("");
    setConfigMsg("");
    try {
      const data = await apiRequest<{ providers?: ProviderInfo[] }>(`${apiBase}/api/settings/providers`, {
        method: "POST",
        body: JSON.stringify({ provider: providerName, api_key: apiKeyInput }),
      });
      if (data.providers) setProviders(data.providers);
      setApiKeyInput("");
      setConfigMsg(`✓ Encrypted ${providerName} key saved.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to save provider key");
    } finally {
      setBusyAction(null);
    }
  }

  async function testProvider() {
    setBusyAction("test-provider");
    setErrorMsg("");
    setConfigMsg("");
    try {
      const data = await apiRequest<{ provider: string; ok: boolean; mode: string }>(
        `${apiBase}/api/settings/providers/test`,
        {
          method: "POST",
          body: JSON.stringify({ provider: providerName, api_key: apiKeyInput }),
        }
      );
      setConfigMsg(
        `${data.ok ? "✓" : "!"} Connection check (${data.provider}): ${data.ok ? "OK" : "Missing key"} (${data.mode})`
      );
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to test provider");
    } finally {
      setBusyAction(null);
    }
  }

  async function saveIntegration() {
    setBusyAction("save-integration");
    setErrorMsg("");
    setConfigMsg("");
    try {
      const data = await apiRequest<{ integrations?: IntegrationInfo[] }>(`${apiBase}/api/settings/integrations`, {
        method: "POST",
        body: JSON.stringify({ tool: toolName, base_url: toolBaseUrl, username: toolUser, token: toolToken }),
      });
      if (data.integrations) setIntegrations(data.integrations);
      setToolToken("");
      setConfigMsg(`✓ Encrypted ${toolName} credentials saved.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to save integration credentials");
    } finally {
      setBusyAction(null);
    }
  }

  async function saveBreakers() {
    setBusyAction("save-breakers");
    setErrorMsg("");
    setConfigMsg("");
    try {
      const updated = await apiRequest<CircuitBreakers>(`${apiBase}/api/settings/circuit-breakers`, {
        method: "PUT",
        body: JSON.stringify(breakers),
      });
      setBreakers(updated);
      setConfigMsg("✓ Circuit breaker limits updated.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to update circuit breakers");
    } finally {
      setBusyAction(null);
    }
  }

  async function saveEnvironment() {
    if (!envName.trim() || !envBaseUrl.trim()) {
      setConfigMsg("");
      setErrorMsg("Environment name and base URL are required.");
      return;
    }
    const featureFlags: Record<string, boolean> = {};
    const pairs = envFlagsInput
      .split(",")
      .map((p) => p.trim())
      .filter(Boolean);
    for (const pair of pairs) {
      const eqIdx = pair.indexOf("=");
      if (eqIdx <= 0) {
        setConfigMsg("");
        setErrorMsg(`Invalid feature flag '${pair}'. Expected key=true or key=false.`);
        return;
      }
      const k = pair.slice(0, eqIdx).trim();
      const rawVal = pair.slice(eqIdx + 1).trim().toLowerCase();
      if (["true", "1", "yes", "on"].includes(rawVal)) {
        featureFlags[k] = true;
      } else if (["false", "0", "no", "off"].includes(rawVal)) {
        featureFlags[k] = false;
      } else {
        setConfigMsg("");
        setErrorMsg(`Invalid boolean value '${rawVal}' for flag '${k}'. Use true/false, 1/0, yes/no, or on/off.`);
        return;
      }
    }
    setBusyAction("save-env");
    setErrorMsg("");
    setConfigMsg("");
    try {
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
      setConfigMsg(`✓ Environment '${envName.trim()}' saved.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to save environment");
    } finally {
      setBusyAction(null);
    }
  }

  async function setDefaultEnvironment(name: string) {
    setBusyAction(`default-${name}`);
    setErrorMsg("");
    setConfigMsg("");
    try {
      const data = await apiRequest<{ environments?: EnvironmentProfile[] }>(
        `${apiBase}/api/settings/environments/${encodeURIComponent(name)}/default`,
        { method: "POST" }
      );
      if (data.environments) setEnvironments(data.environments);
      setConfigMsg(`✓ '${name}' is now the default environment.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to set default environment");
    } finally {
      setBusyAction(null);
    }
  }

  async function checkEnvironmentHealth(name: string) {
    setBusyAction(`health-${name}`);
    setErrorMsg("");
    setConfigMsg("");
    try {
      const data = await apiRequest<{ name: string; ok: boolean; url: string; status_code?: number; error?: string }>(
        `${apiBase}/api/settings/environments/${encodeURIComponent(name)}/health`,
        { method: "POST" }
      );
      if (data.ok) {
        setConfigMsg(`✓ Health check (${data.name}): OK (${data.status_code ?? 200}) at ${data.url}`);
      } else {
        setErrorMsg(`Health check (${data.name}) failed at ${data.url}: ${data.error || `HTTP ${data.status_code}`}`);
      }
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to check environment health");
    } finally {
      setBusyAction(null);
    }
  }

  async function deleteEnvironment(name: string) {
    setBusyAction(`del-${name}`);
    setErrorMsg("");
    setConfigMsg("");
    try {
      const data = await apiRequest<{ environments?: EnvironmentProfile[] }>(
        `${apiBase}/api/settings/environments/${encodeURIComponent(name)}`,
        { method: "DELETE" }
      );
      if (data.environments) setEnvironments(data.environments);
      setConfigMsg(`✓ Deleted environment '${name}'.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to delete environment");
    } finally {
      setBusyAction(null);
    }
  }

  async function loadHardeningStatus() {
    try {
      const data = await apiRequest<HardeningStatus>(`${apiBase}/api/settings/hardening`);
      setHardening(data);
      setHardeningSqlCipher(data.config.sqlcipher_profile_enabled);
      setHardeningDlpProfile(data.config.dlp_profile);
      setHardeningTtlDays(data.config.retention_ttl_days);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to load hardening status");
    }
  }

  async function saveHardening() {
    setBusyAction("save-hardening");
    setErrorMsg("");
    setConfigMsg("");
    try {
      const data = await apiRequest<HardeningStatus>(`${apiBase}/api/settings/hardening`, {
        method: "PUT",
        body: JSON.stringify({
          sqlcipher_profile_enabled: hardeningSqlCipher,
          dlp_profile: hardeningDlpProfile,
          retention_ttl_days: hardeningTtlDays,
        }),
      });
      setHardening(data);
      setConfigMsg("✓ Security/Ops hardening profile updated.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to update hardening profile");
    } finally {
      setBusyAction(null);
    }
  }

  async function runRetentionPrune() {
    setBusyAction("prune-retention");
    setErrorMsg("");
    setConfigMsg("");
    try {
      const data = await apiRequest<{ deleted_dirs: string[]; reclaimed_bytes: number }>(`${apiBase}/api/admin/retention/enforce`, {
        method: "POST",
        body: JSON.stringify({ ttl_days: hardeningTtlDays }),
      });
      setConfigMsg(`✓ Retention prune complete. Deleted ${data.deleted_dirs.length} directories and reclaimed ${data.reclaimed_bytes} bytes.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to enforce retention");
    } finally {
      setBusyAction(null);
    }
  }

  return (
    <>
      <header style={{ marginBottom: 20 }}>
        <h1 style={{ margin: 0, fontSize: 24 }}>Settings & Configurations</h1>
        <p style={{ margin: "4px 0 0", color: "#94a3b8", fontSize: 14 }}>
          AI Providers, Encrypted Tool Credentials, and Circuit Breakers
        </p>
        {onOpenOptimizer && (
          <div style={{ marginTop: 10 }}>
            <button
              onClick={onOpenOptimizer}
              style={{ padding: "8px 12px", borderRadius: 8, background: "#1e293b", color: "#93c5fd", border: "1px solid #334155", fontSize: 12, fontWeight: 600 }}
            >
              Open Optimizer Proposals →
            </button>
          </div>
        )}
      </header>

      {errorMsg && (
        <div role="alert" style={{ ...cardStyle, borderColor: "#ef4444", background: "#261217", padding: "12px 16px" }}>
          <span style={{ color: "#fca5a5", fontSize: 14 }}>✕ {errorMsg}</span>
        </div>
      )}

      {configMsg && (
        <div role="status" aria-live="polite" style={{ ...cardStyle, borderColor: "#0284c7", background: "#0c2238", padding: "12px 16px" }}>
          <span style={{ color: "#38bdf8", fontSize: 14 }}>{configMsg}</span>
        </div>
      )}

      <section style={cardStyle}>
        <h2 style={{ marginTop: 0, fontSize: 18 }}>1. AI Providers & API Keys</h2>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
          <select aria-label="AI Provider" value={providerName} onChange={(e) => setProviderName(e.target.value)} style={inputStyle}>
            <option value="anthropic">Anthropic</option>
            <option value="openai">OpenAI</option>
            <option value="gemini">Google Gemini</option>
            <option value="openrouter">OpenRouter</option>
            <option value="9router">9Router</option>
            <option value="ollama">Ollama (Local, No Key)</option>
          </select>
          <input type="password" aria-label="Provider API Key" placeholder="Paste API key (encrypted at rest)" value={apiKeyInput} onChange={(e) => setApiKeyInput(e.target.value)} style={{ ...inputStyle, flex: 1, minWidth: 200 }} />
          <button
            onClick={testProvider}
            disabled={busyAction !== null}
            aria-busy={busyAction === "test-provider"}
            style={{ padding: "8px 14px", borderRadius: 6, background: "#334155", color: "#fff", border: "none" }}
          >
            {busyAction === "test-provider" ? "Testing..." : "Test"}
          </button>
          <button
            onClick={saveProviderKey}
            disabled={busyAction !== null}
            aria-busy={busyAction === "save-provider"}
            style={{ padding: "8px 14px", borderRadius: 6, background: "#2563eb", color: "#fff", border: "none" }}
          >
            {busyAction === "save-provider" ? "Saving..." : "Save Key"}
          </button>
        </div>
        <div style={{ fontSize: 12, color: "#94a3b8", display: "flex", flexWrap: "wrap", gap: 12 }}>
          {providers.map((p) => (
            <span key={p.provider}>
              {p.configured ? "✓" : "•"} {p.provider}: {p.configured ? p.masked_key || "local" : "not set"}
            </span>
          ))}
        </div>
      </section>

      <section style={cardStyle}>
        <h2 style={{ marginTop: 0, fontSize: 18 }}>2. Tool Integrations (Jira, Confluence, TestRail, GitHub, etc.)</h2>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
          <select aria-label="Integration Tool" value={toolName} onChange={(e) => setToolName(e.target.value)} style={inputStyle}>
            <option value="jira">Jira</option>
            <option value="confluence">Confluence</option>
            <option value="testrail">TestRail</option>
            <option value="xray">Xray</option>
            <option value="zephyr">Zephyr Scale</option>
            <option value="github">GitHub</option>
            <option value="gitlab">GitLab</option>
            <option value="azure_devops">Azure DevOps</option>
            <option value="linear">Linear</option>
            <option value="slack">Slack</option>
          </select>
          <input aria-label="Base URL" placeholder="Base URL (optional)" value={toolBaseUrl} onChange={(e) => setToolBaseUrl(e.target.value)} style={{ ...inputStyle, flex: 1, minWidth: 160 }} />
          <input aria-label="Email or Username" placeholder="Email / User" value={toolUser} onChange={(e) => setToolUser(e.target.value)} style={{ ...inputStyle, flex: 1, minWidth: 140 }} />
          <input type="password" aria-label="API Token" placeholder="API Token / PAT" value={toolToken} onChange={(e) => setToolToken(e.target.value)} style={{ ...inputStyle, flex: 1, minWidth: 160 }} />
          <button
            onClick={saveIntegration}
            disabled={busyAction !== null}
            aria-busy={busyAction === "save-integration"}
            style={{ padding: "8px 14px", borderRadius: 6, background: "#2563eb", color: "#fff", border: "none" }}
          >
            {busyAction === "save-integration" ? "Saving..." : "Save Tool"}
          </button>
        </div>
        <div style={{ fontSize: 12, color: "#94a3b8", display: "flex", flexWrap: "wrap", gap: 12 }}>
          {integrations.filter((i) => i.configured).map((i) => (
            <span key={i.tool}>✓ {i.tool}: {i.masked_token}</span>
          ))}
        </div>
      </section>

      <section style={cardStyle}>
        <h2 style={{ marginTop: 0, fontSize: 18 }}>3. Circuit Breakers</h2>
        <div className="grid-three">
          <label style={{ fontSize: 13 }}>
            Max Cost / Run ($)
            <input type="number" step="0.25" value={breakers.max_cost_usd_per_run} onChange={(e) => setBreakers({ ...breakers, max_cost_usd_per_run: Number(e.target.value) })} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
          </label>
          <label style={{ fontSize: 13 }}>
            Max Tokens / Run
            <input type="number" step="1000" value={breakers.max_tokens_per_run} onChange={(e) => setBreakers({ ...breakers, max_tokens_per_run: Number(e.target.value) })} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
          </label>
          <label style={{ fontSize: 13 }}>
            Max Self-Heal Retries
            <input type="number" min="0" max="5" value={breakers.max_heal_attempts} onChange={(e) => setBreakers({ ...breakers, max_heal_attempts: Number(e.target.value) })} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
          </label>
        </div>
        <button
          onClick={saveBreakers}
          disabled={busyAction !== null}
          aria-busy={busyAction === "save-breakers"}
          style={{ marginTop: 14, padding: "8px 16px", borderRadius: 6, background: "#2563eb", color: "#fff", border: "none" }}
        >
          {busyAction === "save-breakers" ? "Saving..." : "Save Circuit Breakers"}
        </button>
      </section>

      <section style={cardStyle}>
        <h2 style={{ marginTop: 0, fontSize: 18 }}>4. Target Environments</h2>
        <p style={{ marginTop: 0, color: "#94a3b8", fontSize: 13 }}>
          Pick one default environment used in the run wizard. Health checks verify endpoint readiness before execution.
        </p>
        <div className="grid-three" style={{ marginBottom: 12 }}>
          <label style={{ fontSize: 13 }}>
            Environment Name *
            <input aria-label="Environment Name" placeholder="e.g. local-sandbox, staging-app" value={envName} onChange={(e) => setEnvName(e.target.value)} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
          </label>
          <label style={{ fontSize: 13 }}>
            Base URL *
            <input aria-label="Environment Base URL" placeholder="Allowlisted URL (e.g. http://localhost:8100)" value={envBaseUrl} onChange={(e) => setEnvBaseUrl(e.target.value)} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
          </label>
          <label style={{ fontSize: 13 }}>
            OpenAPI URL (optional)
            <input aria-label="OpenAPI URL" placeholder="e.g. http://localhost:8100/openapi.json" value={envOpenApiUrl} onChange={(e) => setEnvOpenApiUrl(e.target.value)} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
          </label>
          <label style={{ fontSize: 13 }}>
            Health Path
            <input aria-label="Health Path" placeholder="/health" value={envHealthPath} onChange={(e) => setEnvHealthPath(e.target.value)} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
          </label>
          <label style={{ fontSize: 13 }}>
            Auth Persona
            <input aria-label="Auth Persona" placeholder="standard_user" value={envPersona} onChange={(e) => setEnvPersona(e.target.value)} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
          </label>
          <label style={{ fontSize: 13 }}>
            Feature Flags
            <input aria-label="Feature Flags" placeholder="k=true,k2=false" value={envFlagsInput} onChange={(e) => setEnvFlagsInput(e.target.value)} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
          </label>
        </div>
        <div style={{ color: "#94a3b8", fontSize: 12, marginTop: -4, marginBottom: 12 }}>
          Boolean values accepted: true/false, 1/0, yes/no, on/off.
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 16, marginBottom: 14, flexWrap: "wrap" }}>
          <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
            <input type="checkbox" checked={envIsDefault} onChange={(e) => setEnvIsDefault(e.target.checked)} />
            Set as default environment
          </label>
          <button
            onClick={saveEnvironment}
            disabled={!canSaveEnvironment}
            aria-busy={busyAction === "save-env"}
            style={{ padding: "8px 16px", borderRadius: 6, background: "#2563eb", color: "#fff", border: "none" }}
          >
            {busyAction === "save-env" ? "Saving..." : "Save Environment"}
          </button>
        </div>
        <div style={{ display: "grid", gap: 8 }}>
          {environments.map((env) => (
            <div key={env.name} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, padding: "10px 12px", background: "#0b1020", border: "1px solid #1e293b", borderRadius: 8, fontSize: 13 }}>
              <div>
                <strong>{env.name}</strong> {env.is_default && <span style={{ color: "#38bdf8", fontSize: 11 }}>(default)</span>}
                <div style={{ color: "#94a3b8", fontSize: 12 }}>
                  {env.base_url} • persona: {env.auth_persona} • health: {env.health_path}
                </div>
                <div style={{ color: "#64748b", fontSize: 11 }}>
                  flags: {Object.keys(env.feature_flags || {}).length}
                  {env.openapi_url ? ` • openapi: ${env.openapi_url}` : ""}
                </div>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                {!env.is_default && (
                  <button
                    onClick={() => void setDefaultEnvironment(env.name)}
                    disabled={busyAction !== null}
                    aria-busy={busyAction === `default-${env.name}`}
                    style={{ padding: "6px 10px", borderRadius: 6, background: "#1e3a8a", color: "#bfdbfe", border: "none", fontSize: 12 }}
                  >
                    {busyAction === `default-${env.name}` ? "Updating..." : "Set Default"}
                  </button>
                )}
                <button
                  onClick={() => void checkEnvironmentHealth(env.name)}
                  disabled={busyAction !== null}
                  aria-busy={busyAction === `health-${env.name}`}
                  style={{ padding: "6px 10px", borderRadius: 6, background: "#334155", color: "#fff", border: "none", fontSize: 12 }}
                >
                  {busyAction === `health-${env.name}` ? "Checking..." : "Pre-Flight Health"}
                </button>
                {!env.is_default && (
                  <button
                    onClick={() => void deleteEnvironment(env.name)}
                    disabled={busyAction !== null}
                    style={{ padding: "6px 10px", borderRadius: 6, background: "#7f1d1d", color: "#fecaca", border: "none", fontSize: 12 }}
                  >
                    Delete
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>

      <section style={cardStyle}>
        <h2 style={{ marginTop: 0, fontSize: 18 }}>5. Security &amp; Ops Hardening</h2>
        <p style={{ marginTop: 0, color: "#94a3b8", fontSize: 13 }}>
          SQLCipher at-rest profile, Presidio DLP analyzer profile, and artifact retention prune controls.
        </p>
        <div className="grid-three" style={{ marginBottom: 12 }}>
          <label style={{ fontSize: 13 }}>
            DLP Profile
            <select aria-label="DLP Profile" value={hardeningDlpProfile} onChange={(e) => setHardeningDlpProfile(e.target.value as "basic" | "presidio")} style={{ ...inputStyle, width: "100%", marginTop: 4 }}>
              <option value="basic">basic (regex redaction)</option>
              <option value="presidio">presidio (analyzer engine)</option>
            </select>
          </label>
          <label style={{ fontSize: 13 }}>
            Retention TTL (days)
            <input type="number" min={1} max={3650} value={hardeningTtlDays} onChange={(e) => setHardeningTtlDays(Number(e.target.value))} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
          </label>
          <label style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 24, fontSize: 13 }}>
            <input type="checkbox" checked={hardeningSqlCipher} onChange={(e) => setHardeningSqlCipher(e.target.checked)} />
            Enable SQLCipher DB profile
          </label>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 10 }}>
          <button onClick={saveHardening} disabled={busyAction !== null} aria-busy={busyAction === "save-hardening"} style={{ padding: "8px 14px", borderRadius: 6, background: "#2563eb", color: "#fff", border: "none" }}>
            {busyAction === "save-hardening" ? "Saving..." : "Save Hardening Profile"}
          </button>
          <button onClick={runRetentionPrune} disabled={busyAction !== null} aria-busy={busyAction === "prune-retention"} style={{ padding: "8px 14px", borderRadius: 6, background: "#334155", color: "#fff", border: "none" }}>
            {busyAction === "prune-retention" ? "Pruning..." : "Run Retention Prune"}
          </button>
        </div>
        {hardening && (
          <div style={{ fontSize: 12, color: "#94a3b8", display: "grid", gap: 4 }}>
            <span>SQLCipher runtime: {hardening.sqlcipher_runtime_available ? "available" : "not installed"} • key: {hardening.sqlcipher_key_configured ? "configured" : "missing"}</span>
            <span>SQLCipher profile active: {hardening.sqlcipher_profile_active ? "yes" : "no"}</span>
            <span>Presidio runtime: {hardening.presidio_runtime_available ? "available" : "not installed"}</span>
          </div>
        )}
      </section>

      <CodeGraphInspectorPanel apiBase={apiBase} variant="classic" title="6. Code DAG Navigator (Graphify-first)" />
    </>
  );
}
