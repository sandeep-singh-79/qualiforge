from __future__ import annotations

import os

import httpx
import pytest


def require_ui_runtime(*, require_api: bool = True) -> None:
    try:
        ui_up = httpx.get("http://127.0.0.1:3000/", timeout=2.0, trust_env=False).status_code == 200
        api_up = True
        if require_api:
            api_up = httpx.get("http://127.0.0.1:8000/api/health", timeout=2.0, trust_env=False).status_code == 200
    except httpx.HTTPError:
        ui_up = False
        api_up = False if require_api else True

    if ui_up and api_up:
        return

    message = "UI (:3000) or API (:8000) not running" if require_api else "Next.js UI not running on :3000"
    strict_runtime = os.getenv("CI", "").lower() == "true" or os.getenv("QA_REQUIRE_PLAYWRIGHT") == "1"
    if strict_runtime:
        pytest.fail(message)
    pytest.skip(message)
