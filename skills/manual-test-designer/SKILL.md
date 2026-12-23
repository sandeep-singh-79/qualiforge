---
name: manual-test-designer
description: Design human-executable Manual Test Cases (Pre-Conditions, numbered Test
  Steps, Expected Results, Test Data) and SQL QA verification cases grounded in SiteExplorationReport
  and OpenAPI schemas. Use when generating manual or SQL QA test proposals from a
  RiskTestPlan.
allowed-tools: read_file, write_file(artifacts/*)
license: Apache-2.0
compatibility: Harness-agnostic (requires RiskTestPlan and SiteExplorationReport)
metadata:
  version: 1.0.0
  stage: stage-3-generate
  hitl-checkpoint: post_test_gen
execution: inline
model_tier: fast
max_turns: 6
output_schema: QAWorkerReport
can_handoff_to: []
---

# Manual & SQL QA Test Designer

## 1. Manual Test Case Structure (`ManualTestCase`)
Every manual test case must be immediately executable by a human tester without guessing:
- **Title & AC Mapping:** Map explicitly to `ac_id` and `priority` (`P0`, `P1`, `P2`).
- **Pre-Conditions:** Auth persona, seeded state, feature flags, and starting URL.
- **Test Steps Table:**
  - `Step #` | `Test Steps` (exact action & UI control label from `SiteExplorationReport`) | `Expected Results` (observable UI/HTTP/DB outcome) | `Test Data` (concrete inputs, valid/invalid/boundary values).
- **ISTQB Black-Box Technique:** Tag each case with `Equivalence Partitioning`, `Boundary Value Analysis`, `Decision Table`, `State Transition`, or `Error Guessing`.

## 2. Grounding Rules
- Ground UI actions in `SiteExplorationReport.ui_elements` (actual button text, input IDs/labels) and `ui_to_api_links`.
- Never invent non-existent pages or fields; if an AC references an unmapped control, flag it in `AmbiguityReport`.

## 3. SQL QA Verification Rules
When an AC mutates persisted state (orders, carts, coupons, user roles):
- Add a corresponding **SQL QA** proposal verifying row creation, foreign-key integrity, exact calculated totals/discounts, and absence of duplicate/orphaned records.
- Implementation: `packages/agents/generator.py` (`generate_manual_cases_from_plan`, `generate_tests_from_plan`).
