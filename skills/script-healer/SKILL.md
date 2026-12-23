---
name: script-healer
description: Investigate failing Playwright/API/SQL tests, separate product bugs from
  locator/timing flakes, and propose minimal PR-diff heals without weakening assertions.
  Use when automated tests fail after UI or timing drift.
allowed-tools: read_file, edit_file(generated/*, tests/*), validate_anti_weakening,
  pytest, npx_playwright
license: Apache-2.0
compatibility: Requires Python 3.12+ (packages/agents/healer.py) and test runner
metadata:
  version: 1.0.0
  stage: stage-4-triage
execution: fork
model_tier: fast
max_turns: 10
output_schema: QAWorkerReport
can_handoff_to:
- triage-rca-clustering
---

# Script Healer (`packages/agents/healer.py`)

## Investigation Protocol
1. **Reproduce & Gather Evidence:** Inspect `ExecutionResult.failure_summary`, trace/screenshot artifacts (`artifact_dir`), and `SiteExplorationReport` (`ui_elements` / `api_operations`).
2. **Classify Root Cause:**
   - **`product_bug`:** Backend returns wrong status/total/business logic, or security/invariant fails → **do not heal test**; route to `triage-rca-clustering` (`DefectDraft`).
   - **`product_bug`:** Includes transaction/idempotency/retry regressions and data race symptoms (duplicate writes, partial commits, stale-read decisions).
   - **`locator_or_ui_drift`:** Target button/input ID or label changed in `SiteExplorationReport` while behavior remains valid → eligible for heal.
   - **`timing_or_flake`:** Race condition / missing deterministic `waitForResponse` or `expect(...)` auto-wait → eligible for heal.
   - **`env_issue`:** Target unreachable or missing test data → report as environment failure, not test heal.

## Anti-Weakening & Review Guardrails (Mandatory)
- Follow `skills/_shared/GLOBAL_GUARDRAILS.md`: **never** edit business application code; propose changes **only** within permitted `generated/*` or `tests/*` files.
- **Never** weaken or delete assertions (`assert True`, broadening status checks to `< 500`, removing exact total/value checks).
- **Never** add arbitrary `sleep()` / `waitForTimeout()` calls.
- Respect `CircuitBreakerConfig.max_heal_attempts` (default `3`).
- Validate every healed test diff with `skills/playwright-test-generator/scripts/validate_anti_weakening.py` and re-run **5/5 random-order** before proposing.
- **Human approval required:** A proposed heal diff requires explicit human approval (`POST /api/pipeline/{run_id}/heals/{test_id}/decide`) before promotion. Distinguish a **healed test** (test maintenance) from a **healthy AUT pass**.
- If observed failures indicate shared-state races or missing cancellation/cleanup, route to product fix; do not mask with weaker waits.
- If a test cannot be healed within `max_heal_attempts`, mark it **quarantined** rather than failing silently.
