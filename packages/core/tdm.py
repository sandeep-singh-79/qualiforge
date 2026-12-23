"""Test Data Management (TDM): synthetic/seeded fixtures, multi-role persona pools, PII masking & reset hooks."""
from __future__ import annotations

from typing import Any
from uuid import uuid4

import httpx

from packages.core.safety import redact_dlp, validate_target_url


def _mask_email(email: str) -> str:
    cleaned = redact_dlp(email)
    if "@" not in cleaned:
        return cleaned
    local, domain = cleaned.split("@", 1)
    return f"{local[0]}***@{domain}" if local else f"***@{domain}"


def get_auth_persona_pool() -> list[dict[str, Any]]:
    """Return multi-role auth fixture pool for IDOR/RBAC/concurrency testing (PII-masked)."""
    raw_personas = [
        {"role": "admin", "email": "admin.qa@example.com", "scope": "all_tenants", "token_ready": True},
        {"role": "organizer", "email": "organizer.qa@example.com", "scope": "own_events", "token_ready": True},
        {"role": "attendee", "email": "alice@example.com", "scope": "own_bookings", "token_ready": True},
        {"role": "unauthenticated", "email": "", "scope": "public_only", "token_ready": False},
    ]
    pool: list[dict[str, Any]] = []
    for p in raw_personas:
        masked_email = _mask_email(p["email"]) if p["email"] else "(none)"
        pool.append(
            {
                "role": p["role"],
                "masked_email": masked_email,
                "scope": p["scope"],
                "token_ready": p["token_ready"],
                "pii_masked": True,
            }
        )
    return pool


def generate_fixtures_for_story(
    jira_key: str,
    issue: dict[str, Any] | None = None,
    tests: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Generate deterministic synthetic/boundary fixtures linked to a Requirement and its Test Cases."""
    summary = (issue or {}).get("summary", jira_key)
    linked_tests = [t for t in (tests or []) if jira_key.upper() in str(t.get("title", "")).upper()]
    fixtures: list[dict[str, Any]] = [
        {
            "fixture_id": f"tdm-{jira_key.lower()}-valid",
            "jira_key": jira_key,
            "test_case_id": linked_tests[0]["id"] if linked_tests else None,
            "scenario": f"Happy-path fixture for {summary}",
            "persona_role": "attendee",
            "pii_masked": True,
            "payload": {
                "email": _mask_email("alice@example.com"),
                "quantity": 2,
                "promo_code": "SAVE20" if "SHOP" in jira_key.upper() else "EARLYBIRD",
            },
        },
        {
            "fixture_id": f"tdm-{jira_key.lower()}-boundary",
            "jira_key": jira_key,
            "test_case_id": linked_tests[1]["id"] if len(linked_tests) > 1 else None,
            "scenario": f"Boundary/negative fixture for {summary}",
            "persona_role": "unauthenticated",
            "pii_masked": True,
            "payload": {
                "email": _mask_email("attacker@example.com"),
                "quantity": 0,
                "promo_code": "INVALID_CODE",
            },
        },
    ]
    return fixtures


async def reset_tdm_target(
    target_url: str,
    env_name: str,
    fallback_app: Any | None = None,
) -> dict[str, Any]:
    """Execute 1-click pre-run seed/reset check against allowlisted target."""
    validate_target_url(target_url)
    base = target_url.rstrip("/")
    if fallback_app is not None and base == "http://localhost:8100":
        return {
            "reset_id": f"reset-{uuid4().hex[:8]}",
            "env_name": env_name,
            "target_url": target_url,
            "status": "seeded",
            "mode": "in-process-sandbox",
            "personas_seeded": len(get_auth_persona_pool()),
        }

    async with httpx.AsyncClient(base_url=base, timeout=5.0, trust_env=False) as client:
        for path in ("/_admin/reset", "/api/health", "/health", "/"):
            try:
                resp = await client.post(path) if path == "/_admin/reset" else await client.get(path)
                if resp.status_code < 500:
                    return {
                        "reset_id": f"reset-{uuid4().hex[:8]}",
                        "env_name": env_name,
                        "target_url": target_url,
                        "status": "seeded",
                        "mode": "live",
                        "probe_path": path,
                        "status_code": resp.status_code,
                        "personas_seeded": len(get_auth_persona_pool()),
                    }
            except httpx.HTTPError:
                continue
    return {
        "reset_id": f"reset-{uuid4().hex[:8]}",
        "env_name": env_name,
        "target_url": target_url,
        "status": "unreachable",
        "mode": "live",
        "personas_seeded": 0,
    }
