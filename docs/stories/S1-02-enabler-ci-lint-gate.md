# S1-02 — Enabler: CI blocking lint gate

## Source items
- CI GATES requirement: linting must block merge.

## User story
As a maintainer, I want lint failures to block CI so style/quality regressions cannot merge.

## Current state (evidence)
- CI runs tests/evals/typecheck, but no explicit lint step: [qa-gate.yml](/Users/sandeep/Projects/agentic-qa-pipeline/.github/workflows/qa-gate.yml)

## In scope
- Add explicit lint command(s) for touched stacks and make them blocking in CI.

## Out of scope
- New lint rule definitions unrelated to current repository standards.

## Acceptance criteria
1. Given CI runs, when lint fails, then workflow fails and blocks merge.
2. Given lint passes, when workflow continues, then no behavior change to test/eval/typecheck stages.
3. Error/empty/permission/keyboard: non-UI infra story; no keyboard interaction, no extra permissions, and explicit error output on lint failures.

## Prototype reference
- N/A (enabler).

## Contract/data changes
- None.

## Tests
- Workflow validation through CI run; verify lint failure path with intentional lint violation in test branch.

## Dependencies
- S1-01.

## Estimate
- **1 point** — straightforward workflow gate addition.

## Tasks
1. Confirm existing lint commands for Python/Web.
2. Add blocking lint step(s) in [qa-gate.yml](/Users/sandeep/Projects/agentic-qa-pipeline/.github/workflows/qa-gate.yml).
3. Validate fail/pass behavior in CI.

