"use client";
import React, { useCallback, useEffect, useState } from "react";
import "./v2.css";
import { ApiError, apiRequest } from "../../components/apiClient";
import {
  CampaignDefinitionItem,
  CircuitBreakers,
  DashboardData,
  EnvironmentProfile,
  IntegrationInfo,
  JiraIssue,
  NfrSuiteReport,
  PipelineResult,
  DefectDraftItem,
  DefectLoggedItem,
  DefectQueueItem,
  ProviderInfo,
  ReleaseReport,
  SprintInfo,
  SubagentRunTrace,
  TraceabilityData,
  UsabilityUxDeepReport,
  V2NavTab,
} from "../../components/types";
import { V2Shell } from "../../components/v2/V2Shell";
import { V2RequirementsView } from "../../components/v2/V2RequirementsView";
import { V2TestDesignView } from "../../components/v2/V2TestDesignView";
import { V2RunCenterView } from "../../components/v2/V2RunCenterView";
import { V2RunMonitorView } from "../../components/v2/V2RunMonitorView";
import { V2RunResultsView } from "../../components/v2/V2RunResultsView";
import { TdmFixture, TdmPersona } from "../../components/TestDataView";
import { V2TestDataView } from "../../components/v2/V2TestDataView";
import { V2NfrView } from "../../components/v2/V2NfrView";
import { V2CampaignsView } from "../../components/v2/V2CampaignsView";
import { V2DashboardView } from "../../components/v2/V2DashboardView";
import { V2ActionCenterView } from "../../components/v2/V2ActionCenterView";
import { V2TraceabilityView } from "../../components/v2/V2TraceabilityView";
import { V2ReleaseView } from "../../components/v2/V2ReleaseView";
import { V2ConfigsView } from "../../components/v2/V2ConfigsView";
import { V2DefectsView } from "../../components/v2/V2DefectsView";
import { usePlanningPoll } from "../../components/hooks/usePlanningPoll";
import { useQaBootstrapLoaderWithSprints } from "../../components/hooks/useQaBootstrapLoader";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://127.0.0.1:8000";

type NormalizedStepState = "completed" | "running" | "failed" | "pending";

function normalizePlanningStepState(raw: string): NormalizedStepState {
  const s = (raw || "").toLowerCase();
  if (s === "done" || s === "completed") return "completed";
  if (s === "in_progress" || s === "running") return "running";
  if (s === "failed" || s === "blocked") return "failed";
  return "pending";
}

function normalizePlanningSteps(
  steps: Array<{ step_id: string; title: string; state: string }> | undefined
): Array<{ step_id: string; title: string; state: NormalizedStepState }> {
  return (steps || []).map((step) => ({
    ...step,
    state: normalizePlanningStepState(step.state),
  }));
}

function dedupeCampaignsByName(items: CampaignDefinitionItem[]): CampaignDefinitionItem[] {
  const seen = new Map<string, CampaignDefinitionItem>();
  for (const item of items) {
    const key = (item.name || item.id).trim().toLowerCase();
    if (!seen.has(key)) {
      seen.set(key, item);
    }
  }
  return Array.from(seen.values());
}

function mapClassicTabToV2(tab: string): V2NavTab {
  if (tab === "wizard") return "run-center";
  if (tab === "defects") return "defects";
  if (tab === "testdata") return "test-data";
  if (tab === "requirements" || tab === "nfr" || tab === "campaigns" || tab === "dashboard" || tab === "traceability" || tab === "release" || tab === "configs" || tab === "defects") {
    return tab;
  }
  return "dashboard";
}

export default function V2Page() {
  const [activeTab, setActiveTab] = useState<V2NavTab>("dashboard");
  const [issues, setIssues] = useState<JiraIssue[]>([]);
  const [sprints, setSprints] = useState<SprintInfo[]>([]);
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

  const [selectedKey, setSelectedKey] = useState("SHOP-101");
  const [selectedEnv, setSelectedEnv] = useState("local-sandbox");
  const [mode, setMode] = useState<"hitl" | "autonomous">("hitl");
  const [autonomousWritesEnabled, setAutonomousWritesEnabled] = useState(false);
  const [includeNfr, setIncludeNfr] = useState(false);
  const [extraKeys, setExtraKeys] = useState("");
  const [edgeCaseHint, setEdgeCaseHint] = useState("");

  const [dashboardWindow, setDashboardWindow] = useState<"all" | "24h" | "7d">("all");
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [latestTrace, setLatestTrace] = useState<SubagentRunTrace | null>(null);
  const [traceability, setTraceability] = useState<TraceabilityData>({});
  const [defectDrafts, setDefectDrafts] = useState<DefectDraftItem[]>([]);
  const [loggedDefects, setLoggedDefects] = useState<DefectLoggedItem[]>([]);
  const [queuedDefects, setQueuedDefects] = useState<DefectQueueItem[]>([]);
  const [defectStatusMsg, setDefectStatusMsg] = useState("");
  const [defectWarningMsg, setDefectWarningMsg] = useState("");
  const [campaigns, setCampaigns] = useState<CampaignDefinitionItem[]>([]);
  const [nfrReport, setNfrReport] = useState<NfrSuiteReport | null>(null);
  const [uxDeepReport, setUxDeepReport] = useState<UsabilityUxDeepReport | null>(null);
  const [releaseVersion, setReleaseVersion] = useState("v1.0");
  const [releaseReport, setReleaseReport] = useState<ReleaseReport | null>(null);

  const [tdmFixtures, setTdmFixtures] = useState<TdmFixture[]>([]);
  const [tdmPersonas, setTdmPersonas] = useState<TdmPersona[]>([]);
  const [tdmResetStatus, setTdmResetStatus] = useState("");

  const [pipelineResult, setPipelineResult] = useState<PipelineResult | null>(null);
  const [planningSteps, setPlanningSteps] = useState<Array<{ step_id: string; title: string; state: string }>>([]);
  const [liveStatus, setLiveStatus] = useState("");
  const [lastPolledAt, setLastPolledAt] = useState("");
  const [lastPolledMs, setLastPolledMs] = useState<number | null>(null);
  const [monitorError, setMonitorError] = useState("");
  const [groupRepeatedCampaigns, setGroupRepeatedCampaigns] = useState(true);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const loadQaBootstrap = useQaBootstrapLoaderWithSprints(API_BASE);
  const handleModeChange = useCallback((nextMode: "hitl" | "autonomous") => {
    setMode(nextMode);
    if (nextMode !== "autonomous") {
      setAutonomousWritesEnabled(false);
    }
  }, []);

  const loadBootstrap = useCallback(async () => {
    setErrorMsg("");
    try {
      const {
        issues: iss,
        sprints: sprintRows,
        providers: prov,
        integrations: integ,
        breakers: brk,
        environments: envs,
      } = await loadQaBootstrap();
      setIssues(iss);
      setSprints(sprintRows);
      setProviders(prov);
      setIntegrations(integ);
      setBreakers(brk);
      setEnvironments(envs);
      const def = envs.find((e) => e.is_default) || envs[0];
      if (def) setSelectedEnv(def.name);
      if (iss[0]?.key) setSelectedKey((prev) => prev || iss[0].key);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to connect to QA API");
    }
  }, [loadQaBootstrap]);

  const loadActiveTab = useCallback(async () => {
    setErrorMsg("");
    setLoading(true);
    try {
      if (activeTab === "dashboard" || activeTab === "action-center") {
        const [dash, tr] = await Promise.all([
          apiRequest<DashboardData>(`${API_BASE}/api/dashboard?version=${encodeURIComponent(releaseVersion)}&window=${dashboardWindow}`),
          apiRequest<SubagentRunTrace | null>(`${API_BASE}/api/router/latest-trace`),
        ]);
        setDashboard(dash);
        setLatestTrace(tr);
      } else if (activeTab === "requirements" || activeTab === "test-design" || activeTab === "traceability") {
        const [iss, spResp, tr] = await Promise.all([
          apiRequest<JiraIssue[]>(`${API_BASE}/api/jira/issues`),
          apiRequest<{ sprints: SprintInfo[] }>(`${API_BASE}/api/sprints`),
          apiRequest<TraceabilityData>(`${API_BASE}/api/traceability`),
        ]);
        setIssues(iss);
        setSprints(spResp.sprints || []);
        setTraceability(tr);
      } else if (activeTab === "defects") {
        const [iss, defectData] = await Promise.all([
          apiRequest<JiraIssue[]>(`${API_BASE}/api/jira/issues`),
          apiRequest<{ drafts: DefectDraftItem[]; logged: DefectLoggedItem[]; queued: DefectQueueItem[] }>(`${API_BASE}/api/defects`),
        ]);
        setIssues(iss);
        setDefectDrafts(defectData.drafts || []);
        setLoggedDefects(defectData.logged || []);
        setQueuedDefects(defectData.queued || []);
      } else if (activeTab === "test-data") {
        const res = await apiRequest<{ personas: TdmPersona[]; fixtures: TdmFixture[] }>(`${API_BASE}/api/tdm/fixtures`);
        setTdmFixtures(res.fixtures || []);
        setTdmPersonas(res.personas || []);
      } else if (activeTab === "campaigns") {
        const camps = await apiRequest<CampaignDefinitionItem[]>(`${API_BASE}/api/campaigns`);
        setCampaigns(camps);
      } else if (activeTab === "release") {
        const [camps, rel] = await Promise.all([
          apiRequest<CampaignDefinitionItem[]>(`${API_BASE}/api/campaigns`),
          apiRequest<ReleaseReport>(`${API_BASE}/api/release/check?version=${encodeURIComponent(releaseVersion)}`),
        ]);
        setCampaigns(camps);
        setReleaseReport(rel);
      } else if (activeTab === "live-monitor" && pipelineResult?.run_id) {
        const plan = await apiRequest<{ steps?: Array<{ step_id: string; title: string; state: string }> } | null>(
          `${API_BASE}/api/planning/current?run_id=${encodeURIComponent(pipelineResult.run_id)}`
        );
        if (plan?.steps) setPlanningSteps(normalizePlanningSteps(plan.steps));
        setMonitorError("");
        setLastPolledAt(new Date().toLocaleTimeString());
        setLastPolledMs(Date.now());
      }
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to load view data");
    } finally {
      setLoading(false);
    }
  }, [activeTab, dashboardWindow, pipelineResult?.run_id, releaseVersion]);

  useEffect(() => {
    void loadBootstrap();
  }, [loadBootstrap]);

  useEffect(() => {
    void loadActiveTab();
  }, [loadActiveTab]);

  const handlePlanningSteps = useCallback(
    (steps: Array<{ step_id: string; title: string; state: string }>) =>
      setPlanningSteps(normalizePlanningSteps(steps)),
    []
  );
  const handlePlanningPollSuccess = useCallback(() => {
    setLastPolledAt(new Date().toLocaleTimeString());
    setLastPolledMs(Date.now());
  }, []);
  const handlePlanningPollError = useCallback((message: string) => {
    setMonitorError(message);
  }, []);

  usePlanningPoll({
    apiBase: API_BASE,
    runId: pipelineResult?.run_id,
    enabled: activeTab === "live-monitor",
    onSteps: handlePlanningSteps,
    onSuccess: handlePlanningPollSuccess,
    onError: handlePlanningPollError,
  });

  async function startPipelineRun() {
    if (loading) return;
    setLoading(true);
    setErrorMsg("");
    setLiveStatus(`Running verification for ${selectedKey}...`);
    setActiveTab("live-monitor");
    try {
      const steering =
        extraKeys.trim() || edgeCaseHint.trim()
          ? {
              event_id: `v2-${Date.now()}`,
              run_id: "pending",
              checkpoint: "risk_test_plan",
              actor_id: "v2-ui",
              added_jira_keys: extraKeys.split(",").map((s) => s.trim()).filter(Boolean),
              edge_case_prompts: edgeCaseHint.trim() ? [edgeCaseHint.trim()] : [],
            }
          : null;
      const out = await apiRequest<PipelineResult>(`${API_BASE}/api/pipeline/run`, {
        method: "POST",
        body: JSON.stringify({
          jira_key: selectedKey,
          env_name: selectedEnv,
          mode,
          autonomous_external_writes_enabled: mode === "autonomous" && autonomousWritesEnabled,
          include_nfr: includeNfr,
          steering,
        }),
      });
      setPipelineResult(out);
      setLiveStatus(`Run ${out.run_id} finished (${out.status})`);
      const plan = await apiRequest<{ steps?: Array<{ step_id: string; title: string; state: string }> } | null>(
        `${API_BASE}/api/planning/current?run_id=${encodeURIComponent(out.run_id)}`
      );
      if (plan?.steps) setPlanningSteps(normalizePlanningSteps(plan.steps));
      setMonitorError("");
      setLastPolledAt(new Date().toLocaleTimeString());
      setLastPolledMs(Date.now());
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Pipeline run failed");
      setLiveStatus("Run failed");
    } finally {
      setLoading(false);
    }
  }

  async function decideDefect(idemKey: string, decision: "approved" | "rejected", rejectionTag?: string, reason?: string) {
    if (!pipelineResult) return;
    try {
      const updated = await apiRequest<{ approval_status: string; external_bug_key?: string }>(
        `${API_BASE}/api/pipeline/${pipelineResult.run_id}/defects/${encodeURIComponent(idemKey)}/decide`,
        {
          method: "POST",
          body: JSON.stringify({
            decision,
            rejection_tag: decision === "rejected" ? rejectionTag || "false_positive" : undefined,
            rejection_reason: reason || undefined,
            actor_id: "v2-ui",
          }),
        }
      );
      setPipelineResult((prev) =>
        prev
          ? {
              ...prev,
              defect_drafts: prev.defect_drafts?.map((d) =>
                d.idempotency_key === idemKey ? { ...d, ...updated } : d
              ),
            }
          : prev
      );
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to submit defect decision");
    }
  }

  async function decideHeal(testId: string, decision: "approved" | "rejected", rejectionTag?: string, reason?: string) {
    if (!pipelineResult) return;
    try {
      const updated = await apiRequest<{ approval_status: string }>(
        `${API_BASE}/api/pipeline/${pipelineResult.run_id}/heals/${encodeURIComponent(testId)}/decide`,
        {
          method: "POST",
          body: JSON.stringify({
            decision,
            rejection_tag: decision === "rejected" ? rejectionTag || "weak_assertion" : undefined,
            rejection_reason: reason || undefined,
            actor_id: "v2-ui",
          }),
        }
      );
      setPipelineResult((prev) =>
        prev
          ? {
              ...prev,
              heal_proposals: prev.heal_proposals?.map((h) =>
                h.test_id === testId ? { ...h, approval_status: updated.approval_status } : h
              ),
            }
          : prev
      );
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to submit heal decision");
    }
  }

  const activeEnvObj = environments.find((e) => e.name === selectedEnv) || environments[0] || null;

  return (
    <V2Shell
      activeTab={activeTab}
      onSelectTab={setActiveTab}
      activeEnv={activeEnvObj}
      mode={mode}
      onModeChange={handleModeChange}
      autonomousWritesEnabled={autonomousWritesEnabled}
      currentRunId={pipelineResult?.run_id}
      dashboardWindow={dashboardWindow}
      onWindowChange={setDashboardWindow}
    >
      {errorMsg && (
        <div className="v2-card" role="alert" style={{ marginBottom: 14, borderColor: "#fecaca", background: "#fef2f2" }}>
          <span style={{ color: "var(--v2-danger)", fontSize: 13 }}>✕ {errorMsg}</span>
        </div>
      )}
      {mode === "autonomous" && (
        <div className="v2-card" role="status" aria-live="polite" tabIndex={0} style={{ marginBottom: 14, borderColor: "#f59e0b", background: "#fffbeb" }}>
          <span style={{ color: "#92400e", fontSize: 13 }}>
            {autonomousWritesEnabled
              ? "Autonomous mode is on. External writes are ON: eligible runs will write to external systems."
              : "Autonomous mode is on. External writes are OFF: no external systems will be updated."}
          </span>
        </div>
      )}

      {activeTab === "requirements" && (
        <V2RequirementsView
          issues={issues}
          sprints={sprints}
          traceability={traceability}
          ambiguityReport={pipelineResult?.ambiguity_report}
          loading={loading}
          onRefresh={() => void loadActiveTab()}
          onRerunAmbiguity={async (key) => {
            await apiRequest(`${API_BASE}/api/requirements/${key}/rerun-ambiguity`, { method: "POST" });
            await loadActiveTab();
          }}
          onUpdateStatus={async (key, status) => {
            await apiRequest(`${API_BASE}/api/requirements/${key}/status`, {
              method: "POST",
              body: JSON.stringify({ status }),
            });
            await loadActiveTab();
          }}
          onPostComment={async (key, comment) => {
            await apiRequest(`${API_BASE}/api/requirements/${key}/comment`, {
              method: "POST",
              body: JSON.stringify({ comment: comment || "" }),
            });
            await loadActiveTab();
          }}
          onCreateStory={async (story) => {
            await apiRequest(`${API_BASE}/api/jira/issues`, {
              method: "POST",
              body: JSON.stringify(story),
            });
            await loadActiveTab();
          }}
          onVerifyInRunCenter={(key) => {
            setSelectedKey(key);
            setActiveTab("run-center");
          }}
        />
      )}

      {activeTab === "test-design" && (
        <V2TestDesignView
          pipelineResult={pipelineResult}
          traceability={traceability}
          issues={issues}
          sprints={sprints}
          onOpenRunCenter={() => setActiveTab("run-center")}
        />
      )}

      {activeTab === "defects" && (
        <V2DefectsView
          issues={issues}
          drafts={defectDrafts}
          logged={loggedDefects}
          queued={queuedDefects}
          loading={loading}
          statusMsg={defectStatusMsg}
          warningMsg={defectWarningMsg}
          onRefresh={() => void loadActiveTab()}
          onSaveDraft={async (draft) => {
            setDefectStatusMsg("");
            setDefectWarningMsg("");
            await apiRequest(`${API_BASE}/api/defects/drafts`, {
              method: "POST",
              body: JSON.stringify({
                id: draft.id,
                jira_key: draft.jira_key,
                summary: draft.summary,
                description: draft.description,
                expected_behavior: draft.expected_behavior,
                actual_behavior: draft.actual_behavior,
                evidence_paths: draft.evidence_paths.split(",").map((p) => p.trim()).filter(Boolean),
                classification: draft.classification,
              }),
            });
            setDefectStatusMsg("Defect draft saved.");
            await loadActiveTab();
          }}
          onLogDraft={async (id) => {
            setDefectStatusMsg("");
            setDefectWarningMsg("");
            const out = await apiRequest<{ queued: boolean; warning?: string; external_bug_key?: string }>(
              `${API_BASE}/api/defects/drafts/${encodeURIComponent(id)}/log`,
              { method: "POST", body: JSON.stringify({ actor_id: "v2-ui" }) }
            );
            if (out.queued) {
              setDefectWarningMsg(out.warning || "Connector unavailable; defect remains queued in outbox.");
              setDefectStatusMsg("Defect queued for sync.");
            } else {
              setDefectStatusMsg(`Defect logged${out.external_bug_key ? ` (${out.external_bug_key})` : ""}.`);
            }
            await loadActiveTab();
          }}
        />
      )}

      {activeTab === "test-data" && (
        <V2TestDataView
          issues={issues}
          environments={environments}
          fixtures={tdmFixtures}
          personas={tdmPersonas}
          loading={loading}
          errorMsg={errorMsg}
          resetStatus={tdmResetStatus}
          onGenerateFixtures={async (key) => {
            await apiRequest(`${API_BASE}/api/tdm/fixtures/generate`, {
              method: "POST",
              body: JSON.stringify({ jira_key: key }),
            });
            await loadActiveTab();
          }}
          onResetTarget={async (envName) => {
            const res = await apiRequest<{ status: string; env_name: string; personas_seeded: number }>(
              `${API_BASE}/api/tdm/reset`,
              { method: "POST", body: JSON.stringify({ env_name: envName }) }
            );
            setTdmResetStatus(`Target ${res.env_name}: ${res.status} (${res.personas_seeded} personas)`);
          }}
        />
      )}

      {activeTab === "run-center" && (
        <V2RunCenterView
          apiBase={API_BASE}
          issues={issues}
          environments={environments}
          providers={providers}
          latestTrace={latestTrace}
          onTraceUpdated={setLatestTrace}
          selectedKey={selectedKey}
          onSelectKey={setSelectedKey}
          selectedEnv={selectedEnv}
          onSelectEnv={setSelectedEnv}
          mode={mode}
          onModeChange={handleModeChange}
          autonomousWritesEnabled={autonomousWritesEnabled}
          onAutonomousWritesEnabledChange={setAutonomousWritesEnabled}
          includeNfr={includeNfr}
          onIncludeNfrChange={setIncludeNfr}
          extraKeys={extraKeys}
          onExtraKeysChange={setExtraKeys}
          edgeCaseHint={edgeCaseHint}
          onEdgeCaseHintChange={setEdgeCaseHint}
          onStartRun={startPipelineRun}
          loading={loading}
        />
      )}

      {activeTab === "live-monitor" && (
        <V2RunMonitorView
          pipelineResult={pipelineResult}
          planningSteps={planningSteps}
          liveStatus={liveStatus}
          lastPolledAt={lastPolledAt}
          lastPolledMs={lastPolledMs}
          monitorError={monitorError}
          loading={loading}
          onRefreshMonitor={() => void loadActiveTab()}
          onOpenResults={() => setActiveTab("results")}
        />
      )}

      {activeTab === "results" && (
        <V2RunResultsView
          apiBase={API_BASE}
          pipelineResult={pipelineResult}
          onDecideDefect={decideDefect}
          onDecideHeal={decideHeal}
        />
      )}

      {activeTab === "nfr" && (
        <V2NfrView
          apiBase={API_BASE}
          environments={environments}
          report={nfrReport}
          setReport={setNfrReport}
          deepReport={uxDeepReport}
          setDeepReport={setUxDeepReport}
        />
      )}

      {activeTab === "campaigns" && (
        <V2CampaignsView
          apiBase={API_BASE}
          campaigns={groupRepeatedCampaigns ? dedupeCampaignsByName(campaigns) : campaigns}
          totalCampaignCount={campaigns.length}
          groupRepeated={groupRepeatedCampaigns}
          onToggleGroupRepeated={() => setGroupRepeatedCampaigns((v) => !v)}
          issues={issues}
          environments={environments}
          loading={loading}
          errorMsg={errorMsg}
          onRefresh={() => void loadActiveTab()}
        />
      )}

      {activeTab === "dashboard" && (
        <V2DashboardView
          dashboard={dashboard}
          latestTrace={latestTrace}
          loading={loading}
          errorMsg={errorMsg}
          onRefresh={() => void loadActiveTab()}
          onNewRun={() => setActiveTab("run-center")}
          onOpenActionCenter={() => setActiveTab("action-center")}
          onNavigate={(tab) => setActiveTab(mapClassicTabToV2(tab))}
        />
      )}

      {activeTab === "action-center" && (
        <V2ActionCenterView
          actions={dashboard?.action_centre || []}
          loading={loading}
          onRefresh={() => void loadActiveTab()}
          onNavigate={(tab) => setActiveTab(mapClassicTabToV2(tab))}
        />
      )}

      {activeTab === "traceability" && (
        <V2TraceabilityView apiBase={API_BASE} traceability={traceability} errorMsg={errorMsg} onRetry={() => void loadActiveTab()} onOpenDefects={() => setActiveTab("defects")} />
      )}

      {activeTab === "release" && (
        <V2ReleaseView
          apiBase={API_BASE}
          releaseVersion={releaseVersion}
          setReleaseVersion={setReleaseVersion}
          releaseReport={releaseReport}
          setReleaseReport={setReleaseReport}
          campaigns={groupRepeatedCampaigns ? dedupeCampaignsByName(campaigns) : campaigns}
        />
      )}

      {activeTab === "configs" && (
        <V2ConfigsView
          apiBase={API_BASE}
          providers={providers}
          setProviders={setProviders}
          integrations={integrations}
          setIntegrations={setIntegrations}
          breakers={breakers}
          setBreakers={setBreakers}
          environments={environments}
          setEnvironments={setEnvironments}
          onOpenOptimizer={() => setActiveTab("results")}
        />
      )}
    </V2Shell>
  );
}
