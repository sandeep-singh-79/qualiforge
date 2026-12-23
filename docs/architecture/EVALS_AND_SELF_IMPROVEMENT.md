# Product Evals, Rubrics, Benchmarks & v2.x Self-Improvement

> **Goal:** Measure whether the pipeline actually improves software quality—not just whether LLMs produce plausible text.  
> **Companion Docs:** [PLAN.md](file:///Users/sandeep/Projects/agentic-qa-pipeline/PLAN.md) | [HLD.md](file:///Users/sandeep/Projects/agentic-qa-pipeline/docs/architecture/HLD.md) | [LLD.md](file:///Users/sandeep/Projects/agentic-qa-pipeline/docs/architecture/LLD.md)

---

## 1. Stage-by-Stage Product Evals (Metrics, Rubrics & Benchmarks)

### Stage 0: Entry & Readiness Gate *(Before Pulling a Story Into QA)*
Prevents burning QA tokens on half-baked tickets or broken developer builds.

| Check | Metric | Rubric | Target Benchmark |
| :--- | :--- | :--- | :--- |
| **Story Quality (INVEST)** | `invest_score` (0–12) | **I**ndependent, **N**egotiable, **V**aluable, **E**stimable, **S**mall, **T**estable (0 = missing, 1 = partial, 2 = clear). | **`>= 9/12`** overall AND **`Testable = 2/2`** hard gate. |
| **Build & Unit Test Gate** | `unit_test_pass_rate`, `diff_coverage_pct` | All unit tests on the linked PR/branch must pass; changed business logic has unit coverage. | **`100%`** unit tests passing; **`>= 80%`** diff coverage. |

**INVEST Failure → PO Clarification → Re-Ingestion Loop:**
1. If `invest_score < 9` or `Testable < 2`, halt before `RiskTestPlan` and set `Requirement.status = needs_po_clarification`.
2. Query SQLite (`status = done`) for **already-delivered stories** in the same feature/service and bundle **3–5 concrete PO questions** with delivered-story references & recommended defaults into one idempotent Jira comment (`qa-needs-clarification` label).
3. On Jira webhook (`issue_updated` / PO `comment_created`) or `qa-pipe recheck`, recompute `spec_hash`: if unchanged, no-op; if updated, incrementally re-score and **auto-resume** into `RiskTestPlan` once `>= 9/12` & `Testable == 2`.

---

### Stage 1: Ambiguity & Spec Critique (`AmbiguityAuditor`)
* **Metrics:**
  * `citation_groundedness`: `%` of flagged issues backed by an exact substring in the Jira/OpenAPI payload.
  * `precision` & `recall` against historical tickets with known spec gaps.
  * `noise_rate`: `%` of questions marked *"Unhelpful / Already Answered"* by PM/QA.
* **Rubric (1–5 Scale):**
  * **5:** Pinpoints exact missing boundary/contradiction with citation; PM can answer in 1 sentence.
  * **3:** Valid concern but vague or partially covered in comments.
  * **1:** Hallucinated requirement or nitpick already answered.
* **Benchmarks:** `citation_groundedness = 100%`, `precision >= 85%`, `recall >= 80%`, `noise_rate < 15%`.

---

### Stage 2: Risk-Based Test Plan & Impact (`RiskTestPlan` & `ImpactDedupAnalyzer`)
* **Metrics:**
  * `impact_recall_at_k`: `%` of truly affected existing tests identified for a PR.
  * `semantic_duplicate_rate`: `%` of proposed tests with `cosine_sim >= 0.85` against existing TestRail/Xray cases.
  * `technique_coverage`: Presence of ISTQB techniques (`positive`, `negative`, `boundary`, `error_guessing`) per risk tier.
* **Rubric:**
  * **`P0` (Critical):** Must include UI + API + a11y + all 4 ISTQB techniques.
  * **`P1` (High):** API + positive/negative/boundary.
  * **`P2` (Low):** Smoke/happy-path only.
* **Benchmarks:** `Recall@10 >= 90%`, `semantic_duplicate_rate < 5%`, `100%` of `P0` ACs mapped.

---

### Stage 3: Test Generation & Grounding (`TestGenerator`)
* **Metrics:**
  * `compile_lint_pass`: `tsc --noEmit` + `eslint` pass rate.
  * `symbol_groundedness`: `%` of API paths/fields and UI ARIA locators verified against OpenAPI / live `ego-lite` ARIA tree.
  * `flake_free_rate`: `%` of generated tests passing `5/5` consecutive random-order runs.
  * **`mutation_kill_rate`** *(Primary Correctness Metric)*: `%` of injected bugs in `sandbox-target/` caught by generated tests.
* **Rubric (Anti-Weakening & Maintainability):**
  * Zero `waitForTimeout`, zero loosened assertions, zero unverified `.first()`, zero `test.skip`.
  * Reuses `PageFactory` / existing fixtures and isolated TDM data.
* **Benchmarks:** `compile_lint_pass = 100%`, `symbol_groundedness = 100%`, `5/5` pass `= 100%`, **`mutation_kill_rate >= 80%`**, `data_flake_rate < 1%`.

---

### Stage 4: Execution, NFRs & Triage/RCA (`5/5 Runner` + `TriageDefectDrafter`)
* **Metrics:**
  * `rca_compression_ratio`: Raw failures grouped into distinct root-cause clusters (prevents Jira bug spam).
  * `root_cause_accuracy`: `%` of defect drafts pointing to the actual broken service/commit.
  * `human_acceptance_rate`: `%` of defect drafts & test cases approved without major edits.
  * `nfr_gates`: `axe-core` critical/serious violations; Web Vitals (`LCP`, `CLS`).
* **Rubric (Evidence Completeness 0–5):**
  * +1 Repro steps, +1 Trace/HAR link, +1 Screenshot/log, +1 Expected vs. Actual, +1 Commit SHA.
* **Benchmarks:** `human_acceptance_rate >= 80%`, `root_cause_accuracy >= 85%`, `evidence_score = 5/5`, `0` critical/serious a11y violations on `P0` flows.

---

### Stage 5: Release Readiness / Go-No-Go Gate (`qa-pipe release-check`)
Evaluates whether a release candidate is safe to ship—without hiding raw facts behind waivers.

| Dimension | Metric | Target Benchmark |
| :--- | :--- | :--- |
| **Requirement / Risk Coverage** | `%` of committed release ACs with verified `5/5` tests | **`100%`** `P0`, **`>= 90%`** `P1` |
| **Risk-Weighted Pass Rate** | Pass rate grouped by `RiskTier` | **`100%`** `P0`, **`>= 95%`** `P1`, **`>= 85%`** `P2` |
| **Open Defect & Residual Risk** | Open `P0/P1` defects + composite risk score | **`0`** open `P0`; **`<= 2`** open `P1` (each requires a signed `ReleaseWaiver` for `Conditional-Go`) |
| **Traceability Freshness** | `%` of `P0` tests executed against latest `commit_sha` / `spec_hash` | **`0`** `stale` `P0` tests |
| **Flake & Quarantine Health** | `%` of suite quarantined; un-triaged `P0` flakes | **`< 3%`** quarantined; **`0`** un-triaged `P0` flakes |
| **Defect Reopen / Hotfix Rate** | `%` of release bugs reopened after fix | **`< 5%`** reopen rate; **`0`** unverified hotfixes |
| **NFR Gates (a11y, Perf, Sec)** | `axe-core` critical/serious; `LCP`/`CLS`; API `p95` delta; v2 Security | **`0`** `P0` a11y criticals; `LCP <= 2.5s`, `CLS <= 0.1`, API `p95` delta `<= +15%`; **`0`** critical security/secret leaks |

**Release Decision Rubric:**
* **`Go`:** `100%` `P0` coverage + `100%` `P0` pass + `0` open `P0/P1` defects + `0` stale `P0` tests + all NFR gates green.
* **`Conditional-Go`:** `100%` `P0` pass + `0` open `P0` defects + every open `P1` or NFR warning has an explicit, signed `ReleaseWaiver` (`HumanSteeringEvent`) with a target fix version.
* **`No-Go`:** Any `P0` failure, unwaived `P0/P1` defect, `P0` coverage `< 100%`, or critical security/secret finding.

---

## 2. ROI Prioritization & Subsystem Evals (What to Build When)

Not all metrics deliver equal value. Prioritize evals by **engineering hours saved and trust built**:

### Tiered SLO Policy (Hard Gates vs. Waivable / Advisory SLOs)
To prevent operational deadlocks from rigid `100%` / `0%` targets, every eval falls into one of two tiers:
* **Hard Gates (Non-Waivable):** Target URL Allowlist (`0` prod hits), PII/Secret DLP (`0` leaked tokens), Anti-Weakening AST Gate (`0%` false-heal / `0` `waitForTimeout`), and `SyncOutbox` idempotency.
* **Waivable / Advisory SLOs:** `mutation_kill_rate >= 80%`, `ambiguity_noise_rate < 15%`, `stale_memory_rate < 1%`, and `P1` defect/NFR thresholds (waivable via signed `ReleaseWaiver` for `Conditional-Go`).

### Tier 1: Highest-ROI Evals *(Must-Have in v1 — Directly Prevent Failure)*
* **`mutation_kill_rate >= 80%`:** Objective proof that generated tests catch real regressions instead of passing vacuously.
* **`5/5` Random-Order Parallel Pass (`100%`, `< 1%` data flake):** Catches brittle selectors, missing waits, and TDM state collisions before human review.
* **INVEST + Unit-Test Entry Gate (`>= 9/12`, `Testable = 2/2`, `100%` unit pass):** Saves 100% of downstream LLM/execution cost on broken builds or unready stories.
* **`false_heal_rate = 0%` (Anti-Weakening AST Gate):** Guarantees self-healing never turns a real product bug into a green test.
* **`pii_leakage_count = 0` & `0` Unallowlisted Target Hits:** Non-negotiable security and blast-radius safety.
* **`human_acceptance_rate >= 80%` & `sync_idempotency = 100%`:** Measures real team trust and prevents Jira/TestRail duplicate spam.

### Tier 2: Practical Operational Evals *(Add in v1.5 for Adoption & Governance)*
* **Onboarding (`qa-pipe init`):** `time_to_first_verified_test <= 5 min`; non-tester setup completion `>= 90%`.
* **TDM & `ego-lite` Latency:** `seed_to_test_latency < 5s`; `capture_bundle_validity = 100%`.
* **Ambiguity Noise Rate (`< 15%`):** Keeps POs from muting the Jira bot.
* **Release Readiness (`100%` `P0` pass/coverage + `0` stale `P0` tests):** Instant, trustworthy Go/Conditional-Go/No-Go signal.

### Tier 3: Defer to v2 *(Expensive Ground-Truth Labeling — Skip in v1)*
* **Granular Historical `Recall@10`, `discovery_recall` %, `page_object_reuse_rate`, `post_sync_revert_rate`:** Defer until months of labeled run history exist.
* **v2 Specialist Swarm Evals:**
  * *Security Worker:* `>= 90%` IDOR/BOLA recall on seeded authz bugs; `< 15%` noise; `0` unallowlisted hits.
  * *Performance Worker:* `100%` valid HAR-to-`k6` scripts; `>= 90%` `p95` regression precision.
  * *Visual/UX Worker & Arbiter:* `>= 85%` layout/keyboard-nav recall; `100%` cross-worker duplicate suppression.

---

## 3. v2.x Roadmap: Self-Improving Product Loop

In **v2.x**, the pipeline moves from static prompts to a **safe, eval-gated self-improvement loop**—so it gets smarter from every team interaction without silent drift or self-poisoning:

```mermaid
flowchart LR
    Prod["Live Runs + HITL Rejections + Escaped Prod Bugs"] --> Mem["Episodic Memory & Failure Dataset"]
    Mem --> Opt["Offline Optimizer Worker (DSPy / Prompt & Skill Search)"]
    Opt --> Cand["Candidate SKILL.md / knowledge/*.md / Model Routing"]
    Cand --> Shadow["Shadow Eval: Golden Set + Mutation Harness"]
    Shadow -->|"Regression or Higher Cost"| Discard["Discard Candidate"]
    Shadow -->|"Beats Baseline (+2% Kill Rate / Lower Noise)"| PR["Open Skill-Update PR with Eval Delta"]
    PR -->|"Human Merge"| Prod
```

### How It Works Safely
1. **Signal Collection (Continuous):**
   * Captures HITL 1-click rejection reasons (*Wrong assertion*, *Duplicate*, *Bad locator*), self-heal diffs, and **escaped production defects** (bugs reported in Jira that QA missed).
2. **Offline Skill & Rule Optimizer (Scheduled):**
   * Replays failed/missed cases against the **Pinned Golden Set + Mutation Harness** to synthesize candidate edits to `skills/<name>/SKILL.md` or `knowledge/*.md`.
3. **Shadow Eval Gate (Zero Silent Drift):**
   * A candidate improvement **never** auto-deploys. It must pass all deterministic gates, beat the current baseline on `mutation_kill_rate` or `noise_rate`, and stay within token/cost budgets.
4. **PR-Gated Promotion & Instant Rollback:**
   * Winning candidates open a **Skill-Update PR** showing exact before/after eval metrics. Every `Run` pins `(skill_version, prompt_hash, model_id)` for 1-click rollback.
