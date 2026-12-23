"use client";
import React, { useState } from "react";
import { ApiError, apiRequest } from "./apiClient";
import {
  CampaignDefinitionItem,
  CampaignRunItem,
  EnvironmentProfile,
  JiraIssue,
  cardStyle,
  inputStyle,
} from "./types";

export function CampaignsView({
  apiBase,
  campaigns,
  issues,
  environments,
  onRefresh,
  loading = false,
  errorMsg,
}: {
  apiBase: string;
  campaigns: CampaignDefinitionItem[];
  issues: JiraIssue[];
  environments: EnvironmentProfile[];
  onRefresh: () => Promise<void> | void;
  loading?: boolean;
  errorMsg?: string;
}) {
  const [name, setName] = useState("Sprint Regression");
  const [campaignType, setCampaignType] = useState<"sprint_end" | "release_end" | "ad_hoc">("sprint_end");
  const [riskScope, setRiskScope] = useState<"P0-only" | "P0+P1" | "full">("P0+P1");
  const [envName, setEnvName] = useState(environments[0]?.name || "local-sandbox");
  const [campaignOwner, setCampaignOwner] = useState("qa-lead");
  const [selectedSprintId, setSelectedSprintId] = useState<string>("");
  const [selectedKeys, setSelectedKeys] = useState<string[]>(issues[0]?.key ? [issues[0].key] : ["SHOP-101"]);
  const [activeCampaignId, setActiveCampaignId] = useState<string>(campaigns[0]?.id || "");
  const [runs, setRuns] = useState<CampaignRunItem[]>([]);
  const [exportedPkg, setExportedPkg] = useState<string>("");
  const [importJson, setImportJson] = useState('[{"ac_id":"SHOP-101-AC-1","status":"passed"}]');
  const [tmProvider, setTmProvider] = useState<"testrail" | "xray" | "reportportal">("testrail");
  const [overrideReason, setOverrideReason] = useState("");
  const [overrideVerdict, setOverrideVerdict] = useState<"go" | "conditional" | "no-go">("conditional");
  const [busy, setBusy] = useState(false);
  const [localError, setLocalError] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  const activeCamp = campaigns.find((c) => c.id === activeCampaignId) || campaigns[0];
  const sprintOptions = Array.from(
    new Map(
      issues
        .filter((i) => i.sprint_id && i.sprint_name)
        .map((i) => [i.sprint_id as string, { id: i.sprint_id as string, name: i.sprint_name as string, state: i.sprint_state || "" }])
    ).values()
  );

  function loadFromSprint(sprintId: string) {
    setSelectedSprintId(sprintId);
    if (!sprintId) return;
    const keys = issues.filter((i) => i.sprint_id === sprintId).map((i) => i.key);
    if (keys.length > 0) setSelectedKeys(keys);
    const sp = sprintOptions.find((s) => s.id === sprintId);
    if (sp) setName(`${sp.name} Regression`);
  }

  function toggleKey(key: string) {
    setSelectedKeys((prev) => (prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]));
  }

  async function loadRuns(campId: string) {
    setActiveCampaignId(campId);
    const list = await apiRequest<CampaignRunItem[]>(`${apiBase}/api/campaigns/${campId}/runs`);
    setRuns(list);
  }

  async function createCampaign() {
    setBusy(true);
    setLocalError("");
    setStatusMsg("");
    try {
      const selectedSprint = sprintOptions.find((s) => s.id === selectedSprintId);
      const created = await apiRequest<CampaignDefinitionItem>(`${apiBase}/api/campaigns`, {
        method: "POST",
        body: JSON.stringify({
          name,
          campaign_type: campaignType,
          story_keys: selectedKeys,
          risk_scope: riskScope,
          env_name: envName,
          sprint_id: selectedSprint?.id || null,
          sprint_name: selectedSprint?.name || null,
          campaign_owner: campaignOwner,
        }),
      });
      setActiveCampaignId(created.id);
      setStatusMsg(`✓ Created campaign "${created.name}"`);
      await onRefresh();
    } catch (err) {
      setLocalError(err instanceof ApiError ? err.message : "Failed to create campaign");
    } finally {
      setBusy(false);
    }
  }

  async function runNow(campId: string) {
    setBusy(true);
    setLocalError("");
    try {
      const run = await apiRequest<CampaignRunItem>(`${apiBase}/api/campaigns/${campId}/run`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setStatusMsg(`✓ Campaign run ${run.id} completed (${run.verdict.toUpperCase()})`);
      await loadRuns(campId);
      await onRefresh();
    } catch (err) {
      setLocalError(err instanceof ApiError ? err.message : "Failed to run campaign");
    } finally {
      setBusy(false);
    }
  }

  async function exportPackage(campId: string) {
    setBusy(true);
    setLocalError("");
    try {
      const pkg = await apiRequest<Record<string, unknown>>(`${apiBase}/api/campaigns/${campId}/export`);
      setExportedPkg(JSON.stringify(pkg, null, 2));
      setStatusMsg("✓ Exported manual run package");
    } catch (err) {
      setLocalError(err instanceof ApiError ? err.message : "Failed to export campaign package");
    } finally {
      setBusy(false);
    }
  }

  async function importResults(campId: string) {
    setBusy(true);
    setLocalError("");
    try {
      const parsed = JSON.parse(importJson);
      const run = await apiRequest<CampaignRunItem>(`${apiBase}/api/campaigns/${campId}/import-results`, {
        method: "POST",
        body: JSON.stringify({ results: parsed, tm_provider: tmProvider }),
      });
      setStatusMsg(`✓ Imported results (${run.verdict.toUpperCase()}) and synced to ${tmProvider}`);
      await loadRuns(campId);
      await onRefresh();
    } catch (err) {
      setLocalError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : "Import failed");
    } finally {
      setBusy(false);
    }
  }

  async function overrideRun(campId: string, runId: string) {
    if (!overrideReason.trim()) {
      setLocalError("Enter an override reason before overriding verdict.");
      return;
    }
    setBusy(true);
    setLocalError("");
    try {
      await apiRequest(`${apiBase}/api/campaigns/${campId}/runs/${runId}/override`, {
        method: "POST",
        body: JSON.stringify({ verdict: overrideVerdict, reason: overrideReason.trim() }),
      });
      setOverrideReason("");
      setStatusMsg(`✓ Verdict overridden to ${overrideVerdict.toUpperCase()}`);
      await loadRuns(campId);
      await onRefresh();
    } catch (err) {
      setLocalError(err instanceof ApiError ? err.message : "Failed to override verdict");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 20 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 24 }}>Regression Campaigns &amp; CI Control Plane</h1>
          <p style={{ margin: "4px 0 0", color: "var(--text-muted)", fontSize: 14 }}>
            Multi-story sprint/release campaigns, risk-tier scoping, manual export/import, CI ingestion, and release-gate overrides
          </p>
        </div>
        <button
          onClick={() => void onRefresh()}
          disabled={loading || busy}
          style={{ padding: "8px 14px", borderRadius: 8, background: "#1e293b", color: "#e2e8f0", border: "1px solid #334155", fontWeight: 600 }}
        >
          Refresh Campaigns
        </button>
      </header>

      {(errorMsg || localError) && (
        <div role="alert" style={{ ...cardStyle, borderColor: "#ef4444", background: "#261217", padding: "12px 16px" }}>
          <span style={{ color: "#fca5a5", fontSize: 14 }}>✕ {localError || errorMsg}</span>
        </div>
      )}
      {statusMsg && (
        <div role="status" style={{ ...cardStyle, borderColor: "#22c55e", background: "#052e16", padding: "10px 16px" }}>
          <span style={{ color: "#86efac", fontSize: 13 }}>{statusMsg}</span>
        </div>
      )}

      <section style={cardStyle}>
        <h2 style={{ marginTop: 0, fontSize: 17 }}>Create Regression Campaign</h2>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center", marginBottom: 10 }}>
          <input
            aria-label="Campaign Name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            style={{ ...inputStyle, minWidth: 200 }}
          />
          <select aria-label="Campaign Type" value={campaignType} onChange={(e) => setCampaignType(e.target.value as "sprint_end" | "release_end" | "ad_hoc")} style={inputStyle}>
            <option value="sprint_end">Sprint-End</option>
            <option value="release_end">Release-End</option>
            <option value="ad_hoc">Ad-Hoc</option>
          </select>
          <select aria-label="Risk Scope" value={riskScope} onChange={(e) => setRiskScope(e.target.value as "P0-only" | "P0+P1" | "full")} style={inputStyle}>
            <option value="P0-only">P0-only</option>
            <option value="P0+P1">P0+P1</option>
            <option value="full">Full (P0+P1+P2)</option>
          </select>
          <select aria-label="Campaign Environment" value={envName} onChange={(e) => setEnvName(e.target.value)} style={inputStyle}>
            {environments.map((env) => (
              <option key={env.name} value={env.name}>{env.name}</option>
            ))}
          </select>
          <select aria-label="Load from Sprint" value={selectedSprintId} onChange={(e) => loadFromSprint(e.target.value)} style={inputStyle}>
            <option value="">Load from Sprint...</option>
            {sprintOptions.map((sp) => (
              <option key={sp.id} value={sp.id}>{sp.name} ({sp.state})</option>
            ))}
          </select>
          <input
            aria-label="Campaign Owner"
            placeholder="Campaign Owner"
            value={campaignOwner}
            onChange={(e) => setCampaignOwner(e.target.value)}
            style={{ ...inputStyle, width: 130 }}
          />
          <button
            onClick={() => void createCampaign()}
            disabled={busy || selectedKeys.length === 0}
            style={{ padding: "8px 14px", borderRadius: 8, background: "#2563eb", color: "#fff", border: "none", fontWeight: 600 }}
          >
            Create Campaign
          </button>
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", fontSize: 12 }}>
          {issues.map((iss) => (
            <label key={iss.key} style={{ display: "flex", alignItems: "center", gap: 4, background: "#0b1020", padding: "4px 8px", borderRadius: 6, border: "1px solid #1e293b" }}>
              <input type="checkbox" checked={selectedKeys.includes(iss.key)} onChange={() => toggleKey(iss.key)} />
              <span>{iss.key}</span>
              <span style={{ color: "var(--text-muted)", fontSize: 10 }}>({iss.assignee || "Unassigned"})</span>
            </label>
          ))}
        </div>
      </section>

      <div className="grid-two">
        <section style={cardStyle}>
          <h2 style={{ marginTop: 0, fontSize: 17 }}>Campaign Definitions ({campaigns.length})</h2>
          {campaigns.length === 0 ? (
            <p style={{ color: "var(--text-muted)", fontSize: 13 }}>No campaigns created yet.</p>
          ) : (
            <div style={{ display: "grid", gap: 8 }}>
              {campaigns.map((c) => (
                <div key={c.id} style={{ padding: 10, borderRadius: 8, background: "#0b1020", border: activeCamp?.id === c.id ? "1px solid #38bdf8" : "1px solid #1e293b" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                    <strong>{c.name} ({c.campaign_type})</strong>
                    <span style={{ fontSize: 12, color: "#38bdf8" }}>{c.risk_scope}</span>
                  </div>
                  <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 4 }}>
                    Stories: {c.story_keys.join(", ")} • Env: {c.env_name}
                  </div>
                  {c.latest_run && (
                    <div style={{ fontSize: 12, color: "#cbd5e1", marginTop: 4 }}>
                      Latest: <strong>{c.latest_run.verdict.toUpperCase()}</strong> ({c.latest_run.summary.pass_rate_pct ?? 100}% pass, Δ {c.latest_run.summary.trend_delta_pct ?? 0}%)
                    </div>
                  )}
                  <div style={{ display: "flex", gap: 6, marginTop: 8, flexWrap: "wrap" }}>
                    <button onClick={() => void runNow(c.id)} disabled={busy} style={{ padding: "5px 10px", borderRadius: 6, background: "#22c55e", color: "#052e16", border: "none", fontWeight: 700, fontSize: 12 }}>
                      Run Now
                    </button>
                    <button onClick={() => void loadRuns(c.id)} disabled={busy} style={{ padding: "5px 10px", borderRadius: 6, background: "#1e293b", color: "#e2e8f0", border: "1px solid #334155", fontSize: 12 }}>
                      View Runs
                    </button>
                    <button onClick={() => void exportPackage(c.id)} disabled={busy} style={{ padding: "5px 10px", borderRadius: 6, background: "#1e293b", color: "#e2e8f0", border: "1px solid #334155", fontSize: 12 }}>
                      Export Package
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section style={cardStyle}>
          <h2 style={{ marginTop: 0, fontSize: 17 }}>Run Timeline, Import &amp; Verdict Override</h2>
          {activeCamp && (
            <div style={{ marginBottom: 12, padding: 10, borderRadius: 8, background: "#0b1020", border: "1px solid #1e293b" }}>
              <div style={{ fontSize: 12, color: "#94a3b8", marginBottom: 6 }}>Import Manual Results ({activeCamp.name})</div>
              <textarea
                aria-label="Import results JSON"
                value={importJson}
                onChange={(e) => setImportJson(e.target.value)}
                rows={2}
                style={{ ...inputStyle, width: "100%", fontFamily: "monospace", fontSize: 11, marginBottom: 6 }}
              />
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <select aria-label="TM Provider" value={tmProvider} onChange={(e) => setTmProvider(e.target.value as "testrail" | "xray" | "reportportal")} style={inputStyle}>
                  <option value="testrail">TestRail</option>
                  <option value="xray">Xray</option>
                  <option value="reportportal">ReportPortal</option>
                </select>
                <button onClick={() => void importResults(activeCamp.id)} disabled={busy} style={{ padding: "6px 12px", borderRadius: 6, background: "#2563eb", color: "#fff", border: "none", fontSize: 12, fontWeight: 600 }}>
                  Import &amp; Sync TM
                </button>
              </div>
            </div>
          )}

          {runs.map((r) => (
            <div key={r.id} style={{ padding: 10, borderRadius: 8, background: "#0b1020", border: "1px solid #1e293b", marginBottom: 8, fontSize: 12 }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                <strong>{r.id} ({r.source})</strong>
                <span style={{ color: r.verdict === "go" ? "#4ade80" : r.verdict === "conditional" ? "#facc15" : "#f87171", fontWeight: 700 }}>
                  {r.verdict.toUpperCase()}
                </span>
              </div>
              <div style={{ color: "#94a3b8", marginTop: 4 }}>
                Pass: {r.summary.pass_rate_pct ?? 100}% • Flaky: {r.summary.flaky_tests ?? 0} • Blocked INVEST: {r.summary.blocked_invest ?? 0} • Δ: {r.summary.trend_delta_pct ?? 0}%
              </div>
              {r.override_reason && (
                <div style={{ color: "#fde68a", marginTop: 4 }}>
                  Override by {r.override_actor}: {r.override_reason}
                </div>
              )}
              {activeCamp && (
                <div style={{ display: "flex", gap: 6, marginTop: 6, flexWrap: "wrap" }}>
                  <select value={overrideVerdict} onChange={(e) => setOverrideVerdict(e.target.value as "go" | "conditional" | "no-go")} style={{ ...inputStyle, fontSize: 11, padding: "4px 6px" }}>
                    <option value="go">go</option>
                    <option value="conditional">conditional</option>
                    <option value="no-go">no-go</option>
                  </select>
                  <input
                    placeholder="Override reason"
                    value={overrideReason}
                    onChange={(e) => setOverrideReason(e.target.value)}
                    style={{ ...inputStyle, flex: 1, fontSize: 11, padding: "4px 6px" }}
                  />
                  <button onClick={() => void overrideRun(activeCamp.id, r.id)} disabled={busy} style={{ padding: "4px 8px", borderRadius: 6, background: "#422006", color: "#fde68a", border: "1px solid #92400e", fontSize: 11 }}>
                    Override
                  </button>
                </div>
              )}
            </div>
          ))}

          {exportedPkg && (
            <pre style={{ marginTop: 10, padding: 10, background: "#0b1020", border: "1px solid #334155", borderRadius: 8, fontSize: 11, maxHeight: 180, overflow: "auto", color: "#cbd5e1" }}>
              {exportedPkg}
            </pre>
          )}
        </section>
      </div>
    </>
  );
}
