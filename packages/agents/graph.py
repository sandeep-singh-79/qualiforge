"""Core LangGraph Pipeline with SqliteSaver HITL checkpoints (LLD.md Section 4)."""
from __future__ import annotations

import ast
import json
import logging
import re
from pathlib import Path
from typing import Any, Literal, TypedDict

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph

from packages.agents.ambiguity import audit_story_invest
from packages.agents.generator import (
    generate_generation_gaps,
    generate_manual_cases_from_plan,
    generate_tests_from_plan,
    generation_status,
)
from packages.agents.healer import diagnose_and_propose_heal
from packages.agents.llm_router import LLMRouter
from packages.agents.planner import build_risk_test_plan
from packages.agents.skill_loader import load_skill
from packages.agents.triage import cluster_and_draft_defects
from packages.connectors.protocols import IssueTrackerProtocol, TestManagementProtocol
from packages.core.code_graph import query_code_graph
from packages.core.contracts import (
    DefectDraft,
    ExecutionResult,
    HumanSteeringEvent,
    RiskTestPlan,
    SiteExplorationReport,
    TestProposal,
)
from packages.core.db import get_engine, init_db
from packages.core.outbox import enqueue_sync, flush_outbox
from packages.core.planning_memory import log_decision
from packages.core.safety import validate_target_url
from packages.runners.explorer import explore_site
from packages.runners.flake_runner import run_proposals_5x5

logger = logging.getLogger(__name__)
REPO_ROOT = Path(__file__).resolve().parents[2]

STAGE_INPUT_BUDGET_BYTES: dict[str, int] = {
    "ambiguity": 80_000,
    "risk_plan": 120_000,
    "generate": 140_000,
    "triage": 180_000,
}


class PipelineState(TypedDict, total=False):
    run_id: str
    jira_key: str
    commit_sha: str
    target_url: str
    env_name: str
    feature_flags: dict[str, bool]
    mode: Literal["hitl", "autonomous"]
    autonomous_external_writes_enabled: bool
    autonomous_external_writes_verified: bool
    autonomous_verification_reasons: list[str]
    issue: dict
    delivered_issues: list[dict]
    ambiguity_report: dict | None
    risk_plan: dict | None
    exploration_report: dict | None
    steering: dict | None
    changed_files: list[str]
    aut_code_root: str | None
    tokens_used: int
    cost_usd: float
    fallback_count: int
    total_latency_ms: float
    manual_cases: list[dict]
    proposals: list[dict]
    execution_results: list[dict]
    defect_drafts: list[dict]
    heal_proposals: list[dict]
    generation_gaps: list[dict]
    generation_status: str
    auto_synced_ids: list[str]
    status: str
    compact_execution_summary: list[dict[str, Any]]
    compact_defect_summary: list[dict[str, Any]]
    autonomous_write_guard: dict[str, Any]
    stage_budget_events: list[dict[str, Any]]


def _json_size_bytes(obj: Any) -> int:
    return len(json.dumps(obj, default=str, ensure_ascii=False).encode("utf-8"))


def _check_stage_budget(stage: str, payload: Any) -> dict[str, Any] | None:
    limit = STAGE_INPUT_BUDGET_BYTES.get(stage, 0)
    if limit <= 0:
        return None
    size = _json_size_bytes(payload)
    if size <= limit:
        return None
    return {
        "stage": stage,
        "input_bytes": size,
        "budget_bytes": limit,
        "status": "over_budget",
        "hint": "Reduce payload by using compact summaries or artifact pointers.",
    }


def _enforce_stage_budget(stage: str, payload: Any) -> None:
    event = _check_stage_budget(stage, payload)
    if event:
        raise RuntimeError(
            f"Stage budget exceeded for {event['stage']}: "
            f"{event['input_bytes']} > {event['budget_bytes']} bytes"
        )


def _compact_execution_summary(results: list[ExecutionResult]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in results:
        out.append(
            {
                "test_id": r.test_id,
                "status": "pass" if r.passed_count == r.total_runs else "fail",
                "pass_rate": f"{r.passed_count}/{r.total_runs}",
                "flake_score": r.flake_score,
                "failure_summary": (r.failure_summary or "")[:160],
            }
        )
    return out


def extract_diff_symbols(changed_files: list[str], repo_root: Path | None = None) -> set[str]:
    """Extract normalized path stems and defined symbols/routes from changed files."""
    symbols: set[str] = set()
    root = repo_root or Path.cwd()
    for raw in changed_files:
        rel = raw.strip()
        if not rel:
            continue
        p = Path(rel)
        if p.stem and p.stem not in {"__init__", "index", "main"}:
            symbols.add(p.stem.lower())
        symbols.add(rel.lower())
        candidate = p if p.is_absolute() else (root / p)
        if candidate.is_file() and candidate.suffix in {".py", ".ts", ".tsx", ".js"}:
            try:
                src = candidate.read_text(encoding="utf-8", errors="ignore")
                if candidate.suffix == ".py":
                    tree = ast.parse(src)
                    for node in ast.walk(tree):
                        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                            symbols.add(node.name.lower())
                else:
                    for m in re.findall(r"(?:function|class|const|export\s+(?:async\s+)?function)\s+([A-Za-z_][A-Za-z0-9_]*)", src):
                        symbols.add(m.lower())
                for route in re.findall(r"['\"](/api/[a-zA-Z0-9_/{}/-]+)['\"]", src):
                    symbols.add(route.lower())
            except Exception:  # noqa: BLE001
                pass
    return symbols


def expand_impacted_symbols(
    changed_files: list[str],
    *,
    repo_root: Path | None = None,
    max_depth: int = 2,
    refresh: bool = True,
) -> set[str]:
    """Expand changed-file symbols through the persisted code graph cache when available."""
    seeds = extract_diff_symbols(changed_files, repo_root=repo_root)
    if not seeds:
        return set()
    root = repo_root or REPO_ROOT
    try:
        engine = get_engine(f"sqlite:///{root / 'pipeline.db'}")
        init_db(engine)
        query = query_code_graph(
            engine,
            root,
            symbols=sorted(seeds),
            max_depth=max_depth,
            refresh=refresh,
            prefer_live_mcp=True,
        )
        expanded = {
            str(node.get("symbol", "")).lower()
            for node in query.get("nodes", [])
            if isinstance(node, dict) and str(node.get("symbol", "")).strip()
        }
        return expanded or seeds
    except Exception as exc:  # noqa: BLE001
        logger.warning("Code graph expansion unavailable; using local symbol extraction: %s", exc)
        return seeds


def is_proposal_impacted(
    proposal: TestProposal | dict[str, Any],
    changed_files: list[str],
    repo_root: Path | None = None,
    precomputed_symbols: set[str] | None = None,
) -> bool:
    """Return True if proposal is P0 smoke or matches changed file stems/AST symbols."""
    priority = proposal.priority if isinstance(proposal, TestProposal) else proposal.get("priority", "")
    if priority == "P0":
        return True
    if not changed_files:
        return True
    symbols = precomputed_symbols if precomputed_symbols is not None else expand_impacted_symbols(changed_files, repo_root=repo_root)
    if not symbols:
        return True
    haystack = " ".join(
        [
            proposal.target_file_path if isinstance(proposal, TestProposal) else str(proposal.get("target_file_path", "")),
            proposal.title if isinstance(proposal, TestProposal) else str(proposal.get("title", "")),
            proposal.code_diff if isinstance(proposal, TestProposal) else str(proposal.get("code_diff", "")),
        ]
    ).lower()
    return any(sym in haystack for sym in symbols)


def build_pipeline_graph(
    jira: IssueTrackerProtocol,
    tm: TestManagementProtocol,
    target_app: Any,
    checkpoint_db_path: str | Path = ":memory:",
    artifact_root: Path | None = None,
    llm_api_key: str | None = None,
    aut_code_root: Path | None = None,
    engine: Any | None = None,
):
    """Compile the LangGraph STLC pipeline with SqliteSaver."""

    router = LLMRouter()

    async def ingest_node(state: PipelineState) -> dict:
        validate_target_url(state["target_url"])
        router.check_budget(float(state.get("cost_usd", 0.0)), int(state.get("tokens_used", 0)))
        issue = await jira.get_issue(state["jira_key"])
        delivered = await jira.list_delivered_issues(issue["project"])
        return {"issue": issue, "delivered_issues": delivered, "status": "running"}

    async def ambiguity_node(state: PipelineState) -> dict:
        _enforce_stage_budget("ambiguity", {"issue": state.get("issue"), "delivered_issues": state.get("delivered_issues", [])})
        tokens = int(state.get("tokens_used", 0))
        cost = float(state.get("cost_usd", 0.0))
        fallbacks = int(state.get("fallback_count", 0))
        latency = float(state.get("total_latency_ms", 0.0))
        llm_res: dict | None = None
        if llm_api_key:
            skill = load_skill("invest-ambiguity-auditor")
            llm_res, usage = await router.invoke_json_skill_with_usage("invest_auditor", skill.body, str(state["issue"]), api_key=llm_api_key)
            tokens += int(usage.get("tokens_used", 0))
            cost += float(usage.get("cost_usd", 0.0))
            fallbacks += 1 if usage.get("fallback_used") else 0
            latency += float(usage.get("latency_ms", 0.0))
            router.check_budget(cost, tokens)
        report = audit_story_invest(state["issue"], state.get("delivered_issues", []))
        if isinstance(llm_res, dict):
            if isinstance(llm_res.get("invest_score"), (int, float)):
                report.invest_score = max(0, min(12, int(llm_res["invest_score"])))
            if isinstance(llm_res.get("proceed_recommended"), bool):
                report.proceed_recommended = llm_res["proceed_recommended"]
            if isinstance(llm_res.get("testable_score"), (int, float)):
                report.testable_score = max(0, min(2, int(llm_res["testable_score"])))
        status = "running" if report.proceed_recommended else "needs_po_clarification"
        return {
            "ambiguity_report": report.model_dump(),
            "status": status,
            "generation_status": None if report.proceed_recommended else "needs_po_clarification",
            "tokens_used": tokens,
            "cost_usd": round(cost, 6),
            "fallback_count": fallbacks,
            "total_latency_ms": round(latency, 2),
        }

    def route_after_ambiguity(state: PipelineState) -> str:
        if state.get("status") == "needs_po_clarification":
            return END
        return "risk_plan"

    async def risk_plan_node(state: PipelineState) -> dict:
        steering_data = state.get("steering")
        steering = HumanSteeringEvent.model_validate(steering_data) if steering_data else None
        issues = [state["issue"]]
        if steering and steering.added_jira_keys:
            for extra_key in steering.added_jira_keys:
                issues.append(await jira.get_issue(extra_key))
        existing = await tm.list_cases(state["issue"]["project"])
        _enforce_stage_budget("risk_plan", {"issues": issues, "existing_cases": existing})
        tokens = int(state.get("tokens_used", 0))
        cost = float(state.get("cost_usd", 0.0))
        fallbacks = int(state.get("fallback_count", 0))
        latency = float(state.get("total_latency_ms", 0.0))
        llm_res: dict | None = None
        if llm_api_key:
            skill = load_skill("risk-based-planner")
            llm_res, usage = await router.invoke_json_skill_with_usage("risk_planner", skill.body, str(state["issue"]), api_key=llm_api_key)
            tokens += int(usage.get("tokens_used", 0))
            cost += float(usage.get("cost_usd", 0.0))
            fallbacks += 1 if usage.get("fallback_used") else 0
            latency += float(usage.get("latency_ms", 0.0))
            router.check_budget(cost, tokens)
        plan = build_risk_test_plan(
            issues=issues,
            existing_cases=existing,
            steering=steering,
            artifact_dir=(artifact_root or Path("artifacts")) / state["run_id"],
        )
        if isinstance(llm_res, dict):
            if isinstance(llm_res.get("out_of_scope"), list) and llm_res["out_of_scope"]:
                plan.out_of_scope = [str(o) for o in llm_res["out_of_scope"]]
        return {
            "risk_plan": plan.model_dump(),
            "tokens_used": tokens,
            "cost_usd": round(cost, 6),
            "fallback_count": fallbacks,
            "total_latency_ms": round(latency, 2),
        }

    async def explore_node(state: PipelineState) -> dict:
        use_fallback = target_app if state["target_url"].rstrip("/") == "http://localhost:8100" else None
        raw_root = state.get("aut_code_root")
        resolved_aut_root = Path(raw_root) if raw_root else aut_code_root
        report = explore_site(state["target_url"], fallback_app=use_fallback, aut_code_root=resolved_aut_root)
        return {"exploration_report": report.model_dump()}

    async def generate_node(state: PipelineState) -> dict:
        _enforce_stage_budget("generate", {"risk_plan": state.get("risk_plan"), "exploration_report": state.get("exploration_report")})
        plan = RiskTestPlan.model_validate(state["risk_plan"])
        steering_data = state.get("steering")
        steering = HumanSteeringEvent.model_validate(steering_data) if steering_data else None
        exp_data = state.get("exploration_report")
        exploration = SiteExplorationReport.model_validate(exp_data) if exp_data else None
        manual = generate_manual_cases_from_plan(plan, exploration=exploration)
        proposals = generate_tests_from_plan(plan, steering=steering, exploration=exploration)
        gaps = generate_generation_gaps(plan)
        return {
            "manual_cases": [m.model_dump() for m in manual],
            "proposals": [p.model_dump() for p in proposals],
            "generation_gaps": [g.model_dump() for g in gaps],
            "generation_status": generation_status(plan),
        }

    async def execute_5x5_node(state: PipelineState) -> dict:
        proposals = [TestProposal.model_validate(p) for p in state["proposals"]]
        changed = [f.strip() for f in (state.get("changed_files") or []) if f.strip()]
        if changed:
            root = Path(state["aut_code_root"]) if state.get("aut_code_root") else REPO_ROOT
            impacted_symbols = expand_impacted_symbols(changed, repo_root=root)
            proposals = [
                p
                for p in proposals
                if is_proposal_impacted(
                    p,
                    changed,
                    repo_root=root,
                    precomputed_symbols=impacted_symbols,
                )
            ]
        use_app = target_app if state["target_url"].rstrip("/") == "http://localhost:8100" else None
        results = run_proposals_5x5(
            run_id=state["run_id"],
            proposals=proposals,
            target_app=use_app,
            base_url=state["target_url"],
            artifact_root=artifact_root,
        )
        return {"execution_results": [r.model_dump() for r in results]}

    async def triage_node(state: PipelineState) -> dict:
        _enforce_stage_budget("triage", {"execution_results": state.get("execution_results"), "proposals": state.get("proposals")})
        results = [ExecutionResult.model_validate(r) for r in state["execution_results"]]
        proposals = [TestProposal.model_validate(p) for p in state["proposals"]]
        drafts = cluster_and_draft_defects(
            jira_key=state["jira_key"],
            results=results,
            commit_sha=state.get("commit_sha", "local"),
        )
        exp_data = state.get("exploration_report") or {}
        ui_ids = [e.get("id") for e in exp_data.get("ui_elements", []) if e.get("id")]
        heals = diagnose_and_propose_heal(results, proposals, available_ui_ids=ui_ids)

        auto_synced: list[str] = []
        mode = state.get("mode", "hitl")
        autonomous_writes_enabled = bool(state.get("autonomous_external_writes_enabled", False))
        autonomous_writes_verified = bool(state.get("autonomous_external_writes_verified", False))
        verification_reasons = [str(r) for r in state.get("autonomous_verification_reasons", [])]
        autonomous_write_guard = {
            "mode": mode,
            "external_writes_enabled": autonomous_writes_enabled,
            "external_writes_verified": autonomous_writes_verified,
            "external_writes_performed": False,
            "reasons": verification_reasons,
        }
        writes_attempted = False

        def _audit_autonomous_write(decision: str, rationale: str, alternatives: list[str] | None = None) -> None:
            if engine is None:
                return
            log_decision(
                engine,
                run_id=state["run_id"],
                jira_key=state["jira_key"],
                commit_sha=state.get("commit_sha", "local"),
                category="autonomous_write",
                decision=decision,
                rationale=rationale,
                owner="system",
                alternatives=alternatives or [],
            )

        if mode == "autonomous" and autonomous_writes_enabled and autonomous_writes_verified:
            plan = RiskTestPlan.model_validate(state["risk_plan"])
            plan_idem = f"auto-plan-{plan.plan_id}"
            writes_attempted = True
            if engine is not None:
                enqueue_sync(engine, plan_idem, "testrail", "upsert_test_plan", plan.model_dump())
                res_plan = await flush_outbox(
                    engine,
                    lambda row: tm.upsert_test_plan(RiskTestPlan.model_validate_json(row.payload_json), row.idempotency_key),
                    idempotency_key=plan_idem,
                )
                if res_plan and res_plan[0].get("external_id"):
                    auto_synced.append(str(res_plan[0]["external_id"]))
                    _audit_autonomous_write(
                        "upsert_test_plan:synced",
                        "Autonomous test plan synced to external test management system.",
                        [f"idempotency_key={plan_idem}", f"external_id={res_plan[0]['external_id']}"],
                    )
                else:
                    _audit_autonomous_write(
                        "upsert_test_plan:attempted",
                        "Autonomous test plan write attempted; connector returned no external id.",
                        [f"idempotency_key={plan_idem}"],
                    )
            else:
                auto_synced.append(await tm.upsert_test_plan(plan, plan_idem))
                _audit_autonomous_write(
                    "upsert_test_plan:synced",
                    "Autonomous test plan synced via direct adapter call.",
                    [f"idempotency_key={plan_idem}"],
                )

            proposals_by_id = {p.ac_id: p for p in proposals}
            for res in results:
                prop = proposals_by_id.get(res.test_id)
                if prop is None:
                    continue
                if res.passed_count == res.total_runs:
                    case_idem = f"auto-case-{prop.ac_id}"
                    writes_attempted = True
                    if engine is not None:
                        enqueue_sync(engine, case_idem, "testrail", "upsert_case", prop.model_dump())
                        res_case = await flush_outbox(
                            engine,
                            lambda row: tm.upsert_case(TestProposal.model_validate_json(row.payload_json), row.idempotency_key),
                            idempotency_key=case_idem,
                        )
                        if res_case and res_case[0].get("external_id"):
                            auto_synced.append(str(res_case[0]["external_id"]))
                            _audit_autonomous_write(
                                "upsert_case:synced",
                                "Autonomous test case synced to external test management system.",
                                [f"idempotency_key={case_idem}", f"ac_id={prop.ac_id}", f"external_id={res_case[0]['external_id']}"],
                            )
                        else:
                            _audit_autonomous_write(
                                "upsert_case:attempted",
                                "Autonomous test case write attempted; connector returned no external id.",
                                [f"idempotency_key={case_idem}", f"ac_id={prop.ac_id}"],
                            )
                    else:
                        auto_synced.append(await tm.upsert_case(prop, case_idem))
                        _audit_autonomous_write(
                            "upsert_case:synced",
                            "Autonomous test case synced via direct adapter call.",
                            [f"idempotency_key={case_idem}", f"ac_id={prop.ac_id}"],
                        )

            for d in drafts:
                d.approval_status = "synced"
                writes_attempted = True
                if engine is not None:
                    enqueue_sync(engine, d.idempotency_key, "jira", "create_defect", d.model_dump())
                    res_def = await flush_outbox(
                        engine,
                        lambda row: jira.create_defect(DefectDraft.model_validate_json(row.payload_json)),
                        idempotency_key=d.idempotency_key,
                    )
                    if res_def and res_def[0].get("external_id"):
                        auto_synced.append(str(res_def[0]["external_id"]))
                        _audit_autonomous_write(
                            "create_defect:synced",
                            "Autonomous defect synced to external issue tracker.",
                            [f"idempotency_key={d.idempotency_key}", f"external_id={res_def[0]['external_id']}"],
                        )
                    else:
                        _audit_autonomous_write(
                            "create_defect:attempted",
                            "Autonomous defect write attempted; connector returned no external id.",
                            [f"idempotency_key={d.idempotency_key}"],
                        )
                else:
                    auto_synced.append(await jira.create_defect(d))
                    _audit_autonomous_write(
                        "create_defect:synced",
                        "Autonomous defect synced via direct adapter call.",
                        [f"idempotency_key={d.idempotency_key}"],
                    )
            if not writes_attempted:
                _audit_autonomous_write(
                    "no_op",
                    "Autonomous writes verified and enabled, but no proposals or defects qualified for external sync.",
                )
            autonomous_write_guard["external_writes_performed"] = writes_attempted
            final_status = "autonomous_completed"
        elif mode == "autonomous":
            if not autonomous_writes_enabled and "autonomous_external_writes_disabled" not in verification_reasons:
                autonomous_write_guard["reasons"].append("autonomous_external_writes_disabled")
            _audit_autonomous_write(
                "blocked",
                "Autonomous external writes blocked by verification gate.",
                [str(r) for r in autonomous_write_guard.get("reasons", [])],
            )
            final_status = "awaiting_sync_hitl" if drafts else "completed"
        else:
            final_status = "awaiting_sync_hitl" if drafts else "completed"

        compact_exec = _compact_execution_summary(results)
        compact_defects = [
            {
                "idempotency_key": d.idempotency_key,
                "classification": d.classification,
                "summary": d.summary[:160],
                "approval_status": d.approval_status,
            }
            for d in drafts
        ]
        return {
            "defect_drafts": [d.model_dump() for d in drafts],
            "heal_proposals": [h.model_dump() for h in heals],
            "compact_execution_summary": compact_exec,
            "compact_defect_summary": compact_defects,
            "auto_synced_ids": auto_synced,
            "autonomous_write_guard": autonomous_write_guard,
            "status": final_status,
        }

    builder = StateGraph(PipelineState)
    builder.add_node("ingest", ingest_node)
    builder.add_node("ambiguity", ambiguity_node)
    builder.add_node("risk_plan", risk_plan_node)
    builder.add_node("explore", explore_node)
    builder.add_node("generate", generate_node)
    builder.add_node("execute_5x5", execute_5x5_node)
    builder.add_node("triage", triage_node)

    builder.add_edge(START, "ingest")
    builder.add_edge("ingest", "ambiguity")
    builder.add_conditional_edges("ambiguity", route_after_ambiguity, {"risk_plan": "risk_plan", END: END})
    builder.add_edge("risk_plan", "explore")
    builder.add_edge("explore", "generate")
    builder.add_edge("generate", "execute_5x5")
    builder.add_edge("execute_5x5", "triage")
    builder.add_edge("triage", END)

    conn = aiosqlite.connect(str(checkpoint_db_path))
    checkpointer = AsyncSqliteSaver(conn)
    return builder.compile(checkpointer=checkpointer)
