"""Tests for planning scratchpad, decision ledger, and token-budget guardrails."""
from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from apps.api.main import create_api_app


def test_pipeline_persists_planning_and_decisions(tmp_path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    auth = {"X-Actor-Role": "qa_sdet"}

    run = client.post("/api/pipeline/run", json={"jira_key": "SHOP-101", "env_name": "local-sandbox"}, headers=auth)
    assert run.status_code == 200
    body = run.json()
    run_id = body["run_id"]
    assert "compact_execution_summary" in body
    assert "compact_defect_summary" in body

    plan = client.get("/api/planning/current", params={"run_id": run_id}, headers=auth)
    assert plan.status_code == 200
    plan_body = plan.json()
    assert plan_body is not None
    assert plan_body["run_id"] == run_id
    assert isinstance(plan_body["decisions"], list)

    decisions = client.get("/api/decisions", params={"run_id": run_id}, headers=auth)
    assert decisions.status_code == 200
    rows = decisions.json()
    assert any(r["category"] == "pipeline_status" for r in rows)


def test_planning_update_endpoint(tmp_path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    auth = {"X-Actor-Role": "qa_sdet"}

    req = {
        "run_id": "run-pln-1",
        "jira_key": "SHOP-101",
        "phase": "risk_plan",
        "goal": "Build focused risk plan",
        "assumptions": ["local-sandbox ready"],
        "open_questions": ["Need additional AC for coupon expiry?"],
        "steps": [{"step_id": "risk-plan", "state": "doing"}],
        "decisions": [{"decision": "Prioritize P0 checkout flows"}],
        "status": "running",
    }
    upd = client.post("/api/planning/update", json=req, headers=auth)
    assert upd.status_code == 200
    got = upd.json()
    assert got["run_id"] == "run-pln-1"
    assert got["phase"] == "risk_plan"
    assert got["steps"][0]["step_id"] == "risk-plan"


def test_pipeline_stage_budget_guard_returns_413(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    from packages.agents import graph as graph_mod

    monkeypatch.setitem(graph_mod.STAGE_INPUT_BUDGET_BYTES, "ambiguity", 10)
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    res = client.post("/api/pipeline/run", json={"jira_key": "SHOP-101", "env_name": "local-sandbox"}, headers={"X-Actor-Role": "qa_sdet"})
    assert res.status_code == 413
    assert "Stage budget exceeded" in res.json()["detail"]


def test_pipeline_run_requires_auth_in_prod_fail_closed(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("QA_ENV", "prod")
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    res = client.post("/api/pipeline/run", json={"jira_key": "SHOP-101", "env_name": "local-sandbox"})
    assert res.status_code == 401


def test_pipeline_autonomous_requires_privileged_role(tmp_path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    bad = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "env_name": "local-sandbox", "mode": "autonomous"},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert bad.status_code == 403
    ok = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "env_name": "local-sandbox", "mode": "autonomous"},
        headers={"X-Actor-Role": "release_lead"},
    )
    assert ok.status_code == 200


def test_planning_and_decision_endpoints_require_auth_in_prod_fail_closed(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("QA_ENV", "prod")
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    assert client.get("/api/planning/current", params={"run_id": "missing"}).status_code == 401
    assert client.post(
        "/api/planning/update",
        json={"run_id": "r", "jira_key": "SHOP-101", "phase": "risk_plan", "goal": "x"},
    ).status_code == 401
    assert client.get("/api/decisions").status_code == 401


def test_admin_settings_and_heal_decision_require_auth_in_prod_fail_closed(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("QA_ENV", "prod")
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    assert client.get("/api/settings/providers").status_code == 401
    assert client.get("/api/settings/integrations").status_code == 401
    assert (
        client.post(
            "/api/pipeline/run-1/heals/t-1/decide",
            json={"decision": "approved", "actor_id": "qa"},
        ).status_code
        == 401
    )
