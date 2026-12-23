# Low-Level Design (LLD) — Contracts, Schemas & Interfaces

> **Scope:** Hard-to-change interfaces (SQLite Blackboard schema, Pydantic handoff contracts, `Protocol` adapters, LangGraph state/topology, and Python ↔ TypeScript runner boundary).  
> **Companion Docs:** [PLAN.md](file:///Users/sandeep/Projects/agentic-qa-pipeline/PLAN.md) | [HLD.md](file:///Users/sandeep/Projects/agentic-qa-pipeline/docs/architecture/HLD.md)

---

## 1. SQLite Blackboard & Traceability Schema

Configured in **WAL mode** (`PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;`). Managed via **SQLModel / SQLAlchemy** so v2 Postgres migration is a `DATABASE_URL` change.

```mermaid
erDiagram
    REQUIREMENTS ||--o{ TEST_PLANS : "plans"
    REQUIREMENTS ||--o{ TESTS : "covers"
    SPECS_AND_CODE ||--o{ TESTS : "grounds"
    TESTS ||--o{ RUNS : "executes"
    RUNS ||--o{ DEFECTS : "produces"
    DEFECTS ||--o{ MEMORY_ENTRIES : "feeds"

    TEST_PLANS {
        string id PK
        string requirement_id FK
        json risk_matrix_json
        string external_plan_id
        string markdown_path
        string status "draft|approved|executed|synced"
        int version
    }

    SYNC_OUTBOX {
        string id PK
        string idempotency_key UK
        string target_system "jira|confluence|testrail|github"
        json payload_json
        string status "pending|sent|failed|dead_letter"
        int attempts
        string last_error
    }

    REQUIREMENTS {
        string id PK
        string jira_key UK
        string title
        json adf_raw
        string spec_hash
        string status "needs_po_clarification|planned|manual-reviewed|automated-generated|done|needs-human|superseded|removed"
        int version
        string lease_owner
        datetime lease_expires_at
    }

    SPECS_AND_CODE {
        string id PK
        string source_type "confluence|openapi|git_diff|graphify"
        string source_id
        string content_hash
        json metadata_json
        datetime updated_at
    }

    TESTS {
        string id PK
        string requirement_id FK
        string spec_id FK
        string title
        string test_type "ui|api|a11y|security|perf"
        string technique "positive|negative|boundary|equivalence|functional|error_guessing"
        string priority "P1|P2"
        string file_path
        string external_id
        string status "draft|verified|stale|quarantined|retired"
        string spec_hash
        int version
    }

    RUNS {
        string id PK
        string test_id FK
        string commit_sha
        string skill_version
        string prompt_hash
        string model_id
        int passed_count
        int total_runs
        int random_seed
        float flake_score
        float lcp_ms
        float cls_score
        int a11y_violations
        string artifact_dir
        float cost_usd
        int tokens_used
        datetime created_at
    }

    DEFECTS {
        string id PK
        string run_id FK
        string cluster_signature
        string idempotency_key UK
        string classification "product_bug|flake|env_issue"
        json jira_draft_json
        string evidence_bundle_path
        string approval_status "pending|approved|rejected|synced"
        string rejection_reason
        int version
    }

    MEMORY_ENTRIES {
        string id PK
        string tier "episodic|semantic|procedural_candidate"
        string service_scope
        string commit_sha
        string spec_hash
        text content
        float confidence
        int failure_count
        bool invalidated
        datetime created_at
    }
```

* **FTS5 Virtual Table:** `memory_fts USING fts5(entry_id, service_scope, content)` for fast BM25 keyword search + local embedding cosine similarity for semantic deduplication.

---

## 2. Typed Handoff Contracts (Pydantic v2)

### A. `CaptureBundle` (`ego-lite` → `TestGenerator` & `TDM`)
```python
class CaptureBundle(BaseModel):
    run_id: str
    base_url: str
    feature_flags: dict[str, bool] = Field(default_factory=dict)
    encrypted_storage_state_path: str  # AES-256-GCM encrypted cookies/JWTs
    aria_tree_path: str                # Pruned accessibility tree JSON
    scrubbed_har_path: str             # DLP-scrubbed network HAR
    external_origins_detected: list[str]
    captured_at: datetime
```

### B. `AmbiguityReport` (`AmbiguityAuditor` Output)
```python
class CitationSpan(BaseModel):
    source_id: str       # e.g., "PROJ-412:description" or "openapi:/checkout"
    quote: str           # Verified substring in source payload

class AmbiguityItem(BaseModel):
    question: str
    severity: Literal["blocker", "warning"]
    category: Literal["missing_ac", "contradiction", "untestable", "boundary_gap"]
    citations: list[CitationSpan]
    delivered_story_refs: list[str] = Field(default_factory=list)  # e.g., ["PROJ-210"]
    recommended_default: str | None = None

class AmbiguityReport(BaseModel):
    jira_key: str
    invest_score: int           # 0-12
    testable_score: int         # 0-2
    items: list[AmbiguityItem]  # Capped to top 3-5 blockers for PO
    proceed_recommended: bool
```

### C. `RiskTestPlan`, `TestProposal` & `ExecutionResult`
```python
class RiskPlanItem(BaseModel):
    ac_id: str
    title: str
    likelihood: Literal["high", "medium", "low"]  # Code churn + past defect/flake history
    impact: Literal["critical", "high", "medium", "low"]  # Business criticality
    risk_tier: Literal["P0", "P1", "P2", "deferred"]
    recommended_types: list[Literal["ui", "api", "a11y"]]
    rationale: str

class RiskTestPlan(BaseModel):
    plan_id: str
    jira_key: str
    items: list[RiskPlanItem]
    out_of_scope: list[str]
    markdown_path: str          # artifacts/<run_id>/test-plan.md
    external_plan_id: str | None = None  # TestRail Plan / Xray Plan / Zephyr Cycle

class TestProposal(BaseModel):
    ac_id: str
    title: str
    test_type: Literal["ui", "api", "a11y"]
    technique: Literal["positive", "negative", "boundary", "equivalence", "functional", "error_guessing"]
    priority: Literal["P1", "P2"]
    tags: list[str]
    target_file_path: str
    code_diff: str
    data_fixtures_required: list[str]

class ExecutionResult(BaseModel):
    run_id: str
    test_id: str
    passed_count: int
    total_runs: int             # Target: 5/5
    random_seed: int = 42
    flake_score: float
    tsc_passed: bool
    eslint_passed: bool
    a11y_violations: int
    lcp_ms: float | None = None
    cls_score: float | None = None
    artifact_dir: str           # Contains trace.zip, screenshots, junit.xml
    failure_summary: str | None = None
```

### D. `DefectDraft` (`TriageDefectDrafter` Output)
```python
class DefectDraft(BaseModel):
    idempotency_key: str        # hash(jira_key + cluster_signature)
    cluster_signature: str      # From rca-clustering
    classification: Literal["product_bug", "flake", "env_issue"]
    summary: str
    repro_steps: list[str]
    expected_behavior: str
    actual_behavior: str
    evidence_paths: list[str]   # Relative to artifacts/<run_id>/
    suspected_commit_sha: str | None = None
    approval_status: Literal["pending", "approved", "rejected", "synced"] = "pending"
```

### E. `HumanSteeringEvent` & `ReleaseWaiver` (Mid-Workflow Steering)
```python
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
    actor: str
    added_jira_keys: list[str] = Field(default_factory=list)
    risk_overrides: dict[str, Literal["P0", "P1", "P2", "deferred"]] = Field(default_factory=dict)
    edge_case_prompts: list[str] = Field(default_factory=list)
    feature_flag_overrides: dict[str, bool] = Field(default_factory=dict)
    note: str | None = None
    created_at: datetime

class ReleaseWaiver(BaseModel):
    waiver_id: str
    release_version: str
    defect_or_violation_id: str
    rationale: str
    target_fix_version: str
    approved_by: str
    created_at: datetime

class SwarmEvent(BaseModel):
    event_id: str
    topic: Literal["ticket.ingested", "plan.ready", "tests.generated", "run.completed", "defect.drafted"]
    correlation_id: str
    payload_json: dict
    attempt: int = 0
    max_attempts: int = 3
    dlq_reason: str | None = None
```

---

## 3. Connector & LLM Router `Protocol` Interfaces

```python
class IssueTrackerProtocol(Protocol):
    async def get_issue(self, key: str) -> dict: ...
    async def post_comment(self, key: str, body: str, idempotency_key: str) -> str: ...
    async def create_defect(self, draft: DefectDraft) -> str: ...

class TestManagementProtocol(Protocol):
    async def list_cases(self, project_key: str) -> list[dict]: ...
    async def upsert_case(self, proposal: TestProposal, idempotency_key: str) -> str: ...
    async def upsert_test_plan(self, plan: RiskTestPlan, idempotency_key: str) -> str: ...
    async def sync_execution_run(self, external_plan_id: str, results: list[ExecutionResult]) -> str: ...

class CodeContextProtocol(Protocol):
    async def get_changed_slices(self, base_ref: str, head_ref: str) -> list[dict]: ...
    async def query_impacted_symbols(self, symbols: list[str]) -> list[str]: ...
```

* **`models.yaml` Schema (LiteLLM Router):**
  * Maps each skill (`ambiguity_auditor`, `impact_analyzer`, `test_generator`, `triage_drafter`) to `primary_model`, `fallback_models`, `temperature`, `max_tokens_per_call`, and `max_cost_usd_per_run`.

---

## 4. LangGraph State & Execution Topology

```python
class PipelineState(TypedDict):
    run_id: str
    jira_key: str
    commit_sha: str
    target_url: str
    ambiguity_report: dict | None
    capture_bundle: dict | None
    impacted_test_ids: list[str]
    proposals: list[dict]
    execution_results: list[dict]
    defect_drafts: list[dict]
    heal_attempts: int          # Max 3
    tokens_used: int
    cost_usd: float
    status: Literal["running", "awaiting_ambiguity_hitl", "awaiting_sync_hitl", "completed", "failed"]
```

```mermaid
flowchart TD
    Start(["Start Run (Check Allowlist + Budget)"]) --> Ingest["Ingest Jira + Specs + Diff"]
    Ingest --> Ambiguity["AmbiguityAuditor"]
    Ambiguity -->|"Blockers Found"| HITL1["Non-Blocking HITL: Spec Questions"]
    Ambiguity -->|"Clear / Proceed"| Impact["ImpactDedupAnalyzer"]
    HITL1 -->|"User Continues"| Impact

    Impact --> Capture["ego-lite CaptureBundle + TDM Seed"]
    Capture --> Gen["TestGenerator (in git worktree)"]
    Gen --> Gate["Deterministic Gate (tsc + eslint + AST/OpenAPI check)"]
    Gate -->|"Syntax/Symbol Error & heal < 3"| Gen
    Gate -->|"Pass"| Exec["5/5 Flake Runner + axe-core + Web Vitals"]

    Exec -->|"All 5/5 Pass"| SyncQueue["HITL Approval Queue (TestProposals)"]
    Exec -->|"Fail & heal < 3"| TriageHeal["Self-Heal or Product Bug?"]
    TriageHeal -->|"Selector/Timing Fix"| Gen
    TriageHeal -->|"Product Bug or heal >= 3"| Defect["RCA Clustering + DefectDraft"]
    Defect --> SyncQueue
```

---

## 5. Python ↔ Runner Boundary (As-Built vs. Target)

* **As-Built (v1/v1.5):**
  * **In-Process / External HTTP API Runner (`packages/runners/flake_runner.py`):** Shuffles tests with logged `random_seed` and executes `5/5` against `TestClient(sandbox-target)` (when `target_url == http://localhost:8100`) or live `httpx.Client(base_url=target_url)` for external dummy apps.
  * **Playwright TS Subprocess Runner (`packages/runners/playwright_ts_runner.py`):** Runs `npx tsc --noEmit` + shuffled `npx playwright test --reporter=json` for TypeScript UI specs.
* **Target State (v2):** Full `git worktree` + Dockerized Playwright + `eslint` + CDP Web Vitals isolation per worker.

---

## 6. Canonical Contract Matrix (Cross-Doc Source of Truth)

| Stage | LangGraph Node | Pydantic Contract | SQLite Table | Primary Gate / SLO |
| :--- | :--- | :--- | :--- | :--- |
| **0–1. Ingest & INVEST** | `ingest`, `ambiguity` | `AmbiguityReport`, `CitationSpan` | `requirements`, `steering_logs` | `invest_score >= 9` & `Testable = 2` |
| **2. Risk Planning** | `risk_plan` | `RiskTestPlan`, `RiskPlanItem` | `test_plans` | `100%` `P0` ACs mapped + ISTQB tags |
| **3. Site Exploration** | `explore` | `SiteExplorationReport`, `CaptureBundle` | `specs_and_code` | Target URL Allowlist + DLP scrubbed |
| **4. Test Generation** | `generate` | `ManualTestCase`, `TestProposal` | `tests` | Anti-weakening AST + deep-assertion gate |
| **5. 5/5 Execution** | `execute_5x5` | `ExecutionResult` (`random_seed`) | `runs` | `5/5` shuffled pass + `mutation_kill >= 80%` |
| **6. Triage & Sync** | `triage` | `DefectDraft`, `SelfHealProposal` | `defects`, `sync_outbox` | `0%` false-heal + crash-safe `SyncOutbox` |
| **7. Release Gate** | `release_check` | `ReleaseReadinessReport`, `ReleaseWaiver` | `test_plans`, `runs`, `defects` | `Go` / `Conditional-Go` (waiver) / `No-Go` |
| **Pre-2.1. Environments** | `run_pipeline` | `EnvironmentProfile` | `environments` | Allowlist-validated `base_url` + health probe |
| **2.1. NFR & Deep UX** | `/api/nfr/*` | `NfrSuiteReport`, `UsabilityUxDeepReport` | `nfr_reports` | OWASP/k6/JMeter/SARIF + Playwright/axe gate |
| **Pre-2.3a. Skill Router** | `skill_graph` (`Send`) | `SkillMetadata`, `ArtifactRef`, `SubagentTask`, `QAWorkerReport` | `artifacts/` + `artifacts_by_id` | Least-privilege `allowed-tools` + `<=2` repair loop |

---

## 7. Pre-2.3a Skill-to-Subagent Router (`skill_loader.py`, `skill_router.py`, `skill_graph.py`)

* **Progressive Discovery & Schema (`packages/agents/skill_loader.py`):**
  * Scans all 19 `skills/*/SKILL.md` files into `SkillMetadata` (`execution: inline | fork`, `model_tier: fast | reasoning`, `max_turns` default `6`, `output_schema`, `can_handoff_to`).
  * `list_skill_summaries(stage=...)` exposes lightweight `(name, description)` summaries so the planner never loads unselected `SKILL.md` bodies.
* **Least-Privilege Registries (`packages/agents/skill_router.py`):**
  * `resolve_scoped_tools` / `invoke_scoped_tool` bind **only** declared `allowed-tools` (`UndeclaredToolError` otherwise), cap `read_file` at `120` lines / `8 KB`, block `.env` / `SecretStore` paths, enforce `validate_target_url()`, and prohibit direct Jira/TestRail writes from forked workers.
  * `assemble_subagent_prompt()` builds the 3-layer prompt: (1) `SKILL.md` system prompt, (2) typed `SubagentTask` envelope + `ArtifactRef` pointers, and (3) `wrap_untrusted_data()` delimiters.
* **Isolated `Send` Execution & Bounded Confidence Loop (`packages/agents/skill_graph.py`):**
  * `OrchestratorState` (`reports` + `artifacts_by_id` reducers) is strictly isolated from `SubagentState` (no parent `messages` key—zero context bleed).
  * `route_skills` fans out up to `MAX_PARALLEL_SUBAGENTS = 3` forked workers via LangGraph `Send` (`MAX_NESTING_DEPTH = 1`).
  * `skill_subagent_worker` enforces `LLMRouter.check_budget()`, runs `Producer → Deterministic Gate → Targeted Repair` (`MAX_REPAIR_ATTEMPTS = 2` → `status="blocked"` for HITL escalation), and scrubs outputs with `scrub_secrets()`.
