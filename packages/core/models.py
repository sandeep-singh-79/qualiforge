"""SQLModel Blackboard & Traceability Graph tables (LLD.md Section 1)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


def _uid() -> str:
    return uuid4().hex[:12]


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Requirement(SQLModel, table=True):
    __tablename__ = "requirements"

    id: str = Field(default_factory=_uid, primary_key=True)
    jira_key: str = Field(index=True, unique=True)
    title: str
    adf_raw_json: str = "{}"
    spec_hash: str
    status: str = Field(default="planned", index=True)
    invest_score: int = 0
    sprint_id: Optional[str] = Field(default=None, index=True)
    sprint_name: Optional[str] = None
    sprint_state: Optional[str] = Field(default=None, index=True)  # active | future | closed | backlog | unknown
    assignee: str = Field(default="Unassigned", index=True)
    version: int = 1
    lease_owner: Optional[str] = None
    lease_expires_at: Optional[datetime] = None
    updated_at: datetime = Field(default_factory=_now)


class TestPlan(SQLModel, table=True):
    __tablename__ = "test_plans"

    id: str = Field(default_factory=_uid, primary_key=True)
    requirement_id: str = Field(foreign_key="requirements.id", index=True)
    risk_matrix_json: str = "[]"
    external_plan_id: Optional[str] = None
    markdown_path: str = ""
    status: str = Field(default="draft", index=True)
    version: int = 1
    created_at: datetime = Field(default_factory=_now)


class SpecAndCode(SQLModel, table=True):
    __tablename__ = "specs_and_code"

    id: str = Field(default_factory=_uid, primary_key=True)
    source_type: str  # confluence | openapi | git_diff | graphify
    source_id: str = Field(index=True)
    content_hash: str
    metadata_json: str = "{}"
    updated_at: datetime = Field(default_factory=_now)


class CodeGraphEdge(SQLModel, table=True):
    __tablename__ = "code_graph_edges"
    __table_args__ = (
        UniqueConstraint("source_symbol", "target_symbol", "relation", "provider", name="uq_code_graph_edge"),
    )

    id: str = Field(default_factory=_uid, primary_key=True)
    source_symbol: str = Field(index=True)
    target_symbol: str = Field(index=True)
    relation: str = Field(default="calls", index=True)
    provider: str = Field(default="graphify", index=True)
    source_file: Optional[str] = None
    target_file: Optional[str] = None
    graph_hash: Optional[str] = Field(default=None, index=True)
    updated_at: datetime = Field(default_factory=_now, index=True)


class TestCase(SQLModel, table=True):
    __tablename__ = "tests"

    id: str = Field(default_factory=_uid, primary_key=True)
    requirement_id: str = Field(foreign_key="requirements.id", index=True)
    spec_id: Optional[str] = Field(default=None, foreign_key="specs_and_code.id")
    title: str
    test_type: str = "ui"  # ui | api | a11y | security | perf
    technique: str = "functional"
    priority: str = "P1"
    file_path: str = ""
    external_id: Optional[str] = None
    status: str = Field(default="draft", index=True)
    spec_hash: str = ""
    version: int = 1


class TestRun(SQLModel, table=True):
    __tablename__ = "runs"

    id: str = Field(default_factory=_uid, primary_key=True)
    test_id: str = Field(foreign_key="tests.id", index=True)
    commit_sha: str = "local"
    skill_version: str = "0.1.0"
    prompt_hash: str = ""
    model_id: str = ""
    passed_count: int = 0
    total_runs: int = 5
    random_seed: int = 42
    flake_score: float = 0.0
    lcp_ms: Optional[float] = None
    cls_score: Optional[float] = None
    a11y_violations: int = 0
    artifact_dir: str = ""
    cost_usd: float = 0.0
    tokens_used: int = 0
    env_name: str = "local-sandbox"
    feature_flags_json: str = "{}"
    created_at: datetime = Field(default_factory=_now)


class EnvironmentRow(SQLModel, table=True):
    __tablename__ = "environments"

    id: str = Field(default_factory=_uid, primary_key=True)
    name: str = Field(index=True, unique=True)
    base_url: str
    openapi_url: Optional[str] = None
    feature_flags_json: str = "{}"
    auth_persona: str = "standard_user"
    health_path: str = "/health"
    is_default: bool = False
    is_prod: bool = False
    updated_at: datetime = Field(default_factory=_now)


class NfrReportRow(SQLModel, table=True):
    __tablename__ = "nfr_reports"

    id: str = Field(default_factory=_uid, primary_key=True)
    run_id: str = Field(index=True, unique=True)
    source_run_id: Optional[str] = Field(default=None, index=True)
    env_name: str = "local-sandbox"
    target_url: str = "http://localhost:8100"
    overall_passed: bool = False
    report_json: str = "{}"
    created_at: datetime = Field(default_factory=_now)


class SubagentTraceRow(SQLModel, table=True):
    __tablename__ = "subagent_traces"

    id: str = Field(default_factory=_uid, primary_key=True)
    run_id: str = Field(index=True, unique=True)
    final_verdict: str = "passed"
    trace_json: str = "{}"
    created_at: datetime = Field(default_factory=_now)


class Defect(SQLModel, table=True):
    __tablename__ = "defects"

    id: str = Field(default_factory=_uid, primary_key=True)
    run_id: str = Field(foreign_key="runs.id", index=True)
    cluster_signature: str
    idempotency_key: str = Field(unique=True, index=True)
    classification: str = "product_bug"
    jira_draft_json: str = "{}"
    evidence_bundle_path: str = ""
    approval_status: str = Field(default="pending", index=True)
    approved_by: Optional[str] = None
    actor_role: Optional[str] = None
    rejection_reason: Optional[str] = None
    version: int = 1


class DefectDraftItem(SQLModel, table=True):
    __tablename__ = "defect_drafts"

    id: str = Field(default_factory=_uid, primary_key=True)
    jira_key: str = Field(index=True)
    summary: str
    description: str = ""
    expected_behavior: str = ""
    actual_behavior: str = ""
    evidence_json: str = "[]"
    classification: str = "product_bug"
    status: str = Field(default="draft", index=True)  # draft | queued | logged | failed
    external_bug_key: Optional[str] = None
    idempotency_key: Optional[str] = Field(default=None, unique=True, index=True)
    last_error: Optional[str] = None
    created_by: str = "ui-user"
    updated_at: datetime = Field(default_factory=_now)
    created_at: datetime = Field(default_factory=_now)


class MemoryEntry(SQLModel, table=True):
    __tablename__ = "memory_entries"

    id: str = Field(default_factory=_uid, primary_key=True)
    tier: str = Field(index=True)  # episodic | semantic | procedural_candidate
    service_scope: str = Field(index=True)
    commit_sha: str = ""
    spec_hash: str = ""
    content: str
    confidence: float = 1.0
    failure_count: int = 0
    invalidated: bool = False
    promoted: bool = False
    promoted_at: Optional[datetime] = None
    promoted_by: Optional[str] = None
    provenance_json: str = "{}"
    created_at: datetime = Field(default_factory=_now)


class SteeringLog(SQLModel, table=True):
    __tablename__ = "steering_logs"

    id: str = Field(default_factory=_uid, primary_key=True)
    run_id: str = Field(index=True)
    checkpoint: str
    actor_id: str
    actor_role: str = "qa_sdet"
    payload_json: str = "{}"
    created_at: datetime = Field(default_factory=_now)


class SyncOutbox(SQLModel, table=True):
    __tablename__ = "sync_outbox"

    id: str = Field(default_factory=_uid, primary_key=True)
    idempotency_key: str = Field(unique=True, index=True)
    semantic_key: Optional[str] = Field(default=None, index=True)
    external_id: Optional[str] = None
    target_system: str = Field(index=True)  # jira | confluence | testrail | github
    operation: str
    payload_json: str = "{}"
    status: str = Field(default="pending", index=True)  # pending | processing | sent | failed | dead_letter
    processing_started_at: Optional[datetime] = None
    attempts: int = 0
    max_attempts: int = 3
    last_error: Optional[str] = None
    created_at: datetime = Field(default_factory=_now)


class ConnectorIdempotency(SQLModel, table=True):
    __tablename__ = "connector_idempotency"
    __table_args__ = (
        UniqueConstraint("provider", "idempotency_key", name="uq_connector_provider_idem_key"),
    )

    id: str = Field(default_factory=_uid, primary_key=True)
    provider: str = Field(index=True)
    idempotency_key: str = Field(index=True)
    external_id: str
    created_at: datetime = Field(default_factory=_now)


class CampaignDefinition(SQLModel, table=True):
    __tablename__ = "campaign_definitions"

    id: str = Field(default_factory=_uid, primary_key=True)
    name: str
    campaign_type: str = Field(default="sprint_end", index=True)  # sprint_end | release_end | ad_hoc
    story_keys_json: str = "[]"
    risk_scope: str = "P0+P1"  # P0-only | P0+P1 | full
    env_name: str = "local-sandbox"
    sprint_id: Optional[str] = Field(default=None, index=True)
    sprint_name: Optional[str] = None
    campaign_owner: str = "qa-lead"
    owner: str = "qa-lead"
    version: int = 1
    lease_owner: Optional[str] = None
    lease_expires_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class CampaignRun(SQLModel, table=True):
    __tablename__ = "campaign_runs"

    id: str = Field(default_factory=_uid, primary_key=True)
    campaign_id: str = Field(foreign_key="campaign_definitions.id", index=True)
    source: str = Field(default="ui_manual", index=True)  # ui_manual | ci_scheduled | external_import
    idempotency_key: str = Field(unique=True, index=True)
    status: str = Field(default="completed", index=True)
    verdict: str = Field(default="go", index=True)  # go | conditional | no-go
    override_reason: Optional[str] = None
    override_actor: Optional[str] = None
    summary_json: str = "{}"
    artifacts_json: str = "[]"
    created_at: datetime = Field(default_factory=_now)


class TdmLease(SQLModel, table=True):
    __tablename__ = "tdm_leases"

    id: str = Field(primary_key=True)  # resource key (for example: env:local-sandbox)
    resource_key: str = Field(index=True, unique=True)
    lease_owner: Optional[str] = Field(default=None, index=True)
    lease_expires_at: Optional[datetime] = Field(default=None, index=True)
    last_cleanup_status: str = Field(default="unknown", index=True)  # unknown | cleaned | failed
    last_run_id: Optional[str] = Field(default=None, index=True)
    updated_at: datetime = Field(default_factory=_now)


class GenerationGapRow(SQLModel, table=True):
    """Criteria that produced no script in a run. Never counted as test coverage."""

    __tablename__ = "generation_gaps"

    id: str = Field(default_factory=_uid, primary_key=True)
    run_id: str = Field(index=True)
    jira_key: str = Field(index=True)
    ac_id: str
    title: str
    check_type: str  # api | sql
    priority: str = "P2"  # P0 | P1 | P2
    status: str = "not_generated"
    reason: str
    created_at: datetime = Field(default_factory=_now)


class ExecutionPlanRow(SQLModel, table=True):
    __tablename__ = "execution_plans"

    id: str = Field(default_factory=_uid, primary_key=True)
    run_id: str = Field(index=True, unique=True)
    jira_key: str = Field(index=True)
    phase: str = Field(default="ingest", index=True)
    goal: str = ""
    assumptions_json: str = "[]"
    open_questions_json: str = "[]"
    steps_json: str = "[]"
    decisions_json: str = "[]"
    status: str = Field(default="running", index=True)
    updated_at: datetime = Field(default_factory=_now)
    created_at: datetime = Field(default_factory=_now)


class DecisionLogRow(SQLModel, table=True):
    __tablename__ = "decision_log"

    id: str = Field(default_factory=_uid, primary_key=True)
    run_id: str = Field(index=True)
    jira_key: str = Field(index=True)
    commit_sha: str = Field(default="local", index=True)
    category: str = Field(default="general", index=True)
    decision: str
    rationale: str = ""
    alternatives_json: str = "[]"
    owner: str = "system"
    superseded_by: Optional[str] = None
    stale_flag: bool = False
    created_at: datetime = Field(default_factory=_now)


class ConcurrencyEventRow(SQLModel, table=True):
    __tablename__ = "concurrency_events"

    id: str = Field(default_factory=_uid, primary_key=True)
    event_type: str = Field(index=True)  # occ_conflict | lease_reclaimed | lease_contention
    entity: str = Field(index=True)
    record_id: str = Field(index=True)
    detail: str = ""
    created_at: datetime = Field(default_factory=_now)


class OptimizerProposalRow(SQLModel, table=True):
    __tablename__ = "optimizer_proposals"

    id: str = Field(default_factory=_uid, primary_key=True)
    status: str = Field(default="ready_for_review", index=True)  # ready_for_review | blocked_by_eval | approved | rejected
    target_file: str = "KNOWLEDGE_MAP.md"
    diff_text: str = ""
    proposed_content: str = ""
    candidate_ids_json: str = "[]"
    eval_report_json: str = "{}"
    created_by: str = "optimizer"
    decided_by: Optional[str] = None
    decision_reason: Optional[str] = None
    created_at: datetime = Field(default_factory=_now)
