# S2-01 — #64 Generator must not file placeholder tests

## Source items
- #64 `{Core}`:
  - Unmatched criteria must return “No script generated” with reason.
  - Must not count as coverage.
  - Review SQL template behavior that self-asserts on synthetic in-memory data.

## User story
As a tester, I want generation gaps to be explicit so false confidence is impossible.

## Current state (evidence)
- Fallback placeholder test is emitted for unmatched criteria: [generator.py:83](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/generator.py:83)
- Generator path that adds steered tests exists: [generator.py:188](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/generator.py:188), [generator.py:234](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/generator.py:234)

## In scope
- Replace placeholder behavior with explicit gap state.
- Prevent placeholder outputs from counting toward coverage/release evidence.
- Validate SQL generation assertions against real persistence source-of-truth.

## Out of scope
- Full redesign of script generation (#83).

## Acceptance criteria
1. Given criterion has no matching grounded template/model output, when generation runs, then result is “No script generated” with reason and gap flag.
2. Given gap flag exists, when coverage/release dashboards calculate status, then gap is not counted as covered.
3. Error path: invalid generation payload returns explicit error, never placeholder script.
4. Empty path: empty criteria list yields empty proposal set with explicit “no criteria” status.
5. Permission path: only authorized generation actions can create draft scripts.
6. Keyboard path: UI gap indicators are keyboard-focusable and readable.

## Sample data
- Story criterion unrelated to catalog/cart/checkout keywords.

## Prototype reference
- Automation > Queue; Test design > Coverage.

## Contract/data changes
- Additive output field: generation status (`generated` | `not_generated`) and reason (proposed).

## Tests
- Unit tests for generator unmatched criteria branch.
- API/integration tests proving no placeholder proposal is emitted.
- UI tests showing explicit gap state.

## Dependencies
- S1-05.

## Estimate
- **3 points** — generator/output/coverage interplay; medium regression risk.

## Tasks
1. Add failing tests for unmatched-criteria behavior.
2. Refactor generator fallback branch to emit typed gap status.
3. Update coverage aggregation to exclude non-generated scripts.
4. Add UI rendering for not-generated gap reason.

