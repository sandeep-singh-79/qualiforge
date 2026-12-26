"""Fail-fast environment and auth persona preflight checks."""
from __future__ import annotations

from typing import Any

import httpx

from packages.core.tdm import get_auth_persona_pool


_PERSONA_ALIASES = {
    "standard_user": "attendee",
    "standard-user": "attendee",
    "qa_user": "attendee",
    "qa-user": "attendee",
    "qa_admin": "admin",
    "qa-admin": "admin",
    "vip_user": "admin",
    "vip-user": "admin",
}


def _resolve_persona(role: str) -> str:
    key = (role or "").strip().lower()
    return _PERSONA_ALIASES.get(key, key or "attendee")


def _persona_check(auth_persona: str) -> dict[str, Any]:
    persona = _resolve_persona(auth_persona)
    pool = {str(p.get("role", "")).lower(): p for p in get_auth_persona_pool()}
    match = pool.get(persona)
    if not match:
        return {
            "ok": False,
            "persona": auth_persona,
            "resolved_persona": persona,
            "reason_code": "AUTH_PERSONA_UNKNOWN",
            "reason": f"Auth persona '{auth_persona}' is not configured in persona pool.",
        }
    token_ready = bool(match.get("token_ready"))
    if not token_ready:
        return {
            "ok": False,
            "persona": auth_persona,
            "resolved_persona": persona,
            "reason_code": "AUTH_PERSONA_INVALID",
            "reason": f"Auth persona '{auth_persona}' does not have a valid token/session.",
        }
    return {"ok": True, "persona": auth_persona, "resolved_persona": persona}


async def run_preflight_canary(
    *,
    target_url: str,
    env_name: str,
    health_path: str = "/health",
    auth_persona: str = "standard_user",
    fallback_app: Any | None = None,
) -> dict[str, Any]:
    path = health_path if health_path.startswith("/") else f"/{health_path}"
    health_url = f"{target_url.rstrip('/')}{path}"
    health_result: dict[str, Any]
    if fallback_app is not None and target_url.rstrip("/") == "http://localhost:8100":
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=fallback_app),
            base_url="http://localhost:8100",
            timeout=5.0,
            trust_env=False,
        ) as client:
            resp = await client.get(path)
        health_ok = resp.status_code < 400
        health_result = {
            "ok": health_ok,
            "mode": "in-process-sandbox",
            "url": health_url,
            "status_code": resp.status_code,
        }
    else:
        try:
            async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
                resp = await client.get(health_url)
            health_ok = resp.status_code < 400
            health_result = {
                "ok": health_ok,
                "mode": "live",
                "url": health_url,
                "status_code": resp.status_code,
            }
        except httpx.HTTPError as exc:
            health_result = {
                "ok": False,
                "mode": "live",
                "url": health_url,
                "error": str(exc),
                "reason_code": "HEALTH_CHECK_UNREACHABLE",
            }
            health_ok = False

    persona_result = _persona_check(auth_persona)

    if not health_ok:
        return {
            "status": "blocked",
            "reason_code": health_result.get("reason_code", "HEALTH_CHECK_FAILED"),
            "reason": f"Environment health check failed for '{env_name}'.",
            "health": health_result,
            "auth": persona_result,
        }
    if not persona_result["ok"]:
        return {
            "status": "blocked",
            "reason_code": persona_result["reason_code"],
            "reason": persona_result["reason"],
            "health": health_result,
            "auth": persona_result,
        }
    return {
        "status": "ok",
        "reason_code": "OK",
        "reason": "Preflight checks passed.",
        "health": health_result,
        "auth": persona_result,
    }
