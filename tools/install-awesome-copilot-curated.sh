#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[curated-awesome-copilot] installing project-scoped skills..."
if ! command -v gh >/dev/null 2>&1; then
  echo "[curated-awesome-copilot] 'gh' CLI not found; cannot install project-scoped skills."
  exit 1
fi

skills=(
  "acquire-codebase-knowledge"
  "playwright-explore-website"
  "playwright-generate-test"
  "agent-owasp-compliance"
  "eval-driven-dev"
  "structured-autonomy-plan"
  "update-implementation-plan"
)

for skill in "${skills[@]}"; do
  gh skill install github/awesome-copilot "$skill" --scope project --agent github-copilot --force
done

echo "[curated-awesome-copilot] downloading project-local agent and instruction files..."
mkdir -p .github/instructions/awesome-copilot
mkdir -p .github/agents/awesome-copilot

instructions=(
  "qa-engineering-best-practices.instructions.md"
  "performance-optimization.instructions.md"
  "a11y.instructions.md"
  "devops-core-principles.instructions.md"
)

for f in "${instructions[@]}"; do
  curl -fsSL "https://raw.githubusercontent.com/github/awesome-copilot/main/instructions/$f" \
    -o ".github/instructions/awesome-copilot/$f"
done

agents=(
  "playwright-tester.agent.md"
  "accessibility-runtime-tester.agent.md"
  "adr-generator.agent.md"
  "accessibility.agent.md"
)

for f in "${agents[@]}"; do
  curl -fsSL "https://raw.githubusercontent.com/github/awesome-copilot/main/agents/$f" \
    -o ".github/agents/awesome-copilot/$f"
done

cat > .github/awesome-copilot-plugins.project.md <<'EOF'
# Project-Scoped Awesome-Copilot Plugin Set

These are recommended for QE harness development in this repository:
- testing-automation@awesome-copilot
- github-security@awesome-copilot
- arch@awesome-copilot
- technical-spike@awesome-copilot
- agent-session-board@awesome-copilot

Note: plugin installation is managed by the Copilot app tooling and is typically machine/user scoped.
This project keeps the plugin set declaration here for consistency and reviewability.
EOF

echo "[curated-awesome-copilot] done (project-scoped skills + repo-local agent/instruction files)."
