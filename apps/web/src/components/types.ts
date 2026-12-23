import React from "react";

export type NavTab = "dashboard" | "requirements" | "testdata" | "wizard" | "nfr" | "campaigns" | "traceability" | "release" | "configs";
export type WizardStage = "scope" | "invest" | "plan" | "explore" | "proposals" | "execute" | "healer";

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
  nfr_report?: NfrSuiteReport | null;
};

export type TraceabilityData = {
  counts?: Record<string, number>;
  requirements?: Array<{ id: string; jira_key: string; title: string; status: string; invest_score: number }>;
  test_plans?: Array<{ id: string; markdown_path: string; status: string }>;
  tests?: Array<{ id: string; title: string; test_type: string; file_path: string; status: string }>;
  runs?: Array<{ id: string; test_id: string; passed_count: number; total_runs: number; artifact_dir: string }>;
  defects?: Array<{ id: string; cluster_signature: string; approval_status: string; evidence_bundle_path: string }>;
  synced_bugs?: Record<string, { summary: string; classification: string }>;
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
};

export type SubagentRunTrace = {
  run_id: string;
  final_verdict: string;
  events: SubagentAssignmentEvent[];
  created_at: string;
};

export type DashboardData = {
  release: ReleaseReport;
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
