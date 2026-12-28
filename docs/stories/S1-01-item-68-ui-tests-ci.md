# S1-01 — #68 Make UI tests run in CI

## Source items
- #68 `{Core}`: start API and web in CI, wait for health, fail (not skip) when unavailable.

## User story
As a QE lead, I want UI tests to run as blocking checks in CI so regressions are caught before merge.

## Current state (evidence)
- UI tests currently skip when servers are not up: [test_phase4c_v2_ui.py:53](/Users/sandeep/Projects/agentic-qa-pipeline/tests/test_phase4c_v2_ui.py:53)
- CI workflow has no explicit API/UI startup+health wait step: [qa-gate.yml](/Users/sandeep/Projects/agentic-qa-pipeline/.github/workflows/qa-gate.yml)

## In scope
- CI workflow bootstrapping for API + web.
- Health checks and fail-fast behavior.
- Remove skip behavior in CI path for UI tests.

## Out of scope
- New UI test scenarios.
- Non-CI local developer workflow changes.

## Acceptance criteria (Given/When/Then)
1. **Main path**: Given PR CI runs, when UI tests execute, then API and web are started and health-checked before Playwright tests.
2. **Error path**: Given one server fails startup/health, when UI tests begin, then job fails with explicit startup/health error (no skip).
3. **Empty path**: Given no UI tests selected, when workflow runs, then step exits explicitly as no-op only when test discovery is empty by design.
4. **Permission path**: Given default CI token permissions, when startup/health runs, then no extra secrets/privileged tokens are required.
5. **Keyboard path**: Given UI smoke runs, when Playwright executes, then keyboard-access checks in existing UI tests still execute (not skipped).

## Sample data
- `http://127.0.0.1:8000/api/health`
- `http://127.0.0.1:3000/v2`

## Prototype reference
- Prototype verification note only (non-screen item): CI infrastructure story.

## Contract/data changes
- None.

## Tests
- Update CI-integrated UI tests to assert fail-not-skip behavior in CI.
- Keep existing Playwright assertions in [test_phase4c_v2_ui.py](/Users/sandeep/Projects/agentic-qa-pipeline/tests/test_phase4c_v2_ui.py).

## Dependencies
- None.

## Estimate
- **2 points** — moderate workflow/test harness changes; medium risk around CI timing/flakiness.

## Tasks (ordered)
1. Add CI startup + health-wait steps for API/web in [qa-gate.yml](/Users/sandeep/Projects/agentic-qa-pipeline/.github/workflows/qa-gate.yml).  
2. Make UI tests fail in CI when required services are unavailable (replace skip path).  
3. Run targeted CI-equivalent tests and document evidence in PR template.

