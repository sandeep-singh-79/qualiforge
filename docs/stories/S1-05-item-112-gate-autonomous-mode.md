# S1-05 — #112 Gate autonomous mode

## Source items
- #112 `{Core}`:
  - Disable automatic external writes unless explicitly enabled and verified.
  - Keep persistent warning when autonomous mode is on.
  - Audit each automatic write.

## User story
As a release lead, I want autonomous mode to be safely gated so no unverified content is auto-written to external systems.

## Current state (evidence)
- Autonomous sync branch performs upserts/defect creation: [graph.py:368](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/graph.py:368), [graph.py:391](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/graph.py:391), [graph.py:405](/Users/sandeep/Projects/agentic-qa-pipeline/packages/agents/graph.py:405)
- API restricts role but still allows autonomous mode for release_lead/admin: [main.py:685](/Users/sandeep/Projects/agentic-qa-pipeline/apps/api/main.py:685)
- Dev fallback can default to admin when insecure local auth is enabled: [rbac.py:77](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/rbac.py:77)

## In scope
- Explicit autonomous-mode enable switch with safer default.
- Audit log enrichment for each autonomous external write.
- UI warning state for autonomous mode in both routes.

## Out of scope
- Graduated autonomy matrix (#122).

## Acceptance criteria
1. Given autonomous mode request, when explicit enable flag is false/unset, then external writes do not occur.
2. Given autonomous mode is explicitly enabled, when external writes execute, then each write emits an auditable record.
3. Given autonomous mode is active, when user is in `/` or `/v2`, then persistent warning banner is visible.
4. Error path: invalid mode/role still returns explicit 4xx with reason.
5. Empty path: no proposals/defects means no write attempts and clear no-op audit entry.
6. Permission path: only authorized roles can enable autonomous execution.
7. Keyboard path: warning/banner is focusable and readable by keyboard/screen-reader path.

## Sample data
- `mode=autonomous`, `actor_role=qa_sdet` (expect deny).
- `mode=autonomous`, `actor_role=release_lead`, `autonomous_enabled=false` (expect no writes).

## Prototype reference
- Dashboard > Agents; Dashboard > Quality run-mode context.

## Contract/data changes
- Additive request field for explicit autonomous enable intent (proposed).
- Add additive audit record fields for autonomous write traces.

## Tests
- Unit/API tests for mode gating and role checks.
- Integration test proving no external sync without explicit enable.
- UI component tests for persistent warning in `/` and `/v2`.

## Dependencies
- S1-01.

## Estimate
- **3 points** — multi-layer change (API + agent + UI + audit).

## Tasks
1. Add failing tests for autonomous gating behavior first.
2. Implement explicit enable flag handling in API/orchestration.
3. Add audit records for autonomous external writes.
4. Add persistent run-mode warning in classic and v2 routes.
5. Validate with role matrix and regression checks.

