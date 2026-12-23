---
name: pre-increment-review
description: Mandatory diff-and-gap review gate before starting a new feature phase
  or version bump so existing gaps do not silently become inherited baseline. Use
  when transitioning between roadmap phases (e.g., v2.1 to v2.2).
allowed-tools: read_file, rg, pytest, tsc
license: Apache-2.0
compatibility: Requires Python 3.12+, Node.js TypeScript, and PLAN.md
metadata:
  version: 1.0.0
  stage: governance
execution: inline
model_tier: fast
max_turns: 6
output_schema: QAWorkerReport
can_handoff_to: []
---

# Pre-Increment Review Gate (Adapted from `mimir`)

Run this gate **before** beginning a new roadmap phase (e.g., `v2.2`, `v2.3a`, `v2.3b`):

1. **Scope & Contract Check:** Compare `PLAN.md` and `docs/architecture/` (`HLD.md`, `LLD.md`) against the current implementation to surface any doc/code drift.
2. **Test & Eval Baseline:** Confirm the full `pytest` suite, TypeScript typecheck (`tsc --noEmit`), and mutation eval (`qa-pipe eval`) pass with zero skipped or relaxed assertions.
3. **Open Gap Triage:** Categorize any known gaps as:
   - **Blocker (Fix First):** Security, RBAC, data-loss, or broken contract issues.
   - **Deferred (Tracked):** Explicitly documented in `PLAN.md` or phase backlog before moving forward.
4. **Data/Concurrency Gate:** Confirm transaction boundaries, idempotency-retry behavior, and timeout/cancellation cleanup are covered by focused tests for changed mutating paths.
5. **Environment & Server Parity:** Confirm local servers/daemons reflect the latest code before user validation.
