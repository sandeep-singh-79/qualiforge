"""18A Risk-Based Multi-Story Regression Campaign Runner."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from packages.agents.ambiguity import audit_story_invest
from packages.agents.generator import generate_manual_cases_from_plan, generate_tests_from_plan
from packages.agents.planner import build_risk_test_plan
from packages.connectors.protocols import IssueTrackerProtocol, TestManagementProtocol
from packages.core.models import CampaignDefinition, CampaignRun
from packages.core.outbox import enqueue_sync, flush_outbox
from packages.runners.explorer import explore_site
from packages.runners.flake_runner import run_proposals_5x5

RISK_SCOPE_MAP: dict[str, set[str]] = {
    "P0-only": {"P0"},
    "P0+P1": {"P0", "P1"},
    "full": {"P0", "P1", "P2"},
}


def serialize_campaign_run(row: CampaignRun) -> dict[str, Any]:
    return {
        "id": row.id,
        "campaign_id": row.campaign_id,
        "source": row.source,
        "idempotency_key": row.idempotency_key,
        "status": row.status,
        "verdict": row.verdict,
        "override_reason": row.override_reason,
        "override_actor": row.override_actor,
        "summary": json.loads(row.summary_json or "{}"),
        "artifacts": json.loads(row.artifacts_json or "[]"),
        "created_at": row.created_at.isoformat(),
    }


def serialize_campaign_definition(row: CampaignDefinition, latest_run: CampaignRun | None = None) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "campaign_type": row.campaign_type,
        "story_keys": json.loads(row.story_keys_json or "[]"),
        "risk_scope": row.risk_scope,
        "env_name": row.env_name,
        "sprint_id": row.sprint_id,
        "sprint_name": row.sprint_name,
        "campaign_owner": row.campaign_owner or row.owner,
        "owner": row.owner,
        "version": row.version,
        "lease_owner": row.lease_owner,
        "created_at": row.created_at.isoformat(),
        "latest_run": serialize_campaign_run(latest_run) if latest_run else None,
    }


async def run_campaign(
    engine: Engine,
    jira: IssueTrackerProtocol,
    tm: TestManagementProtocol,
    target_app: Any,
    campaign: CampaignDefinition,
    target_url: str,
    artifact_root: Path | None = None,
    source: str = "ui_manual",
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Execute multi-story risk-scoped regression campaign and persist CampaignRun."""
    run_id = f"camp-{uuid4().hex[:8]}"
    idem = idempotency_key or f"{source}:{campaign.id}:{run_id}"

    with Session(engine) as session:
        existing = session.exec(select(CampaignRun).where(CampaignRun.idempotency_key == idem)).first()
        if existing:
            return serialize_campaign_run(existing)

    story_keys: list[str] = json.loads(campaign.story_keys_json or "[]")
    allowed_priorities = RISK_SCOPE_MAP.get(campaign.risk_scope, {"P0", "P1"})
    use_fallback = target_app if target_url.rstrip("/") == "http://localhost:8100" else None
    exploration = explore_site(target_url, fallback_app=use_fallback)

    story_outcomes: list[dict[str, Any]] = []
    total_tests = 0
    passed_tests = 0
    failed_tests = 0
    flaky_tests = 0
    blocked_invest = 0
    tier_counts: dict[str, int] = {"P0": 0, "P1": 0, "P2": 0}

    for key in story_keys:
        try:
            issue = await jira.get_issue(key)
        except KeyError:
            story_outcomes.append({"jira_key": key, "status": "missing_issue", "tests": 0, "passed": 0, "failed": 0})
            blocked_invest += 1
            continue

        delivered = await jira.list_delivered_issues(issue["project"])
        amb = audit_story_invest(issue, delivered)
        if not amb.proceed_recommended:
            blocked_invest += 1
            story_outcomes.append(
                {
                    "jira_key": key,
                    "status": "blocked_invest",
                    "invest_score": amb.invest_score,
                    "tests": 0,
                    "passed": 0,
                    "failed": 0,
                }
            )
            continue

        existing_cases = await tm.list_cases(issue["project"])
        plan = build_risk_test_plan(
            issues=[issue],
            existing_cases=existing_cases,
            artifact_dir=(artifact_root or Path("artifacts")) / run_id / key,
        )
        proposals = [
            p for p in generate_tests_from_plan(plan, exploration=exploration) if p.priority in allowed_priorities
        ]
        for p in proposals:
            tier_counts[p.priority] = tier_counts.get(p.priority, 0) + 1

        results = (
            run_proposals_5x5(
                run_id=f"{run_id}-{key}",
                proposals=proposals,
                target_app=use_fallback,
                base_url=target_url,
                artifact_root=artifact_root,
            )
            if proposals
            else []
        )
        s_pass = sum(1 for r in results if r.passed_count == r.total_runs and r.total_runs > 0)
        s_fail = sum(1 for r in results if r.passed_count < r.total_runs)
        s_flake = sum(1 for r in results if r.flake_score > 0)
        total_tests += len(results)
        passed_tests += s_pass
        failed_tests += s_fail
        flaky_tests += s_flake
        story_outcomes.append(
            {
                "jira_key": key,
                "status": "passed" if s_fail == 0 else "failed",
                "invest_score": amb.invest_score,
                "tests": len(results),
                "passed": s_pass,
                "failed": s_fail,
                "flaky": s_flake,
            }
        )

    pass_rate_pct = round((passed_tests / total_tests) * 100.0, 1) if total_tests > 0 else 100.0
    if failed_tests > 0:
        verdict = "no-go"
    elif blocked_invest > 0 or flaky_tests > 0:
        verdict = "conditional"
    else:
        verdict = "go"

    with Session(engine) as session:
        prev_run = session.exec(
            select(CampaignRun)
            .where(CampaignRun.campaign_id == campaign.id)
            .order_by(CampaignRun.created_at.desc())  # type: ignore[arg-type]
        ).first()
        prev_rate = json.loads(prev_run.summary_json or "{}").get("pass_rate_pct") if prev_run else None
        trend_delta_pct = round(pass_rate_pct - float(prev_rate), 1) if prev_rate is not None else 0.0

        summary = {
            "total_stories": len(story_keys),
            "blocked_invest": blocked_invest,
            "total_tests": total_tests,
            "passed_tests": passed_tests,
            "failed_tests": failed_tests,
            "flaky_tests": flaky_tests,
            "pass_rate_pct": pass_rate_pct,
            "trend_delta_pct": trend_delta_pct,
            "risk_scope": campaign.risk_scope,
            "tier_counts": tier_counts,
            "stories": story_outcomes,
        }
        row = CampaignRun(
            id=run_id,
            campaign_id=campaign.id,
            source=source,
            idempotency_key=idem,
            status="completed",
            verdict=verdict,
            summary_json=json.dumps(summary),
            artifacts_json=json.dumps([]),
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        return serialize_campaign_run(row)


async def export_campaign_package(
    jira: IssueTrackerProtocol,
    tm: TestManagementProtocol,
    campaign: CampaignDefinition,
    target_url: str,
    target_app: Any = None,
) -> dict[str, Any]:
    """Export self-contained manual/external run package for a campaign."""
    story_keys: list[str] = json.loads(campaign.story_keys_json or "[]")
    allowed = RISK_SCOPE_MAP.get(campaign.risk_scope, {"P0", "P1"})
    use_fallback = target_app if target_url.rstrip("/") == "http://localhost:8100" else None
    exploration = explore_site(target_url, fallback_app=use_fallback)
    cases: list[dict[str, Any]] = []
    for key in story_keys:
        try:
            issue = await jira.get_issue(key)
        except KeyError:
            continue
        existing_cases = await tm.list_cases(issue["project"])
        plan = build_risk_test_plan(issues=[issue], existing_cases=existing_cases)
        for mc in generate_manual_cases_from_plan(plan, exploration=exploration):
            if mc.priority in allowed:
                cases.append({**mc.model_dump(), "jira_key": key, "status": "pending"})
    return {
        "campaign_id": campaign.id,
        "name": campaign.name,
        "risk_scope": campaign.risk_scope,
        "story_keys": story_keys,
        "cases": cases,
    }


async def ingest_campaign_results(
    engine: Engine,
    tm: TestManagementProtocol,
    campaign: CampaignDefinition,
    results: list[dict[str, Any]],
    source: str,
    idempotency_key: str,
    artifacts: list[str] | None = None,
    tm_provider: str = "testrail",
    ext_connectors: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Idempotently ingest external/manual or CI campaign results and sync to configured TM outbox."""
    if tm_provider not in {"testrail", "xray", "reportportal"}:
        raise ValueError(f"Unsupported tm_provider '{tm_provider}'")
    with Session(engine) as session:
        existing = session.exec(select(CampaignRun).where(CampaignRun.idempotency_key == idempotency_key)).first()
        if existing:
            return serialize_campaign_run(existing)

        total = len(results)
        passed = sum(1 for r in results if str(r.get("status", "")).lower() in {"passed", "pass", "ok"})
        failed = sum(1 for r in results if str(r.get("status", "")).lower() in {"failed", "fail", "error"})
        flaky = sum(1 for r in results if float(r.get("flake_score", 0.0) or 0.0) > 0)
        pass_rate_pct = round((passed / total) * 100.0, 1) if total > 0 else 100.0
        verdict = "no-go" if failed > 0 else ("conditional" if flaky > 0 else "go")

        prev_run = session.exec(
            select(CampaignRun)
            .where(CampaignRun.campaign_id == campaign.id)
            .order_by(CampaignRun.created_at.desc())  # type: ignore[arg-type]
        ).first()
        prev_rate = json.loads(prev_run.summary_json or "{}").get("pass_rate_pct") if prev_run else None
        trend_delta_pct = round(pass_rate_pct - float(prev_rate), 1) if prev_rate is not None else 0.0

        run_id = f"camp-{uuid4().hex[:8]}"
        summary = {
            "total_stories": len(json.loads(campaign.story_keys_json or "[]")),
            "blocked_invest": 0,
            "total_tests": total,
            "passed_tests": passed,
            "failed_tests": failed,
            "flaky_tests": flaky,
            "pass_rate_pct": pass_rate_pct,
            "trend_delta_pct": trend_delta_pct,
            "risk_scope": campaign.risk_scope,
            "tm_provider": tm_provider,
            "results": results,
        }
        row = CampaignRun(
            id=run_id,
            campaign_id=campaign.id,
            source=source,
            idempotency_key=idempotency_key,
            status="completed",
            verdict=verdict,
            summary_json=json.dumps(summary),
            artifacts_json=json.dumps(artifacts or []),
        )
        session.add(row)
        session.commit()
        session.refresh(row)

    tm_idem = f"campaign-tm:{tm_provider}:{idempotency_key}"
    enqueue_sync(engine, tm_idem, tm_provider, "campaign_tm_sync", {"campaign_id": campaign.id, "run_id": run_id, "results": results})
    conns = ext_connectors or {}

    async def _send_tm(_row: Any) -> str:
        if tm_provider == "xray" and "xray" in conns:
            xray_tests = [{"testKey": str(r.get("ac_id") or r.get("test_id") or "T-1"), "status": str(r.get("status", "PASSED")).upper()} for r in results]
            return await conns["xray"].import_execution_results(f"EXEC-{campaign.id}", xray_tests)
        if tm_provider == "reportportal" and "reportportal" in conns:
            import time

            return await conns["reportportal"].start_launch(f"camp-{campaign.id}", int(time.time() * 1000))
        return await tm.sync_execution_run(f"camp-{campaign.id}", results)

    await flush_outbox(engine, _send_tm, idempotency_key=tm_idem)
    return serialize_campaign_run(row)
