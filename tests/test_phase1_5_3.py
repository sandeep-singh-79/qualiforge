"""Phase 1.5.3 verification: Release Readiness Go/Conditional-Go/No-Go, Story Splitter, RBAC, Extension API."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.ext_router import sign_webhook_payload
from apps.api.main import create_api_app
from packages.agents.story_splitter import propose_story_split


def test_release_readiness_and_rbac_waiver(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    # 1. Clean run -> Release Readiness should be Go
    assert client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "target_url": "http://localhost:8100"},
        headers={"X-Actor-Role": "qa_sdet"},
    ).status_code == 200
    rel = client.get("/api/release/check?version=v1.0").json()
    assert rel["decision"] == "Go"
    assert rel["p0_coverage_pct"] == 100.0
    assert rel["p0_pass_rate"] == 100.0

    # 2. RBAC checks: viewer & qa_sdet cannot sign waivers or change circuit breakers
    waiver_payload = {
        "waiver_id": "w-1",
        "release_version": "v1.0",
        "defect_or_violation_id": "DEF-1",
        "rationale": "Known Safari glitch, hotfix v1.0.1",
        "target_fix_version": "v1.0.1",
        "approved_by": "lead",
    }
    assert client.post("/api/release/waivers", json=waiver_payload, headers={"X-Actor-Role": "qa_sdet"}).status_code == 403
    assert client.post("/api/release/waivers", json=waiver_payload, headers={"X-Actor-Role": "release_lead"}).status_code == 200

    # With a signed waiver and 0 unwaived defects -> Conditional-Go
    rel2 = client.get("/api/release/check?version=v1.0").json()
    assert rel2["decision"] == "Conditional-Go"

    # Viewer cannot approve defects; admin-only circuit breakers blocked for qa_sdet
    assert client.put("/api/settings/circuit-breakers", json={"max_cost_usd_per_run": 1.0}, headers={"X-Actor-Role": "qa_sdet"}).status_code == 403


def test_story_splitting_assistant(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    big_story = {
        "key": "SHOP-999",
        "summary": "Full checkout rewrite",
        "acceptance_criteria": [f"AC {i}" for i in range(1, 8)],
    }
    slices = client.post("/api/stories/split", json=big_story).json()
    assert len(slices) == 3
    assert slices[0]["suggested_key"] == "SHOP-999-PART-1"
    assert propose_story_split({"key": "SMALL", "acceptance_criteria": ["AC 1"]}) == []


def test_public_extension_api_and_hmac(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    res1 = client.post(
        "/api/v1/ext/connectors",
        json={"name": "CustomTracker", "kind": "issue_tracker", "webhook_url": "https://internal.example.com/hook"},
        headers={"X-Actor-Role": "admin"},
    )
    assert res1.status_code == 200

    res2 = client.post(
        "/api/v1/ext/webhooks",
        json={"event_type": "release.checked", "target_url": "https://hooks.slack.com/x", "signing_secret": "sec-123"},
        headers={"X-Actor-Role": "admin"},
    )
    assert res2.status_code == 200
    assert client.get("/api/v1/ext/events", headers={"X-Actor-Role": "admin"}).json()["connectors"][0]["name"] == "CustomTracker"

    sig = sign_webhook_payload("sec-123", {"event": "release.checked", "decision": "Go"})
    assert len(sig) == 64


def test_dashboard_overview_endpoint(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    assert client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "target_url": "http://localhost:8100"},
        headers={"X-Actor-Role": "qa_sdet"},
    ).status_code == 200
    dash = client.get("/api/dashboard?version=v1.0").json()
    assert dash["release"]["decision"] == "Go"
    assert dash["flake_free_pct"] == 100.0
    assert dash["test_types"]["manual"] >= 4
    assert dash["test_types"].get("sql", 0) == 0
    assert dash["test_types"]["api"] >= 3
