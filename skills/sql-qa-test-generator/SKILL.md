---
name: sql-qa-test-generator
description: 'Analyze code, SQLModel/ORM, migration, and API mutation diffs to generate
  SQL QA verification tests (data integrity, constraints, totals, transactions, idempotency
  retries, and isolation). Use when application diffs modify database models, migrations,
  or state-mutating endpoints.

  '
allowed-tools: read_file, git_diff_readonly, write_file(generated/*, tests/*), pytest
license: Apache-2.0
compatibility: Requires Python 3.12+, SQLModel/SQLite (tmp_path isolated DBs), and
  pytest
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

# Diff-Driven SQL QA Test Generator

## 1. Diff & Schema Inspection
Inspect `git diff` and modified persistence/endpoint files (`models.py`, migrations, repositories, checkout/order/cart handlers) to identify:
- New or altered tables, columns, defaults, indexes, and unique constraints.
- Foreign-key relationships (`PRAGMA foreign_keys=ON` / cascade behavior).
- Endpoints that insert, update, or delete persisted records.

## 2. SQL QA Test Coverage Matrix
For every impacted table or state-mutating flow, generate `test_*_sql.py` covering:
1. **Row Persistence & Exact Values:** Verify inserted/updated columns match business rules (e.g., exact `discount_cents`, `total_cents`, `status`, `env_name`).
2. **Referential Integrity:** Verify foreign keys link cleanly and no orphaned child records remain after updates/deletes.
3. **Transactions & Partial Failures:** Verify multi-step writes are atomic (no partial commit when one step fails).
4. **Uniqueness & Idempotency Retries:** Verify unique constraints (e.g., `idempotency_key`, `jira_key`, coupon redemptions) reject or deduplicate repeated writes across retries/replays.
5. **Migration Backward Compatibility:** Verify schema migrations (`ALTER TABLE ...`) succeed on pre-existing populated SQLite databases without data loss or lock hazards.
6. **Tenant / User Isolation:** Verify queries scoped to User A never return or mutate User B's persisted rows.
7. **Concurrency Races:** Add at least one check-then-act race test for high-risk flows (double-submit checkout, duplicate webhook delivery, concurrent upserts).

## 3. Guardrails & Least Privilege
- Run SQL QA tests strictly against isolated `tmp_path` test databases—never against production or shared persistent DBs.
- Enforce anti-weakening rules: assert exact row counts, column values, and constraint errors (never `assert len(rows) >= 0`).
- For retry/idempotency tests, assert deterministic final state after N repeated attempts (same primary record, no duplicate side effects).
- Implementation: `packages/agents/generator.py`, `packages/core/db.py`, `packages/core/traceability.py`.
