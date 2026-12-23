"""Tier-1 Mutation / Fault-Injection Eval Harness (target: >= 80% mutation kill rate)."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from packages.agents.graph import build_pipeline_graph
from packages.connectors import MockJiraAdapter, MockTestManagementAdapter
from packages.core.contracts import HumanSteeringEvent

MUTATION_BUGS = [
    "BUG_EXPIRED_COUPON",
    "BUG_DOUBLE_COUPON",
    "BUG_NEGATIVE_QTY",
    "BUG_AUTH_BYPASS_ORDERS",
    "BUG_TOTAL_ROUNDING",
]


def _load_sandbox_app():
    app_path = Path(__file__).resolve().parent.parent / "sandbox-target" / "app.py"
    spec = importlib.util.spec_from_file_location("sandbox_eval_app", app_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod.app


async def run_mutation_eval() -> dict:
    app = _load_sandbox_app()
    client = TestClient(app)
    jira = MockJiraAdapter()
    tm = MockTestManagementAdapter()

    steering = HumanSteeringEvent(
        event_id="eval-steer",
        run_id="eval-run",
        checkpoint="risk_test_plan",
        actor_id="eval-harness",
        edge_case_prompts=["Negative cart quantity returns 422"],
    )

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        # 1. Clean baseline must pass 100% (5/5)
        client.post("/_admin/reset")
        client.post("/_admin/bugs", json={b: False for b in MUTATION_BUGS})

        graph = build_pipeline_graph(jira, tm, app, checkpoint_db_path=tmp_path / "eval.db", artifact_root=tmp_path / "art")
        try:
            clean = await graph.ainvoke(
                {"run_id": "eval-clean", "jira_key": "SHOP-101", "target_url": "http://localhost:8100", "steering": steering.model_dump()},
                config={"configurable": {"thread_id": "eval-clean"}},
            )
            clean_passed = clean["status"] == "completed" and len(clean["defect_drafts"]) == 0

            # 2. Each mutation bug individually toggled must be caught
            killed: list[str] = []
            missed: list[str] = []
            for bug in MUTATION_BUGS:
                client.post("/_admin/reset")
                client.post("/_admin/bugs", json={b: (b == bug) for b in MUTATION_BUGS})
                res = await graph.ainvoke(
                    {"run_id": f"eval-{bug}", "jira_key": "SHOP-101", "target_url": "http://localhost:8100", "steering": steering.model_dump()},
                    config={"configurable": {"thread_id": f"eval-{bug}"}},
                )
                if len(res.get("defect_drafts", [])) >= 1:
                    killed.append(bug)
                else:
                    missed.append(bug)
        finally:
            await graph.checkpointer.conn.close()

    kill_rate = round(len(killed) / len(MUTATION_BUGS), 2)
    return {
        "clean_baseline_passed": clean_passed,
        "killed": killed,
        "missed": missed,
        "mutation_kill_rate": kill_rate,
        "gate_passed": clean_passed and kill_rate >= 0.80,
    }


async def main() -> int:
    report = await run_mutation_eval()
    print(json.dumps(report, indent=2))
    return 0 if report["gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
