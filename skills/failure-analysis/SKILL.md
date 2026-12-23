---
name: failure-analysis
description: Summarize large test execution outputs (Playwright JSON, JUnit XML, Allure,
  k6/JMeter, SARIF) into compact deterministic per-spec failure tables and trend summaries.
  Use when diagnosing test suite failures without loading raw report JSON into context.
allowed-tools: read_file, reporters, importers
license: Apache-2.0
compatibility: Requires Python 3.12+ (packages/runners/reporters.py, packages/nfr/importers.py)
metadata:
  version: 1.0.0
  stage: stage-4-triage
execution: inline
model_tier: fast
max_turns: 6
output_schema: QAWorkerReport
can_handoff_to:
- triage-rca-clustering
- script-healer
---

# Failure Analysis & Compact Reporting

## Purpose
Prevent LLM context-window bloat when diagnosing large test suites. Agents must inspect **compact deterministic tables** rather than reading multi-megabyte raw report files.

## Protocol
1. **Aggregate Deterministically First:**
   - Parse execution outputs via `packages/runners/reporters.py` (JUnit/Playwright) or `packages/nfr/importers.py` (`k6`, `JMeter`, `SARIF`).
   - Group failures by `spec_file` / `ac_id` / `cluster_signature`.
2. **Emit Compact Failure Table:**
   - Columns: `Test / Endpoint` | `Type` (`ui`/`api`/`sql`/`nfr`) | `Status` (`pass`/`fail`/`flake`) | `Pass Rate` (`X/5`) | `Failure Reason (1-line)`.
   - Include aggregate counts (`Total`, `Passed`, `Failed`, `Flaky`, `Skipped`) and run-over-run delta (`New Failures`, `Resolved`, `Pass → Fail`).
3. **Handoff:**
   - Route repeated deterministic failures to `triage-rca-clustering` (`DefectDraft`).
   - Route `locator_or_ui_drift` or `timing_or_flake` failures to `script-healer`.
