---
name: triage-rca-clustering
description: 'Cluster related test failures by root cause and draft evidence-backed
  Jira DefectDrafts with idempotency keys, avoiding duplicate bug spam. Use when 5/5
  test runs fail with deterministic product bugs.

  '
allowed-tools: read_file, traceability_read, defect_draft_create
license: Apache-2.0
compatibility: Harness-agnostic (requires ExecutionResult and IssueTrackerProtocol)
metadata:
  version: 1.0.0
  stage: stage-4-triage
  hitl-checkpoint: triage_defect
execution: inline
model_tier: fast
max_turns: 6
output_schema: DefectDraft
can_handoff_to: []
---
---

# Triage & RCA Clustering

## Workflow
1. Classify each failure as `product_bug`, `flake`, or `env_issue`.
2. Group failures sharing the same endpoint/component/error signature into one `cluster_signature`.
3. Generate a plain-English `DefectDraft` with repro steps, expected vs. actual, trace/artifact paths, and `idempotency_key`.
