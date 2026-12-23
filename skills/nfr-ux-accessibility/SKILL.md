---
name: nfr-ux-accessibility
description: Fast/cheap static HTML/DOM heuristic gate for basic WCAG cues (lang,
  title, h1, viewport meta, positive tabindex, empty buttons); not a full keyboard-flow
  or axe runtime audit. Use when running lightweight static UX/a11y checks on a target
  URL.
allowed-tools: read_file, http_allowlisted
license: Apache-2.0
compatibility: Requires allowlisted HTTP target returning HTML
metadata:
  version: 1.0.0
  stage: nfr-ux
execution: fork
model_tier: fast
max_turns: 6
output_schema: NfrSuiteReport
can_handoff_to:
- nfr-ux-accessibility-deep
---

# NFR Usability & Accessibility (Fast Static Heuristic Gate)

## Scope & Standards
This skill is a **fast, low-cost static HTML/DOM heuristic gate** (`packages/nfr/ux_worker.py`) surfacing basic **WCAG 2.0/2.1 Level AA** cues (see `skills/regulatory-compliance-auditor/SKILL.md` for broader compliance packs).

## Implemented Static HTML/DOM Heuristic Checks (`packages/nfr/ux_worker.py`)
1. **Document Language & Title (critical — WCAG 3.1.1 / 2.4.2 cue):**
   - Checks for `<html lang="...">` and `<title>` in the fetched root HTML.
2. **Primary Heading Landmark (warning — WCAG 1.3.1 / 2.4.6 cue):**
   - Checks for presence of an `<h1>` element.
3. **Mobile Viewport Meta Tag (warning — `mobile-390x844`):**
   - Checks for `<meta name="viewport">` in HTML.
4. **Static Keyboard & Button Label Heuristics (critical — WCAG 2.1.1 / 4.1.2 cue):**
   - Flags positive `tabindex` (`tabindex > 0`) and `<button>` elements with empty text content.

## Paired Deep Skill Guidance (Not Guaranteed Here)
- Full browser-rendered checks—multi-page keyboard-only traversal, `:focus-visible` CSS verification, interactive `<input>`/`<select>`/`<a>` accessible-name checks, and runtime `@axe-core/playwright` serious/critical violation gates—are **not** performed by this static heuristic worker.
- Run the paired deep skill **`skills/nfr-ux-accessibility-deep/SKILL.md`** for UI-changing PRs, pre-release gates, or nightly audits.
