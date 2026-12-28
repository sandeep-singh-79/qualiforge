# Agentic QA Pipeline — Pending Backlog (from PLAN.md)

Last updated: 2026-12-28 (Sprint 1 delivery status)

This backlog compiles pending items from [PLAN.md](/Users/sandeep/Projects/agentic-qa-pipeline/PLAN.md), plus review feedback updates (implemented items narrowed) and newly added product items.  
Prioritization uses:

- **Impact**: effect on quality/risk/release outcomes
- **Effort**: relative implementation effort
- **ROI**: expected value per unit effort

## Cross-dashboard policy for upcoming work

- All upcoming tickets/sprints (pending and newly added) must account for both dashboard routes: Classic `/` and IA `/v2`.
- A ticket should not be considered done until behavior and validation are confirmed for both routes, unless the ticket is explicitly marked route-specific with rationale.

---

## 2026-12-28 — S2-01 generation gaps (#64, implemented, awaiting Tester and acceptance)

- A criterion with no grounded template produces no test script and no manual case. It is reported as a generation gap with the reason `No script generated: no grounded template matches this criterion.` Gaps are not stored as tests, so they never count as coverage.
- Gaps are stored in a new table `generation_gaps` (`GenerationGapRow`). Migration: additive only. `init_db` creates the table with `create_all`, and no existing table changes. Rollback: drop `generation_gaps`. The latest run for a story replaces that story's gap rows.
- The release gate blocks Go when a P0 criterion has no generated script. A P0 criterion whose only gap is a DB check does not block, because its API check still runs.
- Empty or blank criteria stop at the ambiguity gate with `status: needs_po_clarification` and `generation_status: needs_po_clarification`. Generation does not run.
- A criterion with a blank ID or title that reaches generation returns 422 from the API. The CLI and ChatOps paths report the same error.
- The SQL templates were removed. They created their own in-memory SQLite table, seeded it and asserted on that data, so they could not fail on a product bug. Criteria recommending SQL now report `No script generated: no database source configured.` The API checks that those templates also made (tenant isolation on `GET /api/orders`, checkout total) are kept as the existing API tests. `test_orders_tenant_isolated` now fails when `BUG_AUTH_BYPASS_ORDERS` is on.
- `/` and `/v2` show the gap list (`GenerationGapList`). Both views pass the axe and keyboard gate at desktop and 390px width.
- **Follow-up (blocked):** real database verification. Blocked until a persistence source is configured for the target. The sandbox keeps orders in a Python list, so there is nothing to query.
- **Follow-up (not in S2-01):** the steered edge-case test still ignores the hint text (#151).

---

## 2026-12-28 — Sprint 1 delivery status (implemented, awaiting Tester sign-off and acceptance)

- **#68 UI tests in CI** — implemented. CI starts the API and web, health-checks `/`, `/v2` and `/api/health`, and UI tests fail rather than skip when the servers are missing (`QA_REQUIRE_PLAYWRIGHT=1` or `CI=true`).
- **#112 Gate autonomous mode** — implemented. External writes need the enable flag, a release_lead or admin role, passing preflight and OpenAPI gates, and `require_hitl_on_sync` off. Each write, block and no-op is audited. The `/` and `/v2` banners state whether external writes are ON or OFF and are keyboard-focusable.
- **CI gates (enablers)** — implemented: blocking Ruff (`E7,E9,F,I`) and web ESLint lint, a contract triangle test, and a blocking axe and keyboard check on `/` and `/v2` (`tests/test_ui_a11y_routes.py`).
- **Follow-ups not in this sprint:** the axe gate blocks only critical and serious violations, and checks only `/` and `/v2` at desktop width. Moderate and minor issues are not blocking. `tests/test_ui_a11y_routes.py` loads axe from `apps/web/node_modules`, so `npm --prefix apps/web ci` must run first.
- Sprint 2 (#64–#67, #129) has not started.

---

## 2026-12-26 — Usability fixes implemented (Sprint 8 continuation, `/` + `/v2`)

The following usability items were implemented today and validated in regression/proof pass:

1. **Dedicated Defects workflow (v2)**
   - Added new **Defects** workspace in `/v2` navigation and page routing.
   - Implemented draft-first defect authoring UI (story mapping, classification, expected/actual, evidence paths).
   - Added explicit **Log Defect** action with outbox-backed sync semantics and queue/warning feedback.

2. **Defect draft persistence + API support**
   - Added persisted `defect_drafts` table (SQLModel) and supporting backend APIs:
     - `GET /api/defects`
     - `POST /api/defects/drafts`
     - `POST /api/defects/drafts/{draft_id}/log`
   - Fixed a detached-session failure in draft logging flow to ensure successful defect sync.

3. **Traceability UX improvements (v2)**
   - Added clear selected-row visual cue in Trace Matrix.
   - Added per-requirement defect counts.
   - Added linked-defect context in requirement coverage detail and **Open Defects** shortcut.

4. **Risk Plan & Test Cases linkage improvements (v2)**
   - Added **Story** and **Sprint** columns in Test Case Table.
   - Added story and sprint filters for focused analysis.

5. **Requirements status-action feedback fix (v2)**
   - Updated status-chip rendering to reflect actual persisted status values (`active`, `superseded`, `removed`) instead of collapsing to generic ready-state.

6. **Verification Wizard manual-stage behavior (classic `/`)**
   - Enabled direct navigation to all wizard stages (2–7 no longer locked behind prior stage completion).
   - Added explicit manual-mode guidance message.
   - Added stage-level **Re-run this step** actions on stages where run artifacts are present.

7. **Classic Defects visibility**
   - Added **Defects** nav tab to classic `/` and a summary panel showing draft/logged/queued status counts.

8. **Documentation updates**
   - Updated [USAGE_GUIDE.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/USAGE_GUIDE.md) to document the implemented usability behavior:
     - dedicated Defects workflow,
     - traceability selection/defect linkage updates,
     - story/sprint linkage in test design,
     - manual-stage wizard behavior.

---

## Implemented or mostly implemented (narrowed follow-ups only)

1. **Skill-to-subagent router (Pre-2.3a)** — core implementation done  
   - Remaining: wire live LLM + real worker execution paths inside [skill_graph.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/skill_graph.py) (not only dry-run style behavior).

2. **Interactive traceability graph / mind-map** — mostly done  
   - Remaining: per-ticket filtering + clickable node detail drawer in [TraceabilityView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/TraceabilityView.tsx).

3. **Public extension API + signed outbound webhooks** — API surface exists  
   - Remaining: outbound delivery/retry wiring from [ext_router.py](/Users/sandeep/Projects/agentic-qa-pipeline/apps/api/ext_router.py) into robust queue/retry flow.

4. **Phase 2.2 Closed-Loop Quality (Post-Mortem + Spec Drift)** — core implemented ([closed_loop.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/closed_loop.py), `/api/closed-loop/*`).

5. **CI/CD Hard Gate + `qa-pipe ci --pr`** — implemented ([qa-gate.yml](/Users/sandeep/Projects/agentic-qa-pipeline/.github/workflows/qa-gate.yml), [packages/cli/main.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/cli/main.py)).

6. **Live LLM Execution Wiring + Dedicated Requirements Screen + Deep UX UI** — implemented ([llm_router.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/llm_router.py), [graph.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/graph.py), [RequirementsView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/RequirementsView.tsx), [NfrView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/NfrView.tsx)).

7. **Self-healing as reviewable PR diffs + flake quarantine hardening** — implemented ([healer.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/healer.py), [traceability.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/traceability.py), `/api/pipeline/{run_id}/heals/{test_id}/decide`, anti-weakening gate & UI approve/reject controls).

8. **Real Playwright + `@axe-core/playwright` runtime enablement** — implemented (`playwright` + Chromium installed in `.venv` and `pyproject.toml`; `test_ux_deep_real_playwright_smoke` executes live without skipping).

9. **External dummy-app E2E validation milestone (EventHub)** — implemented & validated ([docker-compose.eventhub.yml](/Users/sandeep/Projects/agentic-qa-pipeline/docker-compose.eventhub.yml), EventHub stories `EH-100`…`EH-109` in [mock_adapters.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/connectors/mock_adapters.py), [test_eventhub_e2e.py](/Users/sandeep/Projects/agentic-qa-pipeline/tests/test_eventhub_e2e.py)).

10. **Traceability graph completion (per-ticket filter + detail drawer)** — implemented ([TraceabilityView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/TraceabilityView.tsx)).

11. **Extension/webhook delivery & retry queue** — implemented ([ext_router.py](/Users/sandeep/Projects/agentic-qa-pipeline/apps/api/ext_router.py), `/api/v1/ext/webhooks/dispatch`, `/api/v1/ext/webhooks/deliveries`).

12. **Nightly full regression + eval gate in CI** — implemented ([nightly-regression.yml](/Users/sandeep/Projects/agentic-qa-pipeline/.github/workflows/nightly-regression.yml)).

13. **Test Data Management (TDM) & Dedicated TDM Screen** — implemented ([tdm.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/tdm.py), `/api/tdm/*`, [TestDataView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/TestDataView.tsx)).

14. **Release readiness publishing integrations** — implemented ([release_publisher.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/release_publisher.py), `POST /api/release/publish`, [ReleaseView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/ReleaseView.tsx)).

15. **Team RBAC completion (OIDC/SSO + fail-closed mode)** — implemented ([rbac.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/rbac.py)).

16. **Wire `skill_graph.py` router to real NFR workers** — implemented (`build_live_worker_executor` in [skill_graph.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/skill_graph.py)).

17. **ChatOps triggers (`@qa-agent verify/heal/security/nfr`)** — implemented ([chatops.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/chatops.py), `POST /api/chatops/webhook`).

18. **Live connectors (Jira v3, GitHub/GitLab PR, Confluence/Notion, TestRail/Xray/ReportPortal)** — implemented ([live_adapters.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/connectors/live_adapters.py)).

19. **Hybrid AUT code + live exploration** — implemented (`extract_aut_code_locators` + `explore_site(..., aut_code_root=...)` in [explorer.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/runners/explorer.py)).

20. **Security/ops hardening (DLP redaction + artifact retention TTL)** — implemented (`redact_dlp` in [safety.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/safety.py), `enforce_artifact_retention` in [retention.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/retention.py), `POST /api/admin/retention/enforce`).

21. **NFR Security & Performance depth (OpenAPI fuzzing + HAR-to-k6)** — implemented (`SEC-FUZZ-02` in [security_worker.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/nfr/security_worker.py), `har_to_k6_script` in [performance_worker.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/nfr/performance_worker.py), `POST /api/nfr/performance/har-to-k6`).

22. **18A Risk-based regression campaigns & CI control-plane visibility** — implemented ([campaign_runner.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/campaign_runner.py), `/api/campaigns/*`, [CampaignsView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/CampaignsView.tsx), [ReleaseView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/ReleaseView.tsx)).

23. **Token-efficiency retrofit (34) + `PLAN.md` planner artifact (35) + decision/memory ledger (36)** — implemented ([graph.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/graph.py), [planning_memory.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/planning_memory.py), [models.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/models.py), [main.py](/Users/sandeep/Projects/agentic-qa-pipeline/apps/api/main.py), [test_p3_planning_memory.py](/Users/sandeep/Projects/agentic-qa-pipeline/tests/test_p3_planning_memory.py)).

---

## Priority Order (Impact × ROI, updated)

### P0 — Do Next (highest impact / highest ROI)

All P0 items are implemented. Proceed to **P1 — Next Wave**.

---

### P1 — Next Wave

All P1 items (including 18A Regression Campaigns & CI Control Plane) are implemented. Proceed to **P2 — Strategic Buildout**.

---

### P2 — Strategic Buildout

Items **21–24 are now implemented** (NFR worker depth, 3-sub-tab `NfrView`, and Security/Ops hardening).  
**Updated pending priority (ordered by Impact × ROI, highest first):**

1. **28) External sync idempotency hardening** (High Impact, Low–Med Effort, Highest ROI)
2. **31) Model routing resiliency and cost controls** (High Impact, Low–Med Effort, Very High ROI)
3. **40) Skill governance & prompt hardening** (High Impact, Low Effort, Very High ROI)
4. **30) Expanded blast-radius guardrails** (High Impact, Medium Effort, High ROI)
5. **41) Sprint-aware test execution, sprint readiness & Requirements triage filters** (High Impact, Low–Med Effort, High ROI)
6. **39) Dashboard Redesign — Decision-Focused STLC Control Plane** (High Impact, Medium Effort, High ROI)
7. **38) Documentation & README hardening** (Med–High Impact, Low Effort, High ROI)
8. **29) Concurrency hardening** (Med–High Impact, Med–High Effort, Med–High ROI)
9. **32) Cold-start + continuous learning polish** (Medium Impact, Medium Effort, Med–High ROI)
10. **25) Asynchronous swarm migration (`2.3a`)** (High Impact, Very High Effort, Medium ROI)
11. **27) Eval-gated self-improvement optimizer (`2.3b`)** (High Impact, High Effort, Medium ROI)
12. **26) Team-scale infra migration** (High Impact, Very High Effort, Medium ROI)
13. **37) RTK pilot evaluation** *(optional, independent pilot)* (Low–Med Impact, Low Effort, Medium ROI)
14. **33) LangGraph/LangChain adoption assessment** *(optional, post-swarm)* (Low–Med Impact, Low Effort, Low–Med ROI)

---

## Phase & Sprint Execution Plan

### Phase 3A — Sprint 1: Core Reliability, Governance & Safety Hardening *(Implemented)*
- **Goal:** Eliminate duplicate external writes, protect LLM execution from provider failures/cost spikes, align all 19 `SKILL.md` guardrails, and harden live-target blast radius.
- **Included Items (in order):**
  1. [x] **28) External sync idempotency hardening** — Canonical idempotency keys, semantic dedup, atomic `processing` lease + stale recovery, `ConnectorIdempotency` `(provider, idempotency_key)` persistence, `external_id` persistence, and dead-letter replay (`GET /api/admin/outbox`, `POST /api/admin/outbox/replay`) ([outbox.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/outbox.py), [main.py](/Users/sandeep/Projects/agentic-qa-pipeline/apps/api/main.py)).
  2. [x] **31) Model routing resiliency & cost controls** — Provider `fallback_models` failover on `429`/`5xx`/network errors plus `fallback_used` and `latency_ms` telemetry across `LLMRouter`, `PipelineState`, and `SubagentRunTrace` ([llm_router.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/llm_router.py), [skill_graph.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/skill_graph.py)).
  3. [x] **40) Skill governance & prompt hardening** — Added `skills/_shared/GLOBAL_GUARDRAILS.md` and updated `invest-ambiguity-auditor`, `script-healer`, `risk-based-planner`, `triage-rca-clustering`, `nfr-performance-k6`, `context-recovery`, and `impact-analysis`.
  4. [x] **30) Expanded blast-radius guardrails** — `EnvironmentProfile.is_prod` + `validate_mutation_target(..., is_prod=...)` fail-closed `403` across mutating/NFR/campaign endpoints, plus Playwright third-party SaaS route blocking in [ux_deep_worker.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/nfr/ux_deep_worker.py).
- **Exit Criteria (DoD):** Verified in [test_phase3a_sprint1.py](/Users/sandeep/Projects/agentic-qa-pipeline/tests/test_phase3a_sprint1.py) (`111 passed, 1 skipped` full suite, `evals.run_router_eval` `gate_passed: true`, `tsc --noEmit` green).

### Phase 3B — Sprint 2: Sprint-Aware STLC, Dashboard Redesign & Docs *(Implemented)*
- **Goal:** Deliver sprint-scoped execution & triage, the decision-focused 4-row Dashboard control plane, and up-to-date operator/developer documentation.
- **Included Items (in order):**
  1. [x] **41) Sprint-aware test execution, sprint readiness & Requirements triage filters** — `sprint_id`/`sprint_name`/`sprint_state` + `assignee` (`Unassigned` supported, Jira field discovery + pagination + `unknown` fallback) in adapters/models, Sprint + Assignee filters in [RequirementsView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/RequirementsView.tsx), "Load from Sprint" + `campaign_owner` in [CampaignsView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/CampaignsView.tsx), and `GET /api/sprints` + `/api/sprints/{id}/readiness`.
  2. [x] **39) Dashboard Redesign — Decision-Focused STLC Control Plane** — Implemented the 4-row dark-navy control-plane layout ([dashboard-redesign-mockup.jpg](/Users/sandeep/Projects/agentic-qa-pipeline/docs/references/dashboard-redesign-mockup.jpg)) in [DashboardView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/DashboardView.tsx) backed by [dashboard.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/dashboard.py) (`window=all|24h|7d`, unfiltered `release_health`, joined defect timestamps, operational vs QA Action Centre, collapsible Subagent Trace, `prod-locked`/`sandbox` badge).
  3. [x] **38) Documentation & README hardening** — Created [README.md](/Users/sandeep/Projects/agentic-qa-pipeline/README.md) and step-by-step UI walkthrough [USAGE_GUIDE.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/USAGE_GUIDE.md) with quickstart, architecture, RBAC/run modes, Sprint/Dashboard API contracts, safety guardrails, and known limits/failure modes.
- **Exit Criteria (DoD):** Verified in [test_phase3b_sprint2.py](/Users/sandeep/Projects/agentic-qa-pipeline/tests/test_phase3b_sprint2.py) (`117 passed, 1 skipped` full suite, `evals.run_router_eval` `gate_passed: true`, `tsc --noEmit` green).

### Phase 4A — Sprint 3: Concurrency & Continuous Learning Foundations *(Implemented)*
- **Goal:** Make shared blackboard writes safe under parallel worker execution and structure bootstrap/rejection signals for self-improvement.
- **Included Items:**
  1. [x] **29) Concurrency hardening** — Added `expected_version` OCC + `current_version` hints + unified `409 Conflict` (`OCC_CONFLICT`) envelope across mutating endpoints, `CampaignDefinition` version/lease columns, atomic `acquire_lease`/`renew_lease`/`release_lease` with TTL reclaim, and `ConcurrencyEventRow` metrics in `/api/dashboard` `observability.concurrency` ([db.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/db.py), [main.py](/Users/sandeep/Projects/agentic-qa-pipeline/apps/api/main.py)).
  2. [x] **32) Cold-start + continuous learning polish** — Added read-only `discover_target_profile` + `POST /api/environments/discover` with per-probe timeout & partial-result diagnostics ([explorer.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/runners/explorer.py)), `REJECTION_TAGS` taxonomy validation on defect/heal rejections, `GET /api/learning/candidates`, and `manage_admin`-gated idempotent `POST /api/learning/candidates/{id}/promote` ([planning_memory.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/planning_memory.py)).
- **Exit Criteria (DoD):** Verified in [test_phase4a_sprint3.py](/Users/sandeep/Projects/agentic-qa-pipeline/tests/test_phase4a_sprint3.py) (`121 passed, 1 skipped` full suite, `evals.run_router_eval` `gate_passed: true`, `tsc --noEmit` green).

### Phase 4B — Sprint 4: Autonomous Swarm & Self-Improvement (`v2.3a` / `v2.3b`) *(Implemented)*
- **Goal:** Upgrade from hub-and-spoke routing to peer-to-peer blackboard swarm execution and eval-gated self-improvement.
- **Included Items:**
  1. [x] **25) Asynchronous swarm migration (`2.3a`)** — Typed `BlackboardEvent` + `SwarmHandoffEdge`, `Command(goto=Send(...))` peer transitions with `MAX_SWARM_HOPS` + cycle prevention in [skill_graph.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/skill_graph.py), and arbiter/dedup gate in [swarm_arbiter.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/swarm_arbiter.py).
  2. [x] **27) Eval-gated self-improvement optimizer (`2.3b`)** — Replay dataset + eval-gated patch proposer in [optimizer.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/optimizer.py) and `POST /api/optimizer/propose`, `GET /api/optimizer/proposals`, `POST /api/optimizer/proposals/{id}/decide` (`manage_admin` gated) in [main.py](/Users/sandeep/Projects/agentic-qa-pipeline/apps/api/main.py).
- **Exit Criteria (DoD):** Verified in [test_phase4b_sprint4.py](/Users/sandeep/Projects/agentic-qa-pipeline/tests/test_phase4b_sprint4.py), full `pytest` suite, `evals.run_router_eval`, `evals.run_mutation_eval`, and `tsc --noEmit`.

### Phase 4C — Dual-Route `/v2` UI IA Redesign (`docs/ui-mocks`, Slices 1–7)
- **Goal:** Deliver the 4-group SaaS IA ([FIGMA-HANDOFF.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/ui-mocks/FIGMA-HANDOFF.md), [00-flow-map.html](/Users/sandeep/Projects/agentic-qa-pipeline/docs/ui-mocks/00-flow-map.html)) on `/v2` side-by-side with the existing `/` dark-navy app, sharing the same FastAPI backend (`:8000`) and `apiClient.ts` / `types.ts`.
- **Included Item:**
  1. **43) Dual-route `/v2` UI IA Redesign (Slices 1–7):**
     - [x] **Sprint 5 (Slices 1–4 — Implemented):** `/v2` 4-group navigation shell + Global Top Context Bar + `/` ↔ `/v2` switcher ([V2Shell.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/v2/V2Shell.tsx)), [V2RequirementsView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/v2/V2RequirementsView.tsx) (INVEST + Spec Health), [V2TestDesignView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/v2/V2TestDesignView.tsx), and [V2RunCenterView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/v2/V2RunCenterView.tsx) / [V2RunMonitorView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/v2/V2RunMonitorView.tsx) / [V2RunResultsView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/v2/V2RunResultsView.tsx) (+ Swarm Lab & Optimizer modals).
     - [x] **Sprint 6 (Slices 5–7 — Implemented):** Dashboard decomposition + Action Center in [V2DashboardView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/v2/V2DashboardView.tsx) and [V2ActionCenterView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/v2/V2ActionCenterView.tsx), shared hooks extraction under [hooks/](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/hooks/) ([useQaBootstrapLoader.ts](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/hooks/useQaBootstrapLoader.ts), [usePlanningPoll.ts](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/hooks/usePlanningPoll.ts)), and `page.tsx`/`v2/page.tsx` API cleanup.
- **Exit Criteria (DoD):** Both `/` and `/v2` run simultaneously on `:3000` with a switcher link; `tsc --noEmit` is green and targeted `/v2` parity checks pass (`test_phase4c_v2_ui.py`, `test_p1_18a_slice3.py`).

### Phase 5 — Sprint 5+: Team-Scale Infrastructure & Optional Evaluations
- **Goal:** Enable multi-team horizontal scaling and run optional architectural/token-efficiency pilots.
- **Included Items:**
  1. **26) Team-scale infra migration** — Postgres + `pgvector`, S3/MinIO artifact backend, dockerized swarm workers, schema-per-worker TDM.
  2. **37) RTK pilot evaluation** *(optional, independent)* — Controlled pilot on shell-heavy commands with fail-open guardrails and token/latency comparison.
  3. **33) LangGraph/LangChain adoption assessment** *(optional, post-swarm)* — Decision record (`adopt` / `partial adopt` / `defer`) after Phase 4B stability.
  4. **42) Modular `_shared` skill policies** *(optional, post-hardening)* — Split [GLOBAL_GUARDRAILS.md](/Users/sandeep/Projects/agentic-qa-pipeline/skills/_shared/GLOBAL_GUARDRAILS.md) into selective `evidence_policy.md`, `traceability_policy.md`, and `human_approval_policy.md` prompts with loader-level injection if prompt size/reuse warrants it.
- **Exit Criteria (DoD):** Single config switch moves from SQLite/local artifacts to team-scale stack; pilot/assessment decision records archived.

21. [x] **NFR Specialists 3-Sub-Tab UI + Security worker depth (Phase 2.1 — Implemented)**
    - Split [NfrView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/NfrView.tsx) into 3 sub-tabs (**Security** | **Performance** | **UX & Accessibility**) with a shared target/run header.
    - Security depth: Schemathesis OpenAPI property fuzzing + OWASP ZAP baseline scan hook (building on `SEC-FUZZ-02`).
    - Impact: **High** | Effort: **Medium-High** | ROI: **High**

22. [x] **NFR Performance worker depth (Phase 2.1 — Implemented)**
    - Persistent `baseline_p95_ms` regression store across runs + Locust load script generator alongside k6/HAR-to-k6.
    - Impact: **High** | Effort: **Medium** | ROI: **High**

23. [x] **NFR UX worker depth (Phase 2.1 — Implemented)**
    - Playwright screenshot capture + pixel/layout visual diffing vs. baseline + vision-LLM rubric hook surfaced in the UX & Accessibility sub-tab.
    - Impact: **Medium-High** | Effort: **Medium-High** | ROI: **Medium-High**

24. [x] **Security/ops hardening from v1.5.1 + `ConfigsView` panel (Implemented)**
    - SQLCipher-at-rest profile + Presidio DLP analyzer profile (building on `redact_dlp` & artifact retention TTL) and status + prune controls in [ConfigsView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/ConfigsView.tsx).
    - Impact: **High** | Effort: **Medium** | ROI: **High**

25. **Asynchronous swarm migration (2.3a)**
    - Typed blackboard event-bus orchestration + peer `can_handoff_to` (`Command(goto=...)`) + arbiter/dedup gate.
    - Impact: **High** | Effort: **Very High** | ROI: **Medium**

26. **Team-scale infra migration**
    - Postgres + pgvector, S3/MinIO artifacts, dockerized swarm workers, schema-per-worker TDM.
    - Impact: **High** | Effort: **Very High** | ROI: **Medium**

27. **Eval-gated self-improvement optimizer (2.3b)**
    - Replay HITL rejects/escaped bugs to auto-propose SKILL/knowledge PRs under eval guardrails.
    - Impact: **High** | Effort: **High** | ROI: **Medium**

---

### P3 — Important Operational Hardening

28. **External sync idempotency + approval queue hardening**
    - Semantic dedup and guaranteed replay safety across Jira/Confluence/TestRail writes.
    - Impact: **Medium-High** | Effort: **Medium** | ROI: **Medium-High**

29. **Concurrency hardening for multi-user writes**
    - Expand OCC/leases, arbiter merge controls, and worker isolation guardrails.
    - Impact: **Medium-High** | Effort: **Medium-High** | ROI: **Medium**

30. **Expanded blast-radius guardrails**
    - Multi-role session isolation, SaaS auto-stubbing coverage, complex surface helpers (downloads/frames/canvas fallback).
    - Impact: **Medium** | Effort: **Medium** | ROI: **Medium**

31. **Model routing resiliency and cost controls**
    - More robust fallback chains and cost/SLO observability per skill.
    - Impact: **Medium** | Effort: **Medium** | ROI: **Medium**

32. **Cold-start + continuous learning polish**
    - Improve bootstrap inference and HITL rejection-to-knowledge loop operations.
    - Impact: **Medium** | Effort: **Medium** | ROI: **Medium**

---

## Backlog Coverage Map (PLAN.md → backlog)

- **v1.5.1**: split connector rollout, Graphify hybrid mode, SQLCipher/Presidio/retention ops hardening
- **v1.5.2**: guided vs autonomous execution expansion, self-healing/quarantine, traceability graph completion
- **v1.5.3**: release briefing integrations, story-splitting + RBAC, extension/webhook delivery completion
- **v2.1**: deeper NFR specialist capabilities
- **v2.2**: escaped-defect closed-loop + spec drift/living docs sync
- **Pre-2.3a / 2.3a / 2.3b**: router completion wiring, asynchronous swarm, team-scale infra, eval-gated optimizer
- **CI/CD architecture**: expanded hard gate, PR impact mode, nightly eval gate, ChatOps commands
- **Cross-cutting hardening**: concurrency, sync idempotency, blast-radius controls
- **Newly added by request**: dedicated requirements screen, external dummy-app E2E milestone, multi-story regression campaigns + CI control-plane visibility

---

## Recommended execution sequence

All P0/P1 and P2 21–24 are complete.  
For remaining items, execute in this order:

1. 28 → 30 → 31 → 29 → 32  
2. 25 → 26 → 27  
3. 37 (optional pilot), then 33 (optional/maybe)
4. 38 (docs hardening; can run in parallel with non-schema code work)

---

## Implementation-ready backlog cards

Each card includes concrete execution scope, deliverables, dependencies, and acceptance criteria.

### P0 cards

#### 1) Escaped defect → regression guard
- **Scope:** Map escaped defects to missing tests and auto-create regression proposals.
- **Implementation tasks:**
  - Add ingestion adapter for Sentry/Datadog/Grafana defect signals.
  - Link telemetry incidents to `requirements/tests/runs` via signatures.
  - Generate regression `TestProposal` drafts with HITL approve/reject.
- **Deliverables:** `escaped_defect_links` persistence + proposal API + UI queue.
- **Dependencies:** Existing traceability graph + triage output.
- **Acceptance criteria (DoD):**
  - Given an escaped defect, pipeline emits at least one linked regression proposal.
  - Proposal includes evidence pointers and deterministic repro metadata.
  - No direct external write without HITL approval.

#### 2) Spec drift + living docs sync
- **Scope:** Detect divergence between Jira/Confluence AC, OpenAPI, and observed code behavior.
- **Implementation tasks:**
  - Build drift detector (hash + semantic diff) per requirement/spec.
  - Produce doc-update draft payloads with citations.
  - Add approval flow and outbound sync queue entry.
- **Deliverables:** Drift report endpoint + draft generator + queue records.
- **Dependencies:** Connector read access; untrusted-data wrapping.
- **Acceptance criteria (DoD):**
  - Drift detection triggers when AC/OpenAPI mismatch is introduced.
  - Drafts include exact changed clauses and source citations.
  - False positive rate stays within agreed threshold on golden set.

#### 3) CI/CD hard gate expansion
- **Scope:** Expand CI to protect every PR with test/type/router-eval gates.
- **Implementation tasks:**
  - Update [qa-gate.yml](/Users/sandeep/Projects/agentic-qa-pipeline/.github/workflows/qa-gate.yml) to run `pytest`, `tsc --noEmit`, and `evals/run_router_eval.py`.
  - Fail workflow on any gate failure; upload artifacts.
  - Add parallel jobs with deterministic cache keys.
- **Deliverables:** Updated workflow + concise PR check summaries.
- **Dependencies:** Python + Node deps installed in CI image.
- **Acceptance criteria (DoD):**
  - PR blocked on failing tests/typecheck/router eval.
  - Green path completes within target budgeted CI duration.

#### 4) PR-triggered impact mode (`qa-pipe ci --pr`)
- **Scope:** Execute only impacted tests with deterministic selection evidence.
- **Implementation tasks:**
  - Implement diff→impacted-tests selection path in CLI/API.
  - Add preview URL execution mode + artifact links.
  - Post structured PR summary comment.
- **Deliverables:** `qa-pipe ci --pr` command + PR comment renderer.
- **Dependencies:** Git provider token + diff parser.
- **Acceptance criteria (DoD):**
  - Same diff yields stable impacted set across reruns.
  - PR comment includes pass/fail, deltas, and artifact URLs.

#### 5) Self-healing + flake quarantine hardening
- **Scope:** Make self-heal deterministic, reviewable, and non-regressive.
- **Implementation tasks:**
  - Convert heals to patch proposals only (no silent in-place mutate).
  - Enforce anti-weakening and max-heal-attempt policy.
  - Auto-quarantine flaky tests with reason taxonomy.
- **Deliverables:** Heal proposal objects + quarantine status transitions.
- **Dependencies:** Generator validator + runner telemetry.
- **Acceptance criteria (DoD):**
  - Heals failing deterministic gates are rejected automatically.
  - Quarantined tests are excluded with explicit audit trail.

#### 6) Real Playwright + `@axe-core/playwright` runtime + UX deep UI wiring
- **Scope:** Enable real browser runtime in dev/CI and expose UX deep run control in UI.
- **Implementation tasks:**
  - Install/configure Playwright browsers and `@axe-core/playwright`.
  - Unskip/enable deep UX smoke tests.
  - Add button + status surface in [NfrView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/NfrView.tsx) for `/api/nfr/ux-deep/run`.
- **Deliverables:** Runtime setup docs, passing smoke test, UI trigger.
- **Dependencies:** Node toolchain + Playwright cache strategy.
- **Acceptance criteria (DoD):**
  - `test_ux_deep_real_playwright_smoke` passes in CI.
  - UX deep run is triggerable from UI and persists report.

#### 7) Live LLM execution wiring in pipeline workers
- **Scope:** Use real `LLMRouter` when secrets configured; keep deterministic fallback.
- **Implementation tasks:**
  - Wire `invoke_skill_prompt()` through ambiguity/planner/generator paths.
  - Add explicit mode flag and fallback reason logging.
  - Propagate token/cost accounting per node.
- **Deliverables:** Runtime switch + node-level usage telemetry.
- **Dependencies:** Secret store + model routing config.
- **Acceptance criteria (DoD):**
  - With valid keys, live LLM path is exercised end-to-end.
  - Without keys, deterministic mode still passes existing tests.

#### 8) External dummy-app E2E validation milestone
- **Scope:** Prove Validation Mode #2 against a non-sandbox external app.
- **Implementation tasks:**
  - Define EventHub (or equivalent) test target profile and fixtures.
  - Run full pipeline (ingest→triage) with evidence artifacts.
  - Publish milestone checklist and failure triage outcomes.
- **Deliverables:** Repeatable E2E script + benchmark report.
- **Dependencies:** Stable external app endpoint + seeded data.
- **Acceptance criteria (DoD):**
  - Two consecutive successful E2E runs on external target.
  - Documented known gaps before live connector rollout.

#### 9) Dedicated Requirements screen
- **Scope:** First-class requirements/stories UI with coverage context.
- **Implementation tasks:**
  - Add screen with filters, status lifecycle, ambiguity blockers.
  - Show AC normalization and AC→test mapping preview.
  - Support quick actions: rerun ambiguity, mark superseded/removed.
- **Deliverables:** New requirements route/view + backend query endpoints.
- **Dependencies:** Requirements and test-plan tables.
- **Acceptance criteria (DoD):**
  - User can manage requirement lifecycle without leaving UI.
  - Coverage preview updates after plan generation.

### P1 cards

#### 10) Live connectors split 1/3 (Jira + GitHub/GitLab PR bot)
- **Tasks:** OAuth/API token flows, webhook ingestion, PR bot commands, idempotent comments.
- **DoD:** Jira fetch/post and PR comment trigger work in staging with retry-safe writes.

#### 11) Live connectors split 2/3 (Confluence/Notion + Slack/Teams)
- **Tasks:** Doc read/write drafts + release summary posting channels.
- **DoD:** Release briefing can publish to at least one wiki and one chat target.

#### 12) Live connectors split 3/3 (Test management/reporting suite)
- **Tasks:** Upsert plan/cases/results to TestRail/Xray/Zephyr/Allure/ReportPortal adapters.
- **DoD:** One adapter fully certified; others behind feature flags with conformance tests.

#### 13) Graphify MCP + hybrid AUT code/live exploration
- **Tasks:** Add Graphify connector path, fallback logic, and merged symbol+runtime evidence.
- **DoD:** Impact analyzer combines static and live signals with deterministic precedence rules.

#### 14) Traceability graph completion (narrowed)
- **Tasks:** Per-ticket filter controls + node detail drawer + deep links.
- **DoD:** Ticket-scoped graph renders only relevant nodes and supports drilldown evidence.

#### 15) Release readiness publishing integrations
- **Tasks:** Format release brief payloads and push via connector/outbox.
- **DoD:** `release-check` output can be published and replayed idempotently.

#### 16) Team RBAC completion (OIDC/SSO)
- **Tasks:** Implement OIDC login, role mapping, fail-closed authorization checks.
- **DoD:** Unauthorized access blocked across admin/sync/approval APIs with tests.

#### 17) Extension/webhook completion (narrowed)
- **Tasks:** Queue, retry, dead-letter, signature verification for outbound webhooks.
- **DoD:** Failed deliveries retry with backoff; DLQ records include actionable error.

#### 18) Nightly full regression + eval gate
- **Tasks:** Schedule nightly workflow and quality trend output.
- **DoD:** Nightly run publishes mutation/eval drift status and blocks on threshold breaches.

#### 18A) Risk-based regression campaigns (sprint-end/release-end) + CI control-plane visibility
- **Scope:** First-class multi-story regression orchestration where CI executes scheduled runs and this app supports both CI and manual run control, campaign definition, gating, and visibility.
- **Implementation tasks:**
  - Add campaign entity with `type` (`sprint_end`, `release_end`, `ad_hoc`), `story_keys[]`, risk scope (`P0-only`, `P0+P1`, `full`), optional PR/changed-files context, owner/approval fields.
  - Add API endpoints to create/update/list campaign definitions, trigger runs (`run_now`), export run package for external/manual execution, ingest manual results, and register CI run callbacks/artifacts idempotently.
  - Add dedicated UI screen for campaign creation, story multi-select, risk profile selection, schedule/trigger controls, and run drilldowns.
  - Add release-gate verdict (`go`, `conditional`, `no-go`) with explicit override reason + actor audit.
  - Preserve traceability links from story → generated/selected tests → run outcomes (CI/manual) → defects and release verdict.
- **Deliverables:** Campaign model + APIs + dedicated UI screen + CI integration contract + manual-run/export/import flow + release-gate summary.
- **Dependencies:** Existing nightly workflow, risk planner, traceability graph, RBAC roles, connector/outbox primitives.
- **Acceptance criteria (DoD):**
  - User can create and run a multi-story campaign from the app for sprint-end/release-end.
  - User can manually trigger a newly created campaign/plan-set and track that run in the same campaign timeline.
  - User can export a run package for external/manual execution and import results back into the campaign.
  - Nightly CI runs are ingested into campaign history with status and artifacts (no duplicate ingestion on retries).
  - Imported/manual and CI results both sync to configured test management tools via idempotent upserts.
  - Campaign dashboard shows pass/fail, flaky tests, risk-tier coverage, and trend vs previous campaign.
  - Release summary includes campaign verdict and required approvals/overrides.

#### 19) Wire `skill_graph.py` router to real NFR/healer workers
- **Tasks:** Replace dry-run executor path with real worker invocations and artifact refs.
- **DoD:** NFR/healer requests execute through `Send` graph with isolated worker state.

#### 20) ChatOps triggers
- **Tasks:** Implement `@qa-agent verify/heal/security` command parser + authz checks.
- **DoD:** Comment commands trigger scoped runs and post completion summary.

### P2 cards

#### 21) NFR Specialists 3-Sub-Tab UI + Security depth *(Implemented)*
- **Tasks:** Split [NfrView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/NfrView.tsx) into 3 sub-tabs (**Security** | **Performance** | **UX & Accessibility**) with a shared target/run header; integrate Schemathesis OpenAPI property fuzzing + OWASP ZAP baseline scan hook in [security_worker.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/nfr/security_worker.py) (building on `SEC-FUZZ-02`).
- **DoD:** `NfrView` renders 3 sub-tabs; Security report includes Schemathesis/ZAP findings alongside OWASP checks.

#### 22) NFR Performance depth *(Implemented)*
- **Tasks:** Add persistent `baseline_p95_ms` store + regression compare across runs and Locust load script generator in [performance_worker.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/nfr/performance_worker.py) (building on `har_to_k6_script`), surfaced in the Performance sub-tab.
- **DoD:** Performance gate persists and reports `p95`/`p99` deltas against prior baseline and exports Locust scripts.

#### 23) NFR UX depth *(Implemented)*
- **Tasks:** Capture Playwright screenshots per viewport, compute pixel/layout visual diff vs. baseline, and add vision-LLM rubric hook in [ux_deep_worker.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/nfr/ux_deep_worker.py), surfaced in the UX & Accessibility sub-tab.
- **DoD:** UX deep report includes multi-viewport screenshots, visual diff %, and keyboard/accessibility verdicts.

#### 24) Security/ops hardening (SQLCipher + Presidio + `ConfigsView` panel) *(Implemented)*
- **Tasks:** Enable SQLCipher-at-rest profile in [db.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/db.py) and Presidio DLP analyzer profile in [safety.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/safety.py) (building on `redact_dlp` & `enforce_artifact_retention`), plus a **Security & Ops Hardening** card in [ConfigsView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/ConfigsView.tsx).
- **DoD:** At-rest encryption + Presidio DLP + retention controls are configurable/visible in UI and verifiably tested.

#### 25) Asynchronous swarm migration (`2.3a`) *(Phase 4B — Sprint 4)*
- **Scope:** Upgrade the Phase 1 hub-and-spoke `skill_graph.py` router into a decentralized asynchronous swarm where specialized agents publish typed findings to a shared blackboard event bus and hand off directly to peers (`can_handoff_to`) under an arbiter/dedup gate.
- **Task Breakdown:**
  - Add typed blackboard event-bus topics (`ambiguity.audited`, `plan.ready`, `execution.failed`, `heal.proposed`, `defect.drafted`) and `Command(goto=...)` peer handoff routing in [skill_graph.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/skill_graph.py) using `can_handoff_to` metadata.
  - Implement an arbiter/dedup gate preventing concurrent workers from creating duplicate `DefectDraft`, `TestCase`, or `SyncOutbox` entries for the same failure cluster.
  - Enforce `MAX_NESTING_DEPTH`, `max_turns`, and shared budget accounting across peer handoffs, surfacing swarm handoff edges in `/api/router/latest-trace`.
- **Acceptance Criteria:**
  - Peer handoff (`failure-analysis` → `script-healer` / `triage-rca-clustering`) executes end-to-end without returning to a central planner.
  - Concurrent workers analyzing the same failure produce exactly one deduplicated defect/heal proposal.
- **DoD:** Parallel swarm orchestration runs with peer handoffs and arbiter dedup; all router/swarm unit & trace tests pass.

#### 26) Team-scale infra migration *(Phase 5 — Sprint 5+)*
- **Scope:** Enable horizontal multi-team deployment by migrating from single-node SQLite + local `artifacts/` to Postgres (+ `pgvector` for semantic memory search), S3/MinIO object storage, dockerized worker containers, and schema-per-worker TDM isolation.
- **Task Breakdown:**
  - Add Postgres + `pgvector` engine adapter in [db.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/db.py) and [memory_search.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/memory_search.py), selectable via `QA_DATABASE_URL`.
  - Add S3/MinIO artifact store backend (`QA_ARTIFACT_STORE=local|s3`) alongside local filesystem in [retention.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/retention.py) and NFR/execution workers.
  - Add `docker-compose.team.yml` for Postgres, MinIO, API control plane, and isolated worker containers + schema-per-worker TDM provisioning in [tdm.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/tdm.py).
- **Acceptance Criteria:**
  - Switching `QA_DATABASE_URL` and `QA_ARTIFACT_STORE` runs the full pipeline against Postgres + MinIO without code changes.
  - Two concurrent workers receive isolated TDM schemas without data collision.
- **DoD:** Single config switch moves from SQLite/local artifacts to team-scale Postgres/MinIO stack; integration smoke tests pass.

#### 27) Eval-gated self-improvement optimizer (`2.3b`) *(Phase 4B — Sprint 4)*
- **Scope:** Close the continuous learning loop by replaying HITL rejections and escaped production bugs to propose `SKILL.md` / knowledge updates as PR drafts—strictly gated by Tier-1 mutation and router eval thresholds before opening any PR.
- **Task Breakdown:**
  - Build replay dataset builder in [closed_loop.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/closed_loop.py) ingesting rejected heal diffs, overridden campaign verdicts, and escaped postmortem records.
  - Generate candidate `SKILL.md` / knowledge diff patches and run `evals/run_mutation_eval.py` + `evals/run_router_eval.py` in an isolated sandbox before allowing PR draft creation.
  - Expose `POST /api/optimizer/propose` (`manage_admin`), `GET /api/optimizer/proposals` (`read`), and `POST /api/optimizer/proposals/{id}/decide` (`manage_admin`) to surface candidate diffs + eval deltas for human approval.
  - **Cadence & Trigger Policy:** Run **on-demand** (`POST /api/optimizer/propose`) or via a **weekly scheduled batch / CI cron** (with an optional `min_candidates` threshold, e.g. `>= 5` unpromoted `MemoryEntry` items, or immediate trigger on escaped production defects)—**never** after every pipeline run (to avoid overfitting and eval/token overhead), and **never** auto-apply patches without `manage_admin` HITL approval.
- **Acceptance Criteria:**
  - Candidate `SKILL.md` patches that degrade mutation/router eval scores are blocked automatically.
  - Passing candidates emit a reviewable PR diff + before/after eval score report.
- **DoD:** Optimizer proposals are strictly gated by eval thresholds before PR draft creation, with deterministic pass/block tests.

### P3 cards

#### 28) External sync idempotency + approval queue hardening *(Phase 3A — Sprint 1 — Implemented)*
- **Scope:** Guarantee replay-safe, duplicate-free writes across Jira, Confluence, Notion, TestRail, Xray, and ReportPortal even under retries, partial failures, or concurrent approval clicks.
- **Task Breakdown:**
  - Enforce canonical deterministic `idempotency_key` generation (`<target>:<entity>:<op>:<content_hash>`) and semantic duplicate detection (e.g., matching Jira `cluster_signature` / TestRail `ac_id`) in [outbox.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/outbox.py).
  - Persist `_idempotency_map` / external ID mappings in SQLite (instead of in-memory dicts on `LiveJiraAdapter` / `LiveTestRailAdapter` in [live_adapters.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/connectors/live_adapters.py)) so restarts remain replay-safe.
  - Add approval-queue state locking + dead-letter replay endpoint `POST /api/admin/outbox/replay` (`manage_admin`) in [main.py](/Users/sandeep/Projects/agentic-qa-pipeline/apps/api/main.py).
- **Acceptance Criteria:**
  - Replaying `create_defect`, `post_comment`, `upsert_case`, or `campaign_tm_sync` after process restart returns the existing external ID without creating a second Jira/TestRail/Xray entity.
  - Failed outbox rows transition cleanly to `dead_letter` after `max_attempts` and can be replayed safely.
- **DoD:** Duplicate or restarted sync attempts never create duplicate external entities; SQLite outbox + adapter replay tests pass.

#### 29) Concurrency hardening for multi-user writes *(Phase 4A — Sprint 3)*
- **Scope:** Protect shared SQLite/Postgres blackboard records (`Requirement`, `TestPlan`, `CampaignDefinition`, `CampaignRun`, `Defect`) from lost updates when multiple users or agents write concurrently.
- **Task Breakdown:**
  - Enforce optimistic concurrency control (`version` check on update, returning `409 Conflict` on stale writes) across requirement status, campaign edit, and defect/heal decision endpoints in [models.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/models.py) and [main.py](/Users/sandeep/Projects/agentic-qa-pipeline/apps/api/main.py).
  - Enforce `lease_owner` + `lease_expires_at` acquisition/renewal/expiry in [hardening.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/hardening.py) for long-running pipeline/campaign jobs.
  - Track contention/conflict counts in `/api/dashboard` / metrics.
- **Acceptance Criteria:**
  - Concurrent updates with an outdated `version` fail deterministically with HTTP `409` and a clear conflict message.
  - Expired worker leases are automatically reclaimable without manual DB intervention.
- **DoD:** Concurrent edit conflict and lease-expiry paths are deterministic, user-visible, and covered by multi-client tests.

#### 30) Expanded blast-radius guardrails *(Phase 3A — Sprint 1 — Implemented)*
- **Scope:** Strengthen execution safety against accidental mutations on non-sandbox/production systems, cross-role data leakage, and live third-party SaaS side effects during automated runs.
- **Task Breakdown:**
  - Enforce strict `EnvironmentProfile` prod-blocking (`is_prod` / non-allowlisted host rejection on mutating HTTP methods) in [safety.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/safety.py) and [environments.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/environments.py).
  - Add multi-role session isolation (separate cookie jars/tokens per persona) in [flake_runner.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/runners/flake_runner.py) and [tdm.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/tdm.py).
  - Wire automatic third-party SaaS stubbing via [har_stubber.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/runners/har_stubber.py) during Playwright/Deep UX runs so external payment/email/webhook calls never fire live.
- **Acceptance Criteria:**
  - Non-allowlisted or production-flagged mutation attempts fail closed (`400`/`403`) with explicit diagnostics.
  - External SaaS URLs intercepted during Playwright runs are deterministically stubbed or blocked.
- **DoD:** Blast-radius guardrails block non-allowlisted mutations and isolate multi-role/SaaS sessions in automated tests.

#### 31) Model routing resiliency and cost controls *(Phase 3A — Sprint 1 — Implemented)*
- **Scope:** Ensure LLM-backed stages degrade gracefully on provider outages/rate limits and enforce per-skill & per-run cost/token SLOs.
- **Task Breakdown:**
  - Implement ordered `fallback_models` retry/failover on HTTP `429`/`5xx`/timeout in [llm_router.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/llm_router.py) (`invoke_skill_prompt`).
  - Record per-skill latency, token count, cost USD, and fallback-used telemetry in `PipelineState` and `SubagentRunTrace` ([graph.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/graph.py), [skill_graph.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/skill_graph.py)).
  - Enforce circuit-breaker budget alarms (`max_cost_usd_per_run`, `max_tokens_per_run`) that halt non-critical stages cleanly with an explicit `budget_halted` status.
- **Acceptance Criteria:**
  - When primary model returns `429`/`503`, `LLMRouter` automatically fails over to `fallback_models` and records the fallback in telemetry.
  - Exceeding `max_cost_usd_per_run` or `max_tokens_per_run` halts execution predictably without partial corrupt writes.
- **DoD:** Fallback failover and budget-breach halting are verified with deterministic mock-HTTP tests.

#### 32) Cold-start + continuous learning polish *(Phase 4A — Sprint 3)*
- **Scope:** Improve day-1 onboarding on new repositories/targets with minimal config and structure HITL rejection feedback into curated knowledge candidates.
- **Task Breakdown:**
  - Enhance bootstrap inference in [explorer.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/runners/explorer.py) / environment setup to auto-detect health endpoints, OpenAPI paths (`/openapi.json`, `/api/docs`), and auth login routes.
  - Capture structured rejection tags (`false_positive`, `weak_assertion`, `wrong_layer`, `missing_edge_case`) on defect/heal/verdict rejections and store weekly learning candidates in [planning_memory.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/planning_memory.py).
  - Add `GET /api/learning/candidates` to review and promote candidates into `KNOWLEDGE_MAP.md` / skill context.
- **Acceptance Criteria:**
  - Pointing QualiForge at a new target auto-infers health + OpenAPI defaults cleanly.
  - Rejecting a defect or heal records a tagged learning candidate queryable via `/api/learning/candidates`.
- **DoD:** Bootstrap inference and rejection-tag learning loop are implemented and covered by unit/API tests.

#### 33) (Maybe, much later) LangGraph/LangChain adoption assessment
- **Scope:** Optional post-swarm evaluation of whether additional LangGraph/LangChain usage improves maintainability/reliability without weakening deterministic QA gates.
- **When:** Only after **25) Asynchronous swarm migration** is stable in production-like usage.
- **Tasks:** Gap analysis vs current orchestration, limited pilot on one non-critical flow, cost/perf/reliability comparison.
- **DoD:** Decision record produced (`adopt`, `partial adopt`, or `defer`) with measurable evidence and rollback plan.

#### 34) Token-efficiency retrofit (artifact-pointer + compact reports + stage budgets)
- **Scope:** Reduce LLM context/token usage across existing flows without weakening verification quality.
- **Tasks:** Make compact deterministic summaries the default for large test/NFR artifacts; enforce pointer-only handoff (`ArtifactRef`) between workers/orchestrator; add per-stage token/input-size budgets and over-budget fail-fast diagnostics.
- **Detailed implementation notes:**
  - **Execution surfaces to retrofit first (highest ROI):**
    - `packages/agents/graph.py` (pipeline stage handoffs),
    - `packages/agents/skill_graph.py` (forked worker fan-out/fan-in),
    - `packages/runners/reporters.py` + `packages/nfr/importers.py` (compact reporting adapters),
    - `apps/api/main.py` NFR + pipeline endpoints (input caps + artifact-pointer response shape).
  - **Pointer-only handoff contract:**
    - Expand `ArtifactRef` usage so worker outputs store heavy bodies under `artifacts/<run_id>/...` and return only `{artifact_id, kind, path, sha256, one_line_summary}`.
    - Prohibit embedding raw traces/HAR/HTML/log blobs in `run_store` and inter-node state payloads.
  - **Compact summary adapters (default-on):**
    - Add deterministic table summaries for Playwright/JUnit/SARIF/k6/JMeter before LLM-facing triage/review steps.
    - Keep a `detail_level` switch (`compact` default, `full` explicit) with full evidence retrievable by artifact pointer.
  - **Stage budgets + enforcement:**
    - Add stage-level byte/token budgets (planner/generator/triage/healer/nfr) in config and enforce in router/orchestrator.
    - Over-budget behavior: fail fast with explicit diagnostics (`stage`, `input_bytes`, `budget`, top contributors) and remediation hints.
  - **Success metrics to capture:**
    - `median_input_tokens_per_run`, `p95_input_tokens_per_run`, `cost_per_verified_test`, and `compact_vs_full escalation rate`.
- **DoD:** Median token input per run drops measurably (target threshold defined in eval config), no regression in defect quality/traceability, and over-budget paths fail with explicit diagnostics.

#### 35) `PLAN.md` as planner artifact support (execution planning mode)
- **Scope:** Use `PLAN.md` as a first-class planning input for tool execution sequencing while preserving architecture-roadmap intent.
- **Tasks:** Add explicit planning section/schema (machine-readable block or sidecar artifact) for active execution steps; expose read/update APIs for planning state; route planner/recovery skills to this artifact in deterministic load order.
- **Detailed implementation notes:**
  - **Separation of concerns (required):**
    - Keep `PLAN.md` as strategic/architecture source.
    - Introduce operational planning artifact (preferred: `pipeline.db` table + optional mirrored JSON artifact) for active per-run scratch planning.
  - **Proposed schema (`execution_plans`):**
    - `id`, `run_id`, `jira_key`, `phase`, `goal`, `assumptions_json`, `open_questions_json`, `steps_json`, `decisions_json`, `status`, `updated_at`.
    - `steps_json` entries include `step_id`, `title`, `owner_skill`, `inputs`, `outputs`, `state` (`pending|doing|done|blocked`), `evidence_refs`.
  - **Context-loading strategy (token-safe):**
    - Build `PLAN.md` section index once (headings + byte ranges).
    - At runtime, resolve only relevant sections by stage (`risk planning`, `nfr`, `release`) and merge with compact `execution_plans` snapshot.
    - Persist deltas only (append/patch changed assumptions/steps), not full-plan rewrites.
  - **API/UI surfaces:**
    - `GET /api/planning/current?run_id=...` and `POST /api/planning/update` (RBAC: `run_pipeline`).
    - Add a “Planning Scratchpad” panel in the wizard/risk-plan step with explicit “sync to execution plan” action.
  - **Skill integration:**
    - `context-recovery` loads roadmap sections + latest `execution_plans` snapshot.
    - `risk-based-planner` reads/writes plan steps via contract, not freeform prose injection.
  - **Drift detection:**
    - Add `plan_drift` check when executed steps diverge from planned steps or when roadmap section hash changes.
- **DoD:** Users can see/edit current execution plan, planner nodes consume it consistently, and plan-to-execution drift is surfaced in UI/API.

#### 36) Decision and notes memory ledger (system memory governance)
- **Scope:** Persist key implementation decisions, deferrals, and rationale as queryable governance memory.
- **Tasks:** Add durable decision-log table(s) linked to `run_id`/`jira_key`/`commit_sha`; persist HITL steering rationales + notable tradeoffs; integrate with memory-governance staleness/eviction rules and context-recovery load path.
- **Detailed implementation notes:**
  - **Proposed ledger tables:**
    - `decision_log(id, run_id, jira_key, commit_sha, category, decision, rationale, alternatives_json, owner, created_at, superseded_by, stale_flag)`.
    - `decision_links(decision_id, artifact_id, trace_node, source_type)` for traceability to evidence.
  - **Capture points (automatic):**
    - Pipeline steering checkpoints (`HumanSteeringEvent`) in `graph.py`/`main.py`.
    - NFR gate override decisions, release waiver decisions, and heal approve/reject paths.
  - **Memory-governance alignment:**
    - Index concise decision summaries into `memory_fts` with source refs and confidence.
    - Mark stale when linked `spec_hash` / `content_hash` / environment profile changes.
  - **Context-recovery behavior:**
    - On resume, load latest active decisions per `jira_key` + unresolved deferrals first, then pull supporting artifacts on demand.
    - Never auto-apply stale/superseded decisions without explicit re-validation.
  - **Query/reporting surfaces:**
    - `GET /api/decisions?jira_key=...` and `GET /api/decisions/{id}` with filters (`active`, `stale`, `superseded`).
    - Dashboard card for “Open Decisions / Deferrals” to avoid repeated re-analysis across sessions.
- **DoD:** Decision history is queryable, reconciles with current state on recovery, and stale/invalidated decisions are explicitly marked (not silently reused).

#### 37) RTK pilot evaluation (separate, optional)
- **Scope:** Evaluate RTK (Rust Token Killer) independently from core token-retrofit work.
- **Tasks:** Run controlled dev/CI pilot on shell-output-heavy commands (`git`, test runners, linters); keep fail-open behavior; compare token/cost/latency deltas vs baseline; verify no evidence loss for debugging/review workflows.
- **DoD:** Decision record captured (`adopt`, `partial adopt`, or `defer`) with measured impact, guardrails, and rollback plan.

#### 38) Documentation & README hardening
- **Scope:** Keep user/operator/developer docs in lockstep with implemented behavior and guardrails.
- **Tasks:** Update README quickstart and architecture docs for current run modes, RBAC, NFR endpoints, planning/decision APIs, and security guardrails; add “known limits & failure modes” section; add changelog/release-note checklist enforcing docs updates for behavior changes.
- **DoD:** New contributors can run core flows from docs without guesswork; docs reflect current APIs/flags; CI/docs checks (if enabled) pass with no stale references.

#### 39) Dashboard Redesign — Decision-Focused STLC Control Plane
- **Reference Mockup:** [dashboard-redesign-mockup.jpg](/Users/sandeep/Projects/agentic-qa-pipeline/docs/references/dashboard-redesign-mockup.jpg)
- **Scope:** Redesign [DashboardView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/DashboardView.tsx) and backing `/api/dashboard` payload into a dark-navy decision-focused STLC control plane (matching the 4-row grid mockup) using live pipeline, traceability, NFR, and campaign measurements (no illustrative placeholders):
  - **Header:** `QA Pipeline Overview` + time-window selector + Refresh + **Run New Campaign** CTA.
  - **Row 1 (2-col):** **A. Release Health** (verdict pill, `Tests Passed` / `Open Risks` / `Pending Gate` bars, inline `Release Conditions`) + **B. Action Centre** (`N Actions` badge, prioritized rows with **Review →** / **Start →** buttons).
  - **Row 2 (4-col KPIs):** **C. Quality Metrics** — radial ring gauges + sparklines for `Execution Pass Rate`, `Requirement Coverage`, `Critical Defects`, and `Automation Stability`.
  - **Row 3 (3-col):** **G. Regression Campaigns** (`Total / Completed / In Progress` + progress bars + `View All →`) | **D. Agentic Pipeline Progress** (vertical stepper with timestamps) | **E. Requirement & Test Coverage** (donut + `Covered / Needs Attention / Not Yet Tested`) stacked above **F. Recent Activity** (timestamped feed + `View All →`).
  - **Row 4 (banner):** **Next Best Action** banner with dynamic recommendation + **View Details →** CTA.
  - **Sidebar footer:** `Pipeline Online` live status + `Last Updated` timestamp.
- **DoD:** All sections render in the 4-row grid layout in [DashboardView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/DashboardView.tsx) backed by real `/api/dashboard` SQLite/campaign/traceability data, action-centre/CTA links navigate to target views, and TypeScript + Playwright UI checks pass.

#### 40) Skill governance & prompt hardening *(Phase 3A — Sprint 1 — Implemented)*
- **Scope:** Align the 19 `SKILL.md` definitions with runtime guardrails and close prompt/contract gaps identified in the skills review (without renaming or restructuring existing skill directories).
- **Tasks:**
  - Add `skills/_shared/GLOBAL_GUARDRAILS.md` codifying target allowlist, prod fail-closed rejection, read-only source integrity, and human approval boundaries across all execution skills.
  - Update [invest-ambiguity-auditor/SKILL.md](/Users/sandeep/Projects/agentic-qa-pipeline/skills/invest-ambiguity-auditor/SKILL.md): remove unapproved business-rule default recommendations; enforce structured `CitationSpan` fields (`story_id`/`ac_id`, exact quote, QA impact, clarification question, severity, no duplicates).
  - Update [script-healer/SKILL.md](/Users/sandeep/Projects/agentic-qa-pipeline/skills/script-healer/SKILL.md): explicitly forbid editing business app code, require human PR approval, and distinguish a healed test from a healthy AUT.
  - Update [risk-based-planner/SKILL.md](/Users/sandeep/Projects/agentic-qa-pipeline/skills/risk-based-planner/SKILL.md): map test layers from risk + architecture instead of fixed `P0` → UI + API + A11y.
  - Update [triage-rca-clustering/SKILL.md](/Users/sandeep/Projects/agentic-qa-pipeline/skills/triage-rca-clustering/SKILL.md): separate 5/5 flakiness detection from 1-failure deterministic product defect creation.
  - Update [nfr-performance-k6/SKILL.md](/Users/sandeep/Projects/agentic-qa-pipeline/skills/nfr-performance-k6/SKILL.md), [context-recovery/SKILL.md](/Users/sandeep/Projects/agentic-qa-pipeline/skills/context-recovery/SKILL.md) (selective verification on resume), and [impact-analysis/SKILL.md](/Users/sandeep/Projects/agentic-qa-pipeline/skills/impact-analysis/SKILL.md) (align with AST symbol matching).
- **DoD:** `skills/_shared/GLOBAL_GUARDRAILS.md` and updated `SKILL.md` files pass skill-loader/frontmatter compliance tests and `evals/run_router_eval.py`.

#### 41) Sprint-aware test execution, sprint readiness & Requirements triage filters *(Phase 3B — Sprint 2 — Implemented)*
- **Scope:** Add first-class sprint metadata, assignee triage filtering, and sprint-scoped execution across Jira adapters, Requirements, Campaigns (`18A`), and Dashboard readiness.
- **Tasks:**
  - Add `sprint_id`, `sprint_name`, `sprint_state` (`active|future|closed`), and `assignee` (`displayName` or `"Unassigned"`) to `JiraIssue` / `Requirement` / `CampaignDefinition`, with `list_sprints()` and `fields=...,assignee` in `MockJiraAdapter` and `LiveJiraAdapter`.
  - Add **Sprint** (`Active Sprint` / `Backlog` / specific sprint) and **Assignee** (`All` / specific user / `Unassigned`) triage filters + badges in [RequirementsView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/RequirementsView.tsx) (kept strictly as UI triage filters—never altering risk scope or release gates).
  - Add a **"Load from Sprint"** selector in [CampaignsView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/CampaignsView.tsx) that auto-populates `story_keys[]` for `sprint_end` campaigns and flags mid-sprint scope additions.
  - Add `GET /api/sprints` and `GET /api/sprints/{sprint_id}/readiness` showing per-sprint verified/blocked/unexecuted story counts and sprint closure Go/Conditional/No-Go verdict (preserving carry-over story traceability across sprints).
- **DoD:** Users can filter Requirements by sprint and assignee (`Unassigned` supported), auto-populate and run a `sprint_end` campaign from a sprint, and view sprint-level readiness without breaking existing flat-story workflows.

#### 42) Modular `_shared` skill policy prompts *(Phase 5 — Optional / Later)*
- **Scope:** Split or supplement [GLOBAL_GUARDRAILS.md](/Users/sandeep/Projects/agentic-qa-pipeline/skills/_shared/GLOBAL_GUARDRAILS.md) with three focused, selectively loaded policy files in `skills/_shared/` once skill prompt size or external-harness reuse justifies the extra indirection:
  - `skills/_shared/evidence_policy.md` — `CitationSpan` / artifact-pointer grounding and no-inferred-verdict rules.
  - `skills/_shared/traceability_policy.md` — mandatory `jira_key` + `ac_id` RTM linkage for generated tests, heal proposals, and defects.
  - `skills/_shared/human_approval_policy.md` — explicit `HITL` gate boundaries for `create_defect`, `apply_heal`, `doc_sync`, and `release_waiver`.
- **Tasks:**
  - Create the three concise markdown policy files under `skills/_shared/` without duplicating `GLOBAL_GUARDRAILS.md`.
  - Update [skill_loader.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/skill_loader.py) (or `assemble_subagent_prompt`) to inject only the policies declared/relevant to each skill, avoiding extra tool-call turns.
- **DoD:** Skill compliance tests and `evals/run_router_eval.py` pass with zero regression in schema adherence or token budgets.

#### 43) Dual-Route `/v2` UI IA Redesign (`docs/ui-mocks`, Slices 1–7) *(Phase 4C — Implemented)*
- **Reference Mocks:** [FIGMA-HANDOFF.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/ui-mocks/FIGMA-HANDOFF.md), [00-flow-map.html](/Users/sandeep/Projects/agentic-qa-pipeline/docs/ui-mocks/00-flow-map.html), [00-landing.html](/Users/sandeep/Projects/agentic-qa-pipeline/docs/ui-mocks/00-landing.html) (`01`–`48`).
- **Scope:** Implement the 12 top-level screens (**Planning:** Requirements, Test Design, Test Data | **Execution:** Run Center, Live Monitor, Results, NFR Specialists, Campaigns | **Quality & Release:** Dashboard, Traceability, Release Readiness | **Admin:** Configs) and 36 contextual/tertiary flows (`13`–`48`, including `38-swarm-lab`, `39-optimizer-proposals`, `40-optimizer-proposal-detail`, and `41`–`48`) under `/v2` (`apps/web/src/app/v2/page.tsx`) while keeping `/` intact as Classic UI.
- **PR-Sized Slices:**
  - **Slice 1 — Navigation skeleton & Global Top Context Bar:** `/v2` route with 4-group sidebar, active env (`prod-locked`/`sandbox`), Mode (`HITL`/`Autonomous`), Run ID, Time window (on Dashboard), and Classic `/` ↔ `/v2` switcher.
  - **Slice 2 — Requirements + INVEST/Spec Health:** Absorb Wizard INVEST/spec visibility into `RequirementsView` (`02-requirements`, `17-import-jira`, `18-create-story`).
  - **Slice 3 — Test Design screen:** Combined Risk Plan + Test Cases (`03-test-design`, `19-generate-cases`, `20-approve-plan`).
  - **Slice 4 — Run Center + Live Monitor + Results split:** Split Wizard execution into `RunCenterView` (`05`, `38-swarm-lab`), `RunMonitorView` (`06`, `33`), and `RunResultsView` (`07`, `30`, `37`), plus Optimizer contextual views (`39`, `40`).
  - **Slice 5 — Dashboard decomposition:** Split `DashboardView` into composable cards + Action Center (`01`, `16`).
  - **Slice 6 — Shared data hooks & API cleanup:** Extract `apps/web/src/components/hooks/` and slim `page.tsx`.
  - **Slice 7 — Regression & polish:** Verify `tsc --noEmit`, existing `/` Playwright tests (`test_p1_18a_slice3.py`), and `/v2` E2E parity.
- **DoD:** `/` and `/v2` both work against `:8000`, `tsc --noEmit` exits `0`, and all backend + Playwright tests pass.

---

## Reviewed additions from `docs/backlog.docx` (prioritized)

> Note: The docx used IDs `#40–#57`. To avoid collisions with existing backlog IDs `40–43`, these are tracked below as `44–61` with the original docx IDs in parentheses.

### Priority order (recommended)

1. **Foundational enabler (top priority among new items):** 62  
2. **Immediate hardening / fail-fast:** 46, 48, 51, 45  
3. **Scale + observability:** 44, 47, 49, 52  
4. **New testing disciplines:** 53, 54, 55, 56, 57, 58  
5. **Workflow/operational enablement:** 59, 60, 61, 63

### Sprintized backlog (recommended)

- **Cross-sprint invariant:** all UI/API changes must preserve parity for both dashboard routes: Classic `/` and IA `/v2`.

#### Sprint 7 — Graphify foundation *(completed)*
- 62 (implemented): Code & Function DAG Navigator.

#### Sprint 8 — Reliability guardrails first
- 46: Pre-flight environment & auth canary gate.
- 48: Breaking OpenAPI contract diff gate.
- 51: Deterministic shadow replay runner.
- 45: Shared-staging TDM checkout locking & cleanup.

#### Sprint 9 — Scale & deep observability
- 44: Parallel execution + duration-weighted sharding + warm browser pool.
- 47: Cross-layer failure correlation (`traceparent` -> traces/logs).
- 49: Quarantine auto-expiry/promotion + failure media/waterfall evidence.
- 52: Compliance & release audit pack export.

#### Sprint 10 — New testing disciplines wave 1
- 53: i18n/RTL/pseudo-localization testing.
- 54: AUT resilience/chaos fault-tolerance testing.
- 55: GraphQL & gRPC schema grounding/testing.

#### Sprint 11 — New testing disciplines wave 2
- 56: Async/event-driven queue/webhook verification.
- 57: Data/ETL/migration integrity testing.
- 58: Consumer-driven contract testing.

#### Sprint 12 — Workflow/ops enablement
- 59: HITL auth/MFA handoff queue.
- 60: Interactive test & fixture playground.
- 61: Quality ROI & token-efficiency ledger.
- 63: Continuous refactoring & maintainability guardrails (applies in every sprint; tracked here for governance visibility).

#### 44) Parallel execution, duration-weighted sharding & warm browser pool *(docx #40)*
- **Impact/Effort/ROI:** High / Med-High / Very High
- **Scope:** Add LPT shard planning, warm Playwright context pooling, and cross-shard artifact merging for campaigns and 5/5 verification.
- **Draft kick-in policy (sharding_mode):**
  - `off`: always serial (`1` shard).
  - `on`: force sharding (respecting safety caps and allowlist/prod guardrails).
  - `auto` *(default for CI; local default remains serial unless explicitly enabled)*:
    - Enable sharding when **any** condition is true:
      1. `eligible_tests >= 12`
      2. `estimated_serial_duration_s >= 480` (8 minutes)
      3. rolling `p95_campaign_duration_s` over last 5 comparable runs `>= 600` (10 minutes)
    - Compute shard count as `clamp(ceil(estimated_serial_duration_s / 240), 2, 4)` and cap so each shard has at least 3 tests.
    - Prerequisites before fan-out: pre-flight canary must pass (#46) and TDM lease checkout must succeed (#45).
    - Failure handling: retry one shard bootstrap once; on second infra failure, degrade remaining workload to serial and mark run status `SHARD_DEGRADED` with reason.
- **CI behavior:** keep existing aggregate pass/fail semantics and exit codes, while publishing per-shard JUnit/artifact bundles plus merged campaign summary.
- **UI surfaces:** Campaigns, Configs.
- **DoD:** 4-shard 40-test run reduces wall-clock by `>=60%` with shard skew `<15%`; live shard progress/skew visible in UI.

#### 45) Shared-staging TDM checkout locking & compensating cleanup *(docx #41)*
- **Impact/Effort/ROI:** High / Medium / Very High
- **Scope:** Add `tdm_leases` with atomic checkout/release and guaranteed compensating cleanup for aborted/failed runs.
- **UI surfaces:** Test Data.
- **DoD:** No duplicate lease assignment under concurrent runs; cleanup outcome and active leases visible and force-releasable.

#### 46) Pre-flight environment & auth canary gate *(docx #42)*
- **Impact/Effort/ROI:** Med-High / Low / Very High
- **Scope:** Mandatory preflight (`health + auth persona validity`) before worker dispatch; fail fast with explicit `ENV_BLOCKED`.
- **UI surfaces:** Campaigns, Configs, contracts/types.
- **DoD:** Unhealthy URL/expired auth halts in `<5s`, zero LLM calls, clear `ENV_BLOCKED` reason in UI.

#### 47) Cross-layer failure correlation (`traceparent` -> backend traces/logs) *(docx #43)*
- **Impact/Effort/ROI:** High / Medium / High
- **Scope:** Inject correlation headers and attach scrubbed backend trace evidence to triage/defect artifacts.
- **UI surfaces:** Campaigns, Release, Configs, contracts/types.
- **DoD:** Backend `500/timeout` failures show correlated `trace_id` and scrubbed stack evidence in failure/defect views.

#### 48) Breaking OpenAPI contract diff gate *(docx #44)*
- **Impact/Effort/ROI:** Med-High / Low / Very High
- **Scope:** Deterministic base-vs-head spec diff gating for breaking changes before E2E starts.
- **UI surfaces:** Requirements.
- **DoD:** Breaking schema edits fail in `<2s` with JSONPath-level citations + visible requirement warning badge.

#### 49) Quarantine auto-expiry/promotion + failure video/waterfall cards *(docx #45)*
- **Impact/Effort/ROI:** Medium / Low-Med / High
- **Scope:** Auto-graduate/auto-escalate quarantine lifecycle and attach failure clips + failed network waterfall evidence.
- **UI surfaces:** Release, NFR, contracts/types.
- **DoD:** Quarantine auto-promotes after `10/10` passes, escalates after `>14d`; reviewers can triage via inline media/evidence.

#### 50) Test suite health & debt hygiene pruner *(docx #46)*
- **Impact/Effort/ROI:** Med-High / Medium / High
- **Scope:** Detect duplicate/zero-signal/orphaned tests from traceability graph; HITL archive queue.
- **UI surfaces:** Traceability.
- **DoD:** Precision `>=90%` on fixture data; batch archive remains explicitly human-approved.

#### 51) Deterministic shadow replay runner (proxy write-blocked) *(docx #47)*
- **Impact/Effort/ROI:** Med-High / Medium / Med-High
- **Scope:** Add write-blocked shadow replay mode for preview/staging with payload/status/DOM diff output.
- **UI surfaces:** Configs, run launcher mode, contracts/types.
- **DoD:** 100% mutating methods blocked; diffs classified as `SHADOW_DIFF` with structured report.

#### 52) Compliance & release audit pack export *(docx #48)*
- **Impact/Effort/ROI:** High / Low-Med / High
- **Scope:** One-click immutable sign-off bundle (`zip + sha256 manifest + summary`) for release governance.
- **UI surfaces:** Release.
- **DoD:** Exported pack includes required evidence set + valid manifest checksum + no unredacted secrets.

#### 53) i18n/RTL/pseudo-localization testing *(docx #49)*
- **Impact/Effort/ROI:** Medium / Low / Very High
- **Scope:** Add pseudo-loc expansion + RTL checks and clipped-text/overflow detectors.
- **UI surfaces:** NFR, contracts/types.
- **DoD:** Overflow/localization regressions surfaced with selector + screenshot evidence and low false positives.

#### 54) AUT resilience/chaos fault-tolerance testing *(docx #50)*
- **Impact/Effort/ROI:** High / Low-Med / Very High
- **Scope:** Deterministic fault injection profiles (`429`, `503`, latency jitter, dropped connections) for critical journeys.
- **UI surfaces:** NFR, contracts/types.
- **DoD:** Graceful degradation assertions pass/fail deterministically on allowlisted envs with clear profile attribution.

#### 55) GraphQL & gRPC schema grounding and protocol testing *(docx #51)*
- **Impact/Effort/ROI:** Med-High / Medium / High
- **Scope:** Extend grounding/generation beyond OpenAPI to GraphQL SDL/introspection and protobuf contracts.
- **UI surfaces:** Requirements, NFR.
- **DoD:** Grounded functional/authz tests generate and pass 5/5 gate with protocol provenance shown in UI.

#### 56) Async/event-driven queue/webhook verification *(docx #52)*
- **Impact/Effort/ROI:** High / Med-High / High
- **Scope:** Add event-bus adapters + async verifier skill for eventual consistency, idempotency, ordering, and DLQ checks.
- **UI surfaces:** Traceability, contracts/types.
- **DoD:** End-to-end async flow verifies across 5/5 runs and renders explicit event-flow trace nodes.

#### 57) Data/ETL/migration integrity testing *(docx #53)*
- **Impact/Effort/ROI:** High / Med-High / High
- **Scope:** Read-only SQL integrity assertions + migration safety analyzer for destructive/locking DDL.
- **UI surfaces:** Test Data, Traceability, contracts/types.
- **DoD:** Reconciliation/checksum and destructive migration issues fail verification with structured UI diagnostics.

#### 58) Consumer-driven contract testing (Pact-style) *(docx #54)*
- **Impact/Effort/ROI:** Med-High / Med-High / Med-High
- **Scope:** Verify provider changes against registered consumer contracts on PRs (without full downstream env boot).
- **UI surfaces:** Traceability, Release, contracts/types.
- **DoD:** Provider-breaking change fails quickly and highlights impacted consumer services in release/traceability.

#### 59) HITL auth/MFA handoff queue *(docx #55)*
- **Impact/Effort/ROI:** High / Medium / High
- **Scope:** Pause only blocked worker on auth/CAPTCHA/MFA expiration, notify user, resume shard after refreshed session capture.
- **UI surfaces:** global action queue, run monitor, configs.
- **DoD:** Auth-blocked runs become resumable without killing full campaign; auditable handoff lifecycle captured.

#### 60) Interactive test & fixture playground *(docx #56)*
- **Impact/Effort/ROI:** Med-High / Medium / High
- **Scope:** Split-pane dry-run editor for generated tests/fixtures with 1x/5x validation and promote-to-memory action.
- **UI surfaces:** run wizard, test design, test data.
- **DoD:** Users can edit/validate generated assets pre-promotion; promotion captures provenance and approval actor.

#### 61) Quality ROI & token-efficiency ledger *(docx #57)*
- **Impact/Effort/ROI:** High / Medium / High
- **Scope:** Executive telemetry strip for escaped bugs prevented, CI hours saved, cost per verified test, and top flaky modules.
- **UI surfaces:** dashboard/overview, release analytics.
- **DoD:** Metrics are reproducible from persisted run/trace data with time-window filters and export support.

#### 62) Code & Function DAG Navigator (Graphify-first, token-aware) *(implemented)*
- **Impact/Effort/ROI:** High / Medium / High
- **Priority:** Foundational enabler for #44, `qa-pipe ci --pr` impact narrowing, and traceability depth; implement before broad scale-out/testing-discipline waves.
- **Suggested slot:** Immediate next implementation slice (before other pending waves).
- **Scope:** Add a code navigation graph/DAG for modules, symbols, and call edges to support impact analysis, root-cause tracing, and safer auto-generated test targeting.
- **Option evaluation (for this repo; ~132 TS/Py code files):**
  - **Option A — Graphify MCP + local edge cache (recommended):**
    - **Features supported:** symbol graph, cross-file references, call/dependency edges, multi-repo path.
    - **Features we will use:** impacted-symbol expansion for `qa-pipe ci --pr`, requirement-to-code trace enrichment, duplicate-test detection input.
    - **Token consumption:** low (`~100–400` tokens/query; graph lookup first, LLM only for explanation).
    - **Cost model:** OSS/self-hosted MCP path (infra-only cost).
    - **Runtime overhead:** initial graph build `~20–90s`; incremental diff refresh `~2–10s`.
  - **Option B — Local Tree-sitter DAG extractor + NetworkX/SQLite (fallback):**
    - **Features supported:** deterministic AST-level call/import DAG, strong local control, no external service dependency.
    - **Features we will use:** CI impact set narrowing + local traceability joins.
    - **Token consumption:** low-medium (`~150–600` tokens/query) when summarizing neighborhoods.
    - **Cost model:** OSS (engineering time cost only).
    - **Runtime overhead:** initial parse `~15–60s`; incremental file refresh `<5s`.
  - **Option C — Managed code intelligence platform (e.g., Sourcegraph-class):**
    - **Features supported:** enterprise code graph/search, cross-repo indexing, rich UI.
    - **Features we will use:** limited subset unless organization already standardized on it.
    - **Token consumption:** medium (`~400–1500` tokens/query) when pulling larger context blocks.
    - **Cost model:** freemium/paid tiers (seat + compute/indexing constraints).
    - **Runtime overhead:** repo sync/index `~2–10m` initially; incremental usually faster but externally rate-limited.
- **Recommendation:** implement Option A first; keep Option B as an in-repo deterministic fallback if Graphify is unavailable.
- **Deliverables:** `packages/core/code_graph.py` adapter, persisted symbol-edge cache table, `/api/code-graph/query` endpoint, and UI inspector under Traceability/Configs.
- **DoD:** PR impact mode can return symbol-level impacted DAG nodes in `<1.5s` p95 on warm cache, with reproducible output and no direct secret exposure.
- **Implementation status:** ✅ completed on current branch with Graphify-first cache/query service, PR impact expansion integration, and dual-route (`/` + `/v2`) DAG inspectors in both Traceability and Configs.

#### 63) Continuous refactoring & maintainability guardrails (SOLID + patterns)
- **Impact/Effort/ROI:** High / Medium / High
- **Priority:** Ongoing engineering quality track; apply during all new development without widening feature scope.
- **Scope:** Keep codebase maintainable by applying SOLID principles, proven design patterns where appropriate, and focused refactors in touched areas while preserving behavior.
- **Policy for new development:**
  - Refactor in-scope touched modules when complexity/duplication blocks clarity or extensibility.
  - Prefer incremental extraction (single-responsibility services/helpers, interface-based seams, composable UI/state hooks) over large rewrites.
  - Keep refactors behavior-preserving unless a requirement explicitly changes behavior.
  - Every refactor must include targeted validation for impacted flows (tests/type checks) and must not weaken assertions.
- **Delivery constraints:** no broad opportunistic rewrites; no cross-cutting churn outside directly impacted paths; preserve existing API contracts unless separately approved.
- **DoD:** New feature PRs touching complex areas include necessary local refactors, all impacted checks pass, and no regression is introduced in affected workflows.

---

## Suggested ticket metadata (apply to all items)

- **Owner:** single accountable engineer
- **Estimate:** S/M/L/XL
- **Risk level:** low/medium/high
- **Feature flag:** required for any behavior-changing rollout
- **Metrics to track:** lead time, defect escape rate, flake rate, approval latency, CI failure rate

