"""Phase 1.5.2 verification: Autonomous mode, 0% False-Heal Gate, Flake Quarantine, and HAR Stubbing."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from packages.agents.graph import build_pipeline_graph
from packages.agents.healer import diagnose_and_propose_heal
from packages.connectors import MockJiraAdapter, MockTestManagementAdapter
from packages.core.contracts import ExecutionResult, TestProposal
from packages.runners.har_stubber import generate_playwright_route_stubs


def _load_sandbox_app():
    app_path = Path(__file__).resolve().parent.parent / "sandbox-target" / "app.py"
    spec = importlib.util.spec_from_file_location("sandbox_152_app", app_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod.app


def test_zero_false_heal_gate_and_pr_diff() -> None:
    proposals = [
        TestProposal(
            ac_id="AC-BUG",
            title="Price check",
            test_type="api",
            technique="positive",
            priority="P1",
            target_file_path="tests/test_price.py",
            code_diff="assert res.status_code == 422",
        ),
        TestProposal(
            ac_id="AC-LOCATOR",
            title="Click checkout",
            test_type="ui",
            technique="positive",
            priority="P1",
            target_file_path="tests/test_ui.py",
            code_diff="page.locator('#old-btn').click()",
        ),
        TestProposal(
            ac_id="AC-FLAKE",
            title="Flaky check",
            test_type="ui",
            technique="functional",
            priority="P2",
            target_file_path="tests/test_flake.py",
            code_diff="assert True",
        ),
    ]
    results = [
        ExecutionResult(
            run_id="r1",
            test_id="AC-BUG",
            passed_count=0,
            total_runs=5,
            flake_score=0.0,
            tsc_passed=True,
            eslint_passed=True,
            artifact_dir="art/r1",
            failure_summary="AssertionError: Expired coupon returned 200 instead of 422",
        ),
        ExecutionResult(
            run_id="r1",
            test_id="AC-LOCATOR",
            passed_count=0,
            total_runs=5,
            flake_score=0.0,
            tsc_passed=True,
            eslint_passed=True,
            artifact_dir="art/r1",
            failure_summary="TimeoutError: locator('#old-btn') not found",
        ),
        ExecutionResult(
            run_id="r1",
            test_id="AC-FLAKE",
            passed_count=3,
            total_runs=5,
            flake_score=0.4,
            tsc_passed=True,
            eslint_passed=True,
            artifact_dir="art/r1",
            failure_summary="Timeout",
        ),
    ]
    heals = diagnose_and_propose_heal(results, proposals, available_ui_ids=["checkout-btn"])
    by_id = {h.test_id: h for h in heals}

    assert by_id["AC-BUG"].classification == "product_bug_refused"
    assert by_id["AC-BUG"].pr_diff is None
    assert by_id["AC-LOCATOR"].classification == "selector_drift"
    assert by_id["AC-LOCATOR"].pr_diff and "checkout-btn" in by_id["AC-LOCATOR"].pr_diff
    assert by_id["AC-FLAKE"].classification == "flake"
    assert by_id["AC-FLAKE"].quarantined is True


def test_har_to_playwright_route_stubs(tmp_path: Path) -> None:
    har_path = tmp_path / "scrubbed.har.json"
    har_path.write_text(
        json.dumps([
            {"url": "http://localhost:8100/api/checkout", "status": 200},
            {"url": "https://api.stripe.com/v1/charges", "status": 200, "response_body": {"paid": True}},
        ]),
        encoding="utf-8",
    )
    stubs = generate_playwright_route_stubs(har_path, "http://localhost:8100")
    assert "api.stripe.com/v1/charges" in stubs
    assert "localhost:8100" not in stubs


@pytest.mark.asyncio
async def test_autonomous_mode_auto_syncs_verified_items(tmp_path: Path) -> None:
    app = _load_sandbox_app()
    jira = MockJiraAdapter()
    tm = MockTestManagementAdapter()
    graph = build_pipeline_graph(jira, tm, app, checkpoint_db_path=tmp_path / "cp.db", artifact_root=tmp_path / "art")
    try:
        out = await graph.ainvoke(
            {
                "run_id": "run-auto",
                "jira_key": "SHOP-101",
                "target_url": "http://localhost:8100",
                "mode": "autonomous",
                "autonomous_external_writes_enabled": True,
                "autonomous_external_writes_verified": True,
                "autonomous_verification_reasons": [],
            },
            config={"configurable": {"thread_id": "t-auto"}},
        )
    finally:
        await graph.checkpointer.conn.close()

    assert out["status"] == "autonomous_completed"
    assert len(out["auto_synced_ids"]) >= 5
    assert len(tm.plans) == 1
    assert len(tm.cases) >= 4


@pytest.mark.asyncio
async def test_autonomous_mode_defaults_to_no_external_writes(tmp_path: Path) -> None:
    app = _load_sandbox_app()
    jira = MockJiraAdapter()
    tm = MockTestManagementAdapter()
    graph = build_pipeline_graph(jira, tm, app, checkpoint_db_path=tmp_path / "cp.db", artifact_root=tmp_path / "art")
    try:
        out = await graph.ainvoke(
            {"run_id": "run-auto-guarded", "jira_key": "SHOP-101", "target_url": "http://localhost:8100", "mode": "autonomous"},
            config={"configurable": {"thread_id": "t-auto-guarded"}},
        )
    finally:
        await graph.checkpointer.conn.close()

    assert out["status"] in {"awaiting_sync_hitl", "completed"}
    assert out["auto_synced_ids"] == []
    assert out["autonomous_write_guard"]["external_writes_enabled"] is False
    assert out["autonomous_write_guard"]["external_writes_verified"] is False
    assert out["autonomous_write_guard"]["external_writes_performed"] is False
    assert "autonomous_external_writes_disabled" in out["autonomous_write_guard"]["reasons"]
    assert len(tm.plans) == 0
    assert len(tm.cases) == 0
