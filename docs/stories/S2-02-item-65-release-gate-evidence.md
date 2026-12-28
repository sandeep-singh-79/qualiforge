# S2-02 — #65 Release gate must not return Go without evidence

## Source items
- #65 `{Core}`:
  - Add `evidence_status` (additive) to release report.
  - Empty evidence must evaluate to No-Go.
  - Update all consumers/tests.

## User story
As a release lead, I need a strict evidence-backed release decision so “Go” cannot appear with missing data.

## Current state (evidence)
- Defaults to 100% when no P0 tests/executions exist: [release_readiness.py:46](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/release_readiness.py:46), [release_readiness.py:48](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/release_readiness.py:48)
- Defect severity buckets derive from pass-rate gate side effects: [release_readiness.py:53](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/release_readiness.py:53)

## In scope
- Add evidence-status computation.
- Set empty/unmeasured evidence decision path to No-Go.
- Update API/UI/CLI consumers and tests.

## Out of scope
- Defect severity model redesign (#111).

## Acceptance criteria
1. Given release check on empty DB/no relevant runs, when evaluated, then `decision=No-Go` and `evidence_status` explains missing evidence.
2. Given partial evidence, when evaluated, then decision reflects evidence completeness (no synthetic 100% defaults).
3. Error path: corrupted/missing run references return explicit release-check error.
4. Empty path: no runs/tests returns explicit “not evaluated” evidence status.
5. Permission path: release check read endpoints respect existing role permissions.
6. Keyboard path: release screen presents evidence-status details via keyboard-readable UI.

## Sample data
- `release_version=v1.0`, zero runs.
- one P0 test with no run.

## Prototype reference
- Release > gate checklist card; Dashboard > Quality verdict card.

## Contract/data changes
- Additive `evidence_status` in release report contract and UI types.

## Tests
- Unit tests for release readiness evidence-status logic.
- API contract tests for new field shape.
- UI snapshot/component tests for No-Go empty-evidence rendering.

## Dependencies
- S2-01.

## Estimate
- **3 points** — contract + decision logic + consumer updates.

## Tasks
1. Add failing release-readiness tests for empty-evidence No-Go.
2. Add `evidence_status` contract field and API propagation.
3. Update release/dashboard UI to show evidence status.
4. Regression test decision outcomes for empty/partial/full evidence.

