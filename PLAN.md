# Agentic QA Pipeline — Architecture & Roadmap Plan (v1 → v2)

> **Core Philosophy:** *Deeper, not broader.* Instead of building a shallow LLM wrapper that generates generic test ideas, this system implements a **closed-loop, grounded, verifiable STLC vertical**:
> **Requirement & Spec Ingestion → Ambiguity & Impact Gate → Grounded Test Generation → Isolated Execution (`5/5` Flake Gate) → Evidence-Backed HITL Sync.**

---

## 1. System Architecture & Tech Stack

| Layer | v1 Choice (Local-First, Zero-Infra) | v2 Upgrade Path (Team / Swarm Scale) |
| :--- | :--- | :--- |
| **Frontend (Zero-QA-Experience UI)** | **Next.js (App Router, TS) + Tailwind + shadcn/ui** + Collapsible Left Sidebar (`☰`) + Stage Sub-Tabs (Wizard, Traceability, separate Configs screen) | Same UI + Multi-user Auth + Stage Sub-Tabs for Release Readiness, Self-Healing & Live Swarm |
| **Backend & Streaming** | **Python 3.12 + FastAPI** (SSE/WebSockets for live agent progress) + **CLI (`qa-pipe`)** | Distributed FastAPI + Worker Queue |
| **Agent Orchestration** | **LangGraph** (`SqliteSaver` HITL checkpoints) + **PydanticAI** (strict typed schemas) | **Multi-Agent Swarm** over typed Blackboard + Event Bus + Arbiter Gate |
| **Browser & Exploratory** | **`ego-lite` (`ego-browser`)** (human auth handoff, exploratory ARIA/HAR capture) + **Headless Playwright** (Docker/local `5/5` gate) | Parallel containerized Playwright + `ego-lite` workers |
| **Code & Spec Grounding** | **Tree-sitter** diff slicing + **OpenAPI/JSON Schema** parsers (+ optional **Graphify `graphifyy`** MCP) | **Graphify MCP** across multi-repo microservices |
| **State, Traceability & Memory** | **SQLite (WAL mode + FTS5 + `sqlite-vec`)** + **Markdown** (`knowledge/`, `artifacts/`) | **Postgres + `pgvector`** (portable SQLModel schema; search adapter swaps FTS5 → `pgvector` via `MemorySearchProtocol`) |
| **Test Data Management (TDM)** | **Polyfactory / Faker** + **SQLite snapshot-copy isolation** (`cp seed.db run_<id>.db`) + **Presidio** PII scrubbing | Ephemeral Postgres schema/branch-per-worker + Testcontainers |
| **Observability & Evals** | **OpenTelemetry + Langfuse** + **Mutation/Fault-Injection Harness** + Golden-Set Evals | Automated CI regression gates + drift alerting |

---

## 2. Data Model, Traceability Graph & 4-Tier Memory

All agents communicate via **typed blackboard state** in SQLite (`pipeline.db`), never raw conversational transcripts.

### A. STLC Traceability Graph (SQLite)
Links every artifact bidirectionally so requirement or code changes automatically mark downstream tests `stale`:
* `requirements` (`id`, `jira_key`, `adf_raw`, `spec_hash`, `status`)
* `test_plans` (`id`, `requirement_id`, `risk_matrix_json`, `external_plan_id` [TestRail Plan / Xray Test Plan / Zephyr Cycle], `markdown_path`, `status` [draft/approved/executed/synced])
* `specs_and_code` (`id`, `source_type` [confluence/openapi/git_diff], `source_id`, `content_hash`)
* `tests` (`id`, `title`, `type` [ui/api/a11y/security/perf], `file_path`, `external_id` [TestRail/Xray], `status` [draft/verified/stale/quarantined], `spec_hash`)
* `runs` (`id`, `test_id`, `commit_sha`, `passed_count`, `total_runs`, `flake_score`, `lcp_ms`, `a11y_violations`, `artifact_dir`)
* `defects` (`id`, `run_id`, `jira_draft_json`, `evidence_bundle_path`, `classification` [product_bug/flake/env_issue], `approval_status`)

### B. 4-Tier Memory Architecture
1. **Working Memory (Per-Run):** LangGraph checkpoint state (`SqliteSaver`). Cleared/archived on completion.
2. **Episodic Memory (Run Outcomes):** SQLite + FTS5/`sqlite-vec` storing past test failures, workarounds, and root causes—with **confidence decay** (auto-invalidated after 2 failed reuses).
3. **Semantic / App Knowledge (Living Spec):** Hash-bound rules, auth flows, and locator maps. Filtered by `commit_sha` / `spec_hash` *before* retrieval (Target SLO: `<1%` stale-memory rate).
4. **Procedural Memory (Skills & Fixtures):** Git-versioned `.md` files in `knowledge/` (domain rules, approved Page Object patterns, Graphify `GRAPH_REPORT.md`). Promoted **only** after passing the `5/5` flake gate + human approval.

---

## 3. Test Data Management (TDM) & Guardrails

* **Schema-Driven Synthetic Data:** Generated via `Polyfactory` + `Faker` directly from OpenAPI/Pydantic models (never LLM-invented raw JSON).
* **Per-Run / Per-Worker Isolation:** Each execution gets an isolated DB copy (`cp seed.db runs/<run_id>.db`) or unique `run_id` tenant namespace—enabling **random-order** and **parallel** test execution with `<1%` data-induced flakes.
* **PII & Secret Scrubbing:** All HAR files, DB snapshots, and logs pass through **Microsoft Presidio** + regex/entropy scanners *before* entering any LLM prompt.
* **Deterministic Network Stubs:** Captured `ego-lite` HARs and OpenAPI specs can be compiled into Playwright `page.route()` mocks for hard-to-reproduce edge cases (e.g., `504` gateway timeouts).

---

## 4. Evals, Anti-Hallucination, Drift & Token Management

> Full metrics, **INVEST** & unit-test entry gates, rubrics, benchmarks, and the **v2.x Self-Improvement Loop** are detailed in [EVALS_AND_SELF_IMPROVEMENT.md](file:///Users/sandeep/Projects/agentic-qa-pipeline/docs/architecture/EVALS_AND_SELF_IMPROVEMENT.md).

### Per-Skill Quality Gates
| Skill | Deterministic Gate (Fast/Cheap) | Offline / Golden-Set Eval |
| :--- | :--- | :--- |
| **Ambiguity Auditor** | Strict JSON schema; `cosine_sim < 0.85` vs. existing Jira comments; exact `source_id` + quote citation check. | Precision/Recall on 20–50 historical tickets with known spec gaps (`<15%` false positives). |
| **Impact & Dedup Analyzer** | Every referenced file/test ID exists in repo or Test Management; idempotent per `commit_sha`. | `Recall@K` against historical PRs' impacted tests. |
| **Test Generator** | 100% syntax/lint pass; AST cross-check against OpenAPI & live ARIA tree; **`5/5` consecutive pass** in sandbox. | **Mutation / Fault-Injection Kill Rate `>80%`** (tests must *fail* on buggy builds and *pass* on fixes). |
| **Triage & Defect Drafter** | Mandatory evidence bundle (repro steps, HAR/log snippet, trace link, SHA); Jira duplicate check (`<0.80`). | Root-cause localization accuracy vs. actual fix commits. |

### Token & Context Management
* **Progressive Disclosure:** Pass Tree-sitter changed hunks, compact Jira AC diffs, and pruned ARIA trees—never full files or raw HTML.
* **Artifact Externalization:** Store HARs, traces, and logs in `artifacts/<run_id>/` and pass short IDs in state.
* **Hard Budgets:** Per-skill token caps + max `3` self-heal retries before escalating to HITL. Track **Cost per Verified Test** and **Tokens per Accepted Bug Draft** in Langfuse.

---

## 5. Phased Roadmap (v1 → v2)

### Validation Modes (Explicit Scope)
1. **Mock / In-Process Sandbox Mode (v1 Default):** Uses `MockJiraAdapter` / `MockTestManagementAdapter` and in-process `sandbox-target/` (`http://localhost:8100`) for fast, zero-dependency testing & mutation evals.
2. **Dummy Target App Mode (EventHub / Localhost):** Uses mock/local Jira tickets against a real running external HTTP/UI target (e.g., EventHub or `http://localhost:<port>`) via real `httpx` + Playwright execution (fails fast if unreachable).
3. **Enterprise Live Mode (v1.5+):** Connects live Jira v3, Confluence v2, TestRail/Xray, and staging preview URLs via `SecretStore` & `SyncOutbox`.

### v1: Deep Closed-Loop MVP (Local-First & Verifiable)
* **Goal:** End-to-end working app that a non-tester can use via Web UI (and an SDET via CLI) against a realistic local target app with seeded bugs.
* **Phase 1.1 — Foundation & Sandbox Target:**
  * Scaffold monorepo (`apps/web`, `apps/api`, `packages/core`, `evals/`, `sandbox-target/`).
  * Build `sandbox-target/` (a small FastAPI + React/Next.js checkout app with toggleable feature-flag bugs for mutation testing).
  * Implement SQLite schema (WAL + FTS5 + `SqliteSaver`) and Mock Jira/Confluence/TestRail adapters (behind clean Python `Protocol` interfaces).
* **Phase 1.2 — Core LangGraph Pipeline + Light NFR Gate:**
  * Build `AmbiguityAuditor` (with `INVEST` entry gate & delivered-story lookup), `ImpactDedupAnalyzer`, `RiskPlanner` (`RiskTestPlan`), `TestGenerator` (TypeScript Playwright UI + API + `@axe-core/playwright`), and `TriageDefectDrafter` (`rca-clustering`).
  * Add **`5/5` Flake-Check Runner** + **`axe-core` a11y + Web Vitals (LCP/CLS)** checks in isolated `git worktree`.
  * Enforce citation/AST/OpenAPI grounding validators, `<untrusted_data>` delimiters, and `HumanSteeringEvent` HITL checkpoints.
* **Phase 1.3 — `ego-lite` & TDM Engine:**
  * Integrate **`ego-lite`** for 1-click user login handoff (SSO/2FA) and exploratory ARIA/HAR `CaptureBundle` (AES-256-GCM encrypted `storageState`).
  * Implement `Polyfactory` synthetic data + per-run SQLite DB snapshot isolation (`cp seed.db run_<id>.db`) + regex/entropy secret scrubbing.
* **Phase 1.4 — Polished Non-Tester UI, CLI/MCP & Tier-1 Eval Harness:**
  * Build Next.js First-Time Setup Screen + 4-step guided wizard (*Pick Ticket → Spec Health → Live Verify → Approve & Sync*), plain-English failure cards, and Traceability Graph viewer.
  * Build `qa-pipe` CLI (`qa-pipe run`, `qa-pipe eval`, `qa-pipe mcp`, `qa-pipe link-harnesses`) + `openai/skills` bundles.
  * Run golden-set + mutation/fault-injection eval suite against `sandbox-target/` and verify `>= 80%` mutation kill rate, `100%` `5/5` pass, and `0` PII leaks.

### v1.5: Live Enterprise Integrations, Execution Modes & SDET Ergonomics
* **Phase 1.5.1 — Live Connectors, Graphify & CI/CD Bot:**
  * Live **Jira v3** (OAuth/API token + Webhooks for PO re-ingestion), **Confluence v2 / Notion**, **GitHub / GitLab PR bot** (`@qa-agent verify`, JUnit/SARIF), **Jenkins / CircleCI / Buildkite** webhooks, and **TestRail / Xray / Zephyr Scale / Allure TestOps / ReportPortal** sync.
  * Plug in **Graphify (`graphifyy`) MCP** for large multi-module codebases, plus **Hybrid AUT-Code + Live Exploration** (deterministic Tree-sitter UI component/locator map + live `ego-lite`/ARIA capture for Playwright/Selenium, and **Swagger/OpenAPI contract exploration**—routes, request schemas, auth, response codes—for API tests, with graceful black-box fallback).
  * Enable **SQLCipher** (AES-256 SQLite) and full **Presidio** NER DLP options.
* **Phase 1.5.2 — Execution Modes, Self-Healing & Flake Quarantine:**
  * Ship **`HITL-Guided`** (all 6 `HumanSteeringEvent` checkpoints) vs. **`Autonomous`** mode (auto-executes & publishes verified items within strict allowlist, `5/5`, and budget guardrails).
  * **Self-Healing as PR Diffs** (reviewable Page Object / fixture updates; `0%` false-heal gate) + **Flake Quarantine** + **HAR-to-Playwright `page.route()` Stubbing**.
  * **Interactive Traceability Graph / Mind-Map View:** Dedicated visual graph screen (scoped per Jira ticket with Graph/Table toggle) showing `Requirement → Risk Plan → Site Exploration → Manual/Auto/SQL Tests → 5/5 Runs → Defects` color-coded by pass/fail/stale status with clickable node details.
* **Phase 1.5.3 — Governance, Release Readiness & Team RBAC:**
  * **Release Readiness / Go-No-Go Briefing (`qa-pipe release-check`):** Aggregates `RiskTestPlan` coverage, open defects, flakes, NFR deltas, and signed `ReleaseWaivers` into Confluence / Slack / **Microsoft Teams**.
  * **Story-Splitting Assistant** (for oversized/coupled INVEST failures) + **User Management & 4-Role RBAC** (OIDC/SSO: `Viewer`, `QA/SDET`, `Release Lead`, `Admin`).
  * **Public Extension API (`/api/v1/ext/...`) & Signed Webhooks:** Admin-scoped APIs for custom Issue/Test Management webhook adapters, external TDM seed hooks, custom pre-sync gates, and HMAC-signed outbound events (`run.completed`, `invest.blocked`, `defect.approved`, `release.checked`)—never bypassing Target Allowlist, DLP, or `5/5` gates.

### Pre-v2 Hardening & Remediation Pass (Step A + Step B)
* **Step A — Correctness, Security, Packaging & Persistence:**
  * Fix `P0` filter in `release_readiness.py` (`priority == "P0"` only); fail-closed RBAC in `QA_ENV=prod`.
  * Declare all runtime deps in `pyproject.toml` so `.venv/bin/pytest` runs cleanly without `PYTHONPATH=.`.
  * Wire `build_connectors(secrets)` into `apps/api/main.py`, real HTTP connectivity check in `/api/settings/integrations/test`, and `LLMRouter.check_budget()` into `graph.py`.
  * Add `SyncOutbox` table (crash-safe retries/DLQ) and persist `random_seed` on `ExecutionResult`/`TestRun` + `MemorySearchProtocol` boundary.
* **Step B — Real Execution, Real LLM Grounding, Full MCP & UI Split:**
  * Invoke real LLMs (`LiteLLM`/HTTP) with loaded `SKILL.md` prompts when API keys are configured (keeping deterministic mode as explicit offline/test fallback).
  * Add real TypeScript Playwright + `@axe-core/playwright` subprocess runner (`npx tsc --noEmit`, `npx playwright test`, real LCP/CLS/axe metrics) with shuffled spec manifest.
  * Expand `mcp_server.py` (`audit_invest`, `build_risk_plan`, `explore_site`, `verify_5x5`, `release_check`), add `.github/workflows/qa-gate.yml`, and split `apps/web/src/app/page.tsx` into modular view components.

### v2 / v2.x: Full NFR Specialists, Self-Improvement & Multi-Agent Swarm
* **Pre-2.1 — Environment Management (`EnvironmentProfile`):**
  * Named QA target environments (`local-sandbox`, `staging`, `pr-preview`) stored in SQLite (`environments` table) with allowlist-validated `base_url`, `openapi_url`, `feature_flags`, `auth_persona`, and 1-click pre-flight `/health` check.
  * Exposed via `/api/settings/environments`, an **Environments** card in **Settings & Configs**, and an **Environment** dropdown in `1. Target & Scope` (recording `env_name` + `feature_flags` on every `TestRun`).
* **Phase 2.1 — NFR Specialist Workers (Security, Performance, Usability/Visual UX):**
  1. **Security Worker:** Reuses `ego-lite` auth sessions + TDM multi-user fixtures to run **IDOR/BOLA checks**, **RBAC matrix tests**, **Schemathesis** OpenAPI fuzzing, and **Nuclei / OWASP ZAP** baseline scans.
  2. **Performance Worker:** Converts captured HAR/Playwright flows into **`k6` / Locust** load scripts for changed endpoints and tracks `p95`/`p99` latency regressions against baselines.
  3. **Usability & Visual UX Worker:** Runs multi-viewport (desktop + mobile) screenshot audits with a Vision-LLM UX rubric, **Figma** design-spec diffing, **BrowserStack / Sauce Labs** device matrix execution, and keyboard-only navigation checks.
* **Phase 2.2 — Closed-Loop Quality:**
  * **Escaped-Defect Post-Mortem → Regression Guard:** Traces production Jira bugs + **Sentry / Datadog / Grafana** error telemetry back to `Requirement` & `Tests`, generates the missing regression test, and logs blind spots to `Episodic Memory`.
  * **Spec-Drift & Living-Docs Sync:** Detects code/OpenAPI divergence from Confluence/Jira ACs and generates 1-click Confluence Doc-Update Drafts.
* **Pre-2.3a — Skill-to-Subagent Router (LangGraph `Send` Worker-Spawning Engine):**
  * **Step 1 — Deterministic `SKILL.md` Schema & Loader (`contracts.py`, `skill_loader.py`):** Extend `SkillMetadata` with `execution: inline | fork`, `model_tier: fast | reasoning`, `max_turns`, `output_schema`, and forward-compatible `can_handoff_to: list[str]` (for Phase 2.3a `Command(goto=...)` peer handoffs); add `QAWorkerReport`, `ArtifactRef`, and `SubagentTask`. Expose lightweight `(name, description)` summaries to the planner for progressive discovery.
  * **Step 2 — Tool, Model & Schema Registries (`skill_router.py`):** Bind only each skill's declared `allowed-tools` via `TOOL_REGISTRY` (never mounting `.env` / `SecretStore` into forked workers), resolve `model_tier` via `LLMRouter` (`check_budget()` preserved), and map `output_schema` via `SCHEMA_REGISTRY`.
  * **Step 3 — LangGraph `Send` Subagent Graph (`skill_graph.py`):** Separate `OrchestratorState` (with `reports` + `artifacts_by_id` reducers) from `SubagentState` (no parent `messages` key—zero context bleed). A deterministic `route_skills` edge fans out `execution: fork` skills in parallel via `Send("skill_subagent_worker", ...)` using a single stateless generic worker node.
  * **Step 4 — Artifact Handover & 3-Layer Prompting:**
    * *Artifact Handover:* Workers write heavy outputs to `artifacts/<run_id>/` + SQLite and return lightweight `ArtifactRef` pointers (`artifact_id`, `kind`, `path`, `sha256`, `one_line_summary`); downstream subagents receive only relevant `ArtifactRef` paths and inspect slices via `read_file`.
    * *Hyper-Specific Prompts:* Assemble child prompts from (1) `SKILL.md` body as System Prompt, (2) typed `SubagentTask` envelope (`objective`, `jira_key`/`env_name`/`target_url`, `input_artifacts`, `steering_constraints`, `output_contract`), and (3) `wrap_untrusted_data()` around all external Jira/DOM/log snippets.
    * *Pilot Rollout:* Enable `execution: fork` on `script-healer`, `adversarial-review`, and parallel NFR skills first, verified by `tests/test_skill_router.py`.
  * **Step 5 — Bounded Confidence Loops, Guardrails, Context Controls & Router Evals:**
    * *Bounded Confidence Loop (Producer → Deterministic Gate → Targeted Repair):* Never use open-ended `max_turns` to chase quality. Gate every producer output with deterministic checks (`validate_anti_weakening.py`, `npx tsc --noEmit`, Pydantic `output_schema`, `5/5` flake gate, or `0–12` INVEST rubric); on failure, feed **only the exact failure diff/error** into at most **2** targeted repair retries (capped by `max_heal_attempts`), then escalate to **HITL (`HumanSteeringEvent`)** if confidence remains below threshold.
    * *Hard Guardrails & Token Defaults:* Enforce `allowed-tools` allowlist (no undeclared tools, no `.env`/`SecretStore`, and no direct Jira/TestRail/Confluence writes from forked children—all external syncs route through `synthesizer_node` → `SyncOutbox` + HITL/5x5 gates), default `max_turns = 6` (`10` max for `script-healer`/`ego-lite-capture`), `model_tier: fast` default (reserving `reasoning` for `invest-ambiguity-auditor`, `risk-based-planner`, `playwright-test-generator`, `adversarial-review`), `max_parallel_subagents <= 3`, `max_nesting_depth = 1`, shared `LLMRouter.check_budget()`, `validate_target_url()`, `scrub_secrets()`, and at most `1` schema-repair turn.
    * *Context Controls:* Deterministic pre-routing (`0` planner tokens on known triggers/stages), stage-filtered progressive discovery (`name + description` only), zero `messages` inheritance in `SubagentState`, pointer-only `ArtifactRef` handover, and bounded `read_file` slices (max `120` lines / `8 KB` per call) in `TOOL_REGISTRY`.
    * *Router Evals (`tests/test_skill_router.py` / `evals/`):* Routing accuracy `>= 90%`, `100%` fork isolation (no child traces in parent state), context compression ratio `< 0.15`, confidence-loop convergence (`<= 2` retries), and `100%` adversarial guardrail pass rate (undeclared tool, non-allowlisted URL, budget/`max_turns` halt, `<untrusted_data>` injection resistance).
* **Phase 2.3a — Asynchronous Swarm Migration & Team-Scale Infrastructure:**
  * Migrate from sequential LangGraph to an **Asynchronous Swarm** of specialist workers over the shared Typed Blackboard + Event Bus, gated by a deterministic **Arbiter / Dedup Gate** (prevents duplicate Jira tickets or conflicting test writes).
  * Upgrade path to **Postgres + `pgvector`**, **S3/MinIO** artifacts, and **Dockerized Swarm Workers** (ephemeral Postgres schema-per-worker TDM).
* **Phase 2.3b — Self-Improvement (Eval-Gated Skill Optimizer):**
  * Offline optimizer replays HITL rejections and escaped bugs against the Golden Set + Mutation Harness to open `SKILL.md` / `knowledge/*.md` PRs, gated by eval benchmarks and human PR review.

---

## 6. CI/CD Integration Architecture (v1 → v2)

The pipeline is designed to run both **interactively** (via the Web UI / `ego-lite`) and **headlessly in CI/CD** (GitHub Actions, GitLab CI, Jenkins, Buildkite) using the `qa-pipe` CLI and standard exit codes/artifacts.

### A. Triggers & Workflow Modes
* **PR-Triggered Impact Mode (`qa-pipe ci --pr <id> --base main`):**
  1. Reads the PR diff + linked Jira key (from branch name or PR title).
  2. Runs `ImpactDedupAnalyzer` (+ Graphify/Tree-sitter) to select **only impacted tests** (plus any newly generated tests for changed endpoints/UI).
  3. Executes against an **ephemeral preview URL** (Vercel/Docker Compose/k8s preview) using headless Playwright + TDM isolation.
  4. Posts a **PR Summary Comment** with pass/fail status, plain-English failure triage, `axe-core` a11y delta, Web Vitals delta, and links to trace/screenshot artifacts.
* **Merge / Nightly Full-Regression & Eval Mode:**
  * Runs the full regression suite + **Golden-Set / Mutation Eval** on prompt or model updates (`qa-pipe eval --gate`), blocking deployment if mutation kill rate drops `>3%`.
* **ChatOps / PR Comment Trigger:**
  * Developers or QA can comment `@qa-agent verify`, `@qa-agent heal`, or `@qa-agent security` directly on a PR to trigger targeted runs or reviewable self-healing selector PRs.

### B. Standard CI/CD Outputs & Quality Gates
* **Exit Codes:** `0` (all verified), `1` (product bug / assertion failure), `2` (spec ambiguity or unapproved HITL gate), `3` (infra/TDM error).
* **Standard Machine Formats:** Emits **JUnit XML** (for Jenkins/GitHub/GitLab test tabs), **SARIF** (for Security/a11y findings in GitHub Security tab), and **Playwright HTML/Trace bundles** as CI artifacts.
* **Auth in Headless CI:** Uses short-lived OIDC/service-account tokens or encrypted `ego-lite` storageState secrets (never interactive login in CI).
* **Swarm Fan-Out in v2:** CI triggers parallel containerized Swarm workers (Functional, Security, Performance `k6`, Visual/a11y) with a single aggregated **Check Run** status on the PR.

---

## 7. Skill Authoring Standard & Multi-Harness Compatibility

All agent skills (for Ambiguity Auditing, Impact Analysis, Test Generation, `ego-lite` Capture, Triage, and v2 NFR Specialists) **must** follow the open **Agent Skills** pattern defined in [`openai/skills`](https://github.com/openai/skills), using a **Hybrid Runtime** (LangGraph + PydanticAI control plane loading `SKILL.md` domain bundles):

* **Zero-Duplication Multi-Harness Support (Claude, Codex, Copilot CLI, OpenCode, Hermes, Pi, Antigravity, Cursor):**
  * **Single Source of Truth in Git:** Commit **only** root `AGENTS.md`, scoped sub-`AGENTS.md` files (at runtime boundaries: `apps/web/`, `packages/`, `sandbox-target/`, `evals/`—never repeating root rules), `skills/`, and `.mcp.json`.
  * **Symlink Shims (`qa-pipe link-harnesses`):** Generates gitignored local symlinks (`CLAUDE.md → AGENTS.md`, `.claude/skills → ../skills`, `.agents/skills → ../skills`, `.cursor/rules/agents.mdc → ../../AGENTS.md`) so every harness reads the exact same files with zero drift.
  * **MCP & CLI Exposure (`qa-pipe mcp`):** Exposes all deterministic pipeline tools (`audit_invest`, `build_risk_plan`, `capture_ego_lite`, `verify_5x5`, `triage_rca`, `sync_hitl`) over MCP and CLI so any harness invokes the same guarded engine.

* **Canonical Self-Contained Bundle:**
  ```text
  skills/<skill-name>/
  ├── SKILL.md          # Required: YAML frontmatter (name, description, license) + procedural body
  ├── agents/           # Optional: UI metadata & invocation policies (e.g., openai.yaml)
  ├── scripts/          # Optional: Deterministic helper/validator scripts (*.py, *.js)
  ├── references/       # Optional: Heavy schemas, OpenAPI/ADF specs loaded on demand
  └── assets/           # Optional: Output templates, JSON schemas, sample fixtures
  ```
* **Progressive Disclosure:**
  1. *Discovery:* Agents only load `name` + `description` frontmatter (~75 words) at startup—zero context bloat.
  2. *Activation:* Full `SKILL.md` body (kept concise, `<4,000` words) loads only when the skill is triggered.
  3. *Execution:* `scripts/`, `references/`, and `assets/` are read/executed dynamically on demand.
* **Slim Global Prompts:** Keep global system prompts strictly for safety/routing boundaries; encapsulate all multi-step QA workflows and deterministic validation scripts inside individual skill bundles.
* **Carried-Over Patterns from `QA_Agentic_Workflow`:**
  * **RTM Status Lifecycle & Techniques:** Preserve the `planned → manual-reviewed → automated-generated → done | needs-human | superseded | removed` lifecycle and ISTQB techniques (`positive`, `negative`, `boundary`, `equivalence`, `functional`, `error guessing`), backed by SQLite instead of a flat `rtm.json`.
  * **Anti-Weakening & Infra-Stop Rules:** Enforce *"never make a test green by weakening it"* (no `waitForTimeout`, no loosened assertions, no unverified `.first()`, no silent `test.skip`) and *"stop on infra failure / pass artifact paths, never raw report JSONs inline"*.
  * **Quality Gates & RCA Clustering:** Carry forward the 14-rule spec reviewer / 4-rule manual reviewer, `maxTokensBudget` / `maxDurationMs` guards, and `rca-clustering` (grouping related failures into one root-cause defect draft).
  * **Framework Conventions:** Seed `knowledge/` with `PageFactory`, `zod` schema validation, and custom fixture conventions so generated tests stay idiomatic.

---

## 8. Concurrency, Swarm & Multi-User Isolation

To prevent merge conflicts, write-lock contention, overwritten artifacts, and duplicate Jira/TestRail mutations when multiple people or swarm workers operate concurrently:

* **Code & Generated Tests (`git worktree` + Arbiter Gate):**
  * Workers **never** edit the shared working tree directly. Each run gets an isolated **`git worktree`** (`.worktrees/run_<id>/`) and submits diffs to a single deterministic **Arbiter Gate** (lint + AST check + `5/5` flake gate + semantic dedup) before merging or opening a PR.
* **Immutable, Scoped Artifacts:**
  * Zero shared mutable report files. Every run writes strictly to `artifacts/<run_id>/...` (local disk in v1; S3/MinIO with presigned URLs in v2 for multi-user teams).
* **Blackboard Optimistic Concurrency & Knowledge Proposals:**
  * All Blackboard entities (`Requirement`, `Test`, `Defect`) carry `version` + `lease_owner` / `lease_expires_at` and update via Optimistic Concurrency Control (`WHERE id = ? AND version = ?`).
  * Workers **never** edit `knowledge/*.md` directly; they emit `CandidateRule` proposals to the Blackboard, and only a human-approved Arbiter merges them via Git.
  * Local single-host Swarm uses SQLite WAL; multi-user team deployments (v2) flip `DATABASE_URL` to **Postgres**.
* **External Sync Idempotency & HITL Queue:**
  * Every Jira/Confluence/TestRail write uses a deterministic idempotency key (`hash(jira_key + ac_id + spec_hash)` or `rca_cluster_signature`), pre-write semantic dedup (`cosine_sim >= 0.80`), and an explicit **Approval Queue** in the Web UI.

---

## 9. Edge-Case & Blast-Radius Guardrails

* **Target Allowlist & Safe-Mode:** Hard-block mutations (`POST/PUT/DELETE`) and security fuzzing unless the target URL matches an explicit `localhost` / `*.staging.*` / `*.preview.*` allowlist. Require outbound notification sinks (Mailpit / mock webhook receiver) before bulk runs.
* **Prompt Injection & Runner Isolation:** Wrap all external inputs (Jira ADF, comments, PR diffs, DOM/ARIA) in `<untrusted_data>` delimiters; strip HTML comments, zero-width Unicode, and hidden DOM nodes. Keep all LLM/Jira secrets out of runner containers, enforce egress allowlists on test runners, and validate all gates (AST/anti-weakening/allowlist) in deterministic Python code—backed by adversarial red-team fixtures in `evals/`.
* **Time, Async & Eventual Consistency:** Inject deterministic clocks (`page.clock`, API clock headers) via TDM; ban `waitForTimeout` in favor of bounded `expect.poll()` / event-sink assertions.
* **Multi-Role Auth & Session Isolation:** Support named multi-context `ego-lite` / Playwright sessions (`requester_ctx`, `approver_ctx`), one isolated user account per parallel worker (preventing logout token poisoning), and a pre-flight `GET /me` health check.
* **Feature Flags & 3rd-Party SaaS Stubs:** Record active feature flags in `Run` metadata; auto-stub non-SUT external domains (Stripe, Twilio, Maps) using captured `ego-lite` HARs (`page.route()`) during `5/5` and CI runs.
* **Complex Web Surfaces:** Provide built-in helpers for downloads/PDF/CSV parsing and `frameLocator`; fail fast to `needs-human` (or `ego-lite` handoff) on CAPTCHAs or opaque `<canvas>` flows.
* **HITL Anti-Fatigue & Freshness:** Cap approval batches to top `P1`/delta items (8–10 max per card) and re-verify `commit_sha` / `spec_hash` at approval time.

---

## 10. LLM/Aggregator Configuration & Encryption at Rest

* **Model-Agnostic Gateway (`LiteLLM` / `PydanticAI`):** Support direct providers (Anthropic, OpenAI, Gemini), aggregators (OpenRouter, Bedrock, Vertex, Azure), and local/air-gapped models (Ollama / vLLM) via `models.yaml` + UI Settings (*Local/Private*, *Balanced*, *Max Accuracy* presets).
* **Per-Skill Routing & Resilience:** Route high-reasoning models to `AmbiguityAuditor`, `TestGenerator`, and `TriageDefectDrafter`, and fast/cheap models to `ImpactDedupAnalyzer` and summarization. Include `429`/`503` fallback chains, per-run `max_cost_usd` circuit breakers, and pinned model IDs for golden-set evals.
* **Encryption at Rest:**
  * **API Keys & Integration Tokens:** Stored in OS Keychain (`keyring`) / `.env` in v1, and KMS / HashiCorp Vault in v2—never in SQLite or `models.yaml`.
  * **`ego-lite` / Playwright `storageState`:** Encrypted at rest with **AES-256-GCM / Fernet**, decrypted only in memory when launching browser contexts, with strict TTL expiry.
  * **Database (`pipeline.db`):** **SQLCipher** (AES-256 encrypted SQLite) in v1; Postgres with KMS-encrypted storage + TLS in v2.
  * **Artifacts (`HAR`, `trace.zip`, screenshots):** Pre-scrubbed via **Presidio** + secret regexes before disk write, with automatic TTL retention pruning (14–30 days) and KMS-encrypted S3/MinIO in v2.

---

## 11. First-Time Setup Screen, Cold-Start & Continuous Learning Loop

* **First-Time User Setup Screen (Web UI + `qa-pipe init`):**
  * **Step 1 — Pick Mode & AI Provider:** Choose *Local Sandbox Demo* (zero external keys needed) or *Connect Live Tools*; configure LLM/aggregator (OpenRouter, Anthropic, OpenAI, Gemini, or local Ollama) with a 1-click **"Test Connection"** check and preset profile (*Local/Private*, *Balanced*, *Max Accuracy*).
  * **Step 2 — Target App & Safety Allowlist:** Enter the staging/localhost URL (enforces allowlist), optionally upload/link an OpenAPI spec, and click **"Sign in via `ego-lite`"** if the app requires SSO/2FA.
  * **Step 3 — Integrations (Optional in v1):** Connect Jira, Confluence, GitHub, and TestRail/Xray (stored in OS Keychain / encrypted env) or use built-in Mock Adapters.
  * **Step 4 — Cold-Start Bootstrap:** Automatically scans the repo (Tree-sitter/Graphify + OpenAPI), samples recent Jira tickets to infer tagging/AC conventions, and optionally records one `ego-lite` happy-path walkthrough to seed initial `Semantic Memory` and `knowledge/`.
* **Human Rejection → Learning Loop:**
  * Every HITL rejection/edit in the UI captures a **1-click reason tag** (*Wrong assertion*, *Duplicate*, *Outdated spec*, *Bad locator*) that writes to `Episodic Memory` and surfaces weekly `CandidateRule` improvements for `knowledge/`.
* **Test Suite Pruning & Retirement:**
  * Periodic hygiene pass flags tests linked to `removed` ACs or tests with zero defect/regression signal over 90 days for human archival, preventing CI bloat.
* **Skill & Prompt Version Pinning / Rollback:**
  * Every `Run` row in SQLite records `(skill_version, prompt_hash, model_id)` so any accuracy or flake regression can be bisected and rolled back in 1 click.

---

## 12. Target Repository Structure

```text
~/Projects/agentic-qa-pipeline/
├── PLAN.md
├── AGENTS.md                 # Root repo invariants (~60 lines; single source of truth)
├── .mcp.json                 # Exposes qa-pipe mcp to Claude/Codex/Cursor/OpenCode/Antigravity/etc.
├── apps/
│   ├── web/                  # Next.js + Tailwind + shadcn/ui + scoped AGENTS.md
│   └── api/                  # FastAPI + SSE/WebSockets + LangGraph runner
├── packages/
│   ├── AGENTS.md             # Python/FastAPI/LangGraph/SQLModel rules (<40 lines)
│   ├── core/                 # Blackboard schemas, SQLite/SQLModel, 4-tier memory, OTel
│   ├── agents/               # Ambiguity, Impact/Dedup, TestGen, Triage (+ v2 Swarm workers)
│   ├── connectors/           # Jira, Confluence, GitHub, TestRail/Xray, Graphify MCP
│   ├── runners/              # ego-lite bridge, Playwright Docker/local runner, axe-core
│   └── tdm/                  # Polyfactory generators, DB snapshot isolation, Presidio DLP
├── skills/                   # openai/skills-compliant bundles (SKILL.md, scripts/, references/, assets/)
├── sandbox-target/           # Local FastAPI + UI target app + scoped AGENTS.md
├── evals/                    # Golden-set Jira tickets, mutation harness + scoped AGENTS.md
├── knowledge/                # Git-versioned .md domain rules & procedural test memory
└── artifacts/                # Per-run Playwright traces, HARs, screenshots, bug previews
```

---

## 13. Definition of Done (v1 Gate)
1. A non-tester can paste a Jira ticket in the Web UI, resolve spec ambiguities, authenticate via `ego-lite`, run isolated tests, and approve evidence-backed test cases & bug drafts with **zero** CLI/code interaction.
2. **100%** of generated tests pass `5/5` consecutive runs in random order and parallel execution (`<1%` data-induced flake rate).
3. **Mutation Eval** proves generated tests catch `>80%` of injected bugs in `sandbox-target/` while passing on the clean build.
4. **Zero** raw PII/secrets appear in Langfuse/OTel agent traces.
