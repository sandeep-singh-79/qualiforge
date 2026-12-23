---
name: regulatory-compliance-auditor
description: Cross-cutting regulatory and compliance verification packs (PCI-DSS v4.0,
  HIPAA, GDPR/CCPA, SOC 2 Type II, WCAG 2.0/2.1 Level AA / ADA / Section 508). Use
  when the AUT handles regulated payment, medical, PII, or public-facing data.
allowed-tools: read_file, rg
license: Apache-2.0
compatibility: Harness-agnostic (cross-cutting compliance rubric)
metadata:
  version: 1.0.0
  stage: governance
execution: inline
model_tier: reasoning
max_turns: 6
output_schema: QAWorkerReport
can_handoff_to: []
---

# Regulatory & Compliance Auditor

Apply the relevant compliance pack(s) whenever the Application Under Test (AUT) handles regulated data or operates in a regulated industry.

## 1. Payment & Cardholder Data → PCI-DSS v4.0
- **Data Exposure:** Verify no Primary Account Numbers (PAN), CVV/CVC, or track data appear in API responses, HAR captures, logs, or error traces (`scrub_secrets()`).
- **Transport & Auth:** Enforce TLS/HSTS, strong authentication, and strict access control on payment/checkout endpoints.
- **Transactional Integrity:** Verify idempotency keys prevent double-charging under concurrent retries (`nfr-performance-k6`).

## 2. Healthcare & Medical Data → HIPAA Security Rule
- **Access & Isolation:** Enforce minimum-necessary RBAC and strict BOLA/IDOR isolation on patient/clinical endpoints (`nfr-security-auditor`).
- **PHI Redaction & Auditability:** Verify PHI (SSN, DOB, diagnosis/lab records) is masked in logs and non-privileged views, with auditable access trails.
- **Session Safety:** Verify zero cross-tenant cache or session bleed under stress/soak profiles.

## 3. EU / California Personal Data → GDPR & CCPA
- **Data Minimization:** List/search APIs must return only required fields (no unnecessary PII).
- **Consent & Rights:** Verify consent capture, data export, and deletion (`DSAR`) workflows end-to-end.

## 4. Enterprise SaaS Governance → SOC 2 Type II
- **Least Privilege & Audit Trail:** Verify 4-role RBAC (`Viewer`, `QA/SDET`, `Release Lead`, `Admin`), fail-closed production auth (`QA_ENV=prod`), and immutable audit records for defect approvals and release waivers.

## 5. Digital Accessibility → WCAG 2.0 / 2.1 Level AA, ADA Title III, Section 508
- **Standards:** Verify `<html lang>`, `<title>`, `<h1>` hierarchy, keyboard-only navigation, visible focus, accessible labels, and zero critical/serious `axe-core` violations on `P0` flows (`nfr-ux-accessibility`).
