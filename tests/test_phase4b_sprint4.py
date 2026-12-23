"""Phase 4B Sprint 4 tests: Asynchronous swarm handoffs, arbiter dedup, and eval-gated optimizer."""
from __future__ import annotations

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from apps.api.main import create_api_app
from packages.agents.optimizer import (
    build_replay_dataset,
    decide_optimizer_proposal,
    propose_skill_update,
)
from packages.agents.skill_graph import build_skill_router_graph
from packages.agents.skill_loader import load_skill_registry
from packages.core.contracts import QAWorkerReport, SubagentTask
from packages.core.db import get_engine, init_db
from packages.core.planning_memory import record_learning_candidate


# ---------------------------------------------------------------------------
# #25: Asynchronous Swarm Migration (2.3a)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_swarm_peer_handoff_via_command_goto_and_trace_edges() -> None:
    calls: list[str] = []
    reg = load_skill_registry()
    reg["playwright-test-generator"].metadata.execution = "fork"

    def _exec(skill, task, scoped_tools, model_cfg, repair_err):
        calls.append(skill.name)
        if skill.name == "playwright-test-generator":
            return QAWorkerReport(
                skill_name=skill.name,
                status="passed",
                summary="Generated test; selector unstable, handing off to script-healer",
                structured_payload={
                    "handoff_to": "script-healer",
                    "handoff_objective": "Heal flaky #checkout-btn selector",
                    "dedup_key": "selector-checkout-btn",
                },
            )
        return QAWorkerReport(
            skill_name=skill.name,
            status="healed",
            summary="Healed #checkout-btn to data-testid",
            structured_payload={"status": "healed", "dedup_key": "healed-checkout-btn"},
        )

    graph = build_skill_router_graph(registry=reg, worker_executor=_exec)
    out = await graph.ainvoke(
        {
            "task_input": "Generate and heal checkout test",
            "selected_skills": [
                {
                    "skill": "playwright-test-generator",
                    "task": SubagentTask(objective="Generate checkout Playwright test").model_dump(),
                }
            ],
        }
    )
    assert calls == ["playwright-test-generator", "script-healer"]
    assert out["final_verdict"] == "passed"
    trace = out["run_trace"]
    assert len(trace["handoff_edges"]) == 1
    assert trace["handoff_edges"][0]["from_skill"] == "playwright-test-generator"
    assert trace["handoff_edges"][0]["to_skill"] == "script-healer"
    assert trace["handoff_edges"][0]["topic"] == "heal.proposed"
    assert len(trace["blackboard_events"]) == 1


@pytest.mark.asyncio
async def test_swarm_cycle_prevention_and_arbiter_dedup() -> None:
    reg = load_skill_registry()
    # Inject a cycle edge in a test-local copy of registry metadata
    reg["playwright-test-generator"].metadata.execution = "fork"
    reg["script-healer"].metadata.can_handoff_to = ["playwright-test-generator"]

    def _cyclic_exec(skill, task, scoped_tools, model_cfg, repair_err):
        nxt = "script-healer" if skill.name == "playwright-test-generator" else "playwright-test-generator"
        return QAWorkerReport(
            skill_name=skill.name,
            status="passed",
            summary=f"Hopping to {nxt}",
            structured_payload={"handoff_to": nxt},
        )

    cyclic_graph = build_skill_router_graph(registry=reg, worker_executor=_cyclic_exec)
    out_cyc = await cyclic_graph.ainvoke(
        {
            "selected_skills": [
                {"skill": "playwright-test-generator", "task": SubagentTask(objective="Cycle check").model_dump()}
            ]
        }
    )
    assert out_cyc["final_verdict"] == "blocked"

    # Arbiter deduplication when two parallel workers emit the same cluster_signature
    def _dup_exec(skill, task, scoped_tools, model_cfg, repair_err):
        return QAWorkerReport(
            skill_name=skill.name,
            status="passed",
            summary="Duplicate cluster finding",
            structured_payload={"run_id": "r1", "target_url": task.target_url, "env_name": task.env_name, "cluster_signature": "same-bug-500"},
        )

    dup_graph = build_skill_router_graph(worker_executor=_dup_exec)
    out_dup = await dup_graph.ainvoke(
        {
            "selected_skills": [
                {"skill": "nfr-security-auditor", "task": SubagentTask(objective="Run 1").model_dump()},
                {"skill": "nfr-security-auditor", "task": SubagentTask(objective="Run 2").model_dump()},
            ]
        }
    )
    assert out_dup["run_trace"]["deduped_count"] == 1


# ---------------------------------------------------------------------------
# #27: Eval-Gated Self-Improvement Optimizer (2.3b)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_optimizer_blocks_failing_eval_and_gates_approval(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'opt.db'}")
    init_db(engine)

    record_learning_candidate(
        engine,
        service_scope="SHOP-101",
        run_id="r-opt-1",
        jira_key="SHOP-101",
        rejection_tag="weak_assertion",
        rationale="Always assert exact HTTP status code",
        actor_id="qa-lead",
    )

    dataset = build_replay_dataset(engine)
    assert len(dataset["learning_candidates"]) == 1

    # Below min_candidates threshold -> skipped
    skipped = await propose_skill_update(engine, repo_root=tmp_path, min_candidates=5)
    assert skipped["status"] == "skipped_below_threshold"

    # Failing eval blocks proposal
    blocked = await propose_skill_update(
        engine,
        repo_root=tmp_path,
        min_candidates=1,
        eval_runner=lambda _f, _c: {"gate_passed": False, "routing_accuracy": 0.5, "guardrail_pass_rate": 1.0},
    )
    assert blocked["status"] == "blocked_by_eval"
    with pytest.raises(ValueError):
        decide_optimizer_proposal(engine, blocked["id"], decision="approved", actor_id="admin", repo_root=tmp_path)

    # Passing eval creates ready_for_review proposal
    ready = await propose_skill_update(
        engine,
        repo_root=tmp_path,
        min_candidates=1,
        eval_runner=lambda _f, _c: {"gate_passed": True, "routing_accuracy": 1.0, "guardrail_pass_rate": 1.0, "mutation_kill_rate": 1.0},
    )
    assert ready["status"] == "ready_for_review"
    assert "Proposed Optimizer Rules" in ready["diff_text"]


def test_optimizer_api_rbac_and_approval_projection(tmp_path: Path) -> None:
    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)
    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")

    record_learning_candidate(
        engine,
        service_scope="SHOP-101",
        run_id="r-api-1",
        jira_key="SHOP-101",
        rejection_tag="false_positive",
        rationale="Ignore static healthcheck banner",
        actor_id="qa-lead",
    )

    # Non-admin cannot propose
    r_forbid = client.post("/api/optimizer/propose", json={"min_candidates": 1}, headers={"X-Actor-Role": "qa_sdet"})
    assert r_forbid.status_code == 403

    r_prop = client.post("/api/optimizer/propose", json={"min_candidates": 1}, headers={"X-Actor-Role": "admin"})
    assert r_prop.status_code == 200
    prop = r_prop.json()
    assert prop["status"] == "ready_for_review"
    pid = prop["id"]

    r_list = client.get("/api/optimizer/proposals", headers={"X-Actor-Role": "qa_sdet"})
    assert r_list.status_code == 200
    assert len(r_list.json()) == 1

    # Non-admin cannot approve
    r_dec_forbid = client.post(
        f"/api/optimizer/proposals/{pid}/decide",
        json={"decision": "approved"},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert r_dec_forbid.status_code == 403

    r_dec = client.post(
        f"/api/optimizer/proposals/{pid}/decide",
        json={"decision": "approved", "actor_id": "admin-1", "reason": "Eval passed"},
        headers={"X-Actor-Role": "admin"},
    )
    assert r_dec.status_code == 200
    assert r_dec.json()["status"] == "approved"
    km = (tmp_path / "KNOWLEDGE_MAP.md").read_text(encoding="utf-8")
    assert f"optimizer:{pid}" in km


@pytest.mark.asyncio
async def test_swarm_dedup_preserves_failure_and_counts_all_budget() -> None:
    from packages.agents.llm_router import BudgetExceededError

    # 1) First worker passes, second fails with same cluster_signature -> verdict must be failed
    idx = 0

    def _pass_then_fail(skill, task, scoped_tools, model_cfg, repair_err):
        nonlocal idx
        idx += 1
        st = "passed" if idx == 1 else "failed"
        return QAWorkerReport(
            skill_name=skill.name,
            status=st,
            summary=f"Run {idx} {st}",
            structured_payload={"run_id": "r1", "target_url": task.target_url, "env_name": task.env_name, "cluster_signature": "shared-sig"},
        )

    g = build_skill_router_graph(worker_executor=_pass_then_fail)
    out = await g.ainvoke(
        {
            "selected_skills": [
                {"skill": "nfr-security-auditor", "task": SubagentTask(objective="R1").model_dump()},
                {"skill": "nfr-security-auditor", "task": SubagentTask(objective="R2").model_dump()},
            ]
        }
    )
    assert out["run_trace"]["deduped_count"] == 1
    assert out["final_verdict"] == "failed"

    # 2) Duplicate dedup keys cannot bypass budget (2 * $1.50 = $3.00 > $2.00)
    def _expensive_dup(skill, task, scoped_tools, model_cfg, repair_err):
        return QAWorkerReport(
            skill_name=skill.name,
            status="passed",
            summary="Expensive",
            structured_payload={"run_id": "r1", "target_url": task.target_url, "env_name": task.env_name, "cluster_signature": "dup-budget"},
            cost_usd=1.50,
            tokens_used=1000,
        )

    g_budget = build_skill_router_graph(worker_executor=_expensive_dup)
    with pytest.raises(BudgetExceededError):
        await g_budget.ainvoke(
            {
                "selected_skills": [
                    {"skill": "nfr-security-auditor", "task": SubagentTask(objective="B1").model_dump()},
                    {"skill": "nfr-security-auditor", "task": SubagentTask(objective="B2").model_dump()},
                ]
            }
        )


@pytest.mark.asyncio
async def test_optimizer_cannot_bypass_eval_via_reject_then_approve_and_requires_mutation_rate(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'opt_bypass.db'}")
    init_db(engine)

    record_learning_candidate(
        engine,
        service_scope="SHOP-101",
        run_id="r-b1",
        jira_key="SHOP-101",
        rejection_tag="weak_assertion",
        rationale="Assert 422",
        actor_id="qa",
    )

    # Missing mutation_kill_rate -> blocked_by_eval
    missing_mut = await propose_skill_update(
        engine,
        repo_root=tmp_path,
        eval_runner=lambda _f, _c: {"gate_passed": True, "routing_accuracy": 1.0, "guardrail_pass_rate": 1.0},
    )
    assert missing_mut["status"] == "blocked_by_eval"

    # Moving blocked_by_eval -> rejected -> approved must still raise ValueError
    decide_optimizer_proposal(engine, missing_mut["id"], decision="rejected", actor_id="admin", reason="needs work")
    with pytest.raises(ValueError):
        decide_optimizer_proposal(engine, missing_mut["id"], decision="approved", actor_id="admin", repo_root=tmp_path)
