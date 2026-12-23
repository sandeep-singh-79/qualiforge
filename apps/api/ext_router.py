"""Public Extension API (/api/v1/ext/...) & HMAC-signed outbound webhook retry queue."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
from typing import Any, Callable
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
import httpx
from pydantic import BaseModel

from packages.core.rbac import require_permission
from packages.core.safety import TargetNotAllowedError, validate_target_url


class ExtensionConnectorRequest(BaseModel):
    name: str
    kind: str  # issue_tracker | test_management | tdm_seed | pre_sync_gate
    webhook_url: str


class OutboundWebhookRequest(BaseModel):
    event_type: str  # run.completed | invest.blocked | defect.approved | release.checked | *
    target_url: str
    signing_secret: str


class WebhookDispatchRequest(BaseModel):
    event_type: str
    payload: dict[str, Any] = {}
    max_attempts: int = 3


def sign_webhook_payload(secret: str, payload: dict) -> str:
    body = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


async def _default_webhook_sender(target_url: str, headers: dict[str, str], body: dict[str, Any]) -> int:
    async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
        resp = await client.post(target_url, headers=headers, json=body)
        return resp.status_code


def _validate_webhook_url(url: str) -> None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"https", "http"} or not host:
        raise HTTPException(status_code=400, detail=f"Webhook target_url '{url}' is not permitted")
    if parsed.scheme == "http" and host not in {"localhost", "127.0.0.1", "::1"}:
        raise HTTPException(status_code=400, detail=f"Webhook target_url '{url}' must use HTTPS for non-local hosts")
    try:
        ip = ipaddress.ip_address(host)
        if not ip.is_loopback and (ip.is_link_local or ip.is_private or ip.is_multicast or ip.is_reserved or ip.is_unspecified):
            raise HTTPException(status_code=400, detail=f"Webhook target_url '{url}' IP is not permitted")
    except ValueError:
        pass


def create_extension_router(
    webhook_sender: Callable[..., Any] | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/ext", tags=["extensions"])
    connectors: list[dict] = []
    webhooks: list[dict] = []
    deliveries: list[dict] = []
    sender = webhook_sender or _default_webhook_sender

    @router.post("/connectors", dependencies=[Depends(require_permission("manage_admin"))])
    def register_connector(req: ExtensionConnectorRequest) -> dict:
        entry = {"id": f"ext-{uuid4().hex[:8]}", **req.model_dump()}
        connectors.append(entry)
        return entry

    @router.post("/webhooks", dependencies=[Depends(require_permission("manage_admin"))])
    def register_webhook(req: OutboundWebhookRequest) -> dict:
        _validate_webhook_url(req.target_url)
        entry = {
            "id": f"wh-{uuid4().hex[:8]}",
            "event_type": req.event_type,
            "target_url": req.target_url,
            "secret_configured": bool(req.signing_secret),
            "_secret": req.signing_secret,
        }
        webhooks.append(entry)
        return {k: v for k, v in entry.items() if k != "_secret"}

    @router.post("/webhooks/dispatch", dependencies=[Depends(require_permission("manage_admin"))])
    async def dispatch_webhooks(req: WebhookDispatchRequest) -> dict:
        matched = [w for w in webhooks if w["event_type"] in {req.event_type, "*"}]
        results: list[dict] = []
        max_attempts = max(1, min(req.max_attempts, 5))
        for wh in matched:
            sig = sign_webhook_payload(wh["_secret"], req.payload)
            headers = {
                "Content-Type": "application/json",
                "X-QA-Event": req.event_type,
                "X-QA-Signature": f"sha256={sig}",
            }
            attempts = 0
            last_error = ""
            status = "dead_letter"
            status_code: int | None = None
            for _ in range(max_attempts):
                attempts += 1
                try:
                    code = await sender(wh["target_url"], headers, req.payload)
                    status_code = int(code)
                    if status_code < 400:
                        status = "delivered"
                        last_error = ""
                        break
                    last_error = f"HTTP {status_code}"
                except Exception as exc:  # noqa: BLE001
                    last_error = str(exc)
            record = {
                "delivery_id": f"del-{uuid4().hex[:8]}",
                "webhook_id": wh["id"],
                "event_type": req.event_type,
                "target_url": wh["target_url"],
                "attempts": attempts,
                "status": status,
                "status_code": status_code,
                "signature": sig,
                "last_error": last_error or None,
            }
            deliveries.append(record)
            results.append(record)
        return {"dispatched": len(results), "deliveries": results}

    @router.get("/webhooks/deliveries", dependencies=[Depends(require_permission("read"))])
    def list_deliveries() -> list[dict]:
        return list(deliveries)

    @router.get("/events", dependencies=[Depends(require_permission("read"))])
    def list_extensions() -> dict:
        sanitized_wh = [{k: v for k, v in w.items() if k != "_secret"} for w in webhooks]
        return {"connectors": connectors, "webhooks": sanitized_wh, "deliveries_count": len(deliveries)}

    return router
