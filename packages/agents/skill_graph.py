"""Pre-2.3a Skill-to-Subagent Router using LangGraph Send API & isolated SubagentState."""
from __future__ import annotations

from pathlib import Path
import inspect
import operator
from typing import Annotated, Any, Callable, TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send

from packages.agents.llm_router import LLMRouter
from packages.agents.skill_loader import LoadedSkill, list_skill_summaries, load_skill_registry
from packages.agents.skill_router import (
    SCHEMA_REGISTRY,
    assemble_subagent_prompt,
    resolve_model_for_tier,
    resolve_scoped_tools,
)
from packages.agents.swarm_arbiter import deduplicate_swarm_reports, derive_handoff_topic
from packages.core.contracts import (
    ArtifactRef,
    BlackboardEvent,
    QAWorkerReport,
    SubagentAssignmentEvent,
    SubagentRunTrace,
    SubagentTask,
    SwarmHandoffEdge,
)
from packages.core.safety import redact_dlp, validate_target_url

MAX_PARALLEL_SUBAGENTS = 3
MAX_NESTING_DEPTH = 1
MAX_SWARM_HOPS = 3
MAX_REPAIR_ATTEMPTS = 2


def _merge_artifacts(left: dict[str, ArtifactRef], right: dict[str, ArtifactRef]) -> dict[str, ArtifactRef]:
    merged = dict(left)
    merged.update(right)
    return merged


class OrchestratorState(TypedDict, total=False):
    run_id: str
    task_input: str
    stage: str | None
    target_url: str
    env_name: str
    selected_skills: list[dict[str, Any]]
    inline_instructions: list[str]
    reports: Annotated[list[QAWorkerReport], operator.add]
    trace_events: Annotated[list[SubagentAssignmentEvent], operator.add]
    handoff_edges: Annotated[list[SwarmHandoffEdge], operator.add]
    blackboard_events: Annotated[list[BlackboardEvent], operator.add]
    artifacts_by_id: Annotated[dict[str, ArtifactRef], _merge_artifacts]
    final_verdict: str
    run_trace: dict[str, Any] | None


class SubagentState(TypedDict, total=False):
    run_id: str
    skill_name: str
    task: dict[str, Any]
    nesting_depth: int
    hop_depth: int
    visited_skills: list[str]
    reports: Annotated[list[QAWorkerReport], operator.add]
    trace_events: Annotated[list[SubagentAssignmentEvent], operator.add]
    handoff_edges: Annotated[list[SwarmHandoffEdge], operator.add]
    blackboard_events: Annotated[list[BlackboardEvent], operator.add]
    artifacts_by_id: Annotated[dict[str, ArtifactRef], _merge_artifacts]


WorkerExecutor = Callable[[LoadedSkill, SubagentTask, dict[str, Any], dict[str, Any], str | None], QAWorkerReport]


def _default_worker_executor(
    skill: LoadedSkill,
    task: SubagentTask,
    scoped_tools: dict[str, Any],
    model_cfg: dict[str, Any],
    repair_error: str | None = None,
) -> QAWorkerReport:
    """Deterministic offline worker execution preserving budget, schema, and least-privilege bounds."""
    _ = scoped_tools
    sys_prompt = str(model_cfg.get("system_prompt", ""))
    usr_prompt = str(model_cfg.get("user_prompt", ""))
    if not sys_prompt or not usr_prompt:
        raise ValueError("3-layer prompt assembly missing from worker model_cfg")
    return QAWorkerReport(
        skill_name=skill.name,
        status="passed",
        summary=f"[{skill.metadata.model_tier}:{model_cfg.get('primary_model', 'offline')}] Completed '{task.objective}'",
        artifacts=list(task.input_artifacts),
        structured_payload={
            "run_id": f"dry-{skill.name[:8]}",
            "target_url": task.target_url,
            "env_name": task.env_name,
            "skill": skill.name,
            "output_contract": task.output_contract,
            "prompt_chars": len(sys_prompt) + len(usr_prompt),
            "repair_applied": repair_error is not None,
        },
        tokens_used=120,
        cost_usd=0.0005,
        turns_used=1,
    )


def build_live_worker_executor(fallback_app: Any | None = None) -> WorkerExecutor:
    """Return an async WorkerExecutor that routes NFR skills to real runtime workers."""

    async def _live_executor(
        skill: LoadedSkill,
        task: SubagentTask,
        scoped_tools: dict[str, Any],
        model_cfg: dict[str, Any],
        repair_error: str | None = None,
    ) -> QAWorkerReport:
        if skill.name == "nfr-security-auditor":
            from packages.nfr.security_worker import run_security_scan

            sec = await run_security_scan(task.target_url, task.env_name, fallback_app=fallback_app)
            return QAWorkerReport(
                skill_name=skill.name,
                status="passed" if sec.passed else "failed",
                summary=f"Security scan ({'PASSED' if sec.passed else 'FAILED'}): {sec.critical_count} critical, {sec.high_count} high",
                structured_payload=sec.model_dump(),
                turns_used=1,
            )
        if skill.name == "nfr-performance-k6":
            from packages.nfr.performance_worker import run_performance_probe

            perf = await run_performance_probe(task.target_url, task.env_name, fallback_app=fallback_app)
            max_p95 = max((m.p95_ms for m in perf.metrics), default=0.0)
            return QAWorkerReport(
                skill_name=skill.name,
                status="passed" if perf.passed else "failed",
                summary=f"Performance probe ({'PASSED' if perf.passed else 'FAILED'}): p95={max_p95}ms",
                structured_payload=perf.model_dump(),
                turns_used=1,
            )
        if skill.name == "nfr-ux-accessibility":
            from packages.nfr.ux_worker import run_ux_audit

            ux = await run_ux_audit(task.target_url, task.env_name, fallback_app=fallback_app)
            return QAWorkerReport(
                skill_name=skill.name,
                status="passed" if ux.passed else "failed",
                summary=f"UX heuristic audit ({'PASSED' if ux.passed else 'FAILED'}): {len(ux.checks)} checks",
                structured_payload=ux.model_dump(),
                turns_used=1,
            )
        if skill.name == "nfr-ux-accessibility-deep":
            from packages.nfr.ux_deep_worker import run_ux_deep_audit

            deep = await run_ux_deep_audit(task.target_url, task.env_name, fallback_app=fallback_app, run_axe=True)
            return QAWorkerReport(
                skill_name=skill.name,
                status="passed" if deep.overall_passed else "failed",
                summary=f"Deep UX audit ({'PASSED' if deep.overall_passed else 'FAILED'}): {len(deep.flows)} flows",
                structured_payload=deep.model_dump(),
                turns_used=1,
            )
        return _default_worker_executor(skill, task, scoped_tools, model_cfg, repair_error)

    return _live_executor  # type: ignore[return-value]


def build_skill_router_graph(
    router: LLMRouter | None = None,
    registry: dict[str, LoadedSkill] | None = None,
    worker_executor: WorkerExecutor | None = None,
    deterministic_gate: Callable[[QAWorkerReport], str | None] | None = None,
):
    """Compile the LangGraph Send Skill-to-Subagent Router."""
    llm_router = router or LLMRouter()
    skill_registry = registry or load_skill_registry()
    executor = worker_executor or _default_worker_executor

    def planner_node(state: OrchestratorState) -> dict[str, Any]:
        run_id = state.get("run_id") or f"router-{uuid4().hex[:8]}"
        # Deterministic pre-routing: 0 planner tokens if caller already selected skills
        if state.get("selected_skills"):
            return {"run_id": run_id}
        summaries = list_skill_summaries(stage=state.get("stage"))
        task_lower = state.get("task_input", "").lower()
        task_words = [w.strip(".,:;!?") for w in task_lower.split() if len(w.strip(".,:;!?")) >= 4]
        scored: list[tuple[int, str]] = []
        for s in summaries:
            haystack = f"{s['name']} {s['description']}".lower()
            name_tokens = [t for t in s["name"].split("-") if len(t) >= 3]
            score = sum(3 for t in name_tokens if t in task_lower or any(t.startswith(w) or w.startswith(t) for w in task_words))
            score += sum(1 for w in task_words if w in haystack)
            if score > 0:
                scored.append((score, s["name"]))
        scored.sort(key=lambda x: x[0], reverse=True)
        chosen: list[dict[str, Any]] = []
        for _score, name in scored[:1]:
            chosen.append(
                {
                    "skill": name,
                    "task": SubagentTask(
                        objective=state.get("task_input", f"Run {name}"),
                        env_name=state.get("env_name", "local-sandbox"),
                        target_url=state.get("target_url", "http://localhost:8100"),
                        output_contract=skill_registry[name].metadata.output_schema or "QAWorkerReport",
                    ).model_dump(),
                }
            )
        if not chosen and summaries:
            first = summaries[0]["name"]
            chosen.append(
                {
                    "skill": first,
                    "task": SubagentTask(
                        objective=state.get("task_input", f"Run {first}"),
                        env_name=state.get("env_name", "local-sandbox"),
                        target_url=state.get("target_url", "http://localhost:8100"),
                    ).model_dump(),
                }
            )
        return {"run_id": run_id, "selected_skills": chosen}

    def route_skills(state: OrchestratorState) -> list[Send | str]:
        run_id = state.get("run_id") or f"router-{uuid4().hex[:8]}"
        selected = state.get("selected_skills", [])
        for item in selected:
            if item["skill"] not in skill_registry:
                raise ValueError(f"Unknown skill '{item['skill']}'")
        fork_items = [i for i in selected if skill_registry[i["skill"]].metadata.execution == "fork"]
        if len(fork_items) > MAX_PARALLEL_SUBAGENTS:
            raise ValueError(
                f"Parallel subagent fan-out ({len(fork_items)}) exceeds limit ({MAX_PARALLEL_SUBAGENTS})"
            )

        routes: list[Send | str] = []
        has_inline = False
        for item in selected:
            skill = skill_registry[item["skill"]]
            if skill.metadata.execution == "fork":
                routes.append(
                    Send(
                        "skill_subagent_worker",
                        {
                            "run_id": run_id,
                            "skill_name": skill.name,
                            "task": item["task"],
                            "nesting_depth": 1,
                        },
                    )
                )
            else:
                has_inline = True
        if has_inline:
            routes.append("inline_executor")
        return routes

    def inline_executor(state: OrchestratorState) -> dict[str, Any]:
        run_id = state.get("run_id") or "router-inline"
        instructions: list[str] = []
        reports: list[QAWorkerReport] = []
        events: list[SubagentAssignmentEvent] = []
        for item in state.get("selected_skills", []):
            skill = skill_registry[item["skill"]]
            if skill.metadata.execution == "inline":
                events.append(
                    SubagentAssignmentEvent(
                        run_id=run_id,
                        skill_name=skill.name,
                        execution="inline",
                        model_tier=skill.metadata.model_tier,
                        status="started",
                    )
                )
                instructions.append(skill.body)
                reports.append(
                    QAWorkerReport(
                        skill_name=skill.name,
                        status="passed",
                        summary=f"Executed inline skill '{skill.name}'",
                        tokens_used=50,
                        cost_usd=0.0001,
                    )
                )
                events.append(
                    SubagentAssignmentEvent(
                        run_id=run_id,
                        skill_name=skill.name,
                        execution="inline",
                        model_tier=skill.metadata.model_tier,
                        status="completed",
                        turns_used=1,
                    )
                )
        return {"inline_instructions": instructions, "reports": reports, "trace_events": events}

    async def skill_subagent_worker(state: SubagentState) -> dict[str, Any]:
        depth = state.get("nesting_depth", 1)
        if depth > MAX_NESTING_DEPTH:
            raise RuntimeError(f"Subagent nesting depth {depth} exceeds Phase 1 limit ({MAX_NESTING_DEPTH})")

        skill = skill_registry[state["skill_name"]]
        run_id = state.get("run_id") or "router-worker"
        started_event = SubagentAssignmentEvent(
            run_id=run_id,
            skill_name=skill.name,
            execution="fork",
            model_tier=skill.metadata.model_tier,
            status="started",
        )
        task = SubagentTask.model_validate(state["task"])
        validate_target_url(task.target_url)

        allowed_reads = {Path(a.path).resolve() for a in task.input_artifacts}
        scoped_tools = resolve_scoped_tools(skill.metadata.tools, allowed_read_paths=allowed_reads)
        sys_prompt, user_prompt = assemble_subagent_prompt(skill, task)
        model_cfg = {
            **resolve_model_for_tier(llm_router, skill.metadata.model_tier),
            "system_prompt": sys_prompt,
            "user_prompt": user_prompt,
            "max_turns": skill.metadata.max_turns,
            "can_handoff_to": list(skill.metadata.can_handoff_to),
        }

        # Bounded Confidence Loop: Producer -> Deterministic Gate -> max 2 Targeted Repairs (bounded by max_turns)
        max_repairs = min(MAX_REPAIR_ATTEMPTS, max(0, skill.metadata.max_turns - 1))
        repair_err: str | None = None
        report: QAWorkerReport | None = None
        cumulative_turns = 0
        attempts = 0
        for attempt in range(max_repairs + 1):
            raw_res = executor(skill, task, scoped_tools, model_cfg, repair_err)
            report = await raw_res if inspect.isawaitable(raw_res) else raw_res
            cumulative_turns += report.turns_used
            llm_router.check_budget(report.cost_usd, report.tokens_used)

            if cumulative_turns > skill.metadata.max_turns:
                report.status = "blocked"
                report.turns_used = cumulative_turns
                report.summary = redact_dlp(
                    f"Halted: turns_used ({cumulative_turns}) exceeded skill max_turns ({skill.metadata.max_turns})"
                )
                break

            gate_err: str | None = None
            handoff_target = report.structured_payload.get("handoff_to")
            if handoff_target and handoff_target not in skill.metadata.can_handoff_to:
                gate_err = f"Unauthorized handoff_to '{handoff_target}' (allowed: {skill.metadata.can_handoff_to})"

            expected_schema = skill.metadata.output_schema
            if gate_err is None and expected_schema and expected_schema in SCHEMA_REGISTRY and expected_schema != "QAWorkerReport":
                try:
                    SCHEMA_REGISTRY[expected_schema].model_validate(report.structured_payload)
                except Exception as exc:
                    gate_err = f"Schema validation failed for {expected_schema}: {exc}"
            if gate_err is None and deterministic_gate is not None:
                gate_err = deterministic_gate(report)

            if gate_err is None:
                report.repair_attempts = attempt
                report.turns_used = cumulative_turns
                break
            repair_err = gate_err
            attempts = attempt + 1
        else:
            assert report is not None
            report.status = "blocked"
            report.turns_used = cumulative_turns
            report.repair_attempts = attempts - 1
            report.summary = redact_dlp(f"Escalated to HITL after {max_repairs} repair retries: {repair_err}")

        assert report is not None
        report.summary = redact_dlp(report.summary)
        end_status = "completed" if report.status in {"passed", "healed"} else report.status
        finished_event = SubagentAssignmentEvent(
            run_id=run_id,
            skill_name=skill.name,
            execution="fork",
            model_tier=skill.metadata.model_tier,
            status=end_status,  # type: ignore[arg-type]
            turns_used=report.turns_used,
            repair_attempts=report.repair_attempts,
            fallback_used=report.fallback_used,
            latency_ms=report.latency_ms,
        )
        art_map = {a.artifact_id: a for a in report.artifacts}
        handoff_target = report.structured_payload.get("handoff_to") if report.status in {"passed", "healed"} else None
        if handoff_target and handoff_target in skill.metadata.can_handoff_to and handoff_target in skill_registry:
            hop_depth = int(state.get("hop_depth", 0)) + 1
            visited = list(state.get("visited_skills", [skill.name]))
            if hop_depth > MAX_SWARM_HOPS or handoff_target in visited:
                report.status = "blocked"
                report.summary = redact_dlp(
                    f"Halted swarm handoff to '{handoff_target}': hop/cycle limit ({hop_depth}/{MAX_SWARM_HOPS})"
                )
                finished_event.status = "blocked"
                return {
                    "reports": [report],
                    "trace_events": [started_event, finished_event],
                    "artifacts_by_id": art_map,
                }
            topic = derive_handoff_topic(skill.name, handoff_target)
            edge = SwarmHandoffEdge(
                from_skill=skill.name,
                to_skill=handoff_target,
                topic=topic,
                hop_depth=hop_depth,
            )
            bb_ev = BlackboardEvent(
                event_id=f"bb-{uuid4().hex[:8]}",
                run_id=run_id,
                topic=topic,  # type: ignore[arg-type]
                source_skill=skill.name,
                target_skill=handoff_target,
                dedup_key=str(report.structured_payload.get("dedup_key") or ""),
                payload={"summary": report.summary[:200]},
            )
            next_task = SubagentTask(
                objective=str(report.structured_payload.get("handoff_objective") or f"Handle {topic} from {skill.name}"),
                env_name=task.env_name,
                target_url=task.target_url,
                input_artifacts=list(report.artifacts) or list(task.input_artifacts),
                output_contract=skill_registry[handoff_target].metadata.output_schema or "QAWorkerReport",
            ).model_dump()
            return Command(
                goto=[
                    Send(
                        "skill_subagent_worker",
                        {
                            "run_id": run_id,
                            "skill_name": handoff_target,
                            "task": next_task,
                            "nesting_depth": 1,
                            "hop_depth": hop_depth,
                            "visited_skills": [*visited, handoff_target],
                        },
                    )
                ],
                update={
                    "reports": [report],
                    "trace_events": [started_event, finished_event],
                    "handoff_edges": [edge],
                    "blackboard_events": [bb_ev],
                    "artifacts_by_id": art_map,
                },
            )
        return {"reports": [report], "trace_events": [started_event, finished_event], "artifacts_by_id": art_map}

    def synthesizer_node(state: OrchestratorState) -> dict[str, Any]:
        run_id = state.get("run_id") or "router-run"
        raw_reports = state.get("reports", [])
        reports, _deduped_count = deduplicate_swarm_reports(raw_reports)
        total_tokens = sum(r.tokens_used for r in raw_reports)
        total_cost = sum(r.cost_usd for r in raw_reports)
        llm_router.check_budget(total_cost, total_tokens)

        if any(r.status in {"failed", "blocked"} for r in reports):
            verdict = "blocked" if any(r.status == "blocked" for r in reports) else "failed"
        else:
            verdict = "passed"
        trace = SubagentRunTrace(
            run_id=run_id,
            final_verdict=verdict,
            events=list(state.get("trace_events", [])),
            handoff_edges=list(state.get("handoff_edges", [])),
            blackboard_events=list(state.get("blackboard_events", [])),
            deduped_count=_deduped_count,
            fallback_count=sum(1 for r in reports if r.fallback_used),
            total_latency_ms=round(sum(r.latency_ms for r in reports), 2),
        ).model_dump()
        return {"final_verdict": verdict, "run_trace": trace}

    builder = StateGraph(OrchestratorState)
    builder.add_node("planner", planner_node)
    builder.add_node("skill_subagent_worker", skill_subagent_worker)
    builder.add_node("inline_executor", inline_executor)
    builder.add_node("synthesizer", synthesizer_node)

    builder.add_edge(START, "planner")
    builder.add_conditional_edges("planner", route_skills, ["skill_subagent_worker", "inline_executor"])
    builder.add_edge("skill_subagent_worker", "synthesizer")
    builder.add_edge("inline_executor", "synthesizer")
    builder.add_edge("synthesizer", END)

    return builder.compile()
