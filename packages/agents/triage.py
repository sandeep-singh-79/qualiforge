"""Stage 4: Triage & RCA Clustering -> Evidence-Backed DefectDrafts."""
from __future__ import annotations

import hashlib
from packages.agents.skill_loader import load_skill
from packages.core.contracts import DefectDraft, ExecutionResult


def cluster_and_draft_defects(
    jira_key: str,
    results: list[ExecutionResult],
    commit_sha: str = "local",
) -> list[DefectDraft]:
    """Group failing ExecutionResults by root cause into idempotent DefectDrafts."""
    load_skill("triage-rca-clustering")
    clusters: dict[str, list[ExecutionResult]] = {}

    for res in results:
        if res.passed_count == res.total_runs and res.a11y_violations == 0:
            continue
        sig = (res.failure_summary or "unknown-failure").splitlines()[0][:80]
        clusters.setdefault(sig, []).append(res)

    drafts: list[DefectDraft] = []
    for sig, group in clusters.items():
        idem_key = hashlib.sha256(f"{jira_key}:{sig}".encode("utf-8")).hexdigest()[:16]
        is_flake = any(0 < r.passed_count < r.total_runs for r in group)
        drafts.append(
            DefectDraft(
                idempotency_key=idem_key,
                cluster_signature=sig,
                classification="flake" if is_flake else "product_bug",
                summary=f"[{jira_key}] {sig} ({len(group)} failing test(s))",
                repro_steps=[f"Run {r.test_id} in sandbox ({r.passed_count}/{r.total_runs} passed)" for r in group],
                expected_behavior="All 5/5 isolated runs pass with 0 critical a11y violations.",
                actual_behavior=sig,
                evidence_paths=[r.artifact_dir for r in group],
                suspected_commit_sha=commit_sha,
            )
        )
    return drafts
