# Agentic QA Pipeline — Pending Backlog (from PLAN.md)

Last updated: 2026-12-22 (post review feedback)

This backlog compiles pending items from [PLAN.md](/Users/sandeep/Projects/agentic-qa-pipeline/PLAN.md), plus review feedback updates (implemented items narrowed) and newly added product items.  
Prioritization uses:

- **Impact**: effect on quality/risk/release outcomes
- **Effort**: relative implementation effort
- **ROI**: expected value per unit effort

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
3. **30) Expanded blast-radius guardrails** (High Impact, Medium Effort, High ROI)
4. **38) Documentation & README hardening** (Med–High Impact, Low Effort, High ROI)
5. **39) Dashboard Redesign — Decision-Focused STLC Control Plane** (High Impact, Medium Effort, High ROI)
6. **29) Concurrency hardening** (Med–High Impact, Med–High Effort, Med–High ROI)
7. **32) Cold-start + continuous learning polish** (Medium Impact, Medium Effort, Med–High ROI)
8. **25) Asynchronous swarm migration (`2.3a`)** (High Impact, Very High Effort, Medium ROI)
9. **27) Eval-gated self-improvement optimizer (`2.3b`)** (High Impact, High Effort, Medium ROI)
10. **26) Team-scale infra migration** (High Impact, Very High Effort, Medium ROI)
11. **37) RTK pilot evaluation** *(optional, independent pilot)* (Low–Med Impact, Low Effort, Medium ROI)
12. **33) LangGraph/LangChain adoption assessment** *(optional, post-swarm)* (Low–Med Impact, Low Effort, Low–Med ROI)

21. **NFR Specialists 3-Sub-Tab UI + Security worker depth (Phase 2.1)**
    - Split [NfrView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/NfrView.tsx) into 3 sub-tabs (**Security** | **Performance** | **UX & Accessibility**) with a shared target/run header.
    - Remaining Security depth: Schemathesis OpenAPI property fuzzing + OWASP ZAP baseline scan hook (building on `SEC-FUZZ-02`).
    - Impact: **High** | Effort: **Medium-High** | ROI: **High**

22. **NFR Performance worker depth (Phase 2.1)**
    - Persistent `baseline_p95_ms` regression store across runs + Locust load script generator alongside k6/HAR-to-k6.
    - Impact: **High** | Effort: **Medium** | ROI: **High**

23. **NFR UX worker depth (Phase 2.1)**
    - Playwright screenshot capture + pixel/layout visual diffing vs. baseline + vision-LLM rubric hook surfaced in the UX & Accessibility sub-tab.
    - Impact: **Medium-High** | Effort: **Medium-High** | ROI: **Medium-High**

24. **Security/ops hardening from v1.5.1 + `ConfigsView` panel**
    - Complete SQLCipher-at-rest profile + Presidio DLP analyzer profile (building on `redact_dlp` & artifact retention TTL) and surface status + prune controls in [ConfigsView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/ConfigsView.tsx).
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

#### 21) NFR Specialists 3-Sub-Tab UI + Security depth
- **Tasks:** Split [NfrView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/NfrView.tsx) into 3 sub-tabs (**Security** | **Performance** | **UX & Accessibility**) with a shared target/run header; integrate Schemathesis OpenAPI property fuzzing + OWASP ZAP baseline scan hook in [security_worker.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/nfr/security_worker.py) (building on `SEC-FUZZ-02`).
- **DoD:** `NfrView` renders 3 sub-tabs; Security report includes Schemathesis/ZAP findings alongside OWASP checks.

#### 22) NFR Performance depth
- **Tasks:** Add persistent `baseline_p95_ms` store + regression compare across runs and Locust load script generator in [performance_worker.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/nfr/performance_worker.py) (building on `har_to_k6_script`), surfaced in the Performance sub-tab.
- **DoD:** Performance gate persists and reports `p95`/`p99` deltas against prior baseline and exports Locust scripts.

#### 23) NFR UX depth
- **Tasks:** Capture Playwright screenshots per viewport, compute pixel/layout visual diff vs. baseline, and add vision-LLM rubric hook in [ux_deep_worker.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/nfr/ux_deep_worker.py), surfaced in the UX & Accessibility sub-tab.
- **DoD:** UX deep report includes multi-viewport screenshots, visual diff %, and keyboard/accessibility verdicts.

#### 24) Security/ops hardening (SQLCipher + Presidio + `ConfigsView` panel)
- **Tasks:** Enable SQLCipher-at-rest profile in [db.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/db.py) and Presidio DLP analyzer profile in [safety.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/safety.py) (building on `redact_dlp` & `enforce_artifact_retention`), plus a **Security & Ops Hardening** card in [ConfigsView.tsx](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/ConfigsView.tsx).
- **DoD:** At-rest encryption + Presidio DLP + retention controls are configurable/visible in UI and verifiably tested.

#### 25) Asynchronous swarm migration
- **Tasks:** Event bus topics, arbiter semantics, conflict-resolution rules.
- **DoD:** Parallel worker orchestration runs without duplicate writes/defect creation.

#### 26) Team-scale infra migration
- **Tasks:** Postgres/pgvector migration, S3/MinIO artifact backend, worker containers.
- **DoD:** Single config switch moves from SQLite/local artifacts to team-scale stack.

#### 27) Eval-gated self-improvement optimizer
- **Tasks:** Replay HITL rejects/escapes, propose SKILL/knowledge updates, auto-open PR drafts.
- **DoD:** Optimizer proposals are gated by eval thresholds before PR creation.

### P3 cards

#### 28) External sync idempotency + approval queue hardening
- **Tasks:** Canonical idempotency keys, semantic dedup, replay-safe outbox.
- **DoD:** Duplicate sync attempts do not create duplicate external entities.

#### 29) Concurrency hardening for multi-user writes
- **Tasks:** Extend OCC + leases + contention metrics.
- **DoD:** Concurrent edit conflict paths are deterministic and user-visible.

#### 30) Expanded blast-radius guardrails
- **Tasks:** Strengthen allowlist, role/session isolation, external SaaS stubbing controls.
- **DoD:** Non-allowlisted mutation attempts are blocked with explicit diagnostics.

#### 31) Model routing resiliency and cost controls
- **Tasks:** Add fallback policy matrix and budget alarms per skill.
- **DoD:** Budget threshold breach halts non-critical stages predictably.

#### 32) Cold-start + continuous learning polish
- **Tasks:** Improve bootstrap inference and rejection-tag learning loops.
- **DoD:** Bootstrap produces usable defaults and weekly learning candidates automatically.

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

---

## Suggested ticket metadata (apply to all items)

- **Owner:** single accountable engineer
- **Estimate:** S/M/L/XL
- **Risk level:** low/medium/high
- **Feature flag:** required for any behavior-changing rollout
- **Metrics to track:** lead time, defect escape rate, flake rate, approval latency, CI failure rate

