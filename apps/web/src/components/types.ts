import React from "react";

export type NavTab =
  | "dashboard"
  | "requirements"
  | "testdata"
  | "wizard"
  | "defects"
  | "nfr"
  | "campaigns"
  | "traceability"
  | "release"
  | "configs"
  | "swarm"
  | "optimizer";
export type WizardStage = "scope" | "invest" | "plan" | "explore" | "proposals" | "execute" | "healer";
export type V2NavTab =
  | "requirements"
  | "test-design"
  | "test-data"
  | "defects"
  | "run-center"
  | "live-monitor"
  | "results"
  | "nfr"
  | "campaigns"
  | "dashboard"
  | "action-center"
  | "traceability"
  | "release"
  | "configs";

export type ProviderInfo = {
  provider: string;
  configured: boolean;
  masked_key: string | null;
  source: string;
};

export type IntegrationInfo = {
  tool: string;
  configured: boolean;
  base_url: string;
  masked_token: string | null;
};

export type CircuitBreakers = {
  max_cost_usd_per_run: number;
  max_tokens_per_run: number;
  max_heal_attempts: number;
  max_consecutive_tool_failures: number;
  enforce_target_allowlist: boolean;
  require_hitl_on_sync: boolean;
};

export type EnvironmentProfile = {
  name: string;
  base_url: string;
  openapi_url?: string | null;
  feature_flags: Record<string, boolean>;
  auth_persona: string;
  health_path: string;
  is_default: boolean;
  is_prod?: boolean;
};

export type NfrSuiteReport = {
  run_id: string;
  target_url: string;
  env_name: string;
  overall_passed: boolean;
  security?: {
    passed: boolean;
    critical_count: number;
    high_count: number;
    findings: Array<{
      finding_id: string;
      category: string;
      owasp_category?: string;
      severity: string;
      endpoint: string;
      summary: string;
      passed: boolean;
      evidence: string;
    }>;
  } | null;
  performance?: {
    passed: boolean;
    profile?: "smoke" | "load" | "stress" | "soak";
    k6_script_path: string;
    k6_script_content?: string;
    metrics: Array<{
      endpoint: string;
      requests: number;
      p50_ms: number;
      p90_ms?: number;
      p95_ms: number;
      p99_ms: number;
      rps?: number;
      error_rate_pct: number;
      baseline_p95_ms?: number | null;
      baseline_p99_ms?: number | null;
      budget_p95_ms?: number | null;
      delta_p95_pct?: number | null;
      delta_p99_pct?: number | null;
      regression_pct?: number | null;
      passed: boolean;
    }>;
    locust_script_path?: string;
    locust_script_content?: string;
  } | null;
  usability?: {
    passed: boolean;
    keyboard_nav_passed: boolean;
    summary: string;
    items: Array<{
      viewport: string;
      check_name: string;
      severity: string;
      passed: boolean;
      detail: string;
    }>;
  } | null;
};

export type UxDeepViolation = {
  rule_id: string;
  impact: "critical" | "serious" | "moderate" | "minor";
  flow: string;
  viewport: string;
  selector: string;
  summary: string;
};

export type UxDeepFlowResult = {
  flow: string;
  viewport: "desktop-1280x800" | "mobile-390x844";
  keyboard_steps: number;
  focus_visible_passed: boolean;
  accessible_names_passed: boolean;
  axe_violations: UxDeepViolation[];
  screenshot_path?: string;
  baseline_screenshot_path?: string;
  visual_diff_pct?: number;
  layout_diff_pct?: number;
  vision_rubric_summary?: string;
  passed: boolean;
};

export type HardeningStatus = {
  config: {
    sqlcipher_profile_enabled: boolean;
    dlp_profile: "basic" | "presidio";
    retention_ttl_days: number;
  };
  sqlcipher_runtime_available: boolean;
  sqlcipher_key_configured: boolean;
  sqlcipher_profile_active: boolean;
  presidio_runtime_available: boolean;
};

export type UsabilityUxDeepReport = {
  run_id: string;
  target_url: string;
  env_name: string;
  overall_passed: boolean;
  flows: UxDeepFlowResult[];
  axe_critical_count: number;
  axe_serious_count: number;
  artifacts: string[];
};

export type JiraIssue = {
  key: string;
  summary: string;
  status: string;
  description?: string;
  acceptance_criteria?: string[];
  sprint_id?: string | null;
  sprint_name?: string | null;
  sprint_state?: string | null;
  assignee?: string;
  sprint_mapping_note?: string | null;
};

export type SprintInfo = {
  id: string;
  name: string;
  state: "active" | "future" | "closed" | string;
  goal?: string;
  story_count?: number;
  story_keys?: string[];
};

export type SprintReadiness = {
  sprint_id: string;
  sprint_name: string;
  sprint_state: string;
  readiness_verdict: "ready" | "attention_needed" | "blocked";
  total_stories: number;
  verified_stories: number;
  blocked_stories: number;
  uncovered_stories: number;
  unexecuted_stories: number;
  missing_testability_stories: number;
  pending_qa_activities: string[];
  stories: Array<{
    key: string;
    summary: string;
    jira_status: string;
    assignee: string;
    readiness_state: string;
    linked_tests: number;
    executed_runs: number;
  }>;
};

export type GenerationGap = {
  ac_id: string;
  title: string;
  check_type: "api" | "sql";
  status: "not_generated";
  priority: "P0" | "P1" | "P2";
  reason: string;
};

export type PipelineResult = {
  run_id: string;
  jira_key: string;
  status: string;
  ambiguity_report?: {
    invest_score: number;
    testable_score: number;
    invest_breakdown?: Record<string, number>;
    proceed_recommended: boolean;
    items: Array<{ question: string; delivered_story_refs: string[]; recommended_default?: string }>;
  };
  risk_plan?: {
    plan_id: string;
    items: Array<{
      ac_id: string;
      title: string;
      likelihood: string;
      impact: string;
      risk_tier: string;
      recommended_types: string[];
      istqb_techniques?: string[];
      rationale: string;
    }>;
  };
  exploration_report?: {
    base_url: string;
    ui_elements: Array<{ tag: string; id: string; text: string; type: string }>;
    api_operations: Array<{
      method: string;
      path: string;
      requires_auth: boolean;
      request_schema_fields: string[];
      response_codes?: string[];
    }>;
    ui_to_api_links: string[];
  };
  manual_cases?: Array<{
    ac_id: string;
    title: string;
    preconditions: string[];
    steps: Array<{ step_number: number; action: string; expected_result: string; test_data?: string }>;
    istqb_technique: string;
    priority: string;
  }>;
  proposals?: Array<{
    ac_id: string;
    title: string;
    test_type: string;
    technique: string;
    priority: string;
    tags: string[];
    target_file_path: string;
    code_diff: string;
  }>;
  execution_results?: Array<{
    test_id: string;
    passed_count: number;
    total_runs: number;
    flake_score: number;
    failure_summary?: string | null;
  }>;
  defect_drafts?: Array<{
    idempotency_key: string;
    summary: string;
    classification: string;
    approval_status: string;
    external_bug_key?: string;
  }>;
  heal_proposals?: Array<{
    test_id: string;
    classification: string;
    quarantined: boolean;
    anti_weakening_passed?: boolean;
    approval_status?: string;
    pr_diff: string | null;
    rationale: string;
  }>;
  auto_synced_ids?: string[];
  generation_gaps?: GenerationGap[];
  generation_status?: "completed" | "needs_po_clarification";
  autonomous_write_guard?: {
    mode: "hitl" | "autonomous";
    external_writes_enabled: boolean;
    external_writes_verified: boolean;
    external_writes_performed: boolean;
    reasons?: string[];
  };
  nfr_report?: NfrSuiteReport | null;
};

export type TraceabilityData = {
  counts?: Record<string, number>;
  requirements?: Array<{ id: string; jira_key: string; title: string; status: string; invest_score: number; sprint_name?: string | null }>;
  test_plans?: Array<{ id: string; markdown_path: string; status: string }>;
  tests?: Array<{ id: string; requirement_id?: string; title: string; test_type: string; file_path: string; status: string }>;
  runs?: Array<{ id: string; test_id: string; passed_count: number; total_runs: number; artifact_dir: string }>;
  defects?: Array<{
    id: string;
    run_id?: string;
    idempotency_key?: string;
    cluster_signature: string;
    approval_status: string;
    evidence_bundle_path: string;
  }>;
  synced_bugs?: Record<string, { summary: string; classification: string }>;
};

export type DefectDraftItem = {
  id: string;
  jira_key: string;
  summary: string;
  description: string;
  expected_behavior: string;
  actual_behavior: string;
  evidence_paths: string[];
  classification: string;
  status: "draft" | "queued" | "logged" | "failed" | string;
  external_bug_key?: string | null;
  last_error?: string | null;
  updated_at: string;
};

export type DefectLoggedItem = {
  id: string;
  jira_key: string;
  summary: string;
  classification: string;
  status: string;
  external_bug_key?: string | null;
  evidence_paths: string[];
};

export type DefectQueueItem = {
  idempotency_key: string;
  status: string;
  attempts: number;
  last_error?: string | null;
};

export type CodeGraphNode = {
  symbol: string;
  depth: number;
  is_seed: boolean;
};

export type CodeGraphEdge = {
  source: string;
  target: string;
  relation: string;
};

export type CodeGraphQueryData = {
  source: "graphify_mcp" | "graphify_file" | "cache" | "fallback";
  seeds: string[];
  max_depth: number;
  nodes: CodeGraphNode[];
  edges: CodeGraphEdge[];
  cache: {
    total_edges: number;
    traversed_edges: number;
    refreshed: boolean;
    refresh_warning?: string | null;
  };
};

export type CampaignRunItem = {
  id: string;
  campaign_id: string;
  source: string;
  idempotency_key: string;
  status: string;
  verdict: "go" | "conditional" | "no-go";
  override_reason?: string | null;
  override_actor?: string | null;
  summary: {
    total_stories?: number;
    blocked_invest?: number;
    total_tests?: number;
    passed_tests?: number;
    failed_tests?: number;
    flaky_tests?: number;
    pass_rate_pct?: number;
    trend_delta_pct?: number;
    risk_scope?: string;
    tm_provider?: string;
    stories?: Array<{ jira_key: string; status: string; tests: number; passed: number; failed: number }>;
  };
  artifacts: string[];
  created_at: string;
};

export type CampaignDefinitionItem = {
  id: string;
  name: string;
  campaign_type: "sprint_end" | "release_end" | "ad_hoc";
  story_keys: string[];
  risk_scope: "P0-only" | "P0+P1" | "full";
  env_name: string;
  sprint_id?: string | null;
  sprint_name?: string | null;
  campaign_owner?: string;
  owner: string;
  created_at: string;
  latest_run?: CampaignRunItem | null;
};

export type ReleaseReport = {
  release_version: string;
  decision: "Go" | "Conditional-Go" | "No-Go";
  confidence_score?: number;
  last_evaluated_at?: string;
  p0_coverage_pct: number;
  p0_pass_rate: number;
  open_p0_defects: number;
  open_p1_defects: number;
  stale_p0_tests: number;
  a11y_p0_violations: number;
  blockers: string[];
};

export type DashboardBlockerItem = {
  severity?: string;
  reason: string;
  owner?: string;
  age?: string;
};

export type DashboardExecutionSummary = {
  tests_executed_total?: number;
  tests_passed?: number;
  tests_failed?: number;
  tests_skipped?: number;
  pass_rate_pct?: number;
  execution_duration_sec?: number;
  retry_count?: number;
  flake_rate_pct?: number;
};

export type DashboardChangeSinceLastRun = {
  new_failures_count?: number;
  resolved_failures_count?: number;
  new_defects_count?: number;
  reopened_defects_count?: number;
  pass_to_fail_count?: number;
  fail_to_pass_count?: number;
  new_blockers_count?: number;
};

export type SubagentAssignmentEvent = {
  timestamp: string;
  run_id: string;
  skill_name: string;
  execution: "inline" | "fork";
  model_tier: "fast" | "reasoning";
  status: "started" | "completed" | "blocked" | "failed";
  turns_used: number;
  repair_attempts: number;
  fallback_used?: boolean;
  latency_ms?: number;
};

export type SubagentRunTrace = {
  run_id: string;
  final_verdict: string;
  events: SubagentAssignmentEvent[];
  handoff_edges?: Array<{
    from_skill: string;
    to_skill: string;
    topic: string;
    hop_depth: number;
    deduped?: boolean;
  }>;
  blackboard_events?: Array<{
    event_id: string;
    run_id: string;
    topic: string;
    source_skill: string;
    target_skill?: string | null;
    dedup_key?: string;
  }>;
  deduped_count?: number;
  fallback_count?: number;
  total_latency_ms?: number;
  created_at: string;
};

export type OptimizerProposal = {
  id: string;
  status: "ready_for_review" | "blocked_by_eval" | "approved" | "rejected" | string;
  target_file: string;
  diff_text: string;
  candidate_ids: string[];
  eval_report: {
    gate_passed?: boolean;
    routing_accuracy?: number;
    guardrail_pass_rate?: number;
    mutation_kill_rate?: number;
    [k: string]: unknown;
  };
  created_by: string;
  decided_by?: string | null;
  decision_reason?: string | null;
  created_at: string;
};

export type DashboardMetricCard = {
  value: number;
  numerator: number;
  denominator: number;
  window: string;
  source: string;
  timestamp: string;
};

export type DashboardActionItem = {
  id: string;
  category: "operational_alert" | "qa_workflow";
  severity: "critical" | "high" | "medium" | "info";
  title: string;
  description: string;
  source: string;
  owner: string;
  recommended_action: string;
  target_tab: NavTab;
  timestamp: string;
};

export type DashboardData = {
  window?: "24h" | "7d" | "all";
  last_updated?: string;
  release: ReleaseReport;
  release_health?: {
    verdict: string;
    tests_passed: number;
    tests_total: number;
    pass_rate_pct: number;
    open_risks: number;
    pending_gates: number;
    conditions: Array<{ label: string; status: "passed" | "pending" | "blocked" }>;
    source: string;
  };
  action_centre?: DashboardActionItem[];
  quality_metrics?: {
    execution_pass_rate: DashboardMetricCard;
    requirement_coverage: DashboardMetricCard;
    critical_defects: DashboardMetricCard;
    automation_stability: DashboardMetricCard;
  };
  regression_campaigns?: {
    total: number;
    completed: number;
    in_progress: number;
    pending: number;
    items: CampaignDefinitionItem[];
  };
  agentic_pipeline_progress?: {
    run_id?: string | null;
    jira_key?: string | null;
    status: string;
    updated_at?: string | null;
    steps: Array<{ step_id: string; title: string; state: string }>;
  };
  coverage?: {
    covered: number;
    needs_attention: number;
    not_tested: number;
    total: number;
    coverage_pct: number;
    source: string;
  };
  recent_activity?: Array<{
    id: string;
    timestamp: string;
    kind: string;
    title: string;
    detail: string;
    source: string;
    target_tab: NavTab;
  }>;
  next_best_actions?: Array<{
    title: string;
    action: string;
    target_tab: NavTab;
    severity: string;
  }>;
  observability?: {
    latest_trace?: SubagentRunTrace | null;
    fallback_count: number;
    total_latency_ms: number;
  };
  environment?: {
    name: string;
    base_url: string;
    is_prod: boolean;
    status_label: "prod-locked" | "sandbox";
  };
  active_sprint_readiness?: SprintReadiness | null;
  counts: Record<string, number>;
  test_types: { manual: number; api: number; sql: number; ui: number };
  flake_free_pct: number;
  quarantined_tests_count?: number;
  new_flaky_tests_since_last_run?: number;
  blocker_details?: DashboardBlockerItem[];
  execution_summary?: DashboardExecutionSummary;
  change_since_last_run?: DashboardChangeSinceLastRun;
  configured_providers: number;
  configured_integrations: number;
  circuit_breakers: CircuitBreakers;
  recent_requirements: Array<{ id: string; jira_key: string; title: string; status: string; invest_score: number }>;
  recent_defects: Array<{ id: string; cluster_signature: string; approval_status: string }>;
  latest_nfr?: NfrSuiteReport | null;
};

export const cardStyle: React.CSSProperties = {
  background: "#131a2e",
  border: "1px solid #26314f",
  borderRadius: 12,
  padding: 20,
  marginBottom: 16,
};

export const inputStyle: React.CSSProperties = {
  padding: 10,
  background: "#0b1020",
  color: "#fff",
  border: "1px solid #334155",
  borderRadius: 6,
};
