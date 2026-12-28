# QualiForge — Step-by-Step End-to-End Usage Guide

This guide walks through the complete QualiForge STLC workflow in the Web UI (`http://localhost:3000`), showing exactly which sidebar tab, dropdown, and button to click at each stage.

---

## Prerequisites
1. Start the FastAPI backend (`http://127.0.0.1:8000`) and Next.js Web UI (`http://localhost:3000`):
   ```bash
   .venv/bin/uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
   npm --prefix apps/web run dev
   ```
2. Open `http://localhost:3000/` in your browser. Use the left sidebar to switch between workspaces:
   **Dashboard** (`DB`), **Requirements** (`RQ`), **Test Data** (`TD`), **Verification Wizard** (`QA`), **Defects** (`DF`), **NFR Specialists** (`NF`), **Campaigns** (`CP`), **Traceability** (`TR`), **Release Readiness** (`RL`), and **Settings & Configs** (`CF`).
3. Optional (recommended for backlog #62 Code DAG Navigator): start local Graphify MCP for live graph refresh:
   ```bash
   # Build/update graph artifact for this repo
   .venv/bin/graphify extract . --code-only

   # Export refresh env vars used by /api/code-graph/query
   source tools/graphify-mcp-env.sh

   # Start local Docker MCP endpoint
   export GRAPHIFY_API_KEY="$(openssl rand -hex 32)"
   tools/start-graphify-mcp-docker.sh
   ```
   Notes:
   - `tools/graphify-mcp-env.sh` exports both `GRAPHIFY_MCP_REFRESH_CMD` and compatibility alias `GRAPHIFY_MCP_REFERESH_CMD`.
   - Keep MCP bound to `127.0.0.1` for local use unless you intentionally harden and expose it.

---

## Step 1 — Configure Providers, Environments & Guardrails (`Settings & Configs`)
1. Click **Settings & Configs** (`CF`) in the left sidebar.
2. **Environment Profiles:**
   - Verify `local-sandbox` (`http://localhost:8100`) is set as default, or create a new sandbox environment profile.
   - Any environment flagged **`is_prod = true`** is shown as `prod-locked` and automatically blocks mutating pipeline, NFR, and campaign runs (`HTTP 403`).
   - Sprint 8 guardrails now run before expensive execution:
     - **Pre-flight canary** validates environment health + auth persona validity.
     - **OpenAPI diff gate** blocks breaking contract changes against the stored baseline.
3. **LLM Providers & Integrations:**
   - Enter API keys (e.g., OpenRouter/OpenAI/Anthropic) or leave empty to run in deterministic offline mode.
   - Optionally configure Jira, Confluence, or TestRail/Xray/ReportPortal credentials.
4. **Circuit Breakers & Outbox:**
   - Review `max_cost_usd_per_run`, `max_tokens_per_run`, and `require_hitl_on_sync`.
   - If any external Jira/TestRail syncs fail or enter `dead_letter`, inspect and replay them here (or via `POST /api/admin/outbox/replay`).

---

## Step 2 — Review & Triage Stories (`Requirements`)
1. Click **Requirements** (`RQ`) in the left sidebar.
2. Click **Refresh Stories** (top right) to pull the latest stories from Jira (or `MockJiraAdapter`).
3. Use the **Filter by Sprint** dropdown (`All Sprints`, `Active Sprint`, `Backlog`, `Unmapped`, or a specific sprint like `Sprint 24`) and **Filter by Assignee** dropdown (`All Assignees`, `Unassigned`, or a team member) to focus your triage.
4. Click any story card on the left (e.g. `SHOP-101` or `SHOP-102`) to inspect its Acceptance Criteria, INVEST readiness, and linked tests:
   - Click **Re-run Ambiguity** to re-score INVEST testability.
   - If a story is ambiguous (like `SHOP-102`), enter clarification notes in the comment box and post back to Jira.
   - Use lifecycle buttons (**Mark Superseded** / **Mark Removed** / **Mark Active**) if scope changes.
   - Click **Verify in Wizard** to jump straight to Step 4 with that story pre-selected.

---

## Step 3 — Inspect or Generate Test Data (`Test Data`)
1. Click **Test Data** (`TD`) in the left sidebar.
2. Select a story/requirement to inspect generated **TDM fixtures** (valid, boundary, and negative/RBAC payloads) and **auth personas** (`standard_user`, `admin`, etc.).
3. If testing against a live resettable sandbox, trigger a fixture reset or copy payloads for manual/exploratory checks.

---

## Step 4 — Run the 7-Stage Story Verification (`Verification Wizard`)
1. Click **Verification Wizard** (`QA`) in the left sidebar.
2. **Stage 1 (`1. Select Jira Ticket & Target`):**
   - Choose a **Jira Ticket** (e.g. `SHOP-101`).
   - Choose an **Environment Profile** (e.g. `local-sandbox`, or `Custom Target URL` for an allowlisted local/staging URL).
   - Select **Execution Mode** (`hitl` for Human-in-the-Loop approvals, or `autonomous` if running with `release_lead`/`admin` role).
   - In `autonomous` mode, a banner states whether **external writes are ON or OFF**. Writes stay OFF unless you also check **Enable autonomous external writes**. Even with the box checked, a run writes only if it also passes the gate: release_lead or admin role, preflight and OpenAPI gates passing, and `require_hitl_on_sync` turned off in Settings. Each write, blocked attempt, and no-op is recorded in the Decision Log (`autonomous_write`, `autonomous_write_guard`). The result panel lists the reasons when writes are blocked.
   - Optional: add **Extra Story IDs**, an **Extra Edge Case** prompt, or check **Include NFR Testing** to run NFR checks alongside the functional pipeline.
   - Click **Run Verification** to execute stages 1–6.
3. **Stages 2–6 (`INVEST Gate` → `Risk Plan` → `AUT Explore` → `Proposals` → `5x5 Execute`):**
   - Click through the stage pills at the top of the wizard to inspect the INVEST breakdown, Risk-Based Test Plan (`P0`/`P1`/`P2`), discovered UI/API surface, generated test proposals (manual + API/SQL/UI), and 5x5 flakiness results.
   - If a story fails INVEST (e.g. `SHOP-102`), the pipeline pauses at `needs_po_clarification` and surfaces the exact PO questions.
   - Manual mode is enabled: each stage tab is directly accessible, and each stage has a **Re-run this step** action (executes the latest full verification run and refreshes artifacts).
4. **Stage 7 (`Defect & Healer`):**
   - For any failed test, review the **DefectDraft** (`cluster_signature`, repro steps, expected vs. actual) and **SelfHealProposal** (anti-weakening validated diff).
   - Click **Approve** (enqueues/flushes to Jira via `SyncOutbox`) or **Reject** (optionally tagging `false_positive`, `weak_assertion`, `wrong_layer`, `missing_edge_case`, or `other` to feed the learning candidates queue).

---

## Step 5 — Run Non-Functional Testing (`NFR Specialists`)
1. Click **NFR Specialists** (`NF`) in the left sidebar.
2. Select your target environment/URL and switch across the 3 specialist sub-tabs:
   - **Security:** Run OWASP API/auth probes and inspect findings (`critical`/`high` counts + evidence) or import SARIF.
   - **Performance:** Run `smoke` / `load` / `stress` / `soak` probes, view `p50`/`p90`/`p95`/`p99` & RPS vs. baseline, convert HAR files to k6 scripts, or import `k6` JSON / JMeter results.
   - **UX & Accessibility:** Run heuristic checks or **Deep UX Audit** (Playwright desktop/mobile + `axe-core` WCAG + visual diffing).

---

## Step 6 — Execute Sprint or Release Regression (`Campaigns`)
1. Click **Campaigns** (`CP`) in the left sidebar.
2. In **Create Regression Campaign**:
   - Use **Load from Sprint** (e.g. `Sprint 24 (active)`) to auto-populate `story_keys` and campaign name, or check/uncheck individual stories (each shows its Jira `assignee`).
   - Set **Campaign Type** (`Sprint-End`, `Release-End`, `Ad-Hoc`), **Risk Scope** (`P0-only`, `P0+P1`, `Full`), **Campaign Environment**, and **Campaign Owner**.
   - Click **Create Campaign**.
3. Click **Run Now** on the created campaign to execute all scoped stories and compute the campaign verdict (`GO`, `CONDITIONAL`, `NO-GO`).
   - If preflight/auth or OpenAPI gate fails, the campaign records `ENV_BLOCKED` with the reason in run summary.
   - You can run deterministic **shadow mode** by calling `POST /api/campaigns/{id}/run` with `{ "mode": "shadow", "shadow_requests": [...] }`; mutating methods are blocked and diffs are classified as `SHADOW_DIFF`.
4. Shared staging now uses **TDM lease locking** (`env:<env-name>`) to prevent duplicate concurrent checkouts.
   - Inspect active leases via `GET /api/tdm/leases`.
   - Force release via `POST /api/tdm/leases/{resource_key}/release` (admin only).
5. For manual or external CI runs:
   - Click **Export Package** to download/copy manual test steps.
   - Paste JSON results and click **Import Results** (idempotent by payload hash or explicit `idempotency_key`) to ingest external TestRail/Xray/ReportPortal outcomes.
   - Authorized roles can apply a **Verdict Override** with an audit reason.

---

## Step 7 — Inspect End-to-End Links (`Traceability`)
1. Click **Traceability** (`TR`) in the left sidebar.
2. Filter by Jira ticket or inspect the `Requirement → TestPlan → Spec/Code → TestCase → TestRun → Defect` graph, artifact bundle paths, and synced external bug keys.
3. Use **Code & Function DAG Navigator** to query symbol-impact neighborhoods:
   - Enter one or more symbols/file stems (comma-separated).
   - Choose depth and whether to force refresh from Graphify MCP.
   - Review impacted nodes/edges and source (`graphify_mcp`, `graphify_file`, `cache`, `fallback`).

---

## Step 8 — Evaluate & Sign Off Release (`Release Readiness`)
1. Click **Release Readiness** (`RL`) in the left sidebar.
2. Review the deterministic **Go / Conditional-Go / No-Go** verdict, P0 coverage %, P0 pass rate, open P0/P1 defects, stale P0 tests, and NFR/a11y blockers.
3. If needed, record a time-bound **Release Waiver** (requires `release_lead` or `admin` role) or generate/publish the **Release Briefing**.

---

## Step 9 — Monitor Control Plane (`Dashboard`)
1. Click **Dashboard** (`DB`) in the left sidebar at any time for the executive overview:
   - **Header:** Check the active environment badge (`sandbox` vs `prod-locked`), switch the **Dashboard Time Window** (`All Time`, `Last 24 Hours`, `Last 7 Days` — filters Recent Activity & time-scoped metrics without altering Release Health or active Campaigns), or click **Run New Campaign**.
   - **A. Release Health & B. Action Centre:** Review release conditions and click **Review →** on `OPS ALERT` (outbox failures -> `Settings & Configs`) or `QA WORKFLOW` items (clarifications -> `Requirements`, NFR -> `NFR Specialists`).
   - **C. Quality Metrics, G. Regression Campaigns, D. Agentic Pipeline Progress, E. Coverage, F. Recent Activity & Next Best Action:** Track live numerators/denominators and click **View Details →** to jump directly to the next highest-priority action.
   - **Active Sprint Strip:** View the active sprint's separate readiness counts (`Verified`, `Blocked`, `Uncovered`, `Unexecuted`) and click **Inspect Stories →** or **View Sprint Runs →**.
   - **Subagent Assignment Trace (collapsible):** Expand at the bottom to inspect skill routing, `fallback_count`, and `total_latency_ms` (click **Refresh Trace** to pull the latest router run).

---

## Running UI and accessibility checks

- UI tests need the API on `:8000` and the web app on `:3000`. Run them with `QA_REQUIRE_PLAYWRIGHT=1 .venv/bin/pytest -q tests/`. In CI or strict mode, a missing server fails the test; it never skips.
- `tests/test_ui_a11y_routes.py` runs axe-core and a Tab-key check against `/` and `/v2`. It blocks on any critical or serious violation and on any Tab stop without a visible focused element. Moderate and minor issues are not blocking.

- In `Verification Wizard` stage 5 (`Test Proposals`), a **Generation gaps** list shows each criterion that produced no script, with the reason. Gaps are not counted as coverage. A database check is shown as a gap (`No script generated: no database source configured`) until a database source is configured for the target. `/v2` shows the same list on **Test Plan & Design**.
- In the `Test Plan & Design` view, a run that stopped at `needs_po_clarification` (no criteria, or a blank criterion) shows "Generation did not run" instead of a gap list.

## V2 Usability & Parity Updates (current)

For `http://localhost:3000/v2`, the following operator-facing improvements are available:

- **Traceability**
  - Requirement matrix now includes **Linked Tests** counts per requirement.
  - Requirement matrix now includes **Defects** counts per requirement and a clear selected-row visual state.
  - Clicking a requirement opens **Requirement Coverage Detail** with linked test IDs and run-result summary (`passed/total` or `not executed`).
  - Requirement detail includes linked defect IDs and shortcut navigation to the dedicated Defects workspace.
  - **Find Gaps** is requirement-specific (filters by each requirement’s gap state and linked coverage), not global test count.
  - Code DAG navigator remains available but is collapsed by default in Traceability to prioritize requirement/test evidence.

- **Test Plan & Design**
  - Test-case table supports **pagination** and **rows-per-page** controls (no fixed top-12 truncation).
  - Test-case table now shows **Story** and **Sprint** linkage with story/sprint filters for focused analysis.

- **Defects**
  - New dedicated Defects workspace supports **draft-first** triage with story mapping and evidence paths.
  - Explicit **Log Defect** action syncs through connector outbox; if connector is unavailable, items remain queued with warning status.

- **Test Data**
  - Fixture table includes **Test Case** mapping visibility (`test_case_id` or `unmapped`).
  - Fixture list supports **pagination** and story filtering (`All stories` + per-story selection).

- **Campaigns**
  - Create Campaign modal supports **Load from Sprint** and **manual story selection** via checklist.
  - Campaign creation now posts selected stories and optional sprint metadata instead of auto-slicing to first 3 stories.

- **Configs**
  - Circuit-breaker save path uses `/api/settings/circuit-breakers` with explicit error surfacing.
  - V2 Configs now includes inline editors for:
    - provider key test/save,
    - connector credential save,
    - environment profile create/save.

---

## Graphify MCP Operations (Optional, #62)

### Verify MCP health
```bash
docker ps --filter name=graphify-mcp
docker logs --tail 20 graphify-mcp
```

### Verify MCP initialize handshake
```bash
curl -s -o /dev/null -w "%{http_code}\n" \
  -H "Authorization: Bearer $GRAPHIFY_API_KEY" \
  -H "Content-Type: application/json" \
  --data '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"qa-pipe","version":"1.0"}}}' \
  http://127.0.0.1:8080/mcp
```
Expected status: `200`.

### Troubleshooting
- If query source falls back unexpectedly, ensure `graphify-out/graph.json` exists and is fresh:
  ```bash
  .venv/bin/graphify update .
  ```
- If Docker MCP is unreachable, restart:
  ```bash
  tools/start-graphify-mcp-docker.sh
  ```
- If Graphify refresh command fails, inspect:
  ```bash
  tail -n 100 /tmp/graphify-refresh.log
  ```
