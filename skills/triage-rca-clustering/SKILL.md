---
name: triage-rca-clustering
description: 'Cluster related test failures by root cause and draft evidence-backed
  Jira DefectDrafts with idempotency keys, avoiding duplicate bug spam. Use when triaging
  deterministic product bug failures (separating 5/5 flakiness checks from 1-failure
  product defects).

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

# Triage & RCA Clustering

## Guardrails
- Follow `skills/_shared/GLOBAL_GUARDRAILS.md` (redact PII/secrets via `redact_dlp` before persisting defect drafts, and require HITL approval before external Jira sync).
- Never fabricate repro steps or trace paths; cite only observed execution artifacts.

## Workflow
1. Classify each failure as `product_bug`, `flake`, or `env_issue` — do **not** require 5/5 failures to log a clear deterministic `product_bug`; use the 5/5 run primarily to separate intermittent `flake`s (`0 < passed < 5`) from consistent defects.
2. Group failures sharing the same endpoint/component/error signature into one `cluster_signature`.
3. Generate a plain-English `DefectDraft` with repro steps, expected vs. actual, trace/artifact paths, and canonical `idempotency_key` (requiring human approval before Jira sync).
