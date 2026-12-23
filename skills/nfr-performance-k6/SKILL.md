---
name: nfr-performance-k6
description: Generate profile-aware k6 load scripts (Smoke, Load, Stress, Soak with
  configurable duration), run lightweight async HTTP latency/RPS burst benchmarks,
  and import external k6 or JMeter results. Use when gating performance SLAs (p50,
  p90, p95, p99, RPS, error rate) against an allowlisted target.
allowed-tools: read_file, http_allowlisted, write_file(artifacts/*)
license: Apache-2.0
compatibility: Requires allowlisted HTTP target (or k6/JMeter export JSON/JTL)
metadata:
  version: 1.0.0
  stage: nfr-performance
execution: fork
model_tier: fast
max_turns: 6
output_schema: NfrSuiteReport
can_handoff_to: []
---

# NFR Performance & Reliability (`k6` / JMeter)

## Safety & Workload Policy
- Follow `skills/_shared/GLOBAL_GUARDRAILS.md`: validate target URL, reject production targets (`is_prod=True`), and enforce request/concurrency bounds.
- Use project-defined workload models and explicitly approved SLAs (`p50`, `p90`, `p95`, `p99`, `max_error_rate_pct`, `min_rps`) rather than hardcoded defaults.

## Test Profiles
Select the profile matching the release question:
1. **`smoke`:** 5 VUs, short burst — fast sanity gate (runs inline in UI/CI).
2. **`load`:** Ramp 25 → 50 VUs — validates latency & throughput SLAs under expected peak traffic.
3. **`stress`:** Step-ramp 50 → 150 → 200 VUs — finds breaking points and verifies graceful degradation without `5xx` crashes.
4. **`soak`:** Sustained 30 VUs for configurable **`soak_duration_minutes`** (default `120m` if not overridden by project SLA) — detects memory leaks, connection-pool exhaustion, and GC/latency drift.

## Multi-Metric SLA Gate
Never gate on `p95` alone. Evaluate all configured thresholds:
- **Latency percentiles:** `p50_budget_ms`, `p90_budget_ms`, `p95_budget_ms`, `p99_budget_ms`
- **Reliability:** `max_error_rate_pct` (default `1.0%`)
- **Throughput:** `min_rps` (requests/sec floor)

## Domain-Conditional Compliance
- For regulated reliability/integrity rules (**PCI-DSS** checkout idempotency under load, **HIPAA** session isolation under stress/soak), also load `skills/regulatory-compliance-auditor/SKILL.md`.

## External Result Import
- Import **`k6 --summary-export`** JSON (`format="k6_json"`) or **Apache JMeter** `statistics.json` / `.jtl` CSV (`format="jmeter"`) via `POST /api/nfr/import`.
- Implementation: `packages/nfr/performance_worker.py`, `packages/nfr/importers.py`.
