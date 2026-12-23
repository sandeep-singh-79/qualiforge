---
name: playwright-test-generator
description: 'Generate grounded Playwright (UI, API, axe-core a11y) and pytest API
  tests from RiskTestPlan and CaptureBundle, enforcing strict anti-weakening rules.
  Use when authoring automated UI, API, or accessibility tests after risk planning.

  '
allowed-tools: read_file, write_file(generated/*, tests/*), validate_anti_weakening,
  pytest, npx_playwright
license: Apache-2.0
compatibility: Requires Python 3.12+ and Node.js (Playwright + @axe-core/playwright)
metadata:
  version: 1.0.0
  stage: stage-3-generate
  hitl-checkpoint: post_test_gen
execution: inline
model_tier: reasoning
max_turns: 6
output_schema: QAWorkerReport
can_handoff_to:
- script-healer
---
---

# Grounded Test Generator

## Workflow
1. Ground every API route/field in the OpenAPI schema and every UI locator in `CaptureBundle` ARIA roles.
2. Never use `waitForTimeout`, `time.sleep`, `.first()` without justification, `test.skip`, or empty assertions.
3. Validate generated code with `scripts/validate_anti_weakening.py` before running the `5/5` flake gate.
