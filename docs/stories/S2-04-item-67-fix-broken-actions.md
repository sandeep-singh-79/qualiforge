# S2-04 — #67 Fix broken actions

## Source items
- #67 `{Minimum}`:
  - Fix wrong `/v2` release waiver path and payload shape.
  - Fix `/v2` deep UX path.
  - Ensure route calls use typed API client and show errors.
  - Add path-vs-OpenAPI test.

## User story
As a tester/release lead, I need every UI action to call a real API route with correct payload so actions are trustworthy.

## Current state (evidence)
- `/v2` release uses wrong path `/api/release/waive`: [V2ReleaseView.tsx:43](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/v2/V2ReleaseView.tsx:43)
- Correct backend path is `/api/release/waivers`: [main.py:1391](/Users/sandeep/Projects/agentic-qa-pipeline/apps/api/main.py:1391)
- `/v2` NFR deep UX uses wrong path `/api/nfr/usability/run`: [V2NfrView.tsx:45](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/v2/V2NfrView.tsx:45)
- Correct backend path is `/api/nfr/ux-deep/run`: [main.py:1611](/Users/sandeep/Projects/agentic-qa-pipeline/apps/api/main.py:1611)

## In scope
- Route/payload fixes for affected actions.
- Shared typed API call usage and explicit user-visible errors.
- Route existence test against OpenAPI.

## Out of scope
- New feature endpoints.

## Acceptance criteria
1. Given user submits v2 waiver, when request is sent, then it hits `/api/release/waivers` with required fields.
2. Given user runs deep UX, when request is sent, then it hits `/api/nfr/ux-deep/run`.
3. Error path: bad response/network shows explicit error toast/banner (not silent failure).
4. Empty path: optional fields empty states are validated with explicit message.
5. Permission path: unauthorized calls show 401/403 message without masking.
6. Keyboard path: all action buttons/modal controls remain keyboard operable.

## Sample data
- waiver payload with `waiver_id`, `release_version`, `defect_or_violation_id`, `rationale`, `target_fix_version`, `approved_by`.

## Prototype reference
- Release > Request Sign-off; NFR Specialists > Run Deep UX Audit.

## Contract/data changes
- None (request shape alignment only).

## Tests
- Component/integration tests for corrected endpoints and payload.
- OpenAPI route existence test covering web-called paths.

## Dependencies
- S2-03.

## Estimate
- **2 points** — targeted API path/payload fixes with tests.

## Tasks
1. Add failing UI tests for broken v2 actions.
2. Fix endpoints/payloads via typed API client usage.
3. Add OpenAPI existence/assertion test for called routes.
4. Verify error surfacing and keyboard accessibility in touched modals/forms.

## Deferred (Minimum item follow-up)
- Broader action audit across all screens beyond identified broken paths.

