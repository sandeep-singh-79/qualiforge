"""Stage 5: Release Readiness / Go-No-Go Engine & Auditable Risk Waivers."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from packages.core.contracts import ReleaseWaiver
from packages.core.traceability import get_traceability_graph


class ReleaseReadinessReport(BaseModel):
    release_version: str
    decision: Literal["Go", "Conditional-Go", "No-Go"]
    p0_coverage_pct: float
    p0_pass_rate: float
    open_p0_defects: int
    open_p1_defects: int
    stale_p0_tests: int
    a11y_p0_violations: int
    waivers_applied: list[ReleaseWaiver] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    markdown_path: str = ""


def evaluate_release_readiness(
    engine: Engine,
    release_version: str,
    waivers: list[ReleaseWaiver] | None = None,
    artifact_dir: Path | None = None,
) -> ReleaseReadinessReport:
    """Evaluate Stage 5 metrics & rubric from SQLite Traceability Graph."""
    graph = get_traceability_graph(engine)
    tests = graph["tests"]
    runs = graph["runs"]
    defects = graph["defects"]
    waiver_list = [w for w in (waivers or []) if w.release_version == release_version]
    waived_ids = {w.defect_or_violation_id for w in waiver_list}

    p0_tests = [t for t in tests if t.get("priority") == "P0" and t.get("test_type") != "manual"]
    stale_p0 = sum(1 for t in p0_tests if t.get("status") == "stale")

    # A P0 criterion with no generated script is uncovered. Gap rows hold only the latest run per story.
    uncovered_p0 = [g for g in graph["generation_gaps"] if g["priority"] == "P0" and g["check_type"] == "api"]
    run_by_test = {r["test_id"]: r for r in runs}
    executed_p0 = [t for t in p0_tests if t["id"] in run_by_test]
    p0_total = len(p0_tests) + len(uncovered_p0)
    p0_cov = round((len(executed_p0) / p0_total * 100.0), 1) if p0_total else 100.0
    passed_p0 = [t for t in executed_p0 if run_by_test[t["id"]]["passed_count"] == run_by_test[t["id"]]["total_runs"]]
    p0_pass = round((len(passed_p0) / len(executed_p0) * 100.0), 1) if executed_p0 else 100.0
    a11y_p0 = sum(run_by_test[t["id"]].get("a11y_violations", 0) for t in executed_p0)

    open_defects = [d for d in defects if d.get("approval_status") != "rejected"]
    unwaived_defects = [d for d in open_defects if d["id"] not in waived_ids and d["idempotency_key"] not in waived_ids]
    open_p0_defects = sum(1 for d in unwaived_defects if d.get("classification") == "product_bug" and p0_pass < 100.0)
    open_p1_defects = len(unwaived_defects) - open_p0_defects

    blockers: list[str] = []
    if uncovered_p0:
        blockers.append(f"{len(uncovered_p0)} P0 criteria have no generated script")
    if p0_cov < 100.0:
        blockers.append(f"P0 coverage is {p0_cov}% (requires 100%)")
    if p0_pass < 100.0:
        blockers.append(f"P0 pass rate is {p0_pass}% (requires 100%)")
    if stale_p0 > 0:
        blockers.append(f"{stale_p0} stale P0 tests")
    if a11y_p0 > 0:
        blockers.append(f"{a11y_p0} critical a11y violations")
    if open_p1_defects > 0:
        blockers.append(f"{open_p1_defects} unwaived open defect(s)")

    if not blockers and not waiver_list:
        decision: Literal["Go", "Conditional-Go", "No-Go"] = "Go"
    elif p0_cov == 100.0 and p0_pass == 100.0 and stale_p0 == 0 and a11y_p0 == 0 and open_p1_defects == 0 and waiver_list:
        decision = "Conditional-Go"
    else:
        decision = "No-Go"

    out_dir = artifact_dir or Path("artifacts")
    out_dir.mkdir(parents=True, exist_ok=True)
    md_file = out_dir / f"release-{release_version}.md"
    md_file.write_text(
        "\n".join(
            [
                f"# Release Readiness Briefing — {release_version}: **{decision}**",
                f"- P0 Coverage: {p0_cov}% | P0 Pass Rate: {p0_pass}%",
                f"- Unwaived Open Defects: {len(unwaived_defects)} | Waivers Signed: {len(waiver_list)}",
                f"- Blockers: {', '.join(blockers) if blockers else 'None'}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    return ReleaseReadinessReport(
        release_version=release_version,
        decision=decision,
        p0_coverage_pct=p0_cov,
        p0_pass_rate=p0_pass,
        open_p0_defects=open_p0_defects,
        open_p1_defects=open_p1_defects,
        stale_p0_tests=stale_p0,
        a11y_p0_violations=a11y_p0,
        waivers_applied=waiver_list,
        blockers=blockers,
        markdown_path=str(md_file),
    )
