"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, apiRequest } from "../components/apiClient";
import { CampaignsView } from "../components/CampaignsView";
import { ConfigsView } from "../components/ConfigsView";
import { DashboardView } from "../components/DashboardView";
import { NfrView } from "../components/NfrView";
import { OptimizerView } from "../components/OptimizerView";
import { ReleaseView } from "../components/ReleaseView";
import { RequirementsView } from "../components/RequirementsView";
import { SwarmLabView } from "../components/SwarmLabView";
import { TdmFixture, TdmPersona, TestDataView } from "../components/TestDataView";
import { TraceabilityView } from "../components/TraceabilityView";
import { useQaBootstrapLoader } from "../components/hooks/useQaBootstrapLoader";
import {
  CampaignDefinitionItem,
  CircuitBreakers,
  DashboardData,
  DefectDraftItem,
  DefectLoggedItem,
  DefectQueueItem,
  EnvironmentProfile,
  IntegrationInfo,
  JiraIssue,
  NavTab,
  NfrSuiteReport,
  PipelineResult,
  ProviderInfo,
  ReleaseReport,
  SubagentRunTrace,
  TraceabilityData,
  UsabilityUxDeepReport,
  WizardStage,
  cardStyle,
  inputStyle,
} from "../components/types";

import { GenerationGapList } from "../components/GenerationGapList";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://127.0.0.1:8000";

export default function HomePage() {
  const [activeTab, setActiveTab] = useState<NavTab>("dashboard");
  const [wizardStage, setWizardStage] = useState<WizardStage>("scope");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  const [issues, setIssues] = useState<JiraIssue[]>([]);
  const [selectedKey, setSelectedKey] = useState("SHOP-101");
  const [execMode, setExecMode] = useState<"hitl" | "autonomous">("hitl");
  const [autonomousWritesEnabled, setAutonomousWritesEnabled] = useState(false);
  const [includeNfr, setIncludeNfr] = useState(false);
  const [selectedEnv, setSelectedEnv] = useState("local-sandbox");
  const [targetUrl, setTargetUrl] = useState("http://localhost:8100");
  const [extraKeys, setExtraKeys] = useState("");
  const [edgeCaseHint, setEdgeCaseHint] = useState("");
  const [result, setResult] = useState<PipelineResult | null>(null);
  const [traceability, setTraceability] = useState<TraceabilityData>({ runs: [], synced_bugs: {} });
  const [defectDrafts, setDefectDrafts] = useState<DefectDraftItem[]>([]);
  const [loggedDefects, setLoggedDefects] = useState<DefectLoggedItem[]>([]);
  const [queuedDefects, setQueuedDefects] = useState<DefectQueueItem[]>([]);
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [latestTrace, setLatestTrace] = useState<SubagentRunTrace | null>(null);
  const [traceError, setTraceError] = useState("");
  const [traceLoading, setTraceLoading] = useState(false);
  const [nfrReport, setNfrReport] = useState<NfrSuiteReport | null>(null);
  const [uxDeepReport, setUxDeepReport] = useState<UsabilityUxDeepReport | null>(null);
  const [releaseReport, setReleaseReport] = useState<ReleaseReport | null>(null);
  const [releaseVersion, setReleaseVersion] = useState("v1.0");
  const [tdmFixtures, setTdmFixtures] = useState<TdmFixture[]>([]);
  const [tdmPersonas, setTdmPersonas] = useState<TdmPersona[]>([]);
  const [tdmResetStatus, setTdmResetStatus] = useState<string | null>(null);
  const [campaigns, setCampaigns] = useState<CampaignDefinitionItem[]>([]);

  const [loading, setLoading] = useState(false);
  const [tabLoading, setTabLoading] = useState(false);
  const [decidingDefectKey, setDecidingDefectKey] = useState<string | null>(null);
  const [globalError, setGlobalError] = useState("");
  const [tabError, setTabError] = useState("");
  const [liveStatus, setLiveStatus] = useState("");

  const stageHeadingRef = useRef<HTMLHeadingElement | null>(null);

  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [integrations, setIntegrations] = useState<IntegrationInfo[]>([]);
  const [environments, setEnvironments] = useState<EnvironmentProfile[]>([]);
  const [breakers, setBreakers] = useState<CircuitBreakers>({
    max_cost_usd_per_run: 2.0,
    max_tokens_per_run: 100000,
    max_heal_attempts: 3,
    max_consecutive_tool_failures: 3,
    enforce_target_allowlist: true,
    require_hitl_on_sync: true,
  });
  const [dashboardWindow, setDashboardWindow] = useState<"all" | "24h" | "7d">("all");
  const loadQaBootstrap = useQaBootstrapLoader(API_BASE);

  const loadBootstrap = useCallback(async () => {
    setGlobalError("");
    try {
      const { issues: iss, providers: prov, integrations: integ, breakers: brk, environments: envs } =
        await loadQaBootstrap();
      setIssues(iss);
      setProviders(prov);
      setIntegrations(integ);
      setBreakers(brk);
      setEnvironments(envs);
      const defEnv = envs.find((e) => e.is_default) ?? envs[0];
      if (defEnv) {
        setSelectedEnv(defEnv.name);
        setTargetUrl(defEnv.base_url);
      }
    } catch (err) {
      setGlobalError(err instanceof ApiError ? `API Error (${err.status}): ${err.message}` : "Failed to connect to QA API");
    }
  }, [loadQaBootstrap]);

  const loadActiveTab = useCallback(async () => {
    setTabError("");
    setTabLoading(true);
    try {
      if (activeTab === "dashboard") {
        const [dash, tr] = await Promise.all([
          apiRequest<DashboardData>(`${API_BASE}/api/dashboard?version=${encodeURIComponent(releaseVersion)}&window=${dashboardWindow}`),
          apiRequest<SubagentRunTrace | null>(`${API_BASE}/api/router/latest-trace`),
        ]);
        setDashboard(dash);
        setLatestTrace(tr);
      } else if (activeTab === "requirements") {
        const [iss, tr] = await Promise.all([
          apiRequest<JiraIssue[]>(`${API_BASE}/api/jira/issues`),
          apiRequest<TraceabilityData>(`${API_BASE}/api/traceability`),
        ]);
        setIssues(iss);
        setTraceability(tr);
      } else if (activeTab === "testdata") {
        const tdm = await apiRequest<{ personas: TdmPersona[]; fixtures: TdmFixture[] }>(`${API_BASE}/api/tdm/fixtures`);
        setTdmPersonas(tdm.personas);
        setTdmFixtures(tdm.fixtures);
      } else if (activeTab === "nfr") {
        const [latest, latestDeep] = await Promise.all([
          apiRequest<NfrSuiteReport | null>(`${API_BASE}/api/nfr/latest`),
          apiRequest<UsabilityUxDeepReport | null>(`${API_BASE}/api/nfr/ux-deep/latest`),
        ]);
        if (latest) setNfrReport(latest);
        if (latestDeep) setUxDeepReport(latestDeep);
      } else if (activeTab === "campaigns") {
        setCampaigns(await apiRequest<CampaignDefinitionItem[]>(`${API_BASE}/api/campaigns`));
      } else if (activeTab === "traceability") {
        setTraceability(await apiRequest<TraceabilityData>(`${API_BASE}/api/traceability`));
      } else if (activeTab === "defects") {
        const [iss, defectData] = await Promise.all([
          apiRequest<JiraIssue[]>(`${API_BASE}/api/jira/issues`),
          apiRequest<{ drafts: DefectDraftItem[]; logged: DefectLoggedItem[]; queued: DefectQueueItem[] }>(`${API_BASE}/api/defects`),
        ]);
        setIssues(iss);
        setDefectDrafts(defectData.drafts || []);
        setLoggedDefects(defectData.logged || []);
        setQueuedDefects(defectData.queued || []);
      } else if (activeTab === "release") {
        const [rel, camps] = await Promise.all([
          apiRequest<ReleaseReport>(`${API_BASE}/api/release/check?version=${encodeURIComponent(releaseVersion)}`),
          apiRequest<CampaignDefinitionItem[]>(`${API_BASE}/api/campaigns`),
        ]);
        setReleaseReport(rel);
        setCampaigns(camps);
      } else if (activeTab === "swarm") {
        const tr = await apiRequest<SubagentRunTrace | null>(`${API_BASE}/api/router/latest-trace`);
        setLatestTrace(tr);
      }
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : "Failed to load tab data");
    } finally {
      setTabLoading(false);
    }
  }, [activeTab, releaseVersion, dashboardWindow]);

  useEffect(() => {
    void loadBootstrap();
  }, [loadBootstrap]);

  useEffect(() => {
    void loadActiveTab();
  }, [loadActiveTab]);

  async function runPipeline() {
    if (loading) return;
    setLoading(true);
    setTabError("");
    setLiveStatus(`Running verification for ${selectedKey}...`);
    try {
      const steering =
        extraKeys.trim() || edgeCaseHint.trim()
          ? {
              event_id: `ui-${Date.now()}`,
              run_id: "pending",
              checkpoint: "risk_test_plan",
              actor_id: "web-user",
              added_jira_keys: extraKeys.split(",").map((s) => s.trim()).filter(Boolean),
              edge_case_prompts: edgeCaseHint.trim() ? [edgeCaseHint.trim()] : [],
            }
          : null;
      const data = await apiRequest<PipelineResult>(`${API_BASE}/api/pipeline/run`, {
        method: "POST",
        timeoutMs: 30000,
        body: JSON.stringify({
          jira_key: selectedKey,
          target_url: targetUrl,
          env_name: selectedEnv || null,
          mode: execMode,
          autonomous_external_writes_enabled: execMode === "autonomous" && autonomousWritesEnabled,
          include_nfr: includeNfr,
          steering,
        }),
      });
      setResult(data);
      if (data.nfr_report) setNfrReport(data.nfr_report);
      const nextStage: WizardStage =
        data.ambiguity_report && !data.ambiguity_report.proceed_recommended ? "invest" : "execute";
      setWizardStage(nextStage);
      setLiveStatus(`Run ${data.run_id} finished with status ${data.status}.`);
      setTimeout(() => stageHeadingRef.current?.focus(), 0);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Verification run failed";
      setTabError(msg);
      setLiveStatus(`Run failed: ${msg}`);
    } finally {
      setLoading(false);
    }
  }

  async function decideHeal(testId: string, decision: "approved" | "rejected") {
    if (!result) return;
    setTabError("");
    try {
      await apiRequest(`${API_BASE}/api/pipeline/${result.run_id}/heals/${encodeURIComponent(testId)}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      setResult({
        ...result,
        heal_proposals: result.heal_proposals?.map((h) =>
          h.test_id === testId ? { ...h, approval_status: decision } : h
        ),
      });
      setLiveStatus(`Heal diff for ${testId} marked ${decision}.`);
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : "Failed to update heal decision");
    }
  }

  async function decideDefect(idemKey: string, decision: "approved" | "rejected") {
    if (!result || decidingDefectKey) return;
    setDecidingDefectKey(idemKey);
    setTabError("");
    try {
      await apiRequest(`${API_BASE}/api/pipeline/${result.run_id}/defects/${idemKey}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, rejection_reason: decision === "rejected" ? "Not a bug" : null }),
      });
      setResult({
        ...result,
        defect_drafts: result.defect_drafts?.map((d) =>
          d.idempotency_key === idemKey ? { ...d, approval_status: decision } : d
        ),
      });
      setLiveStatus(`Defect ${idemKey} marked ${decision}.`);
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : "Failed to update defect decision");
    } finally {
      setDecidingDefectKey(null);
    }
  }

  const investPassed = Boolean(result?.ambiguity_report?.proceed_recommended);

  const stageMeta: Array<{ id: WizardStage; label: string; enabled: boolean; badge: string }> = [
    { id: "scope", label: "1. Target & Scope", enabled: true, badge: result ? "✓" : "•" },
    {
      id: "invest",
      label: "2. INVEST & Spec Health",
      enabled: true,
      badge: !result?.ambiguity_report ? "•" : investPassed ? "✓" : "!",
    },
    {
      id: "plan",
      label: "3. Risk-Based Plan",
      enabled: true,
      badge: !result ? "•" : !investPassed ? "✕" : result.risk_plan ? "✓" : "•",
    },
    {
      id: "explore",
      label: "4. Site Exploration",
      enabled: true,
      badge: !result ? "•" : !investPassed ? "✕" : result.exploration_report ? "✓" : "•",
    },
    {
      id: "proposals",
      label: "5. Test Proposals",
      enabled: true,
      badge: !result ? "•" : !investPassed ? "✕" : result.proposals ? "✓" : "•",
    },
    {
      id: "execute",
      label: "6. 5/5 Execution & Defects",
      enabled: true,
      badge: !result
        ? "•"
        : !investPassed
          ? "✕"
          : (result.defect_drafts?.length || 0) > 0
            ? "!"
            : "✓",
    },
    {
      id: "healer",
      label: "7. Self-Healing & Flakes",
      enabled: true,
      badge: !result ? "•" : !investPassed ? "✕" : (result.heal_proposals?.length || 0) > 0 ? "!" : "✓",
    },
  ];

  const navItems: Array<{ id: NavTab; label: string; short: string }> = [
    { id: "dashboard", label: "Dashboard", short: "DB" },
    { id: "requirements", label: "Requirements", short: "RQ" },
    { id: "testdata", label: "Test Data", short: "TD" },
    { id: "wizard", label: "Verification Wizard", short: "QA" },
    { id: "defects", label: "Defects", short: "DF" },
    { id: "nfr", label: "NFR Specialists", short: "NF" },
    { id: "campaigns", label: "Campaigns", short: "CP" },
    { id: "swarm", label: "Swarm Lab", short: "SW" },
    { id: "traceability", label: "Traceability", short: "TR" },
    { id: "release", label: "Release Readiness", short: "RL" },
    { id: "configs", label: "Settings & Configs", short: "CF" },
    { id: "optimizer", label: "Optimizer", short: "OP" },
  ];

  return (
    <div className="app-shell">
      <aside
        style={{
          width: sidebarCollapsed ? 64 : 230,
          transition: "width 0.18s ease",
          background: "#0f1526",
          borderRight: "1px solid #26314f",
          padding: "16px 10px",
          display: "flex",
          flexDirection: "column",
          gap: 8,
          flexShrink: 0,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", justifyContent: sidebarCollapsed ? "center" : "space-between", padding: "4px 6px 12px" }}>
          {!sidebarCollapsed && <strong style={{ fontSize: 15, color: "#f8fafc" }}>QA Pipeline</strong>}
          <button
            aria-label="Toggle navigation"
            aria-expanded={!sidebarCollapsed}
            onClick={() => setSidebarCollapsed(!sidebarCollapsed)}
            style={{ background: "#1e293b", color: "#e2e8f0", border: "1px solid #334155", borderRadius: 6, padding: "6px 10px", fontSize: 16, lineHeight: 1 }}
          >
            &#9776;
          </button>
        </div>

        {navItems.map((item) => {
          const isActive = activeTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              aria-current={isActive ? "page" : undefined}
              title={item.label}
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: sidebarCollapsed ? "center" : "flex-start",
                gap: 10,
                padding: "10px 12px",
                borderRadius: 8,
                border: "none",
                background: isActive ? "#2563eb" : "transparent",
                color: isActive ? "#ffffff" : "#94a3b8",
                fontWeight: isActive ? 600 : 500,
                fontSize: 14,
                textAlign: "left",
              }}
            >
              <span style={{ fontSize: 12, fontWeight: 700 }}>{item.short}</span>
              {!sidebarCollapsed && <span>{item.label}</span>}
            </button>
          );
        })}

        <div style={{ marginTop: "auto", paddingTop: 12, borderTop: "1px solid #1e293b" }}>
          <a
            href="/v2"
            style={{
              display: "block",
              textAlign: "center",
              padding: "8px 10px",
              borderRadius: 8,
              background: "#1e293b",
              color: "#93c5fd",
              textDecoration: "none",
              fontSize: 12,
              fontWeight: 600,
            }}
          >
            {sidebarCollapsed ? "v2" : "Try v2 UI →"}
          </a>
        </div>
      </aside>

      <main className="main-content">
        {globalError && (
          <div role="alert" style={{ ...cardStyle, borderColor: "#ef4444", background: "#261217", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
            <span style={{ color: "#fca5a5", fontSize: 14 }}>✕ {globalError}</span>
            <button onClick={() => void loadBootstrap()} style={{ padding: "6px 12px", borderRadius: 6, background: "#334155", color: "#fff", border: "none" }}>
              Retry
            </button>
          </div>
        )}
        {execMode === "autonomous" && (
          <div
            role="status"
            aria-live="polite"
            tabIndex={0}
            style={{ ...cardStyle, marginBottom: 8, borderColor: "#f59e0b", background: "#2b1907", color: "#fde68a", padding: "10px 12px" }}
          >
            {autonomousWritesEnabled
              ? "Autonomous mode is on. External writes are ON: eligible runs will write to external systems."
              : "Autonomous mode is on. External writes are OFF: no external systems will be updated."}
          </div>
        )}

        {activeTab === "dashboard" && (
          <DashboardView
            dashboard={dashboard}
            loading={tabLoading}
            onNewRun={() => setActiveTab("wizard")}
            onRunNewCampaign={() => setActiveTab("campaigns")}
            onNavigate={(tab) => setActiveTab(tab)}
            windowFilter={dashboardWindow}
            onWindowChange={(w) => setDashboardWindow(w)}
            errorMsg={tabError}
            onRetry={() => void loadActiveTab()}
            latestTrace={latestTrace}
            traceError={traceError}
            traceLoading={traceLoading}
            onRefreshTrace={() => {
              setTraceLoading(true);
              setTraceError("");
              void apiRequest<SubagentRunTrace | null>(`${API_BASE}/api/router/latest-trace`)
                .then((tr) => setLatestTrace(tr))
                .catch((err) => setTraceError(err instanceof ApiError ? err.message : "Failed to refresh subagent trace"))
                .finally(() => setTraceLoading(false));
            }}
          />
        )}

        {activeTab === "requirements" && (
          <RequirementsView
            issues={issues}
            traceability={traceability}
            jiraBaseUrl={integrations.find((i) => i.tool === "jira")?.base_url}
            loading={tabLoading}
            errorMsg={tabError}
            onRefresh={() => void loadActiveTab()}
            onRerunAmbiguity={async (key) => {
              await apiRequest(`/api/requirements/${key}/rerun-ambiguity`, { method: "POST" });
              await loadActiveTab();
            }}
            onUpdateStatus={async (key, status) => {
              await apiRequest(`/api/requirements/${key}/status`, {
                method: "POST",
                body: JSON.stringify({ status }),
              });
              await loadActiveTab();
            }}
            onPostComment={async (key, comment) => {
              await apiRequest(`/api/requirements/${key}/comment`, {
                method: "POST",
                body: JSON.stringify({ comment: comment || "" }),
              });
              await loadActiveTab();
            }}
            onVerifyInWizard={(key) => {
              setSelectedKey(key);
              setActiveTab("wizard");
              setWizardStage("scope");
            }}
          />
        )}

        {activeTab === "testdata" && (
          <TestDataView
            issues={issues}
            environments={environments}
            fixtures={tdmFixtures}
            personas={tdmPersonas}
            loading={tabLoading}
            errorMsg={tabError}
            resetStatus={tdmResetStatus}
            onGenerateFixtures={async (key) => {
              await apiRequest(`/api/tdm/fixtures/generate`, {
                method: "POST",
                body: JSON.stringify({ jira_key: key }),
              });
              await loadActiveTab();
            }}
            onResetTarget={async (envName) => {
              const res = await apiRequest<{ status: string; env_name: string; personas_seeded: number }>(`/api/tdm/reset`, {
                method: "POST",
                body: JSON.stringify({ env_name: envName }),
              });
              setTdmResetStatus(`Target ${res.env_name}: ${res.status} (${res.personas_seeded} personas)`);
            }}
          />
        )}

        {activeTab === "wizard" && (
          <>
            <header style={{ marginBottom: 16 }}>
              <h1 style={{ margin: 0, fontSize: 24 }}>Verification Wizard</h1>
              <p style={{ margin: "4px 0 0", color: "#94a3b8", fontSize: 14 }}>
                Grounded STLC Verification • 5/5 Flake Gate • Zero-QA-Experience Flow
              </p>
            </header>

            <div role="status" aria-live="polite" style={{ minHeight: 20, marginBottom: 8, fontSize: 13, color: "#38bdf8" }}>
              {liveStatus}
            </div>

            {tabError && (
              <div role="alert" style={{ ...cardStyle, borderColor: "#ef4444", background: "#261217", padding: "12px 16px", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ color: "#fca5a5", fontSize: 14 }}>✕ {tabError}</span>
                <button onClick={() => setTabError("")} style={{ padding: "4px 10px", borderRadius: 6, background: "#334155", color: "#fff", border: "none", fontSize: 12 }}>
                  Dismiss
                </button>
              </div>
            )}

            <nav aria-label="Wizard stages" style={{ display: "flex", gap: 8, marginBottom: 16, flexWrap: "wrap" }}>
              {stageMeta.map((st) => {
                const isSelected = wizardStage === st.id;
                return (
                  <button
                    key={st.id}
                    disabled={!st.enabled}
                    onClick={() => setWizardStage(st.id)}
                    aria-current={isSelected ? "step" : undefined}
                    title={st.label}
                    style={{
                      padding: "8px 14px",
                      borderRadius: 8,
                      border: "1px solid #334155",
                      background: isSelected ? "#2563eb" : "#131a2e",
                      color: isSelected ? "#fff" : "#94a3b8",
                      fontSize: 13,
                      fontWeight: isSelected ? 600 : 500,
                      display: "flex",
                      alignItems: "center",
                      gap: 6,
                    }}
                  >
                    <span>{st.badge}</span>
                    <span>{st.label}</span>
                  </button>
                );
              })}
            </nav>
            <p style={{ marginTop: -8, marginBottom: 14, color: "#94a3b8", fontSize: 12 }}>
              Manual mode: open any stage directly. Use &quot;Run Verification Pipeline&quot; from any stage when refreshed artifacts are needed.
            </p>

            {wizardStage === "scope" && (
              <section style={cardStyle}>
                <h2 ref={stageHeadingRef} tabIndex={-1} style={{ marginTop: 0, fontSize: 18 }}>
                  1. Select Jira Ticket & Target
                </h2>
                <div className="grid-two">
                  <label style={{ fontSize: 13 }}>
                    Jira Ticket
                    <select value={selectedKey} onChange={(e) => setSelectedKey(e.target.value)} style={{ ...inputStyle, width: "100%", marginTop: 4 }}>
                      {issues.length === 0 ? (
                        <>
                          <option value="SHOP-101">SHOP-101: Promo code discount & checkout</option>
                          <option value="SHOP-102">SHOP-102: Ambiguous story (fails INVEST)</option>
                        </>
                      ) : (
                        issues.map((i) => <option key={i.key} value={i.key}>{i.key}: {i.summary}</option>)
                      )}
                    </select>
                  </label>
                  <label style={{ fontSize: 13 }}>
                    Environment Profile
                    <select
                      aria-label="Environment Profile"
                      value={selectedEnv}
                      onChange={(e) => {
                        const name = e.target.value;
                        setSelectedEnv(name);
                        const found = environments.find((env) => env.name === name);
                        if (found) setTargetUrl(found.base_url);
                      }}
                      style={{ ...inputStyle, width: "100%", marginTop: 4 }}
                    >
                      {environments.length === 0 ? (
                        <>
                          <option value="local-sandbox">local-sandbox (default)</option>
                          <option value="">Custom Target URL</option>
                        </>
                      ) : (
                        <>
                          {environments.map((env) => (
                            <option key={env.name} value={env.name}>
                              {env.name}{env.is_default ? " (default)" : ""}
                            </option>
                          ))}
                          <option value="">Custom Target URL</option>
                        </>
                      )}
                    </select>
                  </label>
                  {selectedEnv === "" ? (
                    <label style={{ fontSize: 13 }}>
                      Allowlisted Target URL
                      <input
                        value={targetUrl}
                        onChange={(e) => setTargetUrl(e.target.value)}
                        placeholder="http://localhost:3100"
                        style={{ ...inputStyle, width: "100%", marginTop: 4 }}
                      />
                    </label>
                  ) : (
                    <div style={{ fontSize: 13 }}>
                      <div style={{ color: "#94a3b8", marginBottom: 4 }}>Resolved Target</div>
                      <div style={{ ...inputStyle, background: "#0b1020", color: "#cbd5e1", fontSize: 12 }}>
                        <code>{targetUrl}</code>
                        {(() => {
                          const active = environments.find((env) => env.name === selectedEnv);
                          return active ? ` • ${active.auth_persona}` : "";
                        })()}
                      </div>
                    </div>
                  )}
                  <label style={{ fontSize: 13 }}>
                    Execution Mode
                    <select
                      value={execMode}
                      onChange={(e) => {
                        const nextMode = e.target.value as "hitl" | "autonomous";
                        setExecMode(nextMode);
                        if (nextMode !== "autonomous") {
                          setAutonomousWritesEnabled(false);
                        }
                      }}
                      style={{ ...inputStyle, width: "100%", marginTop: 4 }}
                    >
                      <option value="hitl">HITL-Guided (Impactful Checkpoints)</option>
                      <option value="autonomous">Autonomous (Least Human Oversight)</option>
                    </select>
                  </label>
                  {execMode === "autonomous" && (
                    <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, gridColumn: "1 / -1" }}>
                      <input type="checkbox" checked={autonomousWritesEnabled} onChange={(e) => setAutonomousWritesEnabled(e.target.checked)} />
                      Enable autonomous external writes (release_lead/admin only)
                    </label>
                  )}
                  <label style={{ fontSize: 13 }}>
                    Steer: Extra Story IDs (optional)
                    <input value={extraKeys} onChange={(e) => setExtraKeys(e.target.value)} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
                  </label>
                  <label style={{ fontSize: 13, gridColumn: "1 / -1" }}>
                    Steer: Extra Edge Case (optional)
                    <input value={edgeCaseHint} onChange={(e) => setEdgeCaseHint(e.target.value)} placeholder="e.g. Negative cart quantity returns 422" style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
                  </label>
                  <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, gridColumn: "1 / -1", marginTop: 4 }}>
                    <input type="checkbox" checked={includeNfr} onChange={(e) => setIncludeNfr(e.target.checked)} />
                    Include NFR Testing (Security, Performance &amp; UX) in this verification run
                  </label>
                </div>
                {(() => {
                  const selectedIssue = issues.find((i) => i.key === selectedKey);
                  if (!selectedIssue) return null;
                  return (
                    <div style={{ marginTop: 14, padding: 14, background: "#0b1020", border: "1px solid #1e293b", borderRadius: 8, fontSize: 13 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8, marginBottom: 6 }}>
                        <strong>{selectedIssue.key}: {selectedIssue.summary}</strong>
                        <span style={{ color: "#38bdf8" }}>Status: {selectedIssue.status}</span>
                      </div>
                      <p style={{ margin: "0 0 8px", color: "#cbd5e1" }}>{selectedIssue.description || "No description provided."}</p>
                      <strong style={{ color: "#94a3b8" }}>Acceptance Criteria ({selectedIssue.acceptance_criteria?.length || 0}):</strong>
                      {selectedIssue.acceptance_criteria && selectedIssue.acceptance_criteria.length > 0 ? (
                        <ul style={{ margin: "4px 0 0", paddingLeft: 18, color: "#cbd5e1" }}>
                          {selectedIssue.acceptance_criteria.map((ac, idx) => <li key={idx}>{ac}</li>)}
                        </ul>
                      ) : (
                        <span style={{ color: "#f87171", marginLeft: 6 }}>! None specified</span>
                      )}
                    </div>
                  );
                })()}
                <button
                  onClick={runPipeline}
                  disabled={loading}
                  aria-busy={loading}
                  style={{ marginTop: 16, padding: "10px 20px", borderRadius: 8, background: "#22c55e", color: "#052e16", fontWeight: 700, border: "none" }}
                >
                  {loading ? "Running Verification..." : "Run Verification Pipeline"}
                </button>
                <button
                  onClick={() => setActiveTab("swarm")}
                  style={{ marginTop: 10, marginLeft: 10, padding: "10px 20px", borderRadius: 8, background: "#1e293b", color: "#93c5fd", fontWeight: 700, border: "1px solid #334155" }}
                >
                  Open Swarm Lab
                </button>
                <p style={{ marginTop: 10, color: "#94a3b8", fontSize: 12 }}>
                  Swarm is triggered via Router Dry-Run in Swarm Lab. Pipeline run mode remains HITL/Autonomous.
                </p>
              </section>
            )}

            {wizardStage === "invest" && (
              <section style={cardStyle}>
                <h2 ref={stageHeadingRef} tabIndex={-1} style={{ marginTop: 0, fontSize: 18 }}>
                  2. Spec Health & INVEST Gate {result ? `(${result.jira_key})` : ""}
                  {result?.ambiguity_report ? ` — ${result.ambiguity_report.invest_score}/12 (${result.ambiguity_report.proceed_recommended ? "✓ PASS" : "! NEEDS PO CLARIFICATION"})` : ""}
                </h2>
                {!result?.ambiguity_report ? (
                  <p style={{ color: "#94a3b8", fontSize: 14 }}>No run yet. Run a ticket from 1. Target & Scope.</p>
                ) : (
                  <>
                    <button onClick={runPipeline} disabled={loading} style={{ marginBottom: 10, padding: "6px 12px", borderRadius: 6, background: "#1d4ed8", color: "#fff", border: "none" }}>
                      {loading ? "Running..." : "Re-run this step"}
                    </button>
                    {result.ambiguity_report.invest_breakdown && (
                      <div className="grid-invest" style={{ marginBottom: 14 }}>
                        {Object.entries(result.ambiguity_report.invest_breakdown).map(([crit, score]) => (
                          <div key={crit} style={{ padding: 10, background: "#0b1020", border: "1px solid #1e293b", borderRadius: 8, textAlign: "center" }}>
                            <div style={{ fontSize: 11, color: "#94a3b8" }}>{crit}</div>
                            <div style={{ fontSize: 16, fontWeight: 700, color: score === 2 ? "#4ade80" : score === 1 ? "#facc15" : "#f87171" }}>
                              {score === 2 ? "✓" : score === 1 ? "!" : "✕"} {score}/2
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                    {result.ambiguity_report.items.length === 0 ? (
                      <p style={{ color: "#4ade80", fontSize: 14 }}>✓ All acceptance criteria are clear and testable.</p>
                    ) : (
                      result.ambiguity_report.items.map((item, idx) => (
                        <div key={idx} style={{ padding: 10, background: "#0b1020", borderRadius: 8, marginBottom: 8 }}>
                          <div>! {item.question}</div>
                          {item.delivered_story_refs.length > 0 && (
                            <small style={{ color: "#38bdf8" }}>Referenced delivered stories: {item.delivered_story_refs.join(", ")}</small>
                          )}
                        </div>
                      ))
                    )}
                    <div style={{ marginTop: 14, display: "flex", gap: 8 }}>
                      <button onClick={() => setWizardStage("scope")} style={{ padding: "8px 14px", borderRadius: 6, background: "#334155", color: "#fff", border: "none" }}>
                        ← Back to Target & Scope
                      </button>
                      {investPassed && (
                        <button onClick={() => setWizardStage("plan")} style={{ padding: "8px 14px", borderRadius: 6, background: "#2563eb", color: "#fff", border: "none" }}>
                          Next: Risk-Based Plan →
                        </button>
                      )}
                    </div>
                  </>
                )}
              </section>
            )}

            {wizardStage === "plan" && (
              <section style={cardStyle}>
                <h2 ref={stageHeadingRef} tabIndex={-1} style={{ marginTop: 0, fontSize: 18 }}>
                  3. Risk-Based Test Plan {result ? `(${result.jira_key})` : ""} {result?.risk_plan ? `— ${result.risk_plan.items.length} items` : ""}
                </h2>
                {!result?.risk_plan ? (
                  <p style={{ color: "#94a3b8", fontSize: 14 }}>No Risk-Based Test Plan generated yet.</p>
                ) : (
                  <>
                    <button onClick={runPipeline} disabled={loading} style={{ marginBottom: 10, padding: "6px 12px", borderRadius: 6, background: "#1d4ed8", color: "#fff", border: "none" }}>
                      {loading ? "Running..." : "Re-run this step"}
                    </button>
                    {result.risk_plan.items.map((p) => (
                    <div key={p.ac_id} style={{ padding: "10px 0", borderBottom: "1px solid #1e293b", fontSize: 14 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                        <span><strong>[{p.risk_tier}]</strong> <code>{p.ac_id}</code> — {p.title}</span>
                        <span style={{ color: "#38bdf8" }}>{p.recommended_types.join(", ")}</span>
                      </div>
                      <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 4 }}>
                        Likelihood: <strong>{p.likelihood}</strong> • Impact: <strong>{p.impact}</strong> • {p.rationale}
                      </div>
                      {p.istqb_techniques && p.istqb_techniques.length > 0 && (
                        <div style={{ fontSize: 12, color: "#a78bfa", marginTop: 4 }}>
                          ISTQB Techniques: {p.istqb_techniques.join(" • ")}
                        </div>
                      )}
                    </div>
                    ))}
                  </>
                )}
              </section>
            )}

            {wizardStage === "explore" && (
              <section style={cardStyle}>
                <h2 ref={stageHeadingRef} tabIndex={-1} style={{ marginTop: 0, fontSize: 18 }}>
                  4. Site Exploration (UI ↔ Backend API) {result ? `(${result.jira_key})` : ""}
                </h2>
                {!result?.exploration_report ? (
                  <p style={{ color: "#94a3b8", fontSize: 14 }}>No exploration data yet.</p>
                ) : (
                  <div className="grid-two">
                    <button onClick={runPipeline} disabled={loading} style={{ marginBottom: 10, padding: "6px 12px", borderRadius: 6, background: "#1d4ed8", color: "#fff", border: "none", gridColumn: "1 / -1", justifySelf: "start" }}>
                      {loading ? "Running..." : "Re-run this step"}
                    </button>
                    <div style={{ padding: 12, background: "#0b1020", borderRadius: 8 }}>
                      <strong style={{ fontSize: 14, color: "#38bdf8" }}>Discovered UI Controls ({result.exploration_report.ui_elements.length})</strong>
                      <ul style={{ margin: "8px 0 0", paddingLeft: 18, fontSize: 13, color: "#cbd5e1" }}>
                        {result.exploration_report.ui_elements.map((el, i) => (
                          <li key={i}><code>&lt;{el.tag}{el.id ? ` #${el.id}` : ""}&gt;</code> {el.text || el.type}</li>
                        ))}
                      </ul>
                    </div>
                    <div style={{ padding: 12, background: "#0b1020", borderRadius: 8 }}>
                      <strong style={{ fontSize: 14, color: "#4ade80" }}>Backend OpenAPI Endpoints ({result.exploration_report.api_operations.length})</strong>
                      <ul style={{ margin: "8px 0 0", paddingLeft: 18, fontSize: 13, color: "#cbd5e1" }}>
                        {result.exploration_report.api_operations.map((op, i) => (
                          <li key={i} style={{ marginBottom: 4 }}>
                            <strong>{op.method}</strong> <code>{op.path}</code> {op.requires_auth ? "(auth)" : ""}
                            {op.request_schema_fields.length > 0 && <span style={{ color: "#94a3b8" }}> • fields: {op.request_schema_fields.join(", ")}</span>}
                            {op.response_codes && op.response_codes.length > 0 && <span style={{ color: "#38bdf8" }}> • [{op.response_codes.join(", ")}]</span>}
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                )}
              </section>
            )}

            {wizardStage === "proposals" && (
              <section style={cardStyle}>
                <h2 ref={stageHeadingRef} tabIndex={-1} style={{ marginTop: 0, fontSize: 18 }}>
                  5. Test Proposals (Manual & Automated) {result ? `(${result.jira_key})` : ""}
                </h2>
                {!result?.proposals ? (
                  <p style={{ color: "#94a3b8", fontSize: 14 }}>No test proposals generated yet.</p>
                ) : (
                  <>
                    <button onClick={runPipeline} disabled={loading} style={{ marginBottom: 10, padding: "6px 12px", borderRadius: 6, background: "#1d4ed8", color: "#fff", border: "none" }}>
                      {loading ? "Running..." : "Re-run this step"}
                    </button>
                    <GenerationGapList gaps={result.generation_gaps ?? []} status={result.generation_status} />
                    {result.manual_cases && result.manual_cases.length > 0 && (
                      <div style={{ marginBottom: 22 }}>
                        <h3 style={{ fontSize: 15, color: "#38bdf8", marginBottom: 10 }}>Manual Test Cases ({result.manual_cases.length})</h3>
                        {result.manual_cases.map((mc) => (
                          <div key={mc.ac_id} style={{ padding: 12, background: "#0b1020", border: "1px solid #1e293b", borderRadius: 8, marginBottom: 12 }}>
                            <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8, marginBottom: 8 }}>
                              <strong>[{mc.priority}] {mc.title}</strong>
                              <span style={{ color: "#a78bfa", fontSize: 12 }}>{mc.istqb_technique}</span>
                            </div>
                            <div className="table-wrap" role="region" aria-label={`Manual steps for ${mc.ac_id}`} tabIndex={0}>
                              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
                                <thead>
                                  <tr style={{ borderBottom: "1px solid #26314f", color: "#94a3b8", textAlign: "left" }}>
                                    <th style={{ padding: "6px 8px" }}>Pre-Conditions</th>
                                    <th style={{ padding: "6px 8px" }}>Test Steps</th>
                                    <th style={{ padding: "6px 8px" }}>Expected Results</th>
                                    <th style={{ padding: "6px 8px" }}>Test Data</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {mc.steps.map((s, idx) => (
                                    <tr key={s.step_number} style={{ borderBottom: "1px solid #1e293b", verticalAlign: "top" }}>
                                      <td style={{ padding: "6px 8px", color: "#94a3b8" }}>{idx === 0 ? mc.preconditions.join("; ") : "—"}</td>
                                      <td style={{ padding: "6px 8px", color: "#e2e8f0" }}>{s.step_number}. {s.action}</td>
                                      <td style={{ padding: "6px 8px", color: "#4ade80" }}>{s.expected_result}</td>
                                      <td style={{ padding: "6px 8px", color: "#facc15" }}><code>{s.test_data || "—"}</code></td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    {(["ui", "api"] as const).map((cat) => {
                      const group = (result.proposals || []).filter((p) => (cat === "ui" ? p.test_type === "ui" || p.test_type === "a11y" : p.test_type === cat));
                      const labelMap = { ui: "UI & Accessibility Tests", api: "API Tests" };
                      return (
                        <div key={cat} style={{ marginBottom: 16 }}>
                          <h3 style={{ fontSize: 15, color: cat === "ui" ? "#38bdf8" : "#4ade80", marginBottom: 8 }}>
                            {labelMap[cat]} ({group.length})
                          </h3>
                          {group.length === 0 ? (
                            <p style={{ fontSize: 13, color: "#94a3b8", margin: "0 0 8px" }}>No {labelMap[cat]} generated for this run.</p>
                          ) : (
                            group.map((prop) => (
                              <div key={prop.ac_id} style={{ padding: 12, background: "#0b1020", border: "1px solid #1e293b", borderRadius: 8, marginBottom: 10 }}>
                                <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8, marginBottom: 6 }}>
                                  <span><strong>[{prop.priority}]</strong> <code>{prop.ac_id}</code> — {prop.title}</span>
                                  <span style={{ color: prop.test_type === "sql" ? "#facc15" : "#a78bfa", fontSize: 12 }}>{prop.test_type.toUpperCase()} • {prop.technique}</span>
                                </div>
                                <div style={{ fontSize: 12, color: "#94a3b8", marginBottom: 6 }}>File: <code>{prop.target_file_path}</code> • Tags: {prop.tags.join(" ")}</div>
                                <details>
                                  <summary style={{ cursor: "pointer", fontSize: 12, color: "#38bdf8" }}>Review Generated Code / SQL</summary>
                                  <pre style={{ marginTop: 8, padding: 10, background: "#060913", borderRadius: 6, overflowX: "auto", fontSize: 12, color: "#e2e8f0" }}>{prop.code_diff}</pre>
                                </details>
                              </div>
                            ))
                          )}
                        </div>
                      );
                    })}
                  </>
                )}
              </section>
            )}

            {wizardStage === "execute" && (
              <section style={cardStyle}>
                <h2 ref={stageHeadingRef} tabIndex={-1} style={{ marginTop: 0, fontSize: 18 }}>
                  6. 5/5 Flake Gate & Defects {result ? `(${result.jira_key} • ${result.run_id})` : ""}
                </h2>
                {!result?.execution_results ? (
                  <p style={{ color: "#94a3b8", fontSize: 14 }}>No execution results yet.</p>
                ) : (
                  <>
                    <button onClick={runPipeline} disabled={loading} style={{ marginBottom: 10, padding: "6px 12px", borderRadius: 6, background: "#1d4ed8", color: "#fff", border: "none" }}>
                      {loading ? "Running..." : "Re-run this step"}
                    </button>
                    {result.execution_results.map((r) => {
                      const ok = r.passed_count === r.total_runs;
                      return (
                        <div key={r.test_id} style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8, padding: "6px 0", fontSize: 14 }}>
                          <span>{r.test_id}</span>
                          <span style={{ color: ok ? "#4ade80" : "#f87171" }}>
                            {ok ? "✓" : "✕"} {r.passed_count}/{r.total_runs} passed (flake={r.flake_score})
                          </span>
                        </div>
                      );
                    })}
                    {result.defect_drafts?.map((d) => {
                      const isDeciding = decidingDefectKey === d.idempotency_key;
                      return (
                        <div key={d.idempotency_key} style={{ marginTop: 12, padding: 12, background: "#1f1215", border: "1px solid #7f1d1d", borderRadius: 8 }}>
                          <strong>✕ {d.summary}</strong> ({d.classification}) — Status: {d.approval_status}
                          <div style={{ marginTop: 8, display: "flex", gap: 8 }}>
                            <button
                              disabled={isDeciding}
                              aria-busy={isDeciding}
                              onClick={() => decideDefect(d.idempotency_key, "approved")}
                              style={{ padding: "6px 12px", borderRadius: 6, background: "#22c55e", color: "#052e16", border: "none", fontWeight: 600 }}
                            >
                              {isDeciding ? "Syncing..." : "Approve & Sync"}
                            </button>
                            <button
                              disabled={isDeciding}
                              onClick={() => decideDefect(d.idempotency_key, "rejected")}
                              style={{ padding: "6px 12px", borderRadius: 6, background: "#334155", color: "#fff", border: "none" }}
                            >
                              Reject
                            </button>
                          </div>
                        </div>
                      );
                    })}
                    {result.auto_synced_ids && result.auto_synced_ids.length > 0 && (
                      <div role="status" aria-live="polite" style={{ marginTop: 12, padding: 10, background: "#052e16", border: "1px solid #22c55e", borderRadius: 8, fontSize: 13, color: "#4ade80" }}>
                        ✓ Autonomous Mode synced {result.auto_synced_ids.length} item(s): {result.auto_synced_ids.join(", ")}
                      </div>
                    )}
                    {result.autonomous_write_guard?.mode === "autonomous" && !result.autonomous_write_guard.external_writes_verified && (
                      <div role="status" aria-live="polite" style={{ marginTop: 12, padding: 10, background: "#2b1907", border: "1px solid #f59e0b", borderRadius: 8, fontSize: 13, color: "#fde68a" }}>
                        Autonomous run completed with external writes blocked. No external systems were updated.
                        {result.autonomous_write_guard.reasons && result.autonomous_write_guard.reasons.length > 0 && (
                          <span> Reasons: {result.autonomous_write_guard.reasons.join(", ")}</span>
                        )}
                      </div>
                    )}
                  </>
                )}
              </section>
            )}

            {wizardStage === "healer" && (
              <section style={cardStyle}>
                <h2 ref={stageHeadingRef} tabIndex={-1} style={{ marginTop: 0, fontSize: 18 }}>
                  7. Self-Healing PR Diffs & Flake Quarantine {result ? `(${result.jira_key})` : ""}
                </h2>
                {!result?.heal_proposals ? (
                  <p style={{ color: "#94a3b8", fontSize: 14 }}>No healing analysis yet.</p>
                ) : result.heal_proposals.length === 0 ? (
                  <p style={{ color: "#4ade80", fontSize: 14 }}>✓ All tests passed 5/5 — zero selector drift or flakes detected.</p>
                ) : (
                  <>
                    <button onClick={runPipeline} disabled={loading} style={{ marginBottom: 10, padding: "6px 12px", borderRadius: 6, background: "#1d4ed8", color: "#fff", border: "none" }}>
                      {loading ? "Running..." : "Re-run this step"}
                    </button>
                    {result.heal_proposals.map((h) => (
                    <div key={h.test_id} style={{ padding: 12, background: "#0b1020", border: "1px solid #1e293b", borderRadius: 8, marginBottom: 10 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8, marginBottom: 4 }}>
                        <strong>{h.test_id}</strong>
                        <span style={{ color: h.classification === "product_bug_refused" ? "#f87171" : h.quarantined ? "#facc15" : "#38bdf8", fontSize: 12 }}>
                          {h.classification === "product_bug_refused" ? "✕" : h.quarantined ? "!" : "✓"} {h.classification.toUpperCase()} {h.quarantined ? "• QUARANTINED" : ""}
                        </span>
                      </div>
                      <div style={{ fontSize: 13, color: "#cbd5e1" }}>{h.rationale}</div>
                      {h.pr_diff && (
                        <>
                          <pre style={{ marginTop: 8, padding: 10, background: "#060913", borderRadius: 6, overflowX: "auto", fontSize: 12, color: "#4ade80" }}>{h.pr_diff}</pre>
                          <div style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 8 }}>
                            <span style={{ fontSize: 12, color: "#94a3b8" }}>Status: <strong>{h.approval_status || "pending"}</strong></span>
                            {(!h.approval_status || h.approval_status === "pending") && (
                              <>
                                <button onClick={() => void decideHeal(h.test_id, "approved")} style={{ padding: "5px 10px", borderRadius: 6, background: "#16a34a", color: "#fff", border: "none", fontSize: 12 }}>Approve Heal PR</button>
                                <button onClick={() => void decideHeal(h.test_id, "rejected")} style={{ padding: "5px 10px", borderRadius: 6, background: "#dc2626", color: "#fff", border: "none", fontSize: 12 }}>Reject</button>
                              </>
                            )}
                          </div>
                        </>
                      )}
                    </div>
                    ))}
                  </>
                )}
              </section>
            )}
          </>
        )}

        {activeTab === "defects" && (
          <section style={cardStyle}>
            <h2 style={{ marginTop: 0 }}>Defects</h2>
            <p style={{ color: "#94a3b8", fontSize: 13 }}>Draft defects locally, then sync to your bug system with queue visibility.</p>
            <div className="table-wrap">
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                <thead>
                  <tr style={{ textAlign: "left", borderBottom: "1px solid #26314f", color: "#94a3b8" }}>
                    <th style={{ padding: "6px 8px" }}>Story</th>
                    <th style={{ padding: "6px 8px" }}>Summary</th>
                    <th style={{ padding: "6px 8px" }}>Status</th>
                    <th style={{ padding: "6px 8px" }}>External ID</th>
                  </tr>
                </thead>
                <tbody>
                  {defectDrafts.map((d) => (
                    <tr key={d.id} style={{ borderBottom: "1px solid #1e293b" }}>
                      <td style={{ padding: "6px 8px" }}>{d.jira_key}</td>
                      <td style={{ padding: "6px 8px" }}>{d.summary}</td>
                      <td style={{ padding: "6px 8px" }}>{d.status}</td>
                      <td style={{ padding: "6px 8px" }}>{d.external_bug_key || "-"}</td>
                    </tr>
                  ))}
                  {defectDrafts.length === 0 && (
                    <tr><td colSpan={4} style={{ padding: "10px 8px", color: "#94a3b8" }}>No draft defects yet. Use v2 Defects tab for full drafting workflow.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
            {loggedDefects.length > 0 && (
              <p style={{ marginTop: 10, color: "#4ade80", fontSize: 12 }}>Logged defects: {loggedDefects.length}</p>
            )}
            {queuedDefects.length > 0 && (
              <p style={{ marginTop: 6, color: "#facc15", fontSize: 12 }}>Queued items: {queuedDefects.length} (connector unavailable or retry pending)</p>
            )}
          </section>
        )}

        {activeTab === "nfr" && <NfrView apiBase={API_BASE} environments={environments} report={nfrReport} setReport={setNfrReport} deepReport={uxDeepReport} setDeepReport={setUxDeepReport} />}
        {activeTab === "campaigns" && <CampaignsView apiBase={API_BASE} campaigns={campaigns} issues={issues} environments={environments} loading={tabLoading} errorMsg={tabError} onRefresh={() => void loadActiveTab()} />}
        {activeTab === "swarm" && <SwarmLabView apiBase={API_BASE} latestTrace={latestTrace} onTraceUpdated={setLatestTrace} />}
        {activeTab === "traceability" && <TraceabilityView apiBase={API_BASE} traceability={traceability} errorMsg={tabError} onRetry={() => void loadActiveTab()} />}
        {activeTab === "release" && <ReleaseView apiBase={API_BASE} releaseVersion={releaseVersion} setReleaseVersion={setReleaseVersion} releaseReport={releaseReport} setReleaseReport={setReleaseReport} campaigns={campaigns} />}
        {activeTab === "configs" && <ConfigsView apiBase={API_BASE} providers={providers} setProviders={setProviders} integrations={integrations} setIntegrations={setIntegrations} breakers={breakers} setBreakers={setBreakers} environments={environments} setEnvironments={setEnvironments} onOpenOptimizer={() => setActiveTab("optimizer")} />}
        {activeTab === "optimizer" && <OptimizerView apiBase={API_BASE} />}
      </main>
    </div>
  );
}
