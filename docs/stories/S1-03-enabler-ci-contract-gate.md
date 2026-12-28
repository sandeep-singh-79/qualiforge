# S1-03 — Enabler: CI blocking contract checks

## Source items
- CI GATES requirement: contract checks must block merge.

## User story
As an architect/reviewer, I want contract checks in CI so schema and integration drift are caught before merge.

## Current state (evidence)
- No explicit contract-check step found in [qa-gate.yml](/Users/sandeep/Projects/agentic-qa-pipeline/.github/workflows/qa-gate.yml).

## In scope
- Add explicit contract validation command(s) and fail on mismatch.

## Out of scope
- Contract redesign.

## Acceptance criteria
1. Given CI runs, when contract validation fails, then workflow fails and blocks merge.
2. Given contract validation passes, when pipeline proceeds, then no false positives from unchanged contracts.
3. Error/empty/permission/keyboard: non-UI enabler; explicit failure output, no additional permission scope, keyboard N/A.

## Prototype reference
- N/A (enabler).

## Contract/data changes
- None (validation only).

## Tests
- CI run evidence for pass/fail behavior.

## Dependencies
- S1-01.

## Estimate
- **2 points** — depends on selecting/normalizing contract validation entrypoint.

## Tasks
1. Identify canonical contract-check command used by repo tests/tools.
2. Add blocking contract gate in [qa-gate.yml](/Users/sandeep/Projects/agentic-qa-pipeline/.github/workflows/qa-gate.yml).
3. Verify with a controlled contract mismatch in a test branch.

