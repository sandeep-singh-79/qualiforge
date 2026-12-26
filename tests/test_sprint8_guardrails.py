"""Sprint 8 guardrails: preflight/env block, OpenAPI diff gate, shadow replay, and TDM lease locking."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlmodel import Session, select

from apps.api.main import create_api_app
from packages.core.db import get_engine
from packages.core.models import SpecAndCode
from packages.core.openapi_diff import run_openapi_breaking_gate
from packages.core.tdm_leases import checkout_tdm_lease


def _create_campaign(client: TestClient) -> str:
    created = client.post(
        "/api/campaigns",
        json={"name": "Sprint 8 Campaign", "story_keys": ["SHOP-101"], "env_name": "local-sandbox"},
    )
    assert created.status_code == 200
    return created.json()["id"]


def test_pipeline_preflight_blocks_invalid_auth_persona(tmp_path: Path) -> None:
    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)

    env_resp = client.post(
        "/api/settings/environments",
        json={
            "name": "bad-auth",
            "base_url": "http://localhost:8100",
            "auth_persona": "unauthenticated",
            "health_path": "/health",
            "is_default": False,
            "is_prod": False,
        },
        headers={"X-Role": "admin"},
    )
    assert env_resp.status_code == 200

    run = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "env_name": "bad-auth"},
        headers={"X-Role": "admin"},
    )
    assert run.status_code == 200
    data = run.json()
    assert data["status"] == "ENV_BLOCKED"
    assert data["preflight"]["reason_code"] == "AUTH_PERSONA_INVALID"


def test_openapi_breaking_diff_gate_blocks_removed_paths(tmp_path: Path) -> None:
    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)
    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")

    first = client.get("/api/specs/openapi/diff-gate", params={"env_name": "local-sandbox"})
    assert first.status_code == 200
    assert first.json()["status"] in {"ok", "skipped"}

    with Session(engine) as session:
        row = session.exec(
            select(SpecAndCode).where(
                SpecAndCode.source_type == "openapi_baseline",
                SpecAndCode.source_id == "openapi_baseline:local-sandbox",
            )
        ).first()
        assert row is not None
        payload = json.loads(row.metadata_json)
        payload["spec"]["paths"]["/api/nonexistent/breaking"] = {
            "get": {"responses": {"200": {"description": "ok"}}}
        }
        row.metadata_json = json.dumps(payload)
        session.add(row)
        session.commit()

    second = client.get("/api/specs/openapi/diff-gate", params={"env_name": "local-sandbox"})
    assert second.status_code == 200
    blocked = second.json()
    assert blocked["status"] == "blocked"
    assert blocked["reason_code"] == "BREAKING_CHANGES_DETECTED"
    assert any(item["kind"] == "removed_path" for item in blocked["findings"])


def test_shadow_mode_blocks_mutating_methods_and_reports_diffs(tmp_path: Path) -> None:
    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)
    campaign_id = _create_campaign(client)

    run = client.post(
        f"/api/campaigns/{campaign_id}/run",
        json={
            "mode": "shadow",
            "shadow_requests": [
                {"method": "POST", "path": "/api/orders", "expected_status": 201, "observed_status": 200},
                {"method": "GET", "path": "/api/health", "expected_status": 200, "observed_status": 503},
            ],
        },
    )
    assert run.status_code == 200
    summary = run.json()["summary"]
    assert summary["gate_status"] == "SHADOW_DIFF"
    diffs = summary["shadow"]["diffs"]
    assert any(d["classification"] == "MUTATION_BLOCKED" for d in diffs)
    assert any(d["classification"] == "STATUS_DIFF" for d in diffs)
    assert summary["failed_tests"] <= summary["total_tests"]

    bad_shape = client.post(
        f"/api/campaigns/{campaign_id}/run",
        json={"mode": "shadow", "shadow_requests": ["bad-entry"]},
    )
    assert bad_shape.status_code == 400

    bad_numeric = client.post(
        f"/api/campaigns/{campaign_id}/run",
        json={"mode": "shadow", "shadow_requests": [{"method": "GET", "path": "/api/health", "expected_status": "abc"}]},
    )
    assert bad_numeric.status_code == 400


def test_campaign_run_blocks_when_tdm_lease_is_busy_and_force_release_works(tmp_path: Path) -> None:
    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)
    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    campaign_id = _create_campaign(client)

    lease = checkout_tdm_lease(engine, "env:local-sandbox", "other-run", ttl_seconds=900)
    assert lease["acquired"] is True

    blocked = client.post(f"/api/campaigns/{campaign_id}/run", json={})
    assert blocked.status_code == 200
    blocked_data = blocked.json()
    assert blocked_data["summary"]["gate_status"] == "ENV_BLOCKED"
    assert "TDM lease busy" in blocked_data["summary"]["reason"]

    release = client.post(
        "/api/tdm/leases/env:local-sandbox/release",
        json={"owner_run_id": "manual-release", "cleanup_status": "cleaned"},
        headers={"X-Role": "admin"},
    )
    assert release.status_code == 200
    assert release.json()["released"] is True


@pytest.mark.asyncio
async def test_openapi_baseline_isolated_for_custom_targets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    create_api_app(root_dir=tmp_path)
    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")

    async def fake_loader(target_url: str, fallback_app=None):  # type: ignore[no-untyped-def]
        return (
            {
                "openapi": "3.1.0",
                "info": {"title": "Mock", "version": "1.0"},
                "paths": {"/health": {"get": {"responses": {"200": {"description": "ok"}}}}},
            },
            target_url,
        )

    monkeypatch.setattr("packages.core.openapi_diff._load_openapi_head_spec", fake_loader)
    a = await run_openapi_breaking_gate(engine, env_name="custom", target_url="http://localhost:8100")
    b = await run_openapi_breaking_gate(engine, env_name="custom", target_url="http://127.0.0.1:8100")
    assert a["status"] == "ok"
    assert b["status"] == "ok"

    with Session(engine) as session:
        rows = session.exec(
            select(SpecAndCode).where(SpecAndCode.source_type == "openapi_baseline")
        ).all()
    custom_rows = [r for r in rows if r.source_id.startswith("openapi_baseline:custom:")]
    assert len(custom_rows) == 2
