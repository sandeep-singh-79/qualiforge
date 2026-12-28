"""S2-01 (#64): unmatched criteria produce explicit generation gaps, never placeholder tests or DB checks."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.main import _load_sandbox_app, create_api_app
from packages.agents.generator import (
    GenerationPayloadError,
    _build_pytest_for_ac,
    generate_generation_gaps,
    generate_tests_from_plan,
    generation_status,
)
from packages.agents.graph import build_pipeline_graph
from packages.connectors import MockJiraAdapter, MockTestManagementAdapter
from packages.core.contracts import RiskPlanItem, RiskTestPlan

SQL_GAP_REASON = "No script generated: no database source configured."
UNMATCHED_AC = "Shipping labels print in the warehouse console."


def _item(ac_id: str, title: str, recommended: tuple[str, ...] = ("api",)) -> RiskPlanItem:
    return RiskPlanItem(
        ac_id=ac_id,
        title=title,
        likelihood="medium",
        impact="high",
        risk_tier="P1",
        recommended_types=list(recommended),
        rationale="test",
    )


def _plan(items: list[RiskPlanItem]) -> RiskTestPlan:
    return RiskTestPlan(plan_id="plan-s2-01", jira_key="SHOP-900", items=items, markdown_path="plan.md")


def test_unmatched_criterion_emits_gap_not_placeholder() -> None:
    plan = _plan([_item("AC-9", UNMATCHED_AC)])

    assert generate_tests_from_plan(plan) == []

    gaps = generate_generation_gaps(plan)
    assert len(gaps) == 1
    assert gaps[0].ac_id == "AC-9"
    assert gaps[0].check_type == "api"
    assert gaps[0].status == "not_generated"
    assert gaps[0].reason.startswith("No script generated")


def test_sql_check_becomes_gap_and_api_check_is_kept() -> None:
    plan = _plan([_item("AC-4", "Users can only view their own orders on GET /api/orders.", ("api", "sql"))])

    proposals = generate_tests_from_plan(plan)
    assert [p.test_type for p in proposals] == ["api"]
    assert "def test_orders_tenant_isolated" in proposals[0].code_diff
    assert all("sqlite3" not in p.code_diff for p in proposals)

    sql_gaps = [g for g in generate_generation_gaps(plan) if g.check_type == "sql"]
    assert len(sql_gaps) == 1
    assert sql_gaps[0].reason == SQL_GAP_REASON


def test_empty_criteria_report_needs_po_clarification_status() -> None:
    empty = _plan([])
    assert generate_tests_from_plan(empty) == []
    assert generate_generation_gaps(empty) == []
    assert generation_status(empty) == "needs_po_clarification"
    assert generation_status(_plan([_item("AC-1", UNMATCHED_AC)])) == "completed"


@pytest.mark.asyncio
@pytest.mark.parametrize("criteria", [[], ["   "]], ids=["empty", "blank"])
async def test_pipeline_stops_empty_or_blank_criteria_at_needs_po_clarification(tmp_path: Path, criteria: list[str]) -> None:
    jira = MockJiraAdapter()
    jira.issues["SHOP-101"]["acceptance_criteria"] = criteria
    graph = build_pipeline_graph(
        jira,
        MockTestManagementAdapter(),
        _load_sandbox_app(),
        checkpoint_db_path=tmp_path / "cp.db",
        artifact_root=tmp_path / "art",
    )
    try:
        out = await graph.ainvoke(
            {"run_id": "run-empty", "jira_key": "SHOP-101", "target_url": "http://localhost:8100", "mode": "hitl"},
            config={"configurable": {"thread_id": "t-empty"}},
        )
    finally:
        await graph.checkpointer.conn.close()

    assert out["status"] == "needs_po_clarification"
    assert out["generation_status"] == "needs_po_clarification"
    assert "proposals" not in out
    assert "generation_gaps" not in out


def _release_engine(tmp_path: Path):
    from packages.core.db import get_engine, init_db

    engine = get_engine(f"sqlite:///{tmp_path / 'release.db'}")
    init_db(engine)
    return engine


def _gap(priority: str, check_type: str = "api") -> dict:
    return {
        "ac_id": "AC-9",
        "title": UNMATCHED_AC,
        "check_type": check_type,
        "status": "not_generated",
        "priority": priority,
        "reason": "No script generated",
    }


def test_release_blocks_go_when_p0_criterion_has_no_script(tmp_path: Path) -> None:
    from packages.agents.release_readiness import evaluate_release_readiness
    from packages.core.traceability import persist_pipeline_traceability

    engine = _release_engine(tmp_path)
    persist_pipeline_traceability(engine, {"run_id": "run-p0", "jira_key": "SHOP-900", "generation_gaps": [_gap("P0")]})

    report = evaluate_release_readiness(engine, "v1.0")
    assert report.decision != "Go"
    assert report.p0_coverage_pct == 0.0
    assert "1 P0 criteria have no generated script" in report.blockers


def test_release_does_not_block_on_sql_check_gap_when_api_check_exists(tmp_path: Path) -> None:
    from packages.agents.release_readiness import evaluate_release_readiness
    from packages.core.traceability import persist_pipeline_traceability

    engine = _release_engine(tmp_path)
    persist_pipeline_traceability(engine, {"run_id": "run-sql", "jira_key": "SHOP-900", "generation_gaps": [_gap("P0", "sql")]})

    report = evaluate_release_readiness(engine, "v1.0")
    assert not any("no generated script" in b for b in report.blockers)


def test_release_ignores_gap_superseded_by_later_run(tmp_path: Path) -> None:
    from packages.agents.release_readiness import evaluate_release_readiness
    from packages.core.traceability import persist_pipeline_traceability

    engine = _release_engine(tmp_path)
    persist_pipeline_traceability(engine, {"run_id": "run-old", "jira_key": "SHOP-900", "generation_gaps": [_gap("P0")]})
    persist_pipeline_traceability(engine, {"run_id": "run-new", "jira_key": "SHOP-900", "generation_gaps": []})

    report = evaluate_release_readiness(engine, "v1.0")
    assert not any("no generated script" in b for b in report.blockers)


def test_cli_run_reports_invalid_generation_payload(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys) -> None:
    import asyncio

    from packages.agents import graph as graph_mod
    from packages.agents.generator import GenerationPayloadError
    from packages.cli import main as cli_main

    def _reject(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        raise GenerationPayloadError("Invalid generation payload: criterion 1 needs an ac_id and a title.")

    real_build = cli_main.build_pipeline_graph

    def _build_in_tmp(*args, **kwargs):  # type: ignore[no-untyped-def]
        kwargs["checkpoint_db_path"] = tmp_path / "cp.db"
        kwargs["artifact_root"] = tmp_path / "art"
        return real_build(*args, **kwargs)

    monkeypatch.setattr(graph_mod, "generate_tests_from_plan", _reject)
    monkeypatch.setattr(cli_main, "build_pipeline_graph", _build_in_tmp)
    code = asyncio.run(cli_main._cmd_run("SHOP-101", "http://localhost:8100"))
    assert code == 1
    assert "invalid_generation_payload" in capsys.readouterr().out


def test_blank_criterion_is_rejected_as_invalid_payload() -> None:
    with pytest.raises(GenerationPayloadError):
        generate_tests_from_plan(_plan([_item("", "Users can only view their own orders on GET /api/orders.")]))


def test_isolation_check_fails_when_auth_bypass_is_on() -> None:
    client = TestClient(_load_sandbox_app())
    _, code = _build_pytest_for_ac("AC-4", "Users can only view their own orders on GET /api/orders.")
    namespace: dict = {}
    exec(compile(code, "generated_isolation", "exec"), namespace)  # noqa: S102 - generator output under test
    isolation_check = namespace["test_orders_tenant_isolated"]

    login = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "password123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    client.post("/_admin/bugs", json={"BUG_AUTH_BYPASS_ORDERS": False})
    isolation_check(client, headers)

    client.post("/_admin/bugs", json={"BUG_AUTH_BYPASS_ORDERS": True})
    try:
        with pytest.raises(AssertionError):
            isolation_check(client, headers)
    finally:
        client.post("/_admin/bugs", json={"BUG_AUTH_BYPASS_ORDERS": False})


def test_pipeline_api_reports_gaps_and_no_placeholder(tmp_path: Path) -> None:
    client = TestClient(create_api_app(root_dir=tmp_path))
    res = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "env_name": "local-sandbox"},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["generation_status"] == "completed"
    sql_gaps = [g for g in body["generation_gaps"] if g["check_type"] == "sql"]
    assert sql_gaps and all(g["reason"] == SQL_GAP_REASON for g in sql_gaps)
    assert all(p["test_type"] != "sql" for p in body["proposals"])
    assert all("test_catalog_available" not in p["code_diff"] for p in body["proposals"])


def test_viewer_cannot_start_generation(tmp_path: Path) -> None:
    client = TestClient(create_api_app(root_dir=tmp_path))
    res = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "env_name": "local-sandbox"},
        headers={"X-Actor-Role": "viewer"},
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_unmatched_criterion_in_graph_is_gap_and_not_persisted_as_test(tmp_path: Path) -> None:
    from sqlmodel import Session, select

    from packages.core.db import get_engine, init_db
    from packages.core.models import TestCase
    from packages.core.traceability import persist_pipeline_traceability

    jira = MockJiraAdapter()
    jira.issues["SHOP-101"]["acceptance_criteria"] = [*jira.issues["SHOP-101"]["acceptance_criteria"], UNMATCHED_AC]
    graph = build_pipeline_graph(
        jira,
        MockTestManagementAdapter(),
        _load_sandbox_app(),
        checkpoint_db_path=tmp_path / "cp.db",
        artifact_root=tmp_path / "art",
    )
    try:
        out = await graph.ainvoke(
            {"run_id": "run-gap", "jira_key": "SHOP-101", "target_url": "http://localhost:8100", "mode": "hitl"},
            config={"configurable": {"thread_id": "t-gap"}},
        )
    finally:
        await graph.checkpointer.conn.close()

    assert out["generation_status"] == "completed"
    unmatched = [g for g in out["generation_gaps"] if g["title"] == UNMATCHED_AC]
    assert len(unmatched) == 1 and unmatched[0]["check_type"] == "api"
    assert all(UNMATCHED_AC not in p["title"] for p in out["proposals"])

    engine = get_engine(f"sqlite:///{tmp_path / 'gap.db'}")
    init_db(engine)
    persist_pipeline_traceability(engine, out)
    with Session(engine) as session:
        titles = [t.title for t in session.exec(select(TestCase)).all()]
    assert all(UNMATCHED_AC not in title for title in titles)


def test_invalid_generation_payload_returns_422_not_placeholder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from packages.agents import graph as graph_mod
    from packages.agents.generator import GenerationPayloadError

    def _reject(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        raise GenerationPayloadError("Invalid generation payload: criterion 1 needs an ac_id and a title.")

    monkeypatch.setattr(graph_mod, "generate_tests_from_plan", _reject)
    client = TestClient(create_api_app(root_dir=tmp_path))
    res = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "env_name": "local-sandbox"},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert res.status_code == 422
    assert res.json()["detail"] == "Invalid generation payload: criterion 1 needs an ac_id and a title."
