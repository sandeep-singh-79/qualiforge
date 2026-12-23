---
name: nfr-ux-accessibility-deep
description: Playwright + axe-core deep UX/a11y audits across critical flows and viewports.
  Use when validating release readiness or UI-heavy PRs.
allowed-tools: read_file, npx_playwright, http_allowlisted, write_file(artifacts/*)
license: Apache-2.0
compatibility: Requires Playwright browser runtime and allowlisted target
metadata:
  version: 1.0.0
  stage: nfr-ux-deep
execution: fork
model_tier: fast
max_turns: 8
output_schema: UsabilityUxDeepReport
can_handoff_to:
- triage-rca-clustering
---

# NFR Usability & Accessibility — Deep Browser Runtime Audit

## Scope
Multi-page **browser runtime** UX and accessibility audits across critical user journeys (not static HTML-only heuristics).

## Deep Runtime Verification Checklist
1. **Keyboard-Only Traversal on Critical Journeys:**
   - Navigate core flows (`login → catalog → cart → checkout`) using `Tab`, `Shift+Tab`, `Enter`, `Space`, and `Escape` without mouse input; verify zero keyboard traps.
2. **`focus-visible` Verification:**
   - Confirm interactive controls display a visible focus indicator (`:focus-visible` outline/ring) when tabbed to.
3. **Accessible-Name Checks for Interactive Controls:**
   - Verify `<button>`, `<input>`, `<select>`, `<a>`, and custom ARIA roles expose non-empty, unambiguous accessible names via the Playwright accessibility tree.
4. **Axe Serious/Critical Violation Gate:**
   - Run `@axe-core/playwright` on each journey state against **WCAG 2.0/2.1 Level AA**; fail on any `critical` or `serious` violation.
   - If `run_axe=true` but axe runtime is unavailable on the page, treat it as a **serious gate failure** (`axe-runtime-not-loaded`) rather than passing silently.
5. **Desktop + Mobile Viewport Execution:**
   - Execute critical flows at both **Desktop (`1280x800`)** and **Mobile (`390x844`)** viewports, checking for clipped controls or horizontal overflow.

## Output Artifact Expectations
Write under `artifacts/<run_id>/`:
- Summary report (`ux_deep_summary.json` / Markdown) with pass/fail counts per viewport.
- Violations grouped by **page/flow**, `axe` rule ID, impact (`critical`/`serious`), and failing selector.

## Run Policy
- **Always-on fast gate:** Run `nfr-ux-accessibility` (static HTML/DOM heuristic) on every verification run.
- **Deep runtime gate:** Run `nfr-ux-accessibility-deep` on **UI-changing PRs**, **pre-release (`qa-pipe release-check`)**, or **nightly** schedules.
