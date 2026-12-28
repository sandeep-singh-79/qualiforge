# Shared Definition of Done (Sprint 1-2 stories)

1. Every acceptance criterion is covered using the test pyramid at the lowest sufficient levels (unit, API, integration, and DB tests when DB behavior is involved).
2. Test coverage is not happy-path only: each story includes relevant negative, boundary/edge, error, empty-state, permission, and keyboard-access scenarios.
3. CI is blocking for required gates for the story scope (tests/type checks and any gate added by enabler stories).
4. `/` and `/v2` behaviors remain working where the story touches shared user flows.
5. No silent fallbacks for invalid/missing evidence in release or quality decisions.
6. Security and permission boundaries are enforced in API/backend, not UI-only.
7. Accessibility remains WCAG 2.2 AA compliant for touched screens and keyboard path is verified.
8. Contracts/data model/type triangle remains aligned when changed:
   - [contracts.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/contracts.py)
   - [models.py](/Users/sandeep/Projects/agentic-qa-pipeline/packages/core/models.py)
   - [types.ts](/Users/sandeep/Projects/agentic-qa-pipeline/apps/web/src/components/types.ts)
9. Implementation follows repository engineering standards in [AGENTS.md](/Users/sandeep/Projects/agentic-qa-pipeline/AGENTS.md) (Design Discipline), to avoid duplicating global coding rules here.
10. Additive contract updates are allowed when they reduce ambiguity or strengthen verification, without weakening existing guarantees.
11. Story evidence includes:
   - criteria-to-test mapping,
   - CI run links/logs,
   - tester verification notes on running UI (including keyboard),
   - reviewer security/logic review,
   - an independent review pass using a different model or reviewer persona to surface gaps, assumptions, and missing implementation.
12. Developer does not self-signoff; Tester verification and Reviewer signoff are both required.
13. Any unresolved question marks the story **Blocked** and prevents sprint entry.

