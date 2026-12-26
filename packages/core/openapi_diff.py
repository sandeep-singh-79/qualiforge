"""Deterministic OpenAPI breaking-change gate."""
from __future__ import annotations

import hashlib
import json
from typing import Any

import httpx
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from packages.core.models import SpecAndCode
from packages.core.safety import validate_target_url


def _stable_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _extract_ops(spec: dict[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for path, path_obj in (spec.get("paths") or {}).items():
        if not isinstance(path_obj, dict):
            continue
        method_map: dict[str, dict[str, Any]] = {}
        for method, op in path_obj.items():
            m = str(method).lower()
            if m not in {"get", "post", "put", "patch", "delete"}:
                continue
            method_map[m] = op if isinstance(op, dict) else {}
        if method_map:
            out[str(path)] = method_map
    return out


def _required_request_fields(spec: dict[str, Any], op: dict[str, Any]) -> set[str]:
    schema = (
        (op.get("requestBody") or {})
        .get("content", {})
        .get("application/json", {})
        .get("schema", {})
    )
    if not isinstance(schema, dict):
        return set()
    if "$ref" in schema:
        ref = str(schema["$ref"]).split("/")[-1]
        schema = (spec.get("components") or {}).get("schemas", {}).get(ref, {})
        if not isinstance(schema, dict):
            return set()
    required = schema.get("required", [])
    if not isinstance(required, list):
        return set()
    return {str(item) for item in required}


def find_breaking_changes(base_spec: dict[str, Any], head_spec: dict[str, Any]) -> list[dict[str, str]]:
    base_ops = _extract_ops(base_spec)
    head_ops = _extract_ops(head_spec)
    findings: list[dict[str, str]] = []

    for path in sorted(base_ops.keys()):
        if path not in head_ops:
            findings.append(
                {
                    "kind": "removed_path",
                    "json_path": f"$.paths['{path}']",
                    "message": f"Path '{path}' was removed.",
                }
            )
            continue
        for method in sorted(base_ops[path].keys()):
            if method not in head_ops[path]:
                findings.append(
                    {
                        "kind": "removed_method",
                        "json_path": f"$.paths['{path}'].{method}",
                        "message": f"Method '{method.upper()}' for path '{path}' was removed.",
                    }
                )
                continue
            base_op = base_ops[path][method]
            head_op = head_ops[path][method]
            base_responses = set((base_op.get("responses") or {}).keys())
            head_responses = set((head_op.get("responses") or {}).keys())
            removed_codes = sorted(str(code) for code in (base_responses - head_responses))
            for code in removed_codes:
                findings.append(
                    {
                        "kind": "removed_response_code",
                        "json_path": f"$.paths['{path}'].{method}.responses['{code}']",
                        "message": f"Response code '{code}' removed for {method.upper()} {path}.",
                    }
                )

            base_required = _required_request_fields(base_spec, base_op)
            head_required = _required_request_fields(head_spec, head_op)
            newly_required = sorted(head_required - base_required)
            for field in newly_required:
                findings.append(
                    {
                        "kind": "new_required_field",
                        "json_path": f"$.paths['{path}'].{method}.requestBody.content.application/json.schema.required",
                        "message": f"New required field '{field}' added for {method.upper()} {path}.",
                    }
                )
    return findings


async def _load_openapi_head_spec(target_url: str, fallback_app: Any | None = None) -> tuple[dict[str, Any], str]:
    validate_target_url(target_url)
    if fallback_app is not None and target_url.rstrip("/") == "http://localhost:8100":
        return fallback_app.openapi(), "in-process-sandbox"
    openapi_url = f"{target_url.rstrip('/')}/openapi.json"
    async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
        resp = await client.get(openapi_url)
        resp.raise_for_status()
        return resp.json(), openapi_url


async def run_openapi_breaking_gate(
    engine: Engine,
    *,
    env_name: str,
    target_url: str,
    fallback_app: Any | None = None,
    baseline_scope: str | None = None,
) -> dict[str, Any]:
    try:
        head_spec, source = await _load_openapi_head_spec(target_url, fallback_app=fallback_app)
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "status": "skipped",
            "reason_code": "OPENAPI_UNAVAILABLE",
            "reason": f"OpenAPI spec unavailable: {exc}",
            "findings": [],
        }

    head_hash = _stable_hash(head_spec)
    if baseline_scope:
        source_id = f"openapi_baseline:{baseline_scope}"
    elif env_name == "custom":
        source_id = f"openapi_baseline:custom:{_stable_hash({'target_url': target_url.rstrip('/')})}"
    else:
        source_id = f"openapi_baseline:{env_name}"
    with Session(engine) as session:
        baseline = session.exec(
            select(SpecAndCode).where(
                SpecAndCode.source_type == "openapi_baseline",
                SpecAndCode.source_id == source_id,
            )
        ).first()
        if baseline is None:
            seeded = SpecAndCode(
                source_type="openapi_baseline",
                source_id=source_id,
                content_hash=head_hash,
                metadata_json=json.dumps({"spec": head_spec, "source": source}),
            )
            session.add(seeded)
            session.commit()
            return {
                "status": "ok",
                "reason_code": "BASELINE_SEEDED",
                "reason": f"OpenAPI baseline seeded for environment '{env_name}'.",
                "baseline_hash": head_hash,
                "head_hash": head_hash,
                "findings": [],
            }

        payload = json.loads(baseline.metadata_json or "{}")
        base_spec = payload.get("spec") or {}
        findings = find_breaking_changes(base_spec, head_spec)
        status = "blocked" if findings else "ok"
        reason_code = "BREAKING_CHANGES_DETECTED" if findings else "NO_BREAKING_CHANGES"
        reason = "Breaking OpenAPI changes detected." if findings else "No breaking OpenAPI changes detected."
        return {
            "status": status,
            "reason_code": reason_code,
            "reason": reason,
            "baseline_hash": baseline.content_hash,
            "head_hash": head_hash,
            "findings": findings,
        }
