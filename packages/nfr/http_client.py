"""Shared HTTP client helper for NFR workers (live HTTP with in-process sandbox fallback)."""
from __future__ import annotations

from typing import Any
import httpx


async def open_target_client(target_url: str, fallback_app: Any | None = None) -> tuple[httpx.AsyncClient, bool]:
    """Return an AsyncClient for target_url; uses ASGI transport if localhost:8100 isn't externally bound."""
    base = target_url.rstrip("/")
    if fallback_app is not None and base == "http://localhost:8100":
        try:
            async with httpx.AsyncClient(timeout=2.0, trust_env=False) as probe:
                await probe.get(f"{base}/health")
            return httpx.AsyncClient(base_url=base, timeout=5.0, trust_env=False), False
        except httpx.HTTPError:
            return httpx.AsyncClient(transport=httpx.ASGITransport(app=fallback_app), base_url=base), True
    return httpx.AsyncClient(base_url=base, timeout=5.0, trust_env=False), False
