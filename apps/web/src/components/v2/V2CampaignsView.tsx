"use client";
import React, { useState } from "react";
import { apiRequest } from "../apiClient";
import { CampaignDefinitionItem, EnvironmentProfile, JiraIssue } from "../types";

export function V2CampaignsView({
  apiBase,
  campaigns,
  totalCampaignCount,
  groupRepeated,
  onToggleGroupRepeated,
  issues,
  environments,
  loading,
  errorMsg,
  onRefresh,
}: {
  apiBase: string;
  campaigns: CampaignDefinitionItem[];
  totalCampaignCount: number;
  groupRepeated: boolean;
  onToggleGroupRepeated: () => void;
  issues: JiraIssue[];
  environments: EnvironmentProfile[];
  loading: boolean;
  errorMsg?: string;
  onRefresh: () => void;
}) {
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("Sprint Regression Campaign");
  const [envName, setEnvName] = useState(environments[0]?.name || "local-sandbox");
  const [riskScope, setRiskScope] = useState<"P0-only" | "P0+P1" | "full">("P0+P1");
  const [campaignOwner, setCampaignOwner] = useState("qa-lead");
  const [selectedSprintId, setSelectedSprintId] = useState("");
  const [selectedStoryKeys, setSelectedStoryKeys] = useState<string[]>(issues[0]?.key ? [issues[0].key] : []);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState("");
  const [localError, setLocalError] = useState("");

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
    if (keys.length > 0) setSelectedStoryKeys(keys);
    const sprint = sprintOptions.find((s) => s.id === sprintId);
    if (sprint) setName(`${sprint.name} Regression`);
  }

  function toggleStoryKey(key: string) {
    setSelectedStoryKeys((prev) => (prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]));
  }

  async function createCampaign() {
    if (selectedStoryKeys.length === 0) {
      setLocalError("Select at least one story for the campaign.");
      return;
    }
    setBusyId("create");
    setStatusMsg("");
    setLocalError("");
    try {
      const selectedSprint = sprintOptions.find((s) => s.id === selectedSprintId);
      await apiRequest(`${apiBase}/api/campaigns`, {
        method: "POST",
        body: JSON.stringify({
          name: name.trim() || "Regression Campaign",
          campaign_type: "sprint_end",
          story_keys: selectedStoryKeys,
          risk_scope: riskScope,
          env_name: envName,
          sprint_id: selectedSprint?.id || null,
          sprint_name: selectedSprint?.name || null,
          campaign_owner: campaignOwner.trim() || "qa-lead",
        }),
      });
      setShowCreate(false);
      setStatusMsg("Campaign created.");
      onRefresh();
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : "Failed to create campaign.");
    } finally {
      setBusyId(null);
    }
  }

  async function runCampaign(id: string) {
    setBusyId(id);
    setStatusMsg("");
    setLocalError("");
    try {
      await apiRequest(`${apiBase}/api/campaigns/${id}/run`, {
        method: "POST",
        body: JSON.stringify({ actor_id: "v2-ui" }),
      });
      setStatusMsg(`Campaign ${id} executed.`);
      onRefresh();
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : "Failed to run campaign.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>Campaign Planner</h1>
          <div className="v2-muted">Regression Campaigns &amp; CI Control Plane — sprint-end and release-end suites</div>
        </div>
        <div className="v2-actions">
          <button type="button" className="v2-btn" onClick={onToggleGroupRepeated}>
            {groupRepeated
              ? `Grouped (${campaigns.length}/${totalCampaignCount})`
              : `All (${totalCampaignCount})`}
          </button>
          <button type="button" className="v2-btn" onClick={onRefresh} disabled={loading}>
            Refresh
          </button>
          <button type="button" className="v2-btn primary" onClick={() => setShowCreate(true)}>
            Create Campaign
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="v2-card" role="alert" style={{ marginBottom: 14, borderColor: "#fecaca", background: "#fef2f2" }}>
          <span style={{ color: "var(--v2-danger)", fontSize: 13 }}>{errorMsg}</span>
        </div>
      )}
      {localError && (
        <div className="v2-card" role="alert" style={{ marginBottom: 14, borderColor: "#fecaca", background: "#fef2f2" }}>
          <span style={{ color: "var(--v2-danger)", fontSize: 13 }}>{localError}</span>
        </div>
      )}

      {statusMsg && (
        <div className="v2-card" style={{ marginBottom: 14, borderColor: "#b7ead2", background: "#edfbf4" }}>
          <span style={{ color: "var(--v2-success)", fontSize: 13 }}>✓ {statusMsg}</span>
        </div>
      )}

      <div className="v2-grid-2">
        <div className="v2-card">
          <h3 className="v2-section-title">Campaign Definitions ({campaigns.length})</h3>
          {campaigns.length === 0 ? (
            <p className="v2-muted">No regression campaigns defined yet.</p>
          ) : (
            <table className="v2-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Scope</th>
                  <th>Env</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {campaigns.map((c) => {
                  const verdict = c.latest_run?.verdict;
                  const status = c.latest_run?.status || "scheduled";
                  return (
                    <tr key={c.id}>
                      <td><strong>{c.name}</strong></td>
                      <td>{c.risk_scope} ({c.story_keys.length} stories)</td>
                      <td><code>{c.env_name}</code></td>
                      <td>
                        <span className={`v2-status ${verdict === "go" ? "green" : verdict === "no-go" ? "red" : "blue"}`}>
                          {verdict || status}
                        </span>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="v2-btn sm"
                          disabled={busyId === c.id}
                          onClick={() => void runCampaign(c.id)}
                        >
                          {busyId === c.id ? "Running..." : "Run"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>

        <div className="v2-card">
          <h3 className="v2-section-title">Recent Campaign Runs</h3>
          <ul className="v2-list">
            {campaigns.filter((c) => c.latest_run).slice(0, 6).map((c) => (
              <li key={c.id}>
                <div>
                  <strong>{c.name}</strong>
                  <div className="v2-muted">
                    {c.latest_run?.summary?.passed_tests ?? 0}/{c.latest_run?.summary?.total_tests ?? 0} passed • {c.latest_run?.source}
                  </div>
                </div>
                <span className={`v2-status ${c.latest_run?.verdict === "go" ? "green" : "orange"}`}>
                  {c.latest_run?.verdict}
                </span>
              </li>
            ))}
            {campaigns.filter((c) => c.latest_run).length === 0 && (
              <p className="v2-muted">No campaign runs recorded yet. Click Run on any campaign.</p>
            )}
          </ul>
        </div>
      </div>

      {showCreate && (
        <div className="v2-modal-backdrop" role="dialog" aria-modal="true">
          <div className="v2-modal">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <h3 className="v2-section-title" style={{ margin: 0 }}>Create Regression Campaign</h3>
              <button type="button" className="v2-btn sm" onClick={() => setShowCreate(false)}>Close</button>
            </div>
            <div style={{ display: "grid", gap: 10 }}>
              <input className="v2-input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Campaign name" />
              <select className="v2-input" value={riskScope} onChange={(e) => setRiskScope(e.target.value as "P0-only" | "P0+P1" | "full")}>
                <option value="P0-only">P0-only</option>
                <option value="P0+P1">P0+P1</option>
                <option value="full">Full Suite</option>
              </select>
              <select className="v2-input" value={envName} onChange={(e) => setEnvName(e.target.value)}>
                {environments.map((env) => (
                  <option key={env.name} value={env.name}>{env.name}</option>
                ))}
              </select>
              <select className="v2-input" value={selectedSprintId} onChange={(e) => loadFromSprint(e.target.value)}>
                <option value="">Load stories from sprint...</option>
                {sprintOptions.map((sp) => (
                  <option key={sp.id} value={sp.id}>{sp.name} ({sp.state})</option>
                ))}
              </select>
              <input className="v2-input" value={campaignOwner} onChange={(e) => setCampaignOwner(e.target.value)} placeholder="Campaign owner" />
              <div className="v2-card" style={{ padding: 10, maxHeight: 180, overflowY: "auto" }}>
                <div className="v2-muted" style={{ marginBottom: 8 }}>
                  Stories in campaign ({selectedStoryKeys.length})
                </div>
                <div style={{ display: "grid", gap: 6 }}>
                  {issues.map((issue) => (
                    <label key={issue.key} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12 }}>
                      <input
                        type="checkbox"
                        checked={selectedStoryKeys.includes(issue.key)}
                        onChange={() => toggleStoryKey(issue.key)}
                      />
                      <strong>{issue.key}</strong>
                      <span className="v2-muted">{issue.summary}</span>
                    </label>
                  ))}
                </div>
              </div>
              <div className="v2-actions" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="v2-btn primary" disabled={busyId === "create" || selectedStoryKeys.length === 0} onClick={() => void createCampaign()}>
                  {busyId === "create" ? "Creating..." : "Create Campaign"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
