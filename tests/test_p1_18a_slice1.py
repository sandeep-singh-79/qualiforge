"""Tests for 18A Slice 1: Multi-Story Regression Campaigns CRUD & Run Execution."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import create_api_app


def test_campaign_crud_and_multi_story_run(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    # Validation + RBAC
    assert (
        client.post(
            "/api/campaigns",
            json={"name": "Sprint 12", "story_keys": ["SHOP-101"]},
            headers={"X-Actor-Role": "viewer"},
        ).status_code
        == 403
    )
    assert client.post("/api/campaigns", json={"name": "", "story_keys": ["SHOP-101"]}).status_code == 400
    assert client.post("/api/campaigns", json={"name": "Bad", "campaign_type": "bogus", "story_keys": ["SHOP-101"]}).status_code == 400
    assert client.post("/api/campaigns", json={"name": "Bad", "risk_scope": "bogus", "story_keys": ["SHOP-101"]}).status_code == 400

    # Create sprint_end campaign with ready + ambiguous stories (EH-102)
    created = client.post(
        "/api/campaigns",
        json={
            "name": "Sprint 24 Regression",
            "campaign_type": "sprint_end",
            "story_keys": ["SHOP-101", "EH-102"],
            "risk_scope": "P0+P1",
            "env_name": "local-sandbox",
            "owner": "qa-lead",
        },
    )
    assert created.status_code == 200
    camp_id = created.json()["id"]

    # Run campaign -> EH-102 blocked_invest, SHOP-101 executes, verdict conditional
    run1 = client.post(f"/api/campaigns/{camp_id}/run", json={})
    assert run1.status_code == 200
    r1 = run1.json()
    assert r1["verdict"] == "conditional"
    assert r1["summary"]["total_stories"] == 2
    assert r1["summary"]["blocked_invest"] == 1
    assert r1["summary"]["total_tests"] >= 1
    assert r1["summary"]["trend_delta_pct"] == 0.0

    # Second run computes trend_delta_pct against run1
    run2 = client.post(f"/api/campaigns/{camp_id}/run", json={})
    assert run2.status_code == 200
    assert "trend_delta_pct" in run2.json()["summary"]

    # List campaigns & runs
    camps = client.get("/api/campaigns").json()
    assert len(camps) == 1
    assert camps[0]["latest_run"]["id"] == run2.json()["id"]
    runs = client.get(f"/api/campaigns/{camp_id}/runs").json()
    assert len(runs) == 2
