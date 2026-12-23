"""Phase 2.1 Security Worker: OpenAPI-aware IDOR/BOLA, RBAC Matrix, Fuzzing, Schemathesis-style probes & ZAP hook."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

import httpx

from packages.core.contracts import SecurityFinding, SecurityScanReport
from packages.core.safety import TargetNotAllowedError, validate_target_url
from packages.nfr.http_client import open_target_client


def _is_safe_relative_path(path: str) -> bool:
    if not isinstance(path, str):
        return False
    if not path.startswith("/"):
        return False
    if path.startswith("//") or "://" in path:
        return False
    parsed = urlparse(path)
    if parsed.scheme or parsed.netloc:
        return False
    return True


def _sanitize_openapi_paths(paths: dict[str, Any]) -> dict[str, set[str]]:
    safe: dict[str, set[str]] = {}
    for path, ops in paths.items():
        if not isinstance(path, str) or not _is_safe_relative_path(path):
            continue
        if not isinstance(ops, dict):
            continue
        safe[path] = {m.lower() for m in ops.keys()}
    return safe


async def _discover_openapi(client: Any) -> tuple[dict[str, set[str]], dict[str, Any]]:
    """Return ({path: {methods}}, raw_openapi) when /openapi.json is reachable, else ({}, {})."""
    try:
        resp = await client.get("/openapi.json")
        if resp.status_code != 200:
            return {}, {}
        data = resp.json()
        paths = data.get("paths") or {}
        mapped = _sanitize_openapi_paths(paths if isinstance(paths, dict) else {})
        return mapped, data if isinstance(data, dict) else {}
    except Exception:
        return {}, {}


def _schemathesis_like_payload(schema: dict[str, Any]) -> dict[str, Any]:
    properties = schema.get("properties") if isinstance(schema, dict) else None
    required = schema.get("required") if isinstance(schema, dict) else None
    out: dict[str, Any] = {}
    if isinstance(required, list):
        for req in required:
            out[str(req)] = None
    if isinstance(properties, dict):
        for key, prop in properties.items():
            typ = (prop or {}).get("type")
            if typ == "integer":
                out[str(key)] = "not-an-int"
            elif typ == "number":
                out[str(key)] = "NaN"
            elif typ == "boolean":
                out[str(key)] = "maybe"
            elif typ == "array":
                out[str(key)] = "not-an-array"
            elif typ == "object":
                out[str(key)] = []
            else:
                out[str(key)] = 999999
    if not out:
        out = {"invalid": {"nested": ["unexpected"]}, "quantity": -99999}
    return out


async def _run_schemathesis_style_fuzz(
    client: Any,
    openapi_doc: dict[str, Any],
) -> tuple[bool, str, str]:
    paths = openapi_doc.get("paths") if isinstance(openapi_doc, dict) else None
    if not isinstance(paths, dict) or not paths:
        return True, "openapi unavailable; skipped schemathesis-style probes", "N/A"

    probes_run = 0
    failures: list[str] = []
    probe_endpoints: list[str] = []
    for path, methods in list(paths.items())[:8]:
        if not isinstance(path, str) or not _is_safe_relative_path(path):
            continue
        if not isinstance(methods, dict):
            continue
        for method, operation in methods.items():
            m = str(method).upper()
            if m not in {"POST", "PUT", "PATCH"}:
                continue
            payload = {"unexpected": True}
            if isinstance(operation, dict):
                req = operation.get("requestBody") or {}
                content = req.get("content") if isinstance(req, dict) else {}
                app_json = content.get("application/json") if isinstance(content, dict) else {}
                schema = app_json.get("schema") if isinstance(app_json, dict) else {}
                if isinstance(schema, dict):
                    payload = _schemathesis_like_payload(schema)
            probes_run += 1
            probe_endpoints.append(f"{m} {path}")
            try:
                resp = await client.request(m, path, json=payload, headers={"Authorization": "Bearer tok-alice"})
                body_lower = resp.text.lower()
                leak = any(token in body_lower for token in ("traceback (most recent", "sqlalchemy.exc", "exception in asgi"))
                if resp.status_code >= 500 or leak:
                    failures.append(f"{m} {path} -> {resp.status_code}{' leak' if leak else ''}")
            except Exception as exc:
                failures.append(f"{m} {path} -> client_error:{exc}")
            if probes_run >= 12:
                break
        if probes_run >= 12:
            break
    if probes_run == 0:
        return True, "no mutable OpenAPI operations found for schemathesis-style probes", "N/A"
    ok = not failures
    return ok, f"cases={probes_run}, failures={failures[:6]}", ", ".join(probe_endpoints[:5])


async def _run_zap_baseline_hook(target_url: str, zap_base_url: str | None) -> SecurityFinding:
    if not zap_base_url:
        return SecurityFinding(
            finding_id="SEC-ZAP-01",
            category="zap_baseline",
            owasp_category="OWASP ZAP Baseline",
            severity="low",
            endpoint="N/A (ZAP hook disabled)",
            summary="OWASP ZAP baseline hook not configured",
            passed=True,
            evidence="set ZAP_BASELINE_URL to enable live baseline pull",
        )
    try:
        validate_target_url(zap_base_url)
    except TargetNotAllowedError as exc:
        return SecurityFinding(
            finding_id="SEC-ZAP-01",
            category="zap_baseline",
            owasp_category="OWASP ZAP Baseline",
            severity="high",
            endpoint=zap_base_url,
            summary="OWASP ZAP hook configured with non-allowlisted URL",
            passed=False,
            evidence=str(exc),
        )

    async with httpx.AsyncClient(timeout=4.0, trust_env=False) as zap_client:
        try:
            ver_resp = await zap_client.get(f"{zap_base_url.rstrip('/')}/JSON/core/view/version/")
            ver_resp.raise_for_status()
            alerts_resp = await zap_client.get(
                f"{zap_base_url.rstrip('/')}/JSON/alert/view/alertsByRisk/",
                params={"url": target_url, "recurse": "true"},
            )
            alerts_resp.raise_for_status()
        except httpx.HTTPError as exc:
            return SecurityFinding(
                finding_id="SEC-ZAP-01",
                category="zap_baseline",
                owasp_category="OWASP ZAP Baseline",
                severity="high",
                endpoint=zap_base_url,
                summary="OWASP ZAP baseline hook unreachable",
                passed=False,
                evidence=f"http_error: {exc}",
            )

    alerts_data = alerts_resp.json().get("alertsByRisk") if isinstance(alerts_resp.json(), dict) else None
    high_count = 0
    medium_count = 0
    if isinstance(alerts_data, dict):
        high_count = len(alerts_data.get("High") or [])
        medium_count = len(alerts_data.get("Medium") or [])
    ok = high_count == 0
    return SecurityFinding(
        finding_id="SEC-ZAP-01",
        category="zap_baseline",
        owasp_category="OWASP ZAP Baseline",
        severity="high" if not ok else "low",
        endpoint=f"ZAP:{zap_base_url}",
        summary="OWASP ZAP baseline hook report",
        passed=ok,
        evidence=f"high={high_count}, medium={medium_count}",
    )


async def run_security_scan(
    target_url: str,
    env_name: str = "local-sandbox",
    fallback_app: Any | None = None,
    artifact_dir: Path | None = None,
    protected_get_endpoint: str | None = None,
    protected_post_endpoint: str | None = None,
    fuzz_endpoint: str | None = None,
    zap_base_url: str | None = None,
) -> SecurityScanReport:
    """Execute OpenAPI-aware IDOR/BOLA, RBAC, fuzzing, Schemathesis-style probes, ZAP hook, and header checks."""
    validate_target_url(target_url)
    findings: list[SecurityFinding] = []

    client, _used_asgi = await open_target_client(target_url, fallback_app=fallback_app)
    async with client:
        openapi_paths, openapi_doc = await _discover_openapi(client)
        has_openapi = bool(openapi_paths)

        idor_ep = protected_get_endpoint or ("/api/orders" if (not has_openapi or "/api/orders" in openapi_paths) else None)
        rbac_ep = protected_post_endpoint or ("/api/checkout" if (not has_openapi or "/api/checkout" in openapi_paths) else None)
        fuzz_ep = fuzz_endpoint or ("/api/cart/items" if (not has_openapi or "/api/cart/items" in openapi_paths) else None)

        if idor_ep and not _is_safe_relative_path(idor_ep):
            idor_ep = None
        if idor_ep:
            unauth_resp = await client.get(idor_ep)
            unauth_ok = unauth_resp.status_code in {401, 403}
            findings.append(
                SecurityFinding(
                    finding_id="SEC-IDOR-01",
                    category="idor_bola",
                    owasp_category="A01:2021 Broken Access Control (API1 BOLA)",
                    severity="critical",
                    endpoint=f"GET {idor_ep}",
                    summary="Unauthenticated access to user-scoped resource must be denied",
                    passed=unauth_ok,
                    evidence=f"HTTP {unauth_resp.status_code}",
                )
            )
        else:
            findings.append(
                SecurityFinding(
                    finding_id="SEC-IDOR-01",
                    category="idor_bola",
                    owasp_category="A01:2021 Broken Access Control (API1 BOLA)",
                    severity="critical",
                    endpoint="N/A (no matching OpenAPI GET route)",
                    summary="Skipped IDOR probe (configure protected_get_endpoint for non-sandbox apps)",
                    passed=True,
                    evidence="not applicable (endpoint absent in OpenAPI)",
                )
            )

        if rbac_ep and not _is_safe_relative_path(rbac_ep):
            rbac_ep = None
        if rbac_ep:
            bad_auth_resp = await client.post(rbac_ep, headers={"Authorization": "Bearer invalid-token"})
            rbac_ok = bad_auth_resp.status_code in {401, 403}
            findings.append(
                SecurityFinding(
                    finding_id="SEC-RBAC-01",
                    category="rbac_matrix",
                    owasp_category="A07:2021 Auth & Session Failures",
                    severity="high",
                    endpoint=f"POST {rbac_ep}",
                    summary="Invalid or forged bearer token rejected on protected mutation",
                    passed=rbac_ok,
                    evidence=f"HTTP {bad_auth_resp.status_code}",
                )
            )
        else:
            findings.append(
                SecurityFinding(
                    finding_id="SEC-RBAC-01",
                    category="rbac_matrix",
                    owasp_category="A07:2021 Auth & Session Failures",
                    severity="high",
                    endpoint="N/A (no matching OpenAPI POST route)",
                    summary="Skipped RBAC probe (configure protected_post_endpoint for non-sandbox apps)",
                    passed=True,
                    evidence="not applicable (endpoint absent in OpenAPI)",
                )
            )

        if fuzz_ep and not _is_safe_relative_path(fuzz_ep):
            fuzz_ep = None
        if fuzz_ep:
            fuzz_resp = await client.post(
                fuzz_ep,
                json={"sku": "NONEXISTENT-SKU", "quantity": -999},
                headers={"Authorization": "Bearer tok-alice"},
            )
            fuzz_ok = 400 <= fuzz_resp.status_code < 500
            findings.append(
                SecurityFinding(
                    finding_id="SEC-FUZZ-01",
                    category="openapi_fuzz",
                    owasp_category="A03:2021 Injection & Input Validation",
                    severity="medium",
                    endpoint=f"POST {fuzz_ep}",
                    summary="Negative/invalid OpenAPI payload handled with 4xx validation (no 5xx)",
                    passed=fuzz_ok,
                    evidence=f"HTTP {fuzz_resp.status_code}",
                )
            )

        candidate_probe_targets = sorted(openapi_paths.keys())[:5] if openapi_paths else [fuzz_ep or idor_ep or "/health"]
        probe_targets = [ep for ep in candidate_probe_targets if isinstance(ep, str) and _is_safe_relative_path(ep)]
        if not probe_targets:
            probe_targets = ["/health"]
        leaked_endpoints: list[str] = []
        server_errors: list[str] = []
        for probe_ep in probe_targets:
            method_resp = await client.request("PATCH", probe_ep, content="{bad-json", headers={"Content-Type": "application/json"})
            body_lower = method_resp.text.lower()
            if any(tok in body_lower for tok in ("traceback (most recent", "syntaxerror", "sqlalchemy.exc")):
                leaked_endpoints.append(probe_ep)
            if method_resp.status_code >= 500:
                server_errors.append(f"{probe_ep}:{method_resp.status_code}")
        fuzz2_ok = not leaked_endpoints and not server_errors
        findings.append(
            SecurityFinding(
                finding_id="SEC-FUZZ-02",
                category="openapi_fuzz",
                owasp_category="A04:2021 Insecure Design / Malformed Input",
                severity="high" if not fuzz2_ok else "low",
                endpoint=", ".join(f"PATCH {ep}" for ep in probe_targets),
                summary="Malformed JSON & unexpected method across discovered endpoints must not 5xx or leak traces",
                passed=fuzz2_ok,
                evidence=f"probed={len(probe_targets)}, 5xx={server_errors}, leaks={leaked_endpoints}",
            )
        )

        schema_ok, schema_evidence, schema_ep = await _run_schemathesis_style_fuzz(client, openapi_doc)
        findings.append(
            SecurityFinding(
                finding_id="SEC-SCHEMA-01",
                category="openapi_fuzz",
                owasp_category="A04:2021 Insecure Design / Schema Validation",
                severity="high" if not schema_ok else "low",
                endpoint=schema_ep,
                summary="Schemathesis-style OpenAPI property fuzzing across mutable operations",
                passed=schema_ok,
                evidence=schema_evidence,
            )
        )

        findings.append(await _run_zap_baseline_hook(target_url, zap_base_url or os.getenv("ZAP_BASELINE_URL")))

        root_resp = await client.get("/")
        has_nosniff = "x-content-type-options" in {k.lower() for k in root_resp.headers}
        findings.append(
            SecurityFinding(
                finding_id="SEC-HDR-01",
                category="headers_baseline",
                owasp_category="A05:2021 Security Misconfiguration",
                severity="low",
                endpoint="GET /",
                summary="Baseline security header check (X-Content-Type-Options)",
                passed=has_nosniff,
                evidence="present" if has_nosniff else "missing X-Content-Type-Options (advisory)",
            )
        )

    critical_count = sum(1 for f in findings if not f.passed and f.severity == "critical")
    high_count = sum(1 for f in findings if not f.passed and f.severity == "high")
    passed = critical_count == 0 and high_count == 0

    artifacts: list[str] = []
    if artifact_dir is not None:
        artifact_dir.mkdir(parents=True, exist_ok=True)
        out_path = artifact_dir / "security_scan.json"
        out_path.write_text(json.dumps([f.model_dump() for f in findings], indent=2), encoding="utf-8")
        artifacts.append(str(out_path))
        if openapi_doc:
            openapi_out = artifact_dir / f"openapi_snapshot_{quote(env_name)}.json"
            openapi_out.write_text(json.dumps(openapi_doc, indent=2), encoding="utf-8")
            artifacts.append(str(openapi_out))

    return SecurityScanReport(
        target_url=target_url,
        env_name=env_name,
        findings=findings,
        critical_count=critical_count,
        high_count=high_count,
        passed=passed,
        artifacts=artifacts,
    )
