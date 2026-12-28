"""Typed Pydantic v2 handoff contracts (LLD.md Section 2)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class CaptureBundle(BaseModel):
    run_id: str
    base_url: str
    feature_flags: dict[str, bool] = Field(default_factory=dict)
    encrypted_storage_state_path: str
    aria_tree_path: str
    scrubbed_har_path: str
    external_origins_detected: list[str] = Field(default_factory=list)
    captured_at: datetime = Field(default_factory=utc_now)


class CitationSpan(BaseModel):
    source_id: str
    quote: str


class AmbiguityItem(BaseModel):
    question: str
    severity: Literal["blocker", "warning"]
    category: Literal["missing_ac", "contradiction", "untestable", "boundary_gap"]
    citations: list[CitationSpan] = Field(default_factory=list)
    delivered_story_refs: list[str] = Field(default_factory=list)
    recommended_default: str | None = None


class AmbiguityReport(BaseModel):
    jira_key: str
    invest_score: int = Field(ge=0, le=12)
    testable_score: int = Field(ge=0, le=2)
    invest_breakdown: dict[str, int] = Field(default_factory=dict)
    items: list[AmbiguityItem] = Field(default_factory=list)
    proceed_recommended: bool


class RiskPlanItem(BaseModel):
    ac_id: str
    title: str
    likelihood: Literal["high", "medium", "low"]
    impact: Literal["critical", "high", "medium", "low"]
    risk_tier: Literal["P0", "P1", "P2", "deferred"]
    recommended_types: list[Literal["ui", "api", "a11y", "sql"]]
    istqb_techniques: list[str] = Field(default_factory=list)
    rationale: str


class RiskTestPlan(BaseModel):
    plan_id: str
    jira_key: str
    items: list[RiskPlanItem] = Field(default_factory=list)
    out_of_scope: list[str] = Field(default_factory=list)
    markdown_path: str
    external_plan_id: str | None = None


class TestProposal(BaseModel):
    ac_id: str
    title: str
    test_type: Literal["ui", "api", "a11y", "sql"]
    technique: Literal["positive", "negative", "boundary", "equivalence", "functional", "error_guessing"]
    priority: Literal["P0", "P1", "P2"]
    tags: list[str] = Field(default_factory=list)
    target_file_path: str
    code_diff: str
    data_fixtures_required: list[str] = Field(default_factory=list)


class GenerationGap(BaseModel):
    """A criterion that produced no script. It is never counted as coverage."""

    ac_id: str
    title: str
    check_type: Literal["api", "sql"]
    status: Literal["not_generated"] = "not_generated"
    priority: Literal["P0", "P1", "P2"] = "P2"
    reason: str


class ManualTestStep(BaseModel):
    step_number: int
    action: str
    expected_result: str
    test_data: str = ""


class ManualTestCase(BaseModel):
    ac_id: str
    title: str
    preconditions: list[str] = Field(default_factory=list)
    steps: list[ManualTestStep] = Field(default_factory=list)
    istqb_technique: str
    priority: Literal["P0", "P1", "P2"]
    grounded_ui_elements: list[str] = Field(default_factory=list)
    grounded_api_endpoints: list[str] = Field(default_factory=list)


class SiteExplorationReport(BaseModel):
    base_url: str
    ui_elements: list[dict] = Field(default_factory=list)
    api_operations: list[dict] = Field(default_factory=list)
    ui_to_api_links: list[str] = Field(default_factory=list)
    explored_at: datetime = Field(default_factory=utc_now)


class ExecutionResult(BaseModel):
    run_id: str
    test_id: str
    passed_count: int
    total_runs: int
    random_seed: int = 42
    flake_score: float
    tsc_passed: bool
    eslint_passed: bool
    a11y_violations: int = 0
    lcp_ms: float | None = None
    cls_score: float | None = None
    artifact_dir: str
    failure_summary: str | None = None


class DefectDraft(BaseModel):
    idempotency_key: str
    cluster_signature: str
    classification: Literal["product_bug", "flake", "env_issue"]
    summary: str
    repro_steps: list[str] = Field(default_factory=list)
    expected_behavior: str
    actual_behavior: str
    evidence_paths: list[str] = Field(default_factory=list)
    suspected_commit_sha: str | None = None
    approval_status: Literal["pending", "approved", "rejected", "synced"] = "pending"


class HumanSteeringEvent(BaseModel):
    event_id: str
    run_id: str
    checkpoint: Literal[
        "ambiguity_auditor",
        "risk_test_plan",
        "tdm_capture",
        "post_test_gen",
        "triage_defect",
        "release_readiness",
    ]
    actor_id: str
    actor_role: Literal["viewer", "qa_sdet", "release_lead", "admin"] = "qa_sdet"
    added_jira_keys: list[str] = Field(default_factory=list)
    risk_overrides: dict[str, Literal["P0", "P1", "P2", "deferred"]] = Field(default_factory=dict)
    edge_case_prompts: list[str] = Field(default_factory=list)
    feature_flag_overrides: dict[str, bool] = Field(default_factory=dict)
    note: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class PipelineRunRequest(BaseModel):
    jira_key: str = Field(default="SHOP-101", pattern=r"^[A-Z]+-\d+$")
    target_url: str | None = None
    env_name: str | None = None
    mode: Literal["hitl", "autonomous"] = "hitl"
    autonomous_external_writes_enabled: bool = False
    include_nfr: bool = False
    nfr_workers: list[str] = Field(default_factory=lambda: ["security", "performance", "usability"])
    steering: HumanSteeringEvent | None = None


class AutonomousWriteGuard(BaseModel):
    mode: Literal["hitl", "autonomous"]
    external_writes_enabled: bool
    external_writes_verified: bool
    external_writes_performed: bool
    reasons: list[str] = Field(default_factory=list)


class ReleaseWaiver(BaseModel):
    waiver_id: str
    release_version: str
    defect_or_violation_id: str
    rationale: str
    target_fix_version: str
    approved_by: str
    actor_role: Literal["release_lead", "admin"] = "release_lead"
    created_at: datetime = Field(default_factory=utc_now)


class CircuitBreakerConfig(BaseModel):
    max_cost_usd_per_run: float = Field(default=2.0, ge=0.05, le=100.0)
    max_tokens_per_run: int = Field(default=100_000, ge=1000, le=2_000_000)
    max_heal_attempts: int = Field(default=3, ge=0, le=5)
    max_consecutive_tool_failures: int = Field(default=3, ge=1, le=10)
    enforce_target_allowlist: bool = True
    require_hitl_on_sync: bool = True


class EnvironmentProfile(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    base_url: str
    openapi_url: str | None = None
    feature_flags: dict[str, bool] = Field(default_factory=dict)
    auth_persona: str = "standard_user"
    health_path: str = "/health"
    is_default: bool = False
    is_prod: bool = False


class SecurityFinding(BaseModel):
    finding_id: str
    category: Literal["idor_bola", "rbac_matrix", "openapi_fuzz", "headers_baseline", "zap_baseline"]
    owasp_category: str = ""
    severity: Literal["critical", "high", "medium", "low"]
    endpoint: str
    summary: str
    passed: bool
    evidence: str = ""


class SecurityScanReport(BaseModel):
    target_url: str
    env_name: str
    findings: list[SecurityFinding] = Field(default_factory=list)
    critical_count: int = 0
    high_count: int = 0
    passed: bool = True
    artifacts: list[str] = Field(default_factory=list)


class PerformanceEndpointMetric(BaseModel):
    endpoint: str
    requests: int
    p50_ms: float
    p90_ms: float = 0.0
    p95_ms: float
    p99_ms: float
    rps: float = 0.0
    error_rate_pct: float
    baseline_p95_ms: float | None = None
    baseline_p99_ms: float | None = None
    budget_p95_ms: float | None = None
    delta_p95_pct: float | None = None
    delta_p99_pct: float | None = None
    regression_pct: float | None = None
    passed: bool = True


class PerformanceReport(BaseModel):
    target_url: str
    env_name: str
    profile: Literal["smoke", "load", "stress", "soak"] = "smoke"
    k6_script_path: str
    k6_script_content: str = ""
    locust_script_path: str = ""
    locust_script_content: str = ""
    metrics: list[PerformanceEndpointMetric] = Field(default_factory=list)
    passed: bool = True


class UxAuditItem(BaseModel):
    viewport: Literal["desktop-1280x800", "mobile-390x844"]
    check_name: str
    severity: Literal["critical", "warning", "info"]
    passed: bool
    detail: str


class UsabilityUxReport(BaseModel):
    target_url: str
    env_name: str
    items: list[UxAuditItem] = Field(default_factory=list)
    keyboard_nav_passed: bool = True
    passed: bool = True
    summary: str = ""


class UxDeepViolation(BaseModel):
    rule_id: str
    impact: Literal["critical", "serious", "moderate", "minor"]
    flow: str
    viewport: str
    selector: str = ""
    summary: str


class UxDeepFlowResult(BaseModel):
    flow: str
    viewport: Literal["desktop-1280x800", "mobile-390x844"]
    keyboard_steps: int = 0
    focus_visible_passed: bool = True
    accessible_names_passed: bool = True
    axe_violations: list[UxDeepViolation] = Field(default_factory=list)
    screenshot_path: str = ""
    baseline_screenshot_path: str = ""
    visual_diff_pct: float = 0.0
    layout_diff_pct: float = 0.0
    vision_rubric_summary: str = ""
    passed: bool = True


class UsabilityUxDeepReport(BaseModel):
    run_id: str
    target_url: str
    env_name: str
    overall_passed: bool = True
    flows: list[UxDeepFlowResult] = Field(default_factory=list)
    axe_critical_count: int = 0
    axe_serious_count: int = 0
    artifacts: list[str] = Field(default_factory=list)


class SkillMetadata(BaseModel):
    name: str
    description: str
    execution: Literal["inline", "fork"] = "inline"
    model_tier: Literal["fast", "reasoning"] = "fast"
    max_turns: int = Field(default=6, ge=1, le=30)
    tools: list[str] = Field(default_factory=list)
    output_schema: str | None = None
    can_handoff_to: list[str] = Field(default_factory=list)
    stage: str = "general"


class ArtifactRef(BaseModel):
    artifact_id: str
    kind: str
    path: str
    sha256: str = ""
    one_line_summary: str = ""


class SubagentTask(BaseModel):
    objective: str
    jira_key: str = ""
    env_name: str = "local-sandbox"
    target_url: str = "http://localhost:8100"
    input_artifacts: list[ArtifactRef] = Field(default_factory=list)
    steering_constraints: list[str] = Field(default_factory=list)
    untrusted_context: dict[str, str] = Field(default_factory=dict)
    output_contract: str = "QAWorkerReport"


class QAWorkerReport(BaseModel):
    skill_name: str
    status: Literal["passed", "failed", "healed", "blocked"]
    summary: str
    artifacts: list[ArtifactRef] = Field(default_factory=list)
    structured_payload: dict = Field(default_factory=dict)
    tokens_used: int = 0
    cost_usd: float = 0.0
    turns_used: int = 1
    repair_attempts: int = 0
    fallback_used: bool = False
    latency_ms: float = 0.0


class SubagentAssignmentEvent(BaseModel):
    timestamp: datetime = Field(default_factory=utc_now)
    run_id: str
    skill_name: str
    execution: Literal["inline", "fork"]
    model_tier: Literal["fast", "reasoning"] = "fast"
    status: Literal["started", "completed", "blocked", "failed"]
    turns_used: int = 0
    repair_attempts: int = 0
    fallback_used: bool = False
    latency_ms: float = 0.0


class BlackboardEvent(BaseModel):
    event_id: str
    run_id: str
    topic: Literal["ambiguity.audited", "plan.ready", "execution.failed", "heal.proposed", "defect.drafted"]
    source_skill: str
    target_skill: str | None = None
    dedup_key: str = ""
    payload: dict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class SwarmHandoffEdge(BaseModel):
    from_skill: str
    to_skill: str
    topic: str
    hop_depth: int = 1
    deduped: bool = False


class SubagentRunTrace(BaseModel):
    run_id: str
    final_verdict: str
    events: list[SubagentAssignmentEvent] = Field(default_factory=list)
    handoff_edges: list[SwarmHandoffEdge] = Field(default_factory=list)
    blackboard_events: list[BlackboardEvent] = Field(default_factory=list)
    deduped_count: int = 0
    fallback_count: int = 0
    total_latency_ms: float = 0.0
    created_at: datetime = Field(default_factory=utc_now)


class EscapedDefectReport(BaseModel):
    postmortem_id: str
    jira_key: str
    telemetry_source: Literal["sentry", "datadog", "grafana", "jira"] = "sentry"
    error_signature: str
    linked_requirement_id: str | None = None
    linked_test_ids: list[str] = Field(default_factory=list)
    regression_proposal: TestProposal
    memory_entry_id: str
    markdown_path: str


class SpecDriftItem(BaseModel):
    drift_type: Literal["undocumented_endpoint", "missing_endpoint", "ac_mismatch"]
    subject: str
    detail: str


class SpecDriftReport(BaseModel):
    drift_id: str
    jira_key: str
    drifts: list[SpecDriftItem] = Field(default_factory=list)
    drift_detected: bool = False
    confluence_draft_markdown: str = ""
    markdown_path: str = ""


class NfrSuiteReport(BaseModel):
    run_id: str
    target_url: str
    env_name: str
    security: SecurityScanReport | None = None
    performance: PerformanceReport | None = None
    usability: UsabilityUxReport | None = None
    overall_passed: bool = True


class HardeningConfig(BaseModel):
    sqlcipher_profile_enabled: bool = False
    dlp_profile: Literal["basic", "presidio"] = "basic"
    retention_ttl_days: int = Field(default=30, ge=1, le=3650)


class HardeningStatus(BaseModel):
    config: HardeningConfig
    sqlcipher_runtime_available: bool = False
    sqlcipher_key_configured: bool = False
    sqlcipher_profile_active: bool = False
    presidio_runtime_available: bool = False



