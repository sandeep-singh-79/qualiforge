# QualiForge Story Index (Sprints 1-2)

## Scope and ordering constraints applied

- Source of truth order: [qualiforge-backlog-additions.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/redesign/qualiforge-backlog-additions.md) section **F. Suggested order**.
- First-release items are prioritized before later groups.
- Sprint 1 starts with **#68** and is capped to 5 small stories.
- Only current sprint (Sprint 1) and next sprint (Sprint 2) are fully specified here.
- `/` and `/v2` parity is required for every impacted UI flow.

## Persistent process note (context-safe)

This repository uses a **hybrid planning/execution loop**:

1. Draft and evolve sprint specs locally in [docs/stories/](/Users/sandeep/Projects/agentic-qa-pipeline/docs/stories/).
2. Keep GitHub Issues/Projects as execution source of truth (stories as issues, tasks as sub-issues).
3. Sync only approved deltas from local specs to GitHub (to reduce network calls).
4. Execute one story at a time: Developer → Tester → Reviewer → one PR → stop.
5. At sprint end, publish accepted points, rework, defects, and cost; then plan the next sprint window.
6. Re-check dependencies/open questions before sprint entry; blocked stories stay out.

This section is intentionally kept in-repo so session compaction/context cleaning does not lose the operating loop.

## CI gates currently enforced in CI

Evidence from [qa-gate.yml](/Users/sandeep/Projects/agentic-qa-pipeline/.github/workflows/qa-gate.yml):

- ✅ Tests (pytest): enforced.
- ✅ Type checks (web TS): enforced.
- ⚠️ Linting: no explicit blocking lint step found.
- ⚠️ Contract checks: no explicit blocking contract check step found.
- ⚠️ Accessibility gate: no explicit blocking accessibility step found.

Enabler stories are added in Sprint 1 for each missing gate.

## Sprint plan (current + next)

| Story ID | Sprint | Source item(s) | Group | Type | Estimate | Dependencies | Issue | Status |
|---|---|---|---|---|---:|---|---|---|
| S1-01 | Sprint 1 | #68 | Core | Feature | 2 | none | #1 | Ready |
| S1-02 | Sprint 1 | CI GATES (lint) | Enabler | Enabler | 1 | S1-01 | #2 | Ready |
| S1-03 | Sprint 1 | CI GATES (contract checks) | Enabler | Enabler | 2 | S1-01 | #3 | Ready |
| S1-04 | Sprint 1 | CI GATES (accessibility) | Enabler | Enabler | 2 | S1-01 | #4 | Ready |
| S1-05 | Sprint 1 | #112 | Core | Feature | 3 | S1-01 | #5 | Ready |
| S2-01 | Sprint 2 | #64 | Core | Feature | 3 | S1-05 | #6 | Ready |
| S2-02 | Sprint 2 | #65 | Core | Feature | 3 | S2-01 | #7 | Ready |
| S2-03 | Sprint 2 | #66 | Core | Feature | 3 | S2-02 | #8 | Ready |
| S2-04 | Sprint 2 | #67 | Minimum | Feature | 2 | S2-03 | #9 | Ready |
| S2-05 | Sprint 2 | #129 | Core | Feature | 2 | S2-02 | #10 | Ready |

## First-release trust items: placement and exceptions

| Item | Planned | Note |
|---|---|---|
| #68 | Sprint 1 | Must be first. |
| #112 | Sprint 1 | Trust gate before broader autonomy work. |
| #64 | Sprint 2 | Depends on autonomy guard in place. |
| #65 | Sprint 2 | Depends on non-placeholder generation behavior. |
| #66 | Sprint 2 | Depends on evidence-truth model from #65. |
| #67 | Sprint 2 | API path and UX correctness for both routes. |
| #111 | Not in S1-S2 | **Blocked**: severity source/contract decision required. |
| #129 | Sprint 2 | Pulled into Sprint 2 because evidence signaling depends on measured vs not-measured values. |
| #151 | Not in S1-S2 | Queued next after #64 in same generator area. |
| #153 | Not in S1-S2 | Queued after #151 per source ordering. |
| #157 | Not in S1-S2 | **Blocked** on persistence dependencies from #88/#119 as noted in source. |

## Dependency and sequencing alerts

1. **#157 dependency conflict**: listed in first-release trust, but explicitly depends on persistence pieces from #88 and named sign-offs from #119 (later steps). Kept out of Sprint 1-2 and marked blocked.
2. **#111 readiness gap**: backlog notes “confirm severity source” in connectors/contracts. Kept out of Sprint 1-2 until source-of-truth severity field is confirmed.

## Story files

- [DEFINITION_OF_DONE.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/stories/DEFINITION_OF_DONE.md)
- [S1-01-item-68-ui-tests-ci.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/stories/S1-01-item-68-ui-tests-ci.md)
- [S1-02-enabler-ci-lint-gate.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/stories/S1-02-enabler-ci-lint-gate.md)
- [S1-03-enabler-ci-contract-gate.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/stories/S1-03-enabler-ci-contract-gate.md)
- [S1-04-enabler-ci-a11y-gate.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/stories/S1-04-enabler-ci-a11y-gate.md)
- [S1-05-item-112-gate-autonomous-mode.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/stories/S1-05-item-112-gate-autonomous-mode.md)
- [S2-01-item-64-no-placeholder-tests.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/stories/S2-01-item-64-no-placeholder-tests.md)
- [S2-02-item-65-release-gate-evidence.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/stories/S2-02-item-65-release-gate-evidence.md)
- [S2-03-item-66-remove-fabricated-signals.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/stories/S2-03-item-66-remove-fabricated-signals.md)
- [S2-04-item-67-fix-broken-actions.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/stories/S2-04-item-67-fix-broken-actions.md)
- [S2-05-item-129-remove-hardcoded-metrics.md](/Users/sandeep/Projects/agentic-qa-pipeline/docs/stories/S2-05-item-129-remove-hardcoded-metrics.md)
