"""Persist and query all pipeline artifacts in the SQLite STLC Traceability Graph."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy.engine import Engine
from sqlmodel import Session, delete, select

from packages.core.contracts import PerformanceReport
from packages.core.models import (
    Defect,
    GenerationGapRow,
    NfrReportRow,
    Requirement,
    SpecAndCode,
    SteeringLog,
    SubagentTraceRow,
    TestCase,
    TestPlan,
    TestRun,
)


def _hash_obj(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:12]


def persist_pipeline_traceability(engine: Engine, out: dict[str, Any]) -> None:
    """Persist Requirement -> TestPlan -> Spec/Explore -> TestCase -> TestRun -> Defect -> SteeringLog."""
    issue = out.get("issue") or {}
    jira_key = out.get("jira_key", issue.get("key", "UNKNOWN"))
    spec_hash = _hash_obj(issue)

    with Session(engine) as session:
        # 1. Requirement
        req = session.exec(select(Requirement).where(Requirement.jira_key == jira_key)).first()
        invest_score = (out.get("ambiguity_report") or {}).get("invest_score", 0)
        if req is None:
            req = Requirement(
                jira_key=jira_key,
                title=issue.get("summary", jira_key),
                adf_raw_json=json.dumps(issue),
                spec_hash=spec_hash,
                status=out.get("status", "planned"),
                invest_score=invest_score,
                sprint_id=issue.get("sprint_id"),
                sprint_name=issue.get("sprint_name"),
                sprint_state=issue.get("sprint_state"),
                assignee=issue.get("assignee") or "Unassigned",
            )
            session.add(req)
            session.flush()
        else:
            req.spec_hash = spec_hash
            req.status = out.get("status", req.status)
            req.invest_score = invest_score
            if "sprint_id" in issue:
                req.sprint_id = issue.get("sprint_id")
            if "sprint_name" in issue:
                req.sprint_name = issue.get("sprint_name")
            if "sprint_state" in issue:
                req.sprint_state = issue.get("sprint_state")
            if issue.get("assignee"):
                req.assignee = str(issue["assignee"])
            req.version += 1

        # 2. SteeringLog (if provided)
        steering = out.get("steering")
        if steering:
            session.add(
                SteeringLog(
                    run_id=out.get("run_id", ""),
                    checkpoint=steering.get("checkpoint", "risk_test_plan"),
                    actor_id=steering.get("actor_id", "local-user"),
                    actor_role=steering.get("actor_role", "qa_sdet"),
                    payload_json=json.dumps(steering, default=str),
                )
            )

        # 3. SpecAndCode (SiteExplorationReport)
        spec_row: SpecAndCode | None = None
        exploration = out.get("exploration_report")
        if exploration:
            spec_row = SpecAndCode(
                source_type="site_exploration",
                source_id=exploration.get("base_url", ""),
                content_hash=_hash_obj(exploration),
                metadata_json=json.dumps(
                    {
                        "ui_count": len(exploration.get("ui_elements", [])),
                        "api_count": len(exploration.get("api_operations", [])),
                        "links": exploration.get("ui_to_api_links", []),
                    }
                ),
            )
            session.add(spec_row)
            session.flush()

        # 4. TestPlan
        risk_plan = out.get("risk_plan")
        if risk_plan:
            session.add(
                TestPlan(
                    id=risk_plan.get("plan_id", _hash_obj(risk_plan)),
                    requirement_id=req.id,
                    risk_matrix_json=json.dumps(risk_plan.get("items", [])),
                    external_plan_id=risk_plan.get("external_plan_id"),
                    markdown_path=risk_plan.get("markdown_path", ""),
                    status="executed" if out.get("execution_results") else "draft",
                )
            )

        # 5. TestCases (Manual + Automated/SQL Proposals)
        test_id_map: dict[str, str] = {}
        for mc in out.get("manual_cases", []):
            tc = TestCase(
                requirement_id=req.id,
                spec_id=spec_row.id if spec_row else None,
                title=mc["title"],
                test_type="manual",
                technique=mc.get("istqb_technique", "functional"),
                priority=mc.get("priority", "P1"),
                file_path="",
                status="planned",
                spec_hash=spec_hash,
            )
            session.add(tc)
            session.flush()
            test_id_map[f"manual:{mc['ac_id']}"] = tc.id

        for prop in out.get("proposals", []):
            tc = TestCase(
                requirement_id=req.id,
                spec_id=spec_row.id if spec_row else None,
                title=prop["title"],
                test_type=prop.get("test_type", "api"),
                technique=prop.get("technique", "functional"),
                priority=prop.get("priority", "P1"),
                file_path=prop.get("target_file_path", ""),
                status="automated-generated",
                spec_hash=spec_hash,
            )
            session.add(tc)
            session.flush()
            test_id_map[prop["ac_id"]] = tc.id

        # 6. TestRuns
        run_id_map: dict[str, str] = {}
        for res in out.get("execution_results", []):
            linked_tc_id = test_id_map.get(res["test_id"])
            if not linked_tc_id:
                continue
            tr = TestRun(
                test_id=linked_tc_id,
                commit_sha=out.get("commit_sha", "local"),
                passed_count=res.get("passed_count", 0),
                total_runs=res.get("total_runs", 5),
                random_seed=res.get("random_seed", 42),
                flake_score=res.get("flake_score", 0.0),
                lcp_ms=res.get("lcp_ms"),
                cls_score=res.get("cls_score"),
                a11y_violations=res.get("a11y_violations", 0),
                artifact_dir=res.get("artifact_dir", ""),
                env_name=out.get("env_name", "local-sandbox"),
                feature_flags_json=json.dumps(out.get("feature_flags") or {}),
            )
            session.add(tr)
            session.flush()
            run_id_map[res["test_id"]] = tr.id

        # 7. Defects
        first_run_id = next(iter(run_id_map.values()), None)
        if first_run_id:
            for draft in out.get("defect_drafts", []):
                existing_def = session.exec(
                    select(Defect).where(Defect.idempotency_key == draft["idempotency_key"])
                ).first()
                if existing_def is None:
                    session.add(
                        Defect(
                            run_id=first_run_id,
                            cluster_signature=draft["cluster_signature"],
                            idempotency_key=draft["idempotency_key"],
                            classification=draft.get("classification", "product_bug"),
                            jira_draft_json=json.dumps(draft, default=str),
                            evidence_bundle_path=",".join(draft.get("evidence_paths", [])),
                            approval_status=draft.get("approval_status", "pending"),
                        )
                    )

        # 7b. Persist Flake Quarantine status on TestCase rows
        for heal in out.get("heal_proposals", []):
            if heal.get("quarantined"):
                linked_tc_id = test_id_map.get(heal.get("test_id", ""))
                if linked_tc_id:
                    tc_row = session.get(TestCase, linked_tc_id)
                    if tc_row is not None:
                        tc_row.status = "quarantined"

        # 7c. Generation gaps: the latest run defines the story's gaps, so earlier rows for the story are replaced.
        # Stored so the release gate can see uncovered criteria. Never TestCase rows.
        jira_key = out.get("jira_key", "")
        session.exec(delete(GenerationGapRow).where(GenerationGapRow.jira_key == jira_key))
        for gap in out.get("generation_gaps", []):
            session.add(
                GenerationGapRow(
                    run_id=out.get("run_id", ""),
                    jira_key=jira_key,
                    ac_id=gap["ac_id"],
                    title=gap["title"],
                    check_type=gap["check_type"],
                    priority=gap.get("priority", "P2"),
                    status=gap.get("status", "not_generated"),
                    reason=gap["reason"],
                )
            )

        session.commit()


def get_traceability_graph(engine: Engine) -> dict[str, Any]:
    """Read the full persisted STLC Traceability Graph from SQLite."""
    with Session(engine) as session:
        reqs = [r.model_dump() for r in session.exec(select(Requirement)).all()]
        plans = [p.model_dump() for p in session.exec(select(TestPlan)).all()]
        specs = [
            s.model_dump()
            for s in session.exec(select(SpecAndCode).where(SpecAndCode.source_type != "openapi_baseline")).all()
        ]
        tests = [t.model_dump() for t in session.exec(select(TestCase)).all()]
        runs = [r.model_dump() for r in session.exec(select(TestRun)).all()]
        defects = [d.model_dump() for d in session.exec(select(Defect)).all()]
        steerings = [s.model_dump() for s in session.exec(select(SteeringLog)).all()]
        gaps = [g.model_dump() for g in session.exec(select(GenerationGapRow)).all()]
    return {
        "counts": {
            "requirements": len(reqs),
            "test_plans": len(plans),
            "specs": len(specs),
            "tests": len(tests),
            "runs": len(runs),
            "defects": len(defects),
            "steering_events": len(steerings),
            "generation_gaps": len(gaps),
        },
        "requirements": reqs,
        "test_plans": plans,
        "specs": specs,
        "tests": tests,
        "runs": runs,
        "defects": defects,
        "steering_events": steerings,
        "generation_gaps": gaps,
    }


def save_nfr_report(engine: Engine, report: dict[str, Any], source_run_id: str | None = None) -> None:
    """Persist an NfrSuiteReport in SQLite so NFR results survive server restarts."""
    with Session(engine) as session:
        session.add(
            NfrReportRow(
                run_id=report["run_id"],
                source_run_id=source_run_id or report.get("source_run_id"),
                env_name=report.get("env_name", "local-sandbox"),
                target_url=report.get("target_url", "http://localhost:8100"),
                overall_passed=bool(report.get("overall_passed", False)),
                report_json=json.dumps(report, default=str),
            )
        )
        session.commit()


def get_latest_nfr_report(engine: Engine) -> dict[str, Any] | None:
    """Return the most recently persisted NfrSuiteReport from SQLite."""
    with Session(engine) as session:
        rows = session.exec(select(NfrReportRow).order_by(NfrReportRow.created_at.desc())).all()
        for row in rows:
            data = json.loads(row.report_json)
            if data.get("kind") != "ux_deep":
                return data
        return None


def get_latest_ux_deep_report(engine: Engine) -> dict[str, Any] | None:
    """Return the most recently persisted UsabilityUxDeepReport from SQLite."""
    with Session(engine) as session:
        rows = session.exec(select(NfrReportRow).order_by(NfrReportRow.created_at.desc())).all()
        for row in rows:
            data = json.loads(row.report_json)
            if data.get("kind") == "ux_deep":
                return data
        return None


def apply_performance_baseline(engine: Engine, report: PerformanceReport) -> PerformanceReport:
    """Load prior p95/p99 baselines for this environment and attach deltas to current report."""
    baselines: dict[str, tuple[float, float]] = {}
    with Session(engine) as session:
        rows = session.exec(select(NfrReportRow).order_by(NfrReportRow.created_at.desc())).all()
    for row in rows:
        data = json.loads(row.report_json)
        if data.get("kind") == "ux_deep" or data.get("env_name") != report.env_name:
            continue
        perf = data.get("performance") or {}
        for metric in perf.get("metrics") or []:
            endpoint = metric.get("endpoint")
            if not isinstance(endpoint, str) or endpoint in baselines:
                continue
            p95 = metric.get("p95_ms")
            p99 = metric.get("p99_ms")
            if isinstance(p95, (int, float)):
                baselines[endpoint] = (float(p95), float(p99) if isinstance(p99, (int, float)) else float(p95))
        if len(baselines) >= len(report.metrics):
            break
    for metric in report.metrics:
        prev = baselines.get(metric.endpoint)
        if prev is None:
            metric.baseline_p95_ms = metric.p95_ms
            metric.baseline_p99_ms = metric.p99_ms
            metric.delta_p95_pct = 0.0
            metric.delta_p99_pct = 0.0
            metric.regression_pct = 0.0
            continue
        prev_p95, prev_p99 = prev
        metric.baseline_p95_ms = round(prev_p95, 2)
        metric.baseline_p99_ms = round(prev_p99, 2)
        metric.delta_p95_pct = round(((metric.p95_ms - prev_p95) / prev_p95) * 100.0, 1) if prev_p95 > 0 else 0.0
        metric.delta_p99_pct = round(((metric.p99_ms - prev_p99) / prev_p99) * 100.0, 1) if prev_p99 > 0 else 0.0
        metric.regression_pct = metric.delta_p95_pct
    return report


def save_subagent_trace(engine: Engine, trace_dict: dict[str, Any]) -> None:
    """Persist a SubagentRunTrace in SQLite."""
    with Session(engine) as session:
        session.add(
            SubagentTraceRow(
                run_id=trace_dict["run_id"],
                final_verdict=trace_dict.get("final_verdict", "passed"),
                trace_json=json.dumps(trace_dict, default=str),
            )
        )
        session.commit()


def get_latest_subagent_trace(engine: Engine) -> dict[str, Any] | None:
    """Return the most recently persisted SubagentRunTrace or None."""
    with Session(engine) as session:
        row = session.exec(select(SubagentTraceRow).order_by(SubagentTraceRow.created_at.desc())).first()
        if row is None:
            return None
        return json.loads(row.trace_json)
