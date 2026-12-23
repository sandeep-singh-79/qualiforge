"""Swarm Arbiter & Blackboard Topic Routing for Phase 2.3a."""
from __future__ import annotations

from packages.core.contracts import QAWorkerReport


def derive_handoff_topic(from_skill: str, to_skill: str) -> str:
    """Map a peer skill transition to a typed blackboard event topic."""
    if "ambiguity" in from_skill:
        return "ambiguity.audited"
    if "planner" in from_skill or "impact" in from_skill:
        return "plan.ready"
    if "healer" in to_skill:
        return "heal.proposed"
    if "triage" in to_skill or "defect" in to_skill:
        return "defect.drafted"
    return "execution.failed"


_STATUS_SEVERITY: dict[str, int] = {
    "blocked": 4,
    "failed": 3,
    "healed": 2,
    "passed": 1,
}


def deduplicate_swarm_reports(reports: list[QAWorkerReport]) -> tuple[list[QAWorkerReport], int]:
    """Deduplicate concurrent swarm worker reports sharing a dedup_key, preserving the highest-severity outcome."""
    index_by_key: dict[str, int] = {}
    deduped: list[QAWorkerReport] = []
    dropped = 0
    for rep in reports:
        payload = rep.structured_payload or {}
        raw_key = payload.get("dedup_key") or payload.get("cluster_signature") or payload.get("ac_id")
        if raw_key:
            composite = f"{rep.skill_name}:{raw_key}"
            if composite in index_by_key:
                dropped += 1
                existing_idx = index_by_key[composite]
                if _STATUS_SEVERITY.get(rep.status, 0) > _STATUS_SEVERITY.get(deduped[existing_idx].status, 0):
                    deduped[existing_idx] = rep
                continue
            index_by_key[composite] = len(deduped)
        deduped.append(rep)
    return deduped, dropped
