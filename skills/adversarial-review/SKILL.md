---
name: adversarial-review
description: Run a severity-ranked adversarial review (correctness, security/privacy,
  data/concurrency, performance/reliability, and non-blocking maintainability/test
  quality) on changes. Use when reviewing code diffs, PRs, or generated tests before
  presenting or merging.
allowed-tools: read_file, rg
license: Apache-2.0
compatibility: Harness-agnostic (read-only code and spec review)
metadata:
  version: 1.0.0
  stage: governance
execution: fork
model_tier: reasoning
max_turns: 6
output_schema: QAWorkerReport
can_handoff_to: []
---

# Adversarial Review Protocol (Adapted from `mimir`)

Review all modified code, specs, and generated tests through the tracks below and report findings ordered by severity:
- **P0 (blocker):** exploitable security, data loss/corruption, broken authz/authn, broken contracts/invariants.
- **P1 (high):** likely production failure, race/timeout leaks, unsafe retries/idempotency gaps, major performance regressions.
- **P2 (medium):** correctness edge-case risk or reliability debt with bounded blast radius.
- **Non-blocking:** maintainability/test-quality concerns that should be tracked but need not block merge.

## Track 1 — Correctness & Edge Cases
- Check Pydantic contracts (`packages/core/contracts.py`), SQLModel schemas (`models.py`), API routes (`apps/api/main.py`), and TypeScript types (`apps/web/src/components/types.ts`) for drift.
- Verify logic/control flow: unreachable branches, inverted conditions, off-by-one errors, broken short-circuiting.
- Verify boundaries: null/empty collections, partial failures, timezone/DST assumptions, and explicit error mapping (`400`/`401`/`404`/`502`).
- Flag contract/invariant violations: pre/postcondition mismatch, silent coercion, swallowed exceptions.

## Track 2 — Security, Privacy & Trust Boundaries
- Verify `validate_target_url()` is enforced on every external URL entry point (no SSRF / allowlist bypass).
- Verify `require_permission(...)` fails closed in `QA_ENV=prod` on mutating/admin routes.
- Verify `scrub_secrets()` / `SecretStore` prevents plaintext key/token/PII leakage in responses, logs, and artifacts.
- Check authz/authn gaps (IDOR/BOLA, tenant scoping, privilege escalation).
- Check injection sinks (SQL/command/template), unsafe deserialization, and dynamic execution patterns.
- Cross-check OWASP Top 10 and `regulatory-compliance-auditor` where applicable.

## Track 3 — Data, Concurrency & State Safety
- Check multi-step writes are transactionally safe (commit/rollback boundaries explicit).
- Check idempotency/retry safety for webhooks, async jobs, and external sync/outbox flows.
- Check race patterns: shared mutable state, check-then-act gaps, stale reads, cancellation/cleanup on timeout.
- Check migration safety and lock contention risks (large-table alter/backfill paths).

## Track 4 — Performance & Reliability
- Check query and I/O patterns for N+1, unbounded scans/pagination, missing timeouts, and retry storms (require backoff/jitter).
- Check resource lifecycle hygiene: unclosed connections/streams, listener leaks, heavy work in hot paths.

## Track 5 — User Workflow + Non-Blocking Code Health
- Walk the end-to-end UI/CLI flow as a first-time user: loading states, error recovery, accessibility (`aria-live`, `aria-busy`), and clear feedback.
- Verify no silent `catch(() => {})` failures or hardcoded mock assumptions leak into live flows.
- Record non-blocking hygiene findings: dead code, unused imports, copy-paste duplication, over-broad diffs, and weak “no-error-only” tests.
