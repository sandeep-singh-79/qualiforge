#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

REFRESH_CMD="bash -lc 'cd \"$REPO_ROOT\" && .venv/bin/graphify update . >/tmp/graphify-refresh.log 2>&1 && cat graphify-out/graph.json'"

export GRAPHIFY_MCP_REFRESH_CMD="$REFRESH_CMD"
# Compatibility alias requested by user (note spelling):
export GRAPHIFY_MCP_REFERESH_CMD="$REFRESH_CMD"

echo "Set GRAPHIFY_MCP_REFRESH_CMD and GRAPHIFY_MCP_REFERESH_CMD for repo: $REPO_ROOT"
