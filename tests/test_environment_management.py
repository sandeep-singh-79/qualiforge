"""Pre-2.1 Environment Management tests: CRUD, allowlist, default invariant, RBAC, steering, and drift guard."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlmodel import Session, select

from apps.api.main import create_api_app
from packages.core.db import get_engine, init_db
from packages.core.environments import ensure_default_environment
from packages.core.models import EnvironmentRow


def test_environment_crud_and_allowlist(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    # Default local-sandbox environment is seeded
    res = client.get("/api/settings/environments")
    assert res.status_code == 200
    envs = res.json()
    assert any(e["name"] == "local-sandbox" and e["is_default"] is True for e in envs)

    # Non-allowlisted URL is rejected
    bad = client.post(
        "/api/settings/environments",
        json={"name": "prod-bad", "base_url": "https://evil.example.com"},
        headers={"X-Actor-Role": "admin"},
    )
    assert bad.status_code == 400
    assert "allowlist" in bad.json()["detail"].lower()
    bad_staging_shape = client.post(
        "/api/settings/environments",
        json={"name": "looks-staging", "base_url": "https://api.staging.attacker.com"},
        headers={"X-Actor-Role": "admin"},
    )
    assert bad_staging_shape.status_code == 400

    # Allowlisted staging environment succeeds
    good = client.post(
        "/api/settings/environments",
        json={
            "name": "staging-app",
            "base_url": "https://app.staging.company.internal",
            "openapi_url": "https://app.staging.company.internal/openapi.json",
            "feature_flags": {"new_checkout": True, "beta_banner": False},
            "auth_persona": "qa_admin",
            "health_path": "/healthz",
        },
        headers={"X-Actor-Role": "admin"},
    )
    assert good.status_code == 200
    assert good.json()["saved"] is True
    assert any(e["name"] == "staging-app" for e in good.json()["environments"])

    # Cannot delete active default environment
    del_default = client.delete("/api/settings/environments/local-sandbox", headers={"X-Actor-Role": "admin"})
    assert del_default.status_code == 400

    # Switch default to staging-app, then local-sandbox can be deleted
    sw = client.post("/api/settings/environments/staging-app/default", headers={"X-Actor-Role": "admin"})
    assert sw.status_code == 200
    assert sw.json()["default"] == "staging-app"

    del_staging = client.delete("/api/settings/environments/staging-app", headers={"X-Actor-Role": "admin"})
    assert del_staging.status_code == 400

    del_old = client.delete("/api/settings/environments/local-sandbox", headers={"X-Actor-Role": "admin"})
    assert del_old.status_code == 200
    assert not any(e["name"] == "local-sandbox" for e in del_old.json()["environments"])


def test_default_invariant_repairs_missing_default(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'env.db'}")
    init_db(engine)
    with Session(engine) as session:
        session.add(EnvironmentRow(name="staging-only", base_url="https://app.staging.internal", is_default=False))
        session.commit()

    ensure_default_environment(engine)
    with Session(engine) as session:
        rows = session.exec(select(EnvironmentRow)).all()
        assert any(r.is_default for r in rows)


def test_environment_health_drift_guard_and_steering(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    health = client.post("/api/settings/environments/local-sandbox/health")
    assert health.status_code == 200
    assert health.json()["ok"] is True
    assert health.json()["mode"] in {"live", "in-process-sandbox"}

    client.post(
        "/api/settings/environments",
        json={
            "name": "local-promo",
            "base_url": "http://localhost:8100",
            "feature_flags": {"promo_codes": True, "vip_tier": True},
            "auth_persona": "vip_user",
        },
        headers={"X-Actor-Role": "admin"},
    )

    # Mismatched target_url + env_name is rejected (prevents env identity drift)
    drift = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "env_name": "local-promo", "target_url": "http://localhost:9999"},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert drift.status_code == 400
    assert "does not match" in drift.json()["detail"]

    run_res = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "env_name": "local-promo", "mode": "hitl"},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert run_res.status_code == 200
    body = run_res.json()
    assert body["env_name"] == "local-promo"
    assert body["feature_flags"] == {"promo_codes": True, "vip_tier": True}

    # Steering preserves env_name and feature_flags
    steer_res = client.post(
        f"/api/pipeline/{body['run_id']}/steer",
        json={
            "event_id": "steer-env-1",
            "run_id": body["run_id"],
            "checkpoint": "risk_test_plan",
            "actor_id": "qa-1",
            "edge_case_prompts": ["Negative qty returns 422"],
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert steer_res.status_code == 200
    steered_body = steer_res.json()
    assert steered_body["env_name"] == "local-promo"
    assert steered_body["feature_flags"] == {"promo_codes": True, "vip_tier": True}

    trace = client.get("/api/traceability").json()
    assert len(trace["runs"]) > 0
    assert trace["runs"][0]["env_name"] == "local-promo"
    assert json.loads(trace["runs"][0]["feature_flags_json"]) == {"promo_codes": True, "vip_tier": True}


def test_environment_mutations_require_admin_in_prod(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("QA_ENV", "prod")
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    assert client.post("/api/settings/environments", json={"name": "s", "base_url": "http://localhost:8100"}).status_code == 401
    assert client.post("/api/settings/environments/local-sandbox/default").status_code == 401
    assert client.delete("/api/settings/environments/local-sandbox").status_code == 401
