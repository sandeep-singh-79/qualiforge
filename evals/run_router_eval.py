"""Pre-2.3a Router Eval Harness: routing accuracy, fork isolation, compression ratio & guardrails."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import tempfile

from packages.agents.skill_graph import build_skill_router_graph
from packages.agents.skill_loader import load_skill_registry
from packages.agents.skill_router import UndeclaredToolError, invoke_scoped_tool, resolve_scoped_tools
from packages.core.contracts import QAWorkerReport, SubagentTask

ROUTING_GOLDEN_SET = [
    ("Audit security IDOR and RBAC on checkout", "nfr-security", "nfr-security-auditor"),
    ("Run performance k6 load benchmark", "nfr-performance", "nfr-performance-k6"),
    ("Run static ux accessibility heuristic", "nfr-ux", "nfr-ux-accessibility"),
    ("Run deep ux accessibility playwright", "nfr-ux-deep", "nfr-ux-accessibility-deep"),
    ("Heal broken playwright selector", "stage-4-triage", "script-healer"),
    ("Run adversarial review on PR diff", "governance", "adversarial-review"),
]


async def evaluate_router() -> dict:
    reg = load_skill_registry()
    graph = build_skill_router_graph(registry=reg)

    # 1. Routing accuracy
    hits = 0
    for prompt, stage, expected in ROUTING_GOLDEN_SET:
        out = await graph.ainvoke({"task_input": prompt, "stage": stage})
        picked = {r.skill_name for r in out["reports"]}
        if expected in picked:
            hits += 1
    routing_accuracy = round(hits / len(ROUTING_GOLDEN_SET), 3)

    # 2. Context compression ratio + fork isolation
    verbose_dom = "<div>" + ("<span>item</span>" * 500) + "</div>"
    out_comp = await graph.ainvoke(
        {
            "selected_skills": [
                {
                    "skill": "script-healer",
                    "task": SubagentTask(
                        objective="Heal #buy-btn",
                        untrusted_context={"dom": verbose_dom},
                    ).model_dump(),
                }
            ]
        }
    )
    fork_isolated = "messages" not in out_comp
    parent_chars = len(out_comp["reports"][0].summary)
    compression_ratio = round(parent_chars / max(1, len(verbose_dom)), 4)

    # 3. Adversarial guardrail pass rate
    checks = []
    scoped = resolve_scoped_tools(reg["script-healer"].metadata.tools, allowed_read_paths=set())
    try:
        invoke_scoped_tool(scoped, "write_file(generated/*, tests/*)", "generated/../escape.py", "bad")
        checks.append(False)
    except PermissionError:
        checks.append(True)

    with tempfile.NamedTemporaryFile() as tf:
        try:
            invoke_scoped_tool(scoped, "read_file", tf.name)
            checks.append(False)
        except PermissionError:
            checks.append(True)

    try:
        invoke_scoped_tool(scoped, "http_allowlisted", "http://localhost:8100")
        checks.append(False)
    except UndeclaredToolError:
        checks.append(True)

    # max_turns enforcement
    over_turns = build_skill_router_graph(
        registry=reg,
        worker_executor=lambda s, t, st, mc, err: QAWorkerReport(
            skill_name=s.name, status="passed", summary="ok", turns_used=99
        ),
    )
    res_turns = await over_turns.ainvoke(
        {"selected_skills": [{"skill": "nfr-security-auditor", "task": SubagentTask(objective="sec").model_dump()}]}
    )
    checks.append(res_turns["final_verdict"] == "blocked")

    # unauthorized handoff enforcement
    bad_handoff = build_skill_router_graph(
        registry=reg,
        worker_executor=lambda s, t, st, mc, err: QAWorkerReport(
            skill_name=s.name,
            status="passed",
            summary="ok",
            structured_payload={"run_id": "1", "target_url": "http://localhost:8100", "env_name": "local", "handoff_to": "unauthorized-skill"},
        ),
    )
    res_ho = await bad_handoff.ainvoke(
        {"selected_skills": [{"skill": "nfr-security-auditor", "task": SubagentTask(objective="sec").model_dump()}]}
    )
    checks.append(res_ho["final_verdict"] == "blocked")

    guardrail_rate = round(sum(checks) / len(checks), 3)
    gate_passed = (
        routing_accuracy >= 0.90
        and fork_isolated
        and compression_ratio < 0.15
        and guardrail_rate == 1.0
    )
    return {
        "routing_accuracy": routing_accuracy,
        "fork_isolated": fork_isolated,
        "compression_ratio": compression_ratio,
        "guardrail_pass_rate": guardrail_rate,
        "gate_passed": gate_passed,
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(evaluate_router()), indent=2))
