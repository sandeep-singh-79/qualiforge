"""Tests for 18A Slice 2: Fail-Fast Env, Export/Import, Idempotent CI Callback, Verdict Override & TM Sync."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from apps.api.main import create_api_app
from packages.core.db import get_engine
from packages.core.models import SyncOutbox


def test_campaign_slice2_export_import_ci_idempotency_and_override(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    # 1. Fail-fast 404 when campaign references missing environment
    bad_camp = client.post(
        "/api/campaigns",
        json={"name": "Missing Env Camp", "story_keys": ["SHOP-101"], "env_name": "nonexistent-env"},
    ).json()
    assert client.post(f"/api/campaigns/{bad_camp['id']}/run", json={}).status_code == 404

    # 2. Create valid campaign & export manual run package
    camp = client.post(
        "/api/campaigns",
        json={"name": "Release v1.0", "campaign_type": "release_end", "story_keys": ["SHOP-101"], "risk_scope": "P0+P1"},
    ).json()
    camp_id = camp["id"]
    pkg = client.get(f"/api/campaigns/{camp_id}/export")
    assert pkg.status_code == 200
    assert len(pkg.json()["cases"]) >= 1

    # 3. Import manual results -> syncs to TM outbox
    imp = client.post(
        f"/api/campaigns/{camp_id}/import-results",
        json={"results": [{"ac_id": "SHOP-101-AC-1", "status": "passed"}]},
    )
    assert imp.status_code == 200
    assert imp.json()["source"] == "external_import"
    assert imp.json()["verdict"] == "go"

    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    with Session(engine) as session:
        tm_rows = session.exec(select(SyncOutbox).where(SyncOutbox.operation == "campaign_tm_sync")).all()
        assert len(tm_rows) == 1
        assert tm_rows[0].status == "sent"

    # 4. Idempotent CI callback (retry with same idempotency_key returns same run_id)
    assert client.post(f"/api/campaigns/{camp_id}/ci-callback", json={"results": []}).status_code == 400
    ci1 = client.post(
        f"/api/campaigns/{camp_id}/ci-callback",
        json={
            "idempotency_key": "ci:gh-run-777:abc123",
            "results": [{"ac_id": "SHOP-101-AC-1", "status": "failed"}],
            "artifacts": ["artifacts/ci/junit.xml"],
        },
    )
    assert ci1.status_code == 200
    assert ci1.json()["verdict"] == "no-go"
    ci2 = client.post(
        f"/api/campaigns/{camp_id}/ci-callback",
        json={
            "idempotency_key": "ci:gh-run-777:abc123",
            "results": [{"ac_id": "SHOP-101-AC-1", "status": "failed"}],
        },
    )
    assert ci2.status_code == 200
    assert ci2.json()["id"] == ci1.json()["id"]

    # 5. Verdict override requires sign_waiver (qa_sdet -> 403, release_lead -> 200)
    run_id = ci1.json()["id"]
    assert (
        client.post(
            f"/api/campaigns/{camp_id}/runs/{run_id}/override",
            json={"verdict": "conditional", "reason": "Known UI copy issue"},
            headers={"X-Actor-Role": "qa_sdet"},
        ).status_code
        == 403
    )
    ov = client.post(
        f"/api/campaigns/{camp_id}/runs/{run_id}/override",
        json={"verdict": "conditional", "reason": "Known UI copy issue", "actor_id": "rel-lead-1"},
        headers={"X-Actor-Role": "release_lead"},
    )
    assert ov.status_code == 200
    assert ov.json()["verdict"] == "conditional"
    assert ov.json()["override_actor"] == "rel-lead-1"

    # 6. Strict CI callback shape validation & multi-TM provider routing (xray/reportportal)
    assert client.post(f"/api/campaigns/{camp_id}/ci-callback", json={"idempotency_key": "k1", "results": "bad"}).status_code == 400
    assert client.post(f"/api/campaigns/{camp_id}/ci-callback", json={"idempotency_key": "k1", "results": [{"ac_id": "A1"}]}).status_code == 400
    assert client.post(f"/api/campaigns/{camp_id}/import-results", json={"tm_provider": "unknown_tm", "results": [{"ac_id": "A1", "status": "passed"}]}).status_code == 400

    xray_imp = client.post(
        f"/api/campaigns/{camp_id}/import-results",
        json={"tm_provider": "xray", "results": [{"ac_id": "SHOP-101-AC-1", "status": "passed"}]},
    )
    assert xray_imp.status_code == 200
    assert xray_imp.json()["summary"]["tm_provider"] == "xray"
    with Session(engine) as session:
        xray_rows = session.exec(select(SyncOutbox).where(SyncOutbox.target_system == "xray")).all()
        assert len(xray_rows) == 1
        assert xray_rows[0].status == "sent"
