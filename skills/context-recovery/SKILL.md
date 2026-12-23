---
name: context-recovery
description: Rebuild accurate working state from persistent repository artifacts (PLAN.md,
  SQLite Traceability Graph, checkpoints.db, and test results). Use when resuming
  after session gaps, server restarts, or context compaction.
allowed-tools: read_file, rg, pytest, tsc
license: Apache-2.0
compatibility: Requires Python 3.12+ and local SQLite/API workspace
metadata:
  version: 1.0.0
  stage: governance
execution: inline
model_tier: fast
max_turns: 6
output_schema: QAWorkerReport
can_handoff_to: []
---

# Context Recovery Protocol (Adapted from `mimir`)

When resuming after a session gap, server restart, or context compaction:

## 1. File-Over-Chat Authority
- Treat **on-disk files and live tool outputs** as authoritative over conversational memory.
- Never assume an unverified test pass, server state, or schema from an earlier turn.

## 2. Deterministic Load Order
1. **Roadmap & Contracts:** Check `PLAN.md` and `packages/core/contracts.py` / `models.py` for current phase scope and schemas.
2. **Persisted QA State:** Query `GET /api/traceability`, `GET /api/dashboard`, and `GET /api/settings/environments` (or SQLite `pipeline.db` / `checkpoints.db`) to see completed runs, defects, and active environment profiles.
3. **Live Verification:** Re-run `.venv/bin/pytest -q tests/` and `tsc --noEmit` (or check running server logs) before claiming current status.

## 3. Reconciliation Gate
- If persisted state contradicts prior notes, update working assumptions to match the actual files and report any discrepancies explicitly.
