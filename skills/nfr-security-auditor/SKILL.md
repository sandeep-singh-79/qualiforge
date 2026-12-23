---
name: nfr-security-auditor
description: Run allowlist-guarded OWASP Top 10 & API Top 10 security probes (IDOR/BOLA,
  RBAC matrix, OpenAPI negative fuzzing, security headers) and ingest SARIF 2.1.0
  scans. Use when auditing API/web security or importing ZAP/Nuclei/Trivy findings.
allowed-tools: read_file, http_allowlisted, write_file(artifacts/*)
license: Apache-2.0
compatibility: Requires allowlisted HTTP target (or SARIF 2.1.0 JSON report)
metadata:
  version: 1.0.0
  stage: nfr-security
execution: fork
model_tier: fast
max_turns: 6
output_schema: NfrSuiteReport
can_handoff_to:
- triage-rca-clustering
---

# NFR Security Auditor

## Safety & Target Guardrails
- **Always validate `target_url`** via `validate_target_url()` before any probe (only `localhost`, `127.0.0.1`, `*.staging.*`, `*.preview.*`).
- **Never log or persist raw secrets, tokens, PANs, or PHI**; pass all artifacts through `scrub_secrets()`.
- **Fail closed** on `Critical` or `High` findings (`passed = False`).

## Core OWASP Top 10 (2021) & OWASP API Security Top 10 (2023) Checklist
1. **A01:2021 Broken Access Control / API1 BOLA (IDOR):**
   - Verify unauthenticated calls to user-scoped resources (e.g., `GET /api/orders`) return `401`/`403`.
   - Verify User A cannot read or mutate User B's records with User A's bearer token.
2. **A07:2021 Auth & RBAC Matrix:**
   - Verify forged, expired, or lower-privilege tokens are rejected (`401`/`403`) on protected mutations.
3. **A03:2021 Injection & Input Validation:**
   - Fuzz OpenAPI request schemas with negative quantities, oversized strings, and type mismatches; require `4xx` validation (never `5xx`).
4. **A05:2021 Security Misconfiguration:**
   - Check baseline security headers (`X-Content-Type-Options`, `Content-Security-Policy` / `X-Frame-Options`).

## Domain-Conditional Regulatory Compliance
- Defer domain-specific regulatory packs (**PCI-DSS v4.0**, **HIPAA**, **GDPR/CCPA**, **SOC 2 Type II**) to `skills/regulatory-compliance-auditor/SKILL.md` when the AUT handles regulated data.

## External Scan Ingestion
- Import **SARIF 2.1.0** outputs from **OWASP ZAP**, **Nuclei**, **Trivy**, or **Semgrep** via `POST /api/nfr/import` (`format="sarif"`).
- Implementation: `packages/nfr/security_worker.py`, `packages/nfr/importers.py`.
