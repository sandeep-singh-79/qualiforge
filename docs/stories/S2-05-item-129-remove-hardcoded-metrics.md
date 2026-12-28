# S2-05 — #129 Remove hard-coded execution metrics

## Source items
- #129 `{Core}`:
  - Stop writing fixed metrics (`lcp`, `cls`, `a11y`, `tsc`, `eslint`) when not measured.
  - Store not-measured state and prevent false gate pass.

## User story
As a release approver, I need execution metrics to reflect measured reality so quality gates are not falsely green.

## Current state (evidence)
- Flake runner writes hardcoded “good” values: [flake_runner.py:85](/Users/sandeep/Projects/agentic-qa-pipeline/packages/runners/flake_runner.py:85), [flake_runner.py:88](/Users/sandeep/Projects/agentic-qa-pipeline/packages/runners/flake_runner.py:88), [flake_runner.py:89](/Users/sandeep/Projects/agentic-qa-pipeline/packages/runners/flake_runner.py:89)
- Contracts/models support nullable LCP/CLS but a11y defaults to zero in many paths: [contracts.py:115](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/contracts.py:115), [models.py:110](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/models.py:110)

## In scope
- Replace hardcoded metric writes with measured/null semantics.
- Ensure gate/report layers interpret unmeasured as `Not evaluated`, never passed.

## Out of scope
- New runtime collectors for all metrics.

## Acceptance criteria
1. Given a runner that did not execute metric tooling, when result is stored, then metrics are null/not-measured and explicitly flagged.
2. Given release/quality views consume unmeasured metrics, when rendering/gating, then they show `Not evaluated` and do not count as passing evidence.
3. Error path: malformed metric payload is rejected with explicit validation error.
4. Empty path: run with zero measured metrics persists as explicit unmeasured state.
5. Permission path: read-only users can view metric-state truth; writes remain role-restricted.
6. Keyboard path: affected status badges/rows remain keyboard readable.

## Sample data
- ExecutionResult without Web Vitals/a11y tool outputs.

## Prototype reference
- Dashboard > Quality; Release > Gate checklist.

## Contract/data changes
- Additive `measured`/`not_measured` signal per metric family (proposed), preserving backward compatibility.

## Tests
- Unit tests for flake-runner output semantics.
- Integration tests ensuring release gate does not treat null metrics as pass.
- UI tests for not-measured labeling.

## Dependencies
- S2-02.

## Estimate
- **2 points** — targeted runner/result semantics with downstream consumers.

## Tasks
1. Add failing tests for hardcoded metric assumptions.
2. Change runner outputs to measured/null semantics only.
3. Update gate/report consumers for not-measured handling.
4. Verify `/` and `/v2` status rendering parity.

