#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONTAINER_NAME="${GRAPHIFY_MCP_CONTAINER_NAME:-graphify-mcp}"
IMAGE_NAME="${GRAPHIFY_MCP_IMAGE:-graphify-mcp:local}"
PORT="${GRAPHIFY_MCP_PORT:-8080}"

if [[ ! -f "$REPO_ROOT/graphify-out/graph.json" ]]; then
  echo "Missing $REPO_ROOT/graphify-out/graph.json"
  echo "Run: cd \"$REPO_ROOT\" && .venv/bin/graphify extract . --code-only"
  exit 1
fi

if [[ -z "${GRAPHIFY_API_KEY:-}" ]]; then
  echo "GRAPHIFY_API_KEY is not set. Generate one, for example:"
  echo "  export GRAPHIFY_API_KEY=\$(openssl rand -hex 32)"
  exit 1
fi

docker rm -f "$CONTAINER_NAME" >/dev/null 2>&1 || true
docker run -d \
  --name "$CONTAINER_NAME" \
  -p "127.0.0.1:${PORT}:8080" \
  -v "$REPO_ROOT/graphify-out:/data:ro" \
  "$IMAGE_NAME" \
  /data/graph.json --transport http --host 0.0.0.0 --port 8080 --api-key "$GRAPHIFY_API_KEY" >/dev/null

echo "Started $CONTAINER_NAME on http://127.0.0.1:${PORT}/mcp"
echo "Probe (expect 401 without auth): curl -i http://127.0.0.1:${PORT}/mcp"
