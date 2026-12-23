"""OpenAPI / Swagger spec connector for reading and analyzing API contracts before test generation."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import httpx
import yaml
from pydantic import BaseModel, Field

from packages.core.safety import validate_target_url


class OpenAPIOperation(BaseModel):
    operation_id: str
    method: str
    path: str
    summary: str = ""
    requires_auth: bool = False
    request_schema_fields: list[str] = Field(default_factory=list)
    response_codes: list[str] = Field(default_factory=list)


class OpenAPISpecSummary(BaseModel):
    title: str
    version: str
    content_hash: str
    operations: list[OpenAPIOperation] = Field(default_factory=list)


def _resolve_schema_fields(spec: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    if "$ref" in schema:
        ref_name = schema["$ref"].split("/")[-1]
        schema = spec.get("components", {}).get("schemas", {}).get(ref_name, {})
    return sorted(schema.get("properties", {}).keys())


def parse_openapi_spec(raw_spec: dict[str, Any]) -> OpenAPISpecSummary:
    """Parse OpenAPI 3.x / Swagger 2.0 dict into typed operations & field contracts."""
    info = raw_spec.get("info", {})
    content_hash = hashlib.sha256(json.dumps(raw_spec, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    operations: list[OpenAPIOperation] = []

    for path_str, path_item in raw_spec.get("paths", {}).items():
        if not isinstance(path_item, dict):
            continue
        for method, op in path_item.items():
            if method.lower() not in {"get", "post", "put", "patch", "delete"} or not isinstance(op, dict):
                continue
            req_fields: list[str] = []
            req_body = op.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema", {})
            if req_body:
                req_fields = _resolve_schema_fields(raw_spec, req_body)
            params = op.get("parameters", [])
            has_auth_header = any(p.get("name", "").lower() == "authorization" for p in params if isinstance(p, dict))
            operations.append(
                OpenAPIOperation(
                    operation_id=op.get("operationId", f"{method.upper()} {path_str}"),
                    method=method.upper(),
                    path=path_str,
                    summary=op.get("summary", ""),
                    requires_auth=bool(op.get("security") or has_auth_header),
                    request_schema_fields=req_fields,
                    response_codes=sorted(str(k) for k in op.get("responses", {}).keys()),
                )
            )

    return OpenAPISpecSummary(
        title=str(info.get("title", "API")),
        version=str(info.get("version", "0.0.0")),
        content_hash=content_hash,
        operations=operations,
    )


async def load_openapi_from_url(spec_url: str) -> OpenAPISpecSummary:
    """Fetch OpenAPI JSON/YAML from an allowlisted URL and parse it."""
    validate_target_url(spec_url)
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(spec_url)
        resp.raise_for_status()
        raw = yaml.safe_load(resp.text)
    return parse_openapi_spec(raw)


def load_openapi_from_file(path: Path) -> OpenAPISpecSummary:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return parse_openapi_spec(raw)
