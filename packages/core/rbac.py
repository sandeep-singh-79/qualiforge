"""4-Role RBAC Guardrails (Viewer, QA/SDET, Release Lead, Admin) with OIDC/SSO claims & fail-closed prod mode."""
from __future__ import annotations

import base64
import json
import os
from fastapi import Header, HTTPException, status

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "viewer": {"read"},
    "qa_sdet": {"read", "run_pipeline", "steer", "approve_defect"},
    "release_lead": {"read", "run_pipeline", "steer", "approve_defect", "sign_waiver"},
    "admin": {"read", "run_pipeline", "steer", "approve_defect", "sign_waiver", "manage_admin"},
}


def extract_role_from_oidc_claims(raw_claims: str | None) -> str | None:
    """Parse OIDC/SSO role from JSON or base64-encoded JSON claim header."""
    if not raw_claims or not raw_claims.strip():
        return None
    text = raw_claims.strip()
    data: dict | None = None
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            data = parsed
    except json.JSONDecodeError:
        try:
            padded = text + "=" * (-len(text) % 4)
            decoded = base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8")
            parsed = json.loads(decoded)
            if isinstance(parsed, dict):
                data = parsed
        except Exception:  # noqa: BLE001
            return None
    if not data:
        return None
    if isinstance(data.get("role"), str):
        return data["role"].strip().lower()
    roles = data.get("roles")
    if isinstance(roles, list):
        for candidate in ("admin", "release_lead", "qa_sdet", "viewer"):
            if any(str(r).strip().lower() == candidate for r in roles):
                return candidate
    return None


def require_permission(permission: str):
    """Enforce 4-role RBAC (OIDC claims or X-Actor-Role); fails closed by default."""
    def _checker(
        x_actor_role: str | None = Header(default=None),
        x_oidc_claims: str | None = Header(default=None),
    ) -> str:
        qa_env = os.getenv("QA_ENV", "dev").strip().lower()
        allow_insecure_raw = os.getenv("QA_ALLOW_INSECURE_LOCAL_AUTH")
        if qa_env in {"dev", "local", "test"}:
            insecure_local = True if allow_insecure_raw is None else allow_insecure_raw == "1"
        else:
            insecure_local = allow_insecure_raw == "1"
        fail_closed = not insecure_local
        oidc_role = extract_role_from_oidc_claims(x_oidc_claims)
        if fail_closed and qa_env in {"prod", "production"} and oidc_role is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="OIDC claims are required in production",
            )
        if oidc_role is not None:
            role = oidc_role
        elif x_actor_role is not None:
            role = x_actor_role.strip().lower()
        else:
            if fail_closed:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="OIDC claims or X-Actor-Role header is required",
                )
            role = "admin"

        allowed = ROLE_PERMISSIONS.get(role)
        if not allowed or permission not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{role}' lacks permission '{permission}'",
            )
        return role

    return _checker
