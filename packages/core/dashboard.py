"""Decision-focused STLC Dashboard aggregation backed by persisted SQLite state."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any

from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from packages.agents.campaign_runner import serialize_campaign_definition
from packages.core.db import get_concurrency_metrics
from packages.core.environments import list_environments
from packages.core.models import (
    CampaignDefinition,
    CampaignRun,
    DecisionLogRow,
    Defect,
    ExecutionPlanRow,
    SyncOutbox,
    TestRun,
)
from packages.agents.release_readiness import evaluate_release_readiness
from packages.core.traceability import (
    get_latest_nfr_report,
    get_latest_subagent_trace,
    get_traceability_graph,
)


def _cutoff_for_window(window: str) -> datetime | None:
    now = datetime.now(timezone.utc)
    if window == "24h":
        return now - timedelta(hours=24)
    if window == "7d":
        return now - timedelta(days=7)
    return None


def _parse_iso(ts: Any) -> datetime | None:
    if isinstance(ts, datetime):
        return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
    if isinstance(ts, str) and ts:
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _in_window(ts: Any, cutoff: datetime | None) -> bool:
    if cutoff is None:
        return True
    dt = _parse_iso(ts)
    if dt is None:
        return True
    return dt >= cutoff


def build_dashboard_payload(
    engine: Engine,
    *,
    version: str = "v1.0",
    window: str = "all",
    waivers: list[Any] | None = None,
    artifact_dir: Path | None = None,
    configured_providers: int = 0,
    configured_integrations: int = 0,
    circuit_breakers: dict[str, Any] | None = None,
    active_sprint_readiness: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble the complete decision-focused Dashboard control-plane payload."""
    win = window if window in {"24h", "7d", "all"} else "all"
    cutoff = _cutoff_for_window(win)
    now_iso = datetime.now(timezone.utc).isoformat()

    trace = get_traceability_graph(engine)
    rel = evaluate_release_readiness(engine, version, waivers=waivers or [], artifact_dir=artifact_dir)

    reqs = trace["requirements"]
    tests = trace["tests"]
    runs = trace["runs"]
    defects = trace["defects"]

    # Window-filtered runs & defects for time-dependent Quality Metrics
    window_runs = [r for r in runs if _in_window(r.get("created_at"), cutoff)]
    total_runs_count = len(window_runs)
    passed_runs_count = sum(1 for r in window_runs if r["passed_count"] == r["total_runs"])
    exec_pass_pct = round((passed_runs_count / total_runs_count) * 100.0, 1) if total_runs_count else 100.0

    # Overall flake-free pct (preserved for backward compat)
    all_flake_free = sum(1 for r in runs if r["passed_count"] == r["total_runs"])
    flake_free_pct = round((all_flake_free / len(runs) * 100.0), 1) if runs else 100.0

    # Requirement & Test Coverage (unfiltered current state)
    covered_count = 0
    needs_attention_count = 0
    not_tested_count = 0
    for r in reqs:
        linked = [
            t for t in tests
            if t.get("requirement_id") == r["id"] or r["jira_key"].upper() in t["title"].upper()
        ]
        if r.get("status") == "needs_po_clarification":
            needs_attention_count += 1
        elif linked:
            covered_count += 1
        else:
            not_tested_count += 1
    req_total = len(reqs)
    cov_pct = round((covered_count / req_total) * 100.0, 1) if req_total else 0.0

    window_defects = [d for d in defects if _in_window(d.get("created_at"), cutoff)]
    open_critical_defects = sum(
        1 for d in window_defects if d.get("approval_status") in {"pending", "approved", "synced"}
    )

    by_type = {
        "manual": sum(1 for t in tests if t["test_type"] == "manual"),
        "api": sum(1 for t in tests if t["test_type"] == "api"),
        "sql": sum(1 for t in tests if t["test_type"] == "sql"),
        "ui": sum(1 for t in tests if t["test_type"] in ("ui", "a11y")),
    }

    latest_nfr = get_latest_nfr_report(engine)
    latest_trace = get_latest_subagent_trace(engine)

    # Query outbox, campaigns, execution plan, decision logs, and environments
    with Session(engine) as session:
        outbox_alerts = session.exec(
            select(SyncOutbox).where(SyncOutbox.status.in_(["failed", "dead_letter"]))  # type: ignore[attr-defined]
        ).all()

        camp_defs = session.exec(
            select(CampaignDefinition).order_by(CampaignDefinition.created_at.desc())  # type: ignore[arg-type]
        ).all()
        camp_items: list[dict[str, Any]] = []
        camp_completed = 0
        camp_in_progress = 0
        camp_pending = 0
        for cd in camp_defs:
            latest_run = session.exec(
                select(CampaignRun)
                .where(CampaignRun.campaign_id == cd.id)
                .order_by(CampaignRun.created_at.desc())  # type: ignore[arg-type]
            ).first()
            serialized = serialize_campaign_definition(cd, latest_run)
            camp_items.append(serialized)
            if latest_run is None:
                camp_pending += 1
            elif latest_run.status == "completed":
                camp_completed += 1
            else:
                camp_in_progress += 1

        latest_plan = session.exec(
            select(ExecutionPlanRow).order_by(ExecutionPlanRow.updated_at.desc())  # type: ignore[arg-type]
        ).first()
        decision_rows = session.exec(
            select(DecisionLogRow).order_by(DecisionLogRow.created_at.desc()).limit(25)  # type: ignore[arg-type]
        ).all()
        test_run_rows = session.exec(
            select(TestRun).order_by(TestRun.created_at.desc()).limit(25)  # type: ignore[arg-type]
        ).all()
        defect_with_ts = session.exec(
            select(Defect, TestRun.created_at)
            .join(TestRun, Defect.run_id == TestRun.id)
            .order_by(TestRun.created_at.desc())  # type: ignore[arg-type]
            .limit(25)
        ).all()

    # Environment status (read-only visibility)
    envs = list_environments(engine)
    default_env = next((e for e in envs if e.is_default), envs[0] if envs else None)
    env_info = {
        "name": default_env.name if default_env else "local-sandbox",
        "base_url": default_env.base_url if default_env else "http://localhost:8100",
        "is_prod": bool(default_env.is_prod) if default_env else False,
        "status_label": "prod-locked" if (default_env and default_env.is_prod) else "sandbox",
    }

    # Action Centre: operational alerts + QA workflow actions
    action_centre: list[dict[str, Any]] = []
    for ob in outbox_alerts:
        action_centre.append(
            {
                "id": f"outbox-{ob.id}",
                "category": "operational_alert",
                "severity": "critical" if ob.status == "dead_letter" else "high",
                "title": f"Sync {ob.status}: {ob.target_system}.{ob.operation}",
                "description": ob.last_error or f"Idempotency key {ob.idempotency_key} requires attention.",
                "source": f"sync_outbox:{ob.idempotency_key}",
                "owner": "platform-ops",
                "recommended_action": "Inspect & replay in Configs -> Outbox",
                "target_tab": "configs",
                "timestamp": ob.created_at.isoformat(),
            }
        )

    for r in reqs:
        if r.get("status") == "needs_po_clarification":
            action_centre.append(
                {
                    "id": f"clarify-{r['jira_key']}",
                    "category": "qa_workflow",
                    "severity": "high",
                    "title": f"Clarify {r['jira_key']} acceptance criteria",
                    "description": r.get("title", ""),
                    "source": f"requirement:{r['jira_key']}",
                    "owner": r.get("assignee") or "Unassigned",
                    "recommended_action": "Review ambiguity & post Jira comment",
                    "target_tab": "requirements",
                    "timestamp": str(r.get("updated_at") or now_iso),
                }
            )

    if latest_nfr is None or not latest_nfr.get("overall_passed", False):
        action_centre.append(
            {
                "id": "nfr-verification",
                "category": "qa_workflow",
                "severity": "medium",
                "title": "Execute or resolve NFR verification" if latest_nfr is None else "NFR suite has failing checks",
                "description": "Security, Performance, and UX/Accessibility verification gate.",
                "source": f"nfr:{latest_nfr['run_id']}" if latest_nfr else "nfr:none",
                "owner": "qa-lead",
                "recommended_action": "Run NFR Specialists",
                "target_tab": "nfr",
                "timestamp": now_iso,
            }
        )

    if not_tested_count > 0:
        action_centre.append(
            {
                "id": "uncovered-reqs",
                "category": "qa_workflow",
                "severity": "medium",
                "title": f"Review {not_tested_count} uncovered requirement(s)",
                "description": "Requirements exist without linked automated or manual tests.",
                "source": "traceability:coverage",
                "owner": "qa-lead",
                "recommended_action": "Inspect Traceability matrix",
                "target_tab": "traceability",
                "timestamp": now_iso,
            }
        )

    # Agentic Pipeline Progress from ExecutionPlanRow
    pipeline_progress: dict[str, Any] = {
        "run_id": latest_plan.run_id if latest_plan else None,
        "jira_key": latest_plan.jira_key if latest_plan else None,
        "status": latest_plan.status if latest_plan else "idle",
        "updated_at": latest_plan.updated_at.isoformat() if latest_plan else None,
        "steps": json.loads(latest_plan.steps_json) if latest_plan and latest_plan.steps_json else [],
    }

    # Recent Activity from DecisionLog, TestRun, Defect (window-filtered)
    recent_activity: list[dict[str, Any]] = []
    for dl in decision_rows:
        if _in_window(dl.created_at, cutoff):
            recent_activity.append(
                {
                    "id": f"dec-{dl.id}",
                    "timestamp": dl.created_at.isoformat(),
                    "kind": f"decision:{dl.category}",
                    "title": f"{dl.jira_key}: {dl.decision}",
                    "detail": dl.rationale or dl.owner,
                    "source": f"decision_log:{dl.id}",
                    "target_tab": "traceability",
                }
            )
    for tr in test_run_rows:
        if _in_window(tr.created_at, cutoff):
            recent_activity.append(
                {
                    "id": f"run-{tr.id}",
                    "timestamp": tr.created_at.isoformat(),
                    "kind": "test_run",
                    "title": f"Test run {tr.id}: {tr.passed_count}/{tr.total_runs} passed",
                    "detail": tr.env_name,
                    "source": f"runs:{tr.id}",
                    "target_tab": "traceability",
                }
            )
    for df, df_ts in defect_with_ts:
        if df_ts is not None and _in_window(df_ts, cutoff):
            recent_activity.append(
                {
                    "id": f"def-{df.id}",
                    "timestamp": df_ts.isoformat(),
                    "kind": "defect",
                    "title": f"Defect {df.cluster_signature} ({df.approval_status})",
                    "detail": df.idempotency_key,
                    "source": f"defects:{df.id}",
                    "target_tab": "wizard",
                }
            )
    recent_activity.sort(key=lambda x: x["timestamp"], reverse=True)
    recent_activity = recent_activity[:12]

    all_runs_total = len(runs)
    release_conditions = [
        {"label": "Functional P0 execution", "status": "passed" if rel.p0_pass_rate >= 100.0 and all_runs_total > 0 else "pending"},
        {"label": "NFR verification", "status": "passed" if (latest_nfr and latest_nfr.get("overall_passed")) else "pending"},
        {"label": "Requirement clarifications", "status": "passed" if needs_attention_count == 0 else "blocked"},
    ]

    return {
        "window": win,
        "last_updated": now_iso,
        "release": rel.model_dump(),
        "release_health": {
            "verdict": rel.decision,
            "tests_passed": all_flake_free,
            "tests_total": all_runs_total,
            "pass_rate_pct": flake_free_pct,
            "open_risks": rel.open_p0_defects + rel.open_p1_defects,
            "pending_gates": len(rel.blockers),
            "conditions": release_conditions,
            "source": "evaluate_release_readiness",
        },
        "action_centre": action_centre,
        "quality_metrics": {
            "execution_pass_rate": {
                "value": exec_pass_pct,
                "numerator": passed_runs_count,
                "denominator": total_runs_count,
                "window": win,
                "source": "runs",
                "timestamp": now_iso,
            },
            "requirement_coverage": {
                "value": cov_pct,
                "numerator": covered_count,
                "denominator": req_total,
                "window": "all",
                "source": "requirements+tests",
                "timestamp": now_iso,
            },
            "critical_defects": {
                "value": open_critical_defects,
                "numerator": open_critical_defects,
                "denominator": len(window_defects),
                "window": win,
                "source": "defects",
                "timestamp": now_iso,
            },
            "automation_stability": {
                "value": flake_free_pct,
                "numerator": all_flake_free,
                "denominator": len(runs),
                "window": "all",
                "source": "runs",
                "timestamp": now_iso,
            },
        },
        "regression_campaigns": {
            "total": len(camp_items),
            "completed": camp_completed,
            "in_progress": camp_in_progress,
            "pending": camp_pending,
            "items": camp_items[:6],
        },
        "agentic_pipeline_progress": pipeline_progress,
        "coverage": {
            "covered": covered_count,
            "needs_attention": needs_attention_count,
            "not_tested": not_tested_count,
            "total": req_total,
            "coverage_pct": cov_pct,
            "source": "requirements+tests",
        },
        "recent_activity": recent_activity,
        "next_best_actions": [
            {
                "title": a["title"],
                "action": a["recommended_action"],
                "target_tab": a["target_tab"],
                "severity": a["severity"],
            }
            for a in action_centre[:3]
        ],
        "observability": {
            "latest_trace": latest_trace,
            "fallback_count": int((latest_trace or {}).get("fallback_count", 0)),
            "total_latency_ms": float((latest_trace or {}).get("total_latency_ms", 0.0)),
            "concurrency": get_concurrency_metrics(engine),
        },
        "environment": env_info,
        "active_sprint_readiness": active_sprint_readiness,
        # Backward-compatible fields
        "counts": trace["counts"],
        "test_types": by_type,
        "flake_free_pct": flake_free_pct,
        "configured_providers": configured_providers,
        "configured_integrations": configured_integrations,
        "circuit_breakers": circuit_breakers or {},
        "recent_requirements": reqs[-5:],
        "recent_defects": defects[-5:],
        "latest_nfr": latest_nfr,
    }


async def compute_sprint_readiness(
    engine: Engine,
    jira: Any,
    sprint_id: str,
) -> dict[str, Any] | None:
    """Compute sprint-level readiness separately from release gates."""
    sprints = await jira.list_sprints()
    sp = next((s for s in sprints if s["id"] == sprint_id), None)
    issues = await jira.list_issues()
    sprint_issues = [i for i in issues if i.get("sprint_id") == sprint_id]
    if sp is None and not sprint_issues:
        return None

    trace = get_traceability_graph(engine)
    req_by_key = {r["jira_key"]: r for r in trace["requirements"]}
    tests = trace["tests"]
    runs_by_test: dict[str, list[dict]] = {}
    for r in trace["runs"]:
        runs_by_test.setdefault(r["test_id"], []).append(r)

    verified = 0
    blocked = 0
    uncovered = 0
    unexecuted = 0
    missing_testability = 0
    pending_qa: list[str] = []
    story_rows: list[dict[str, Any]] = []

    for iss in sprint_issues:
        key = iss["key"]
        persisted = req_by_key.get(key)
        linked_tests = [
            t for t in tests
            if (persisted and t.get("requirement_id") == persisted["id"]) or key.upper() in t["title"].upper()
        ]
        test_runs = [run for t in linked_tests for run in runs_by_test.get(t["id"], [])]
        has_acs = bool(iss.get("acceptance_criteria"))
        invest_ok = (persisted["invest_score"] >= 6) if persisted else has_acs
        is_blocked = (persisted is not None and persisted["status"] == "needs_po_clarification") or any(
            run["passed_count"] < run["total_runs"] for run in test_runs
        )
        if not has_acs or not invest_ok:
            missing_testability += 1
        if not linked_tests:
            uncovered += 1
        elif not test_runs:
            unexecuted += 1

        if is_blocked:
            blocked += 1
            state_label = "blocked"
            pending_qa.append(f"Resolve blocker/clarification for {key}")
        elif linked_tests and test_runs and all(run["passed_count"] == run["total_runs"] for run in test_runs):
            verified += 1
            state_label = "verified"
        else:
            state_label = "pending"
            pending_qa.append(f"Complete QA verification for {key}")

        story_rows.append(
            {
                "key": key,
                "summary": iss.get("summary", ""),
                "jira_status": iss.get("status", ""),
                "assignee": iss.get("assignee") or "Unassigned",
                "readiness_state": state_label,
                "linked_tests": len(linked_tests),
                "executed_runs": len(test_runs),
            }
        )

    if blocked > 0:
        verdict = "blocked"
    elif uncovered > 0 or unexecuted > 0 or missing_testability > 0:
        verdict = "attention_needed"
    else:
        verdict = "ready"

    return {
        "sprint_id": sprint_id,
        "sprint_name": (sp or {}).get("name") or (sprint_issues[0].get("sprint_name") if sprint_issues else sprint_id),
        "sprint_state": (sp or {}).get("state") or "active",
        "readiness_verdict": verdict,
        "total_stories": len(sprint_issues),
        "verified_stories": verified,
        "blocked_stories": blocked,
        "uncovered_stories": uncovered,
        "unexecuted_stories": unexecuted,
        "missing_testability_stories": missing_testability,
        "pending_qa_activities": pending_qa[:10],
        "stories": story_rows,
    }
