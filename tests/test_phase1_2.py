"""Phase 1.2 verification: INVEST gate, RiskTestPlan + Steering, 5/5 runner, and Mutation Evals."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from packages.agents.graph import build_pipeline_graph
from packages.connectors import MockJiraAdapter, MockTestManagementAdapter
from packages.core.contracts import HumanSteeringEvent


def _load_sandbox_app():
    app_path = Path(__file__).resolve().parent.parent / "sandbox-target" / "app.py"
    spec = importlib.util.spec_from_file_location("sandbox_target_app_12", app_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module.app


def test_anti_weakening_validator() -> None:
    val_path = (
        Path(__file__).resolve().parent.parent
        / "skills"
        / "playwright-test-generator"
        / "scripts"
        / "validate_anti_weakening.py"
    )
    spec = importlib.util.spec_from_file_location("val_mod", val_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)

    violations = mod.validate_test_code("await page.waitForTimeout(500);\npage.locator('btn').first().click();")
    assert any("waitForTimeout" in v for v in violations)
    assert any(".first()" in v for v in violations)
    assert any("zero assertions" in v for v in violations)

    shallow_py = "def test_shallow(client):\n    res = client.get('/api/catalog')\n    assert res.status_code == 200\n"
    py_violations = mod.validate_test_code(shallow_py)
    assert any("Shallow test" in v for v in py_violations)

    tautology_py = "def test_fake():\n    assert True\n"
    assert any("tautological" in v for v in mod.validate_test_code(tautology_py))


def test_circuit_breaker_config_persistence(tmp_path: Path) -> None:
    from packages.agents.llm_router import BudgetExceededError, LLMRouter
    from packages.core.contracts import CircuitBreakerConfig

    router = LLMRouter(breaker_path=tmp_path / "breakers.json")
    updated = router.update_circuit_breakers(CircuitBreakerConfig(max_cost_usd_per_run=0.50, max_tokens_per_run=5000))
    assert updated.max_cost_usd_per_run == 0.50
    assert router.get_circuit_breakers().max_tokens_per_run == 5000

    with pytest.raises(BudgetExceededError):
        router.check_budget(current_cost_usd=0.75, tokens_used=1000)


@pytest.mark.asyncio
async def test_invest_failure_halts_with_delivered_story_ref(tmp_path: Path) -> None:
    app = _load_sandbox_app()
    jira = MockJiraAdapter()
    tm = MockTestManagementAdapter()
    graph = build_pipeline_graph(jira, tm, app, checkpoint_db_path=tmp_path / "cp.db", artifact_root=tmp_path / "art")

    out = await graph.ainvoke(
        {
            "run_id": "run-invest-fail",
            "jira_key": "SHOP-102",
            "target_url": "http://localhost:8100",
            "mode": "hitl",
        },
        config={"configurable": {"thread_id": "t-102"}},
    )
    await graph.checkpointer.conn.close()
    assert out["status"] == "needs_po_clarification"
    report = out["ambiguity_report"]
    assert report["invest_score"] < 9
    assert report["items"][0]["delivered_story_refs"] == ["SHOP-100"]


@pytest.mark.asyncio
async def test_clean_pipeline_and_mutation_kill_eval(tmp_path: Path) -> None:
    app = _load_sandbox_app()
    client = TestClient(app)
    client.post("/_admin/reset")
    client.post(
        "/_admin/bugs",
        json={
            "BUG_EXPIRED_COUPON": False,
            "BUG_DOUBLE_COUPON": False,
            "BUG_NEGATIVE_QTY": False,
            "BUG_AUTH_BYPASS_ORDERS": False,
            "BUG_TOTAL_ROUNDING": False,
        },
    )

    jira = MockJiraAdapter()
    tm = MockTestManagementAdapter()
    graph = build_pipeline_graph(jira, tm, app, checkpoint_db_path=tmp_path / "cp2.db", artifact_root=tmp_path / "art")

    steering = HumanSteeringEvent(
        event_id="steer-1",
        run_id="run-clean",
        checkpoint="risk_test_plan",
        actor_id="sandeep",
        added_jira_keys=["SHOP-100"],
        edge_case_prompts=["Negative cart quantity returns 422"],
    )

    clean_out = await graph.ainvoke(
        {
            "run_id": "run-clean",
            "jira_key": "SHOP-101",
            "target_url": "http://localhost:8100",
            "mode": "hitl",
            "steering": steering.model_dump(),
        },
        config={"configurable": {"thread_id": "t-clean"}},
    )
    assert clean_out["status"] == "completed"
    assert clean_out["defect_drafts"] == []
    assert len(clean_out["proposals"]) >= 5
    assert len(clean_out["execution_results"]) >= 5
    assert len(clean_out["execution_results"]) == len(clean_out["proposals"])
    assert {r["test_id"] for r in clean_out["execution_results"]} == {p["ac_id"] for p in clean_out["proposals"]}
    assert all(r["passed_count"] == 5 and r["total_runs"] == 5 for r in clean_out["execution_results"])

    # Mutation check: inject all 5 bugs and verify pipeline catches them
    client.post(
        "/_admin/bugs",
        json={
            "BUG_EXPIRED_COUPON": True,
            "BUG_DOUBLE_COUPON": True,
            "BUG_NEGATIVE_QTY": True,
            "BUG_AUTH_BYPASS_ORDERS": True,
            "BUG_TOTAL_ROUNDING": True,
        },
    )
    mut_out = await graph.ainvoke(
        {
            "run_id": "run-mut",
            "jira_key": "SHOP-101",
            "target_url": "http://localhost:8100",
            "mode": "hitl",
            "steering": steering.model_dump(),
        },
        config={"configurable": {"thread_id": "t-mut"}},
    )
    await graph.checkpointer.conn.close()
    assert mut_out["status"] == "awaiting_sync_hitl"
    assert len(mut_out["defect_drafts"]) >= 3
