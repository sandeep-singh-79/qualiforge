# QualiForge — Agentic QA & STLC Control Plane

QualiForge is an agentic Software Testing Lifecycle (STLC) orchestration platform combining LangGraph pipelines, deterministic quality gates, non-functional testing (Security, Performance, UX/Accessibility), regression campaign management, and a decision-focused Next.js control plane.

---

## Quickstart

### 1. Backend API (FastAPI)
```bash
.venv/bin/uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

### 2. Web UI (Next.js)
```bash
npm --prefix apps/web run dev
```
Open `http://localhost:3000` in your browser.

For a click-by-click walkthrough of all 9 UI workspaces, see the **[Step-by-Step Usage Guide](docs/USAGE_GUIDE.md)**.
For rollout/rollback of the latest v2 usability parity changes, see **[V2 Usability Release Runbook](docs/V2_USABILITY_RELEASE_RUNBOOK.md)**.

### 3. Verification Commands
```bash
# Full backend + Playwright test suite
QA_REQUIRE_PLAYWRIGHT=1 .venv/bin/pytest -q tests/

# Skill-to-Subagent router evals
.venv/bin/python -m evals.run_router_eval

# Frontend TypeScript check
apps/web/node_modules/.bin/tsc -p apps/web/tsconfig.json --noEmit
```

### 4. Optional: Graphify MCP (for Code DAG Navigator #62)
Use this if you want live Graphify-backed refresh for `/api/code-graph/query` and the DAG inspector in Traceability/Configs.

```bash
# Generate repo graph artifact
.venv/bin/graphify extract . --code-only

# Export refresh command env vars (both spellings are set)
source tools/graphify-mcp-env.sh

# Start local Docker MCP server
export GRAPHIFY_API_KEY="$(openssl rand -hex 32)"
tools/start-graphify-mcp-docker.sh
```

Quick verify:
```bash
curl -s -o /dev/null -w "%{http_code}\n" \
  -H "Authorization: Bearer $GRAPHIFY_API_KEY" \
  -H "Content-Type: application/json" \
  --data '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"qa-pipe","version":"1.0"}}}' \
  http://127.0.0.1:8080/mcp
```
Expected status: `200`.

---

## Architecture Overview

- **`apps/api/main.py`** — FastAPI control plane exposing pipeline, requirements, sprint readiness, campaigns, NFR, traceability, outbox, and dashboard endpoints.
- **`apps/web/`** — Next.js 15 App Router UI with 9 tabs: Dashboard, Requirements, Test Data (TDM), Verification Wizard, NFR Specialists, Campaigns, Traceability, Release Readiness, and Settings & Configs.
- **`packages/core/`** — SQLModel persistence (`models.py`, `db.py`), traceability (`traceability.py`), durable `SyncOutbox` + `ConnectorIdempotency` (`outbox.py`), blast-radius safety (`safety.py`), RBAC (`rbac.py`), release gate (`release_gate.py`), and dashboard aggregation (`dashboard.py`).
- **`packages/agents/`** — LangGraph STLC pipeline (`graph.py`), Skill-to-Subagent router (`skill_graph.py`, `skill_loader.py`), LLM failover router (`llm_router.py`), and campaign runner (`campaign_runner.py`).
- **`packages/connectors/`** — `MockJiraAdapter` / `LiveJiraAdapter`, Confluence, TestRail, GitHub, GitLab, Notion, Xray, and ReportPortal adapters (`live_adapters.py`, `mock_adapters.py`, `factory.py`).
- **`packages/nfr/`** — Security, Performance (`k6` / `Locust` / HAR-to-k6), and Deep UX/Playwright + `axe-core` workers.
- **`skills/`** — 19 `SKILL.md` definitions governed by `skills/_shared/GLOBAL_GUARDRAILS.md`.

---

## Core Workflows & API Surfaces

### Run Modes & RBAC
- **`hitl` (default):** Pauses before external Jira/TestRail mutations; defects and heals require explicit operator approval (`/api/pipeline/{run_id}/defects/{idempotency_key}/decide`).
- **`autonomous`:** Requires `release_lead` or `admin` role (`X-Role` / `X-Actor-Role` header) and routes external writes through `SyncOutbox`.

### Sprint-Aware STLC & Campaigns
- **`GET /api/sprints`** — Lists sprints from Jira (`MockJiraAdapter` seeds `Sprint 24` active, `Sprint 25` future, and `Backlog`; `LiveJiraAdapter` discovers the Jira sprint custom field via `/rest/api/3/field`).
- **`GET /api/sprints/{sprint_id}/readiness`** — Computes sprint-level readiness (`verified`, `blocked`, `uncovered`, `unexecuted`, `missing_testability`) without altering release gates.
- **`POST /api/campaigns`** — Supports `sprint_id`, `sprint_name`, `campaign_owner`, `risk_scope` (`P0-only | P0+P1 | full`), and story-level assignee visibility.
- **`POST /api/campaigns/{id}/run`** — Adds Sprint 8 guardrails: pre-flight canary, OpenAPI breaking-change gate, write-blocked shadow mode (`mode=shadow`), and shared-staging TDM lease checkout/release.
- **`GET /api/tdm/leases` / `POST /api/tdm/leases/{resource_key}/release`** — Inspect and force-release TDM leases for shared environments.

### Decision-Focused Dashboard (`GET /api/dashboard?version=v1.0&window=all`)
- **`window` (`all` | `24h` | `7d`):** Filters **Recent Activity** and time-dependent **Quality Metrics** while keeping **Regression Campaigns**, **Release Health**, and **Environment** unfiltered.
- **Action Centre:** Distinguishes `operational_alert` items (e.g., failed / `dead_letter` `SyncOutbox` rows linking to Configs) from `qa_workflow` items (story clarifications, NFR verification, uncovered requirements).
- **Observability:** Surfaces `SubagentRunTrace` including `fallback_count` and `total_latency_ms`.

### Safety, Reliability & Guardrails
- **Blast-Radius Guardrails:** Environments with `is_prod=True` fail closed (`HTTP 403`) on `/api/pipeline/run`, `/api/nfr/run`, `/api/nfr/ux-deep`, and `/api/campaigns/{id}/run`. Non-allowlisted targets are rejected with `HTTP 400`.
- **Fail-Fast Reliability Gates:** Pipeline/campaign execution returns explicit `ENV_BLOCKED` when environment/auth preflight fails or OpenAPI breaking diffs are detected against baseline (`GET /api/specs/openapi/diff-gate`).
- **Durable Outbox & Idempotency:** `flush_outbox` uses atomic `pending/failed -> processing` claiming with `processing_started_at` stale-lease recovery (`300s` default) and `POST /api/admin/outbox/replay` (`manage_admin`). `ConnectorIdempotency` persists `(provider, idempotency_key) -> external_id` in SQLite.
- **LLM Failover:** `LLMRouter.invoke_skill_prompt` fails over across `fallback_models` on HTTP `429`/`5xx`/network errors and records `fallback_used` and `latency_ms`.

### Sprint 8 Validation Commands
- Backend integration/guardrail suite:
  - `.venv/bin/pytest -q tests/test_sprint8_guardrails.py tests/test_p1_18a_slice1.py tests/test_p1_18a_slice2.py tests/test_phase3b_sprint2.py tests/test_phase4a_sprint3.py tests/test_p3_planning_memory.py`
- Frontend type safety:
  - `npm --prefix apps/web run typecheck`

---

## Known Limits & Failure Modes
- **Live Jira Sprint Field Discovery:** If a Jira instance restricts `/rest/api/3/field` or omits sprint fields, issues are preserved as `sprint_state="unknown"` (`Unmapped`) rather than being misclassified as `Backlog`.
- **External EventHub E2E Tests:** `tests/test_eventhub_e2e.py` skips unless `RUN_EVENTHUB_E2E=1` is set with the EventHub Docker stack running.
- **Local Sandbox Proxy:** In restricted sandboxes without loopback socket access, `httpx` requests to closed ports may receive proxy responses instead of `ConnectError`.
