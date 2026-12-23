---
name: risk-based-planner
description: 'Analyze PR/spec impact, deduplicate against existing tests, and generate
  a Risk-Based Test Plan (P0/P1/P2/deferred) scored by Likelihood x Impact. Use when
  a story passes the INVEST gate and needs prioritized test planning.

  '
allowed-tools: read_file, traceability_read, write_file(artifacts/*)
license: Apache-2.0
compatibility: Harness-agnostic (requires AmbiguityReport and TestManagementProtocol)
metadata:
  version: 1.0.0
  stage: stage-1-plan
  hitl-checkpoint: risk_test_plan
execution: inline
model_tier: reasoning
max_turns: 6
output_schema: RiskTestPlan
can_handoff_to:
- playwright-test-generator
- manual-test-designer
---
---

# Risk-Based Test Planner

## Workflow
1. Read existing test inventory to prevent duplicate test creation.
2. Score each AC by **Impact** (auth/checkout/revenue = critical) and **Likelihood** (diff size + episodic failure history).
3. Assign test depth (`P0` -> UI + API + a11y; `P1` -> API + boundary; `P2` -> smoke).
4. Apply any `HumanSteeringEvent` (`added_jira_keys`, `risk_overrides`) and emit `test-plan.md`.
