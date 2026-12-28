"""Verification tests for Site Exploration, Manual Test Cases, and SQL QA Test Cases."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from packages.agents.graph import build_pipeline_graph
from packages.connectors import MockJiraAdapter, MockTestManagementAdapter
from packages.runners.explorer import explore_site


def _load_sandbox_app():
    app_path = Path(__file__).resolve().parent.parent / "sandbox-target" / "app.py"
    spec = importlib.util.spec_from_file_location("sandbox_explore_test", app_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod.app


def test_site_explorer_discovers_ui_and_api() -> None:
    app = _load_sandbox_app()
    report = explore_site("http://localhost:8100", fallback_app=app)
    ui_ids = {el["id"] for el in report.ui_elements if el.get("id")}
    assert "login-btn" in ui_ids
    assert "checkout-btn" in ui_ids
    api_paths = {op["path"] for op in report.api_operations}
    assert "/api/cart/coupon" in api_paths
    assert "UI -> /api/checkout" in report.ui_to_api_links


@pytest.mark.asyncio
async def test_pipeline_generates_manual_and_sql_cases(tmp_path: Path) -> None:
    app = _load_sandbox_app()
    jira = MockJiraAdapter()
    tm = MockTestManagementAdapter()
    graph = build_pipeline_graph(jira, tm, app, checkpoint_db_path=tmp_path / "cp.db", artifact_root=tmp_path / "art")
    try:
        out = await graph.ainvoke(
            {"run_id": "run-manual-sql", "jira_key": "SHOP-101", "target_url": "http://localhost:8100", "mode": "hitl"},
            config={"configurable": {"thread_id": "t-manual-sql"}},
        )
    finally:
        await graph.checkpointer.conn.close()

    assert len(out["exploration_report"]["ui_elements"]) >= 4
    assert len(out["manual_cases"]) >= 4
    assert not any("in DB" in s["action"] for mc in out["manual_cases"] for s in mc["steps"])
    assert not [p for p in out["proposals"] if p["test_type"] == "sql"]
    sql_reasons = {g["reason"] for g in out["generation_gaps"] if g["check_type"] == "sql"}
    assert sql_reasons == {"No script generated: no database source configured."}
    assert any(p["code_diff"].count("def test_orders_tenant_isolated") == 1 for p in out["proposals"])
    assert all(r["passed_count"] == 5 for r in out["execution_results"])
