"""Tests for P2 Wave 1: DLP Redaction, Artifact Retention TTL, Security Fuzz Depth & HAR-to-k6."""
from __future__ import annotations

import os
from pathlib import Path
import time

from fastapi.testclient import TestClient
import pytest

from apps.api.main import _load_sandbox_app, create_api_app
from packages.core.retention import enforce_artifact_retention
from packages.core.safety import get_dlp_profile, redact_dlp
from packages.nfr.security_worker import _sanitize_openapi_paths, run_security_scan


def test_dlp_redaction_and_artifact_retention_ttl(tmp_path: Path) -> None:
    raw = "User alice@example.com SSN 123-45-6789 card 4111-1111-1111-1111 Bearer sk-secret-123"
    redacted = redact_dlp(raw)
    assert "alice@example.com" not in redacted
    assert "123-45-6789" not in redacted
    assert "4111-1111-1111-1111" not in redacted
    assert "sk-secret-123" not in redacted

    art_root = tmp_path / "artifacts"
    old_dir = art_root / "run-old"
    new_dir = art_root / "run-new"
    old_dir.mkdir(parents=True)
    new_dir.mkdir(parents=True)
    (old_dir / "trace.log").write_text("old-bytes", encoding="utf-8")
    (new_dir / "trace.log").write_text("new-bytes", encoding="utf-8")
    old_ts = time.time() - (45 * 86400)
    os.utime(old_dir, (old_ts, old_ts))

    res = enforce_artifact_retention(art_root, ttl_days=30)
    assert res["deleted_dirs"] == ["run-old"]
    assert res["reclaimed_bytes"] >= len("old-bytes")
    assert not old_dir.exists()
    assert new_dir.exists()

    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    assert client.post("/api/admin/retention/enforce", json={"ttl_days": 30}, headers={"X-Actor-Role": "viewer"}).status_code == 403
    assert client.post("/api/admin/retention/enforce", json={"ttl_days": -5}, headers={"X-Actor-Role": "admin"}).status_code == 400
    assert client.post("/api/admin/retention/enforce", json={"ttl_days": "bad"}, headers={"X-Actor-Role": "admin"}).status_code == 400
    ok = client.post("/api/admin/retention/enforce", json={"ttl_days": 30}, headers={"X-Actor-Role": "admin"})
    assert ok.status_code == 200

    # Runtime DLP redaction wired into postmortem endpoint
    pm = client.post(
        "/api/closed-loop/postmortem",
        json={
            "jira_key": "SHOP-101",
            "bug_summary": "Crash for alice@example.com SSN 123-45-6789",
            "error_signature": "Bearer sk-secret-99",
            "telemetry_source": "sentry",
        },
    )
    assert pm.status_code == 200
    import json

    pm_text = json.dumps(pm.json())
    assert "alice@example.com" not in pm_text
    assert "123-45-6789" not in pm_text


@pytest.mark.asyncio
async def test_security_fuzz_depth_and_har_to_k6(tmp_path: Path) -> None:
    sec = await run_security_scan("http://localhost:8100", fallback_app=_load_sandbox_app())
    ids = {f.finding_id for f in sec.findings}
    fuzz2 = next(f for f in sec.findings if f.finding_id == "SEC-FUZZ-02")
    assert "probed=" in fuzz2.evidence and "probed=1," not in fuzz2.evidence

    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    bad = client.post("/api/nfr/performance/har-to-k6", json={"target_url": "https://evil.example.com", "har": {}})
    assert bad.status_code == 400

    har = {
        "log": {
            "entries": [
                {"request": {"method": "GET", "url": "http://localhost:8100/health"}},
                {"request": {"method": "POST", "url": 'http://localhost:8100/api/cart/items?q=${inject}"`test'}},
            ]
        }
    }
    res = client.post("/api/nfr/performance/har-to-k6", json={"target_url": "http://localhost:8100", "har": har, "p95_budget_ms": 300})
    assert res.status_code == 200
    body = res.json()
    assert Path(body["k6_script_path"]).exists()
    assert "p(95)<300" in body["k6_script_content"]
    assert "BASE_URL + \"/api/cart/items?q=${inject}\\\"`test\"" in body["k6_script_content"]


def test_openapi_path_sanitization_blocks_absolute_urls() -> None:
    sanitized = _sanitize_openapi_paths(
        {
            "/safe/path": {"get": {}, "post": {}},
            "http://169.254.169.254/latest/meta-data": {"get": {}},
            "//evil.example.com/path": {"post": {}},
            "not/relative": {"get": {}},
        }
    )
    assert "/safe/path" in sanitized
    assert "http://169.254.169.254/latest/meta-data" not in sanitized
    assert "//evil.example.com/path" not in sanitized
    assert "not/relative" not in sanitized


def test_hardening_status_and_profile_controls(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("apps.api.main.sqlcipher_runtime_available", lambda: False)
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    baseline = client.get("/api/settings/hardening")
    assert baseline.status_code == 200
    status = baseline.json()
    assert status["config"]["dlp_profile"] == "basic"
    assert status["config"]["retention_ttl_days"] == 30

    forbidden = client.put(
        "/api/settings/hardening",
        json={"sqlcipher_profile_enabled": True, "dlp_profile": "basic", "retention_ttl_days": 45},
        headers={"X-Actor-Role": "viewer"},
    )
    assert forbidden.status_code == 403

    updated = client.put(
        "/api/settings/hardening",
        json={"sqlcipher_profile_enabled": False, "dlp_profile": "basic", "retention_ttl_days": 45},
        headers={"X-Actor-Role": "admin"},
    )
    assert updated.status_code == 200
    assert updated.json()["config"]["retention_ttl_days"] == 45
    assert get_dlp_profile() == "basic"

    sqlcipher_blocked = client.put(
        "/api/settings/hardening",
        json={"sqlcipher_profile_enabled": True, "dlp_profile": "basic", "retention_ttl_days": 45},
        headers={"X-Actor-Role": "admin"},
    )
    assert sqlcipher_blocked.status_code == 400
    assert "SQLCipher profile requires pysqlcipher3 runtime." in sqlcipher_blocked.json()["detail"]

    if not status["presidio_runtime_available"]:
        presidio_reject = client.put(
            "/api/settings/hardening",
            json={"dlp_profile": "presidio"},
            headers={"X-Actor-Role": "admin"},
        )
        assert presidio_reject.status_code == 400


def test_sqlcipher_active_reflects_runtime_engine_state(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("apps.api.main.sqlcipher_runtime_available", lambda: True)
    monkeypatch.setenv("SQLCIPHER_KEY", "test-key")
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    res = client.put(
        "/api/settings/hardening",
        json={"sqlcipher_profile_enabled": True, "dlp_profile": "basic", "retention_ttl_days": 30},
        headers={"X-Actor-Role": "admin"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["config"]["sqlcipher_profile_enabled"] is True
    assert body["sqlcipher_profile_active"] is False
