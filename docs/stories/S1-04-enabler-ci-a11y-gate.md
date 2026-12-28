# S1-04 — Enabler: CI blocking accessibility gate

## Source items
- CI GATES requirement: accessibility must block merge.

## User story
As a tester, I want automated accessibility checks to block CI so severe a11y regressions do not ship.

## Current state (evidence)
- CI does not contain explicit accessibility gate step in [qa-gate.yml](/Users/sandeep/Projects/agentic-qa-pipeline/.github/workflows/qa-gate.yml).

## In scope
- Add explicit accessibility check execution and blocking threshold policy.

## Out of scope
- New accessibility audits outside existing framework/tools.

## Acceptance criteria
1. Given CI runs, when accessibility threshold fails, then workflow fails and blocks merge.
2. Given accessibility checks pass, when workflow continues, then release gate and dashboard consume true measured values only.
3. Error/empty/permission/keyboard: gate emits explicit errors; no extra permissions; keyboard path verification remains in UI tests.

## Prototype reference
- N/A (enabler).

## Contract/data changes
- None.

## Tests
- CI pass/fail evidence using existing accessibility checks.

## Dependencies
- S1-01.

## Estimate
- **2 points** — moderate wiring and threshold definition.

## Tasks
1. Confirm canonical a11y check command(s) already in repo.
2. Add blocking accessibility gate in [qa-gate.yml](/Users/sandeep/Projects/agentic-qa-pipeline/.github/workflows/qa-gate.yml).
3. Validate fail/pass behavior and document threshold rationale.

