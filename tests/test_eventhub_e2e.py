"""P0 #1 (Self-Heal PR Diff + Quarantine) & P0 #3 (External EventHub E2E Validation)."""
from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from apps.api.main import create_api_app
from packages.agents.healer import diagnose_and_propose_heal
from packages.core.contracts import ExecutionResult, TestProposal
from packages.core.db import get_engine
from packages.core.models import TestCase


def test_self_heal_pr_diff_anti_weakening_and_quarantine(tmp_path: Path) -> None:
    # 1. Anti-weakening gate refuses heal containing waitForTimeout
    bad_prop = TestProposal(
        ac_id="AC-WEAK",
        title="Weak",
        test_type="ui",
        technique="functional",
        priority="P1",
        target_file_path="tests/weak.spec.ts",
        code_diff="await page.waitForTimeout(5000);\nawait page.click('#old-btn');",
    )
    res_bad = ExecutionResult(
        run_id="r1",
        test_id="AC-WEAK",
        passed_count=0,
        total_runs=5,
        flake_score=0.0,
        tsc_passed=True,
        eslint_passed=True,
        artifact_dir="artifacts/r1",
        failure_summary="locator #old-btn not found",
    )
    heals_bad = diagnose_and_propose_heal([res_bad], [bad_prop], available_ui_ids=["new-btn"])
    assert heals_bad[0].anti_weakening_passed is False
    assert heals_bad[0].pr_diff is None

    # 2. Valid selector drift produces unified diff and can be approved via API
    good_prop = TestProposal(
        ac_id="AC-OK",
        title="Good",
        test_type="ui",
        technique="functional",
        priority="P0",
        target_file_path="tests/ok.spec.ts",
        code_diff="await page.click('#old-btn');",
    )
    res_ok = ExecutionResult(
        run_id="r1",
        test_id="AC-OK",
        passed_count=0,
        total_runs=5,
        flake_score=0.0,
        tsc_passed=True,
        eslint_passed=True,
        artifact_dir="artifacts/r1",
        failure_summary="locator #old-btn not found",
    )
    heals_ok = diagnose_and_propose_heal([res_ok], [good_prop], available_ui_ids=["checkout-btn"])
    assert heals_ok[0].anti_weakening_passed is True
    assert "+await page.click('#checkout-btn');" in (heals_ok[0].pr_diff or "")

    # 3. Flake quarantine status persists in SQLite TestCase
    from packages.core.db import init_db
    from packages.core.traceability import persist_pipeline_traceability

    engine = get_engine(f"sqlite:///{tmp_path / 'q.db'}")
    init_db(engine)
    persist_pipeline_traceability(
        engine,
        {
            "run_id": "r-q",
            "jira_key": "SHOP-101",
            "status": "completed",
            "proposals": [good_prop.model_dump()],
            "execution_results": [res_ok.model_dump()],
            "heal_proposals": [{"test_id": "AC-OK", "classification": "flake", "quarantined": True, "rationale": "flaky"}],
        },
    )
    with Session(engine) as session:
        tc = session.exec(select(TestCase).where(TestCase.title == "Good")).first()
        assert tc is not None and tc.status == "quarantined"


def test_eventhub_external_e2e_validation(tmp_path: Path) -> None:
    try:
        be_up = httpx.get("http://127.0.0.1:3001/api/health", timeout=2.0, trust_env=False).status_code == 200
        fe_up = httpx.get("http://127.0.0.1:3005/", timeout=3.0, trust_env=False).status_code == 200
    except httpx.HTTPError:
        be_up = False
        fe_up = False

    if not (be_up and fe_up):
        import os
        if os.environ.get("QA_REQUIRE_EVENTHUB") == "1":
            pytest.fail("QA_REQUIRE_EVENTHUB=1 is set but EventHub containers are not running on :3001/:3005")
        pytest.skip("EventHub Docker containers not running on :3001/:3005")

    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    # 1. Register EventHub backend & frontend environments and verify Pre-Flight Health
    assert client.post(
        "/api/settings/environments",
        json={"name": "eventhub-be", "base_url": "http://localhost:3001", "health_path": "/api/health"},
        headers={"X-Actor-Role": "admin"},
    ).status_code == 200
    assert client.post(
        "/api/settings/environments",
        json={"name": "eventhub-fe", "base_url": "http://localhost:3005", "health_path": "/"},
        headers={"X-Actor-Role": "admin"},
    ).status_code == 200
    assert client.post("/api/settings/environments/eventhub-be/health").json()["ok"] is True
    assert client.post("/api/settings/environments/eventhub-fe/health").json()["ok"] is True

    # 2. Ambiguous EventHub story EH-102 fails INVEST gate cleanly
    ambig = client.post(
        "/api/pipeline/run",
        json={"jira_key": "EH-102", "env_name": "eventhub-be"},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert ambig.status_code == 200
    assert ambig.json()["status"] == "needs_po_clarification"

    # 3. Valid EventHub story EH-101 runs end-to-end against EventHub
    eh_run = client.post(
        "/api/pipeline/run",
        json={"jira_key": "EH-101", "env_name": "eventhub-be"},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert eh_run.status_code == 200
    assert eh_run.json()["status"] in {"awaiting_sync_hitl", "completed"}
    assert eh_run.json()["env_name"] == "eventhub-be"

    # 4. NFR Suite against EventHub backend + Deep UX Playwright against EventHub frontend
    nfr = client.post(
        "/api/nfr/run",
        json={"env_name": "eventhub-be", "workers": ["security", "performance", "usability"], "p95_budget_ms": 500.0},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert nfr.status_code == 200
    assert nfr.json()["performance"]["passed"] is True

    deep_ux = client.post(
        "/api/nfr/ux-deep/run",
        json={"env_name": "eventhub-fe", "flows": ["/"], "run_axe": False},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert deep_ux.status_code == 200
    assert len(deep_ux.json()["flows"]) == 2
    assert Path(deep_ux.json()["artifacts"][0]).exists()

    # 5. Traceability + Release Readiness reflect EventHub run
    trace = client.get("/api/traceability").json()
    assert any(r["jira_key"] == "EH-101" for r in trace["requirements"])
    rel = client.get("/api/release/check?version=v1.0").json()
    assert rel["decision"] in {"Go", "Conditional-Go", "No-Go"}


@pytest.mark.asyncio
async def test_pr_impact_filtering_llm_tokens_requirements_and_drift_outbox(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fastapi import FastAPI

    from packages.agents.graph import build_pipeline_graph
    from packages.agents.llm_router import LLMRouter
    from packages.connectors.mock_adapters import (
        MockJiraAdapter,
        MockTestManagementAdapter,
    )

    # 1. Deterministic EventHub contract E2E check (never skips in CI)
    eh_mock = FastAPI()

    @eh_mock.get("/api/health")
    def _eh_health() -> dict:
        return {"status": "ok"}

    @eh_mock.post("/api/auth/login")
    def _eh_login() -> dict:
        return {"access_token": "eh-tok"}

    @eh_mock.get("/api/events")
    def _eh_events() -> list[dict]:
        return [{"id": 1, "title": "TechConf", "seats": 10}]

    # 2. Live LLM output + token/cost propagation + PR impact execution filtering
    async def _fake_llm_skill(self, skill_key: str, skill_body: str, user_payload: str, api_key: str | None = None):
        if skill_key == "invest_auditor":
            return {
                "mode": "live",
                "model": "mock-llm",
                "content": '{"invest_score": 11, "testable_score": 2, "proceed_recommended": true}',
                "tokens_used": 120,
                "cost_usd": 0.00024,
            }
        return {
            "mode": "live",
            "model": "mock-llm",
            "content": '{"assumptions": ["LLM verified EventHub contract"], "out_of_scope": ["Legacy billing"]}',
            "tokens_used": 180,
            "cost_usd": 0.00036,
        }

    monkeypatch.setattr(LLMRouter, "invoke_skill_prompt", _fake_llm_skill)

    jira = MockJiraAdapter()
    tm = MockTestManagementAdapter()
    graph = build_pipeline_graph(
        jira, tm, eh_mock, checkpoint_db_path=tmp_path / "cp.db", artifact_root=tmp_path / "art", llm_api_key="test-key"
    )
    try:
        out_full = await graph.ainvoke(
            {"run_id": "run-full", "jira_key": "EH-101", "target_url": "http://localhost:8100", "mode": "hitl"},
            config={"configurable": {"thread_id": "run-full"}},
        )
        out_pr = await graph.ainvoke(
            {
                "run_id": "run-pr",
                "jira_key": "EH-101",
                "target_url": "http://localhost:8100",
                "mode": "hitl",
                "changed_files": ["non_matching_module.py"],
            },
            config={"configurable": {"thread_id": "run-pr"}},
        )
        out_auto = await graph.ainvoke(
            {
                "run_id": "run-auto",
                "jira_key": "EH-101",
                "target_url": "http://localhost:8100",
                "mode": "autonomous",
                "autonomous_external_writes_enabled": True,
                "autonomous_external_writes_verified": True,
                "autonomous_verification_reasons": [],
                "changed_files": ["non_matching_module.py"],
            },
            config={"configurable": {"thread_id": "run-auto"}},
        )
    finally:
        await graph.checkpointer.conn.close()

    assert out_full["ambiguity_report"]["invest_score"] == 11
    assert out_full["ambiguity_report"]["testable_score"] == 2
    assert "Legacy billing" in out_full["risk_plan"]["out_of_scope"]
    assert out_full["tokens_used"] == 300
    assert out_full["cost_usd"] == pytest.approx(0.0006)
    # PR impact filtering executes only P0 smoke when changed_files doesn't match P1/P2 target files
    assert len(out_pr["execution_results"]) <= len(out_full["execution_results"])
    assert all(
        p["priority"] == "P0"
        for p in out_pr["proposals"]
        if p["ac_id"] in {r["test_id"] for r in out_pr["execution_results"]}
    )

    # 3. Requirements lifecycle endpoints + Spec Drift outbox decide endpoint
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    reqs = client.get("/api/requirements").json()
    assert any(r["key"] == "EH-101" for r in reqs)
    assert any(r["key"] == "EH-103" for r in reqs)
    assert any(r["key"] == "EH-104" for r in reqs)
    assert any(r["key"] == "EH-105" for r in reqs)
    assert any(r["key"] == "EH-106" for r in reqs)
    assert any(r["key"] == "EH-107" for r in reqs)
    assert any(r["key"] == "EH-108" for r in reqs)
    assert any(r["key"] == "EH-109" for r in reqs)

    rerun = client.post("/api/requirements/EH-101/rerun-ambiguity", headers={"X-Actor-Role": "qa_sdet"})
    assert rerun.status_code == 200
    assert rerun.json()["status"] == "ready"
    rerun_103 = client.post("/api/requirements/EH-103/rerun-ambiguity", headers={"X-Actor-Role": "qa_sdet"})
    assert rerun_103.status_code == 200
    assert rerun_103.json()["status"] == "ready"
    rerun_102 = client.post("/api/requirements/EH-102/rerun-ambiguity", headers={"X-Actor-Role": "qa_sdet"})
    assert rerun_102.status_code == 200
    assert rerun_102.json()["status"] == "needs_po_clarification"

    sup = client.post("/api/requirements/EH-101/status", json={"status": "superseded"}, headers={"X-Actor-Role": "qa_sdet"})
    assert sup.status_code == 200
    assert sup.json()["status"] == "superseded"

    bad_status = client.post("/api/requirements/EH-101/status", json={"status": "invalid_xyz"}, headers={"X-Actor-Role": "qa_sdet"})
    assert bad_status.status_code == 400

    drift_decide = client.post(
        "/api/closed-loop/spec-drift/EH-101/decide",
        json={"decision": "approved", "actor_id": "qa-lead"},
    )
    assert drift_decide.status_code == 200
    assert drift_decide.json()["outbox_status"] == "enqueued_and_flushed"

    # 4. Symbol-aware PR diff impact & autonomous sync pairing by test_id
    from packages.agents.graph import is_proposal_impacted
    from packages.core.contracts import TestProposal

    changed_py = tmp_path / "bookings_api.py"
    changed_py.write_text("def create_booking():\n    return '/api/bookings'\n", encoding="utf-8")
    p_match = TestProposal(
        ac_id="AC-2",
        title="Verify create_booking",
        test_type="api",
        technique="boundary",
        priority="P1",
        target_file_path="tests/generated/test_eh.py",
        code_diff="def test_booking(client): client.post('/api/bookings')",
        rationale="Booking API",
    )
    p_other = TestProposal(
        ac_id="AC-3",
        title="Verify catalog",
        test_type="api",
        technique="boundary",
        priority="P2",
        target_file_path="tests/generated/test_catalog.py",
        code_diff="def test_cat(client): client.get('/api/catalog')",
        rationale="Catalog API",
    )
    assert is_proposal_impacted(p_match, [str(changed_py)], repo_root=tmp_path) is True
    assert is_proposal_impacted(p_other, [str(changed_py)], repo_root=tmp_path) is False

    executed_ids = {r["test_id"] for r in out_auto["execution_results"]}
    assert len(out_auto["auto_synced_ids"]) == 1 + len(executed_ids)
