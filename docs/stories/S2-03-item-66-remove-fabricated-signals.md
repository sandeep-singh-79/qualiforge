# S2-03 — #66 Remove fabricated quality signals

## Source items
- #66 `{Core}`:
  - Remove hardcoded “pass” criteria status and optimistic INVEST defaults.
  - Stop cross-story INVEST bleed.
  - Remove fixed progress values.
  - Show status only from persisted evidence.

## User story
As a QE user, I need every quality signal to reflect stored evidence, not UI defaults.

## Current state (evidence)
- Criteria rows always render pass: [V2RequirementsView.tsx:201](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/v2/V2RequirementsView.tsx:201)
- INVEST score has optimistic fallback defaults: [V2RequirementsView.tsx:235](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/v2/V2RequirementsView.tsx:235)
- Run monitor uses fixed 55% while loading: [V2RunMonitorView.tsx:39](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/v2/V2RunMonitorView.tsx:39)

## In scope
- Replace fabricated UI states with persisted evidence or explicit `Not evaluated`.
- Story-scoped INVEST display isolation.
- Progress indicator based only on plan/run state.

## Out of scope
- New dashboard metric families.

## Acceptance criteria
1. Given no stored criterion/run evidence, when requirements/run views load, then status is `Not evaluated` (never pass).
2. Given selected story changes, when INVEST card updates, then it shows only selected story’s report.
3. Error path: failed data fetch shows explicit error state, no synthetic green defaults.
4. Empty path: no data shows empty-state cards with no pass-rate badges.
5. Permission path: read-only users see same truth-based status without edit controls.
6. Keyboard path: all state badges/cards remain keyboard navigable and screen-reader readable.

## Sample data
- story with no traceability row.
- run monitor with no planning steps and no pipeline result.

## Prototype reference
- Requirements > INVEST & Spec Checks; Runs > Progress & Events.

## Contract/data changes
- Possible additive enum/value for `not_evaluated` status in UI type layer.

## Tests
- Component tests for requirements and run-monitor status rendering.
- API/UI integration tests for selected-story scoping and no-data states.

## Dependencies
- S2-02.

## Estimate
- **3 points** — multi-view state cleanup with regression risk.

## Tasks
1. Add failing UI tests for fabricated/pass-default states.
2. Remove optimistic fallbacks and implement not-evaluated states.
3. Scope INVEST and progress to persisted selected-story/run data.
4. Run parity checks for `/` and `/v2`.

