---
applyTo: "**/*.{py,ts,tsx,md,yml,yaml}"
description: Curated awesome-copilot overlays for QE harness development
---

# QE Harness Development — Curated Awesome-Copilot Overlay (Project-Scoped)

Use this overlay as an optional accelerator for harness development in this repository.
Treat this as a project-only allowlist; do not broaden to unrelated global catalogs from this file.

## Curated Integrations

### Plugins
- `testing-automation@awesome-copilot`
- `github-security@awesome-copilot`
- `arch@awesome-copilot`
- `technical-spike@awesome-copilot` *(planning/risk-reduction workflows)*
- `agent-session-board@awesome-copilot` *(planning/coordination visibility for parallel workstreams)*

### Skills
- `acquire-codebase-knowledge`
- `playwright-explore-website`
- `playwright-generate-test`
- `agent-owasp-compliance`
- `eval-driven-dev` *(planning/measurement loop for eval criteria and quality gates)*
- `structured-autonomy-plan` *(planning structure for multi-step execution)*
- `update-implementation-plan` *(update/maintain implementation plans during scope changes)*

### Agents
- `playwright-tester`
- `accessibility-runtime-tester`
- `adr-generator`
- `accessibility` *(design-time planning for WCAG-related acceptance criteria)*

### Instruction overlays
- `qa-engineering-best-practices.instructions.md`
- `performance-optimization.instructions.md`
- `a11y.instructions.md`
- `devops-core-principles.instructions.md` *(planning + delivery metrics alignment)*

## Usage Policy (Important)
- Keep repository-native skills and orchestration as the source of truth for pipeline behavior and release gates.
- Use awesome-copilot assets as assistive overlays for analysis, generation, and reviews.
- Keep adoption project-scoped: no auto-install scripts should perform global plugin/skill installation.
- Keep context bounded: pass only task-relevant files/artifacts and avoid broad repo dumps.
- For code-graph work (backlog #62), prefer Graphify-first refresh via `GRAPHIFY_MCP_REFRESH_CMD`; if unavailable, explicitly fall back to cached/local `graphify-out/graph.json`.
- Enforce maximum 3 outer explain/fix loops; if unresolved after loop 3, escalate options.
- Preserve test rigor: never weaken assertions, never add static waits, and always run targeted validation for touched areas.
