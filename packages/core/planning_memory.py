"""Execution plan scratchpad + decision ledger persistence helpers."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from sqlalchemy.engine import Engine
from sqlalchemy import and_
from sqlmodel import Session, select

from packages.core.models import DecisionLogRow, ExecutionPlanRow, MemoryEntry, _now


def _loads_list(raw: str) -> list[Any]:
    try:
        data = json.loads(raw or "[]")
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def _row_to_plan_dict(row: ExecutionPlanRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "run_id": row.run_id,
        "jira_key": row.jira_key,
        "phase": row.phase,
        "goal": row.goal,
        "assumptions": _loads_list(row.assumptions_json),
        "open_questions": _loads_list(row.open_questions_json),
        "steps": _loads_list(row.steps_json),
        "decisions": _loads_list(row.decisions_json),
        "status": row.status,
        "updated_at": row.updated_at.isoformat(),
        "created_at": row.created_at.isoformat(),
    }


def get_execution_plan(engine: Engine, run_id: str) -> dict[str, Any] | None:
    with Session(engine) as session:
        row = session.exec(select(ExecutionPlanRow).where(ExecutionPlanRow.run_id == run_id)).first()
        return _row_to_plan_dict(row) if row else None


def upsert_execution_plan(
    engine: Engine,
    run_id: str,
    jira_key: str,
    *,
    phase: str,
    goal: str,
    assumptions: list[Any] | None = None,
    open_questions: list[Any] | None = None,
    steps: list[Any] | None = None,
    decisions: list[Any] | None = None,
    status: str = "running",
) -> dict[str, Any]:
    with Session(engine) as session:
        row = session.exec(select(ExecutionPlanRow).where(ExecutionPlanRow.run_id == run_id)).first()
        if row is None:
            row = ExecutionPlanRow(
                run_id=run_id,
                jira_key=jira_key,
                phase=phase,
                goal=goal,
                assumptions_json=json.dumps(assumptions or []),
                open_questions_json=json.dumps(open_questions or []),
                steps_json=json.dumps(steps or []),
                decisions_json=json.dumps(decisions or []),
                status=status,
            )
            session.add(row)
        else:
            row.jira_key = jira_key
            row.phase = phase
            row.goal = goal
            if assumptions is not None:
                row.assumptions_json = json.dumps(assumptions)
            if open_questions is not None:
                row.open_questions_json = json.dumps(open_questions)
            if steps is not None:
                row.steps_json = json.dumps(steps)
            if decisions is not None:
                row.decisions_json = json.dumps(decisions)
            row.status = status
            row.updated_at = _now()
        session.commit()
        session.refresh(row)
        return _row_to_plan_dict(row)


def plan_seed_from_plan_md(plan_path: Path, phase_hint: str = "risk_test_plan") -> dict[str, Any]:
    """Extract a compact roadmap excerpt from PLAN.md for execution planning prompts."""
    if not plan_path.exists():
        return {"source": str(plan_path), "phase_hint": phase_hint, "excerpt": "", "headings": []}
    text = plan_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    headings = [ln.strip() for ln in lines if ln.startswith("#")]
    phase_tokens = {tok for tok in phase_hint.lower().replace("-", " ").replace("_", " ").split() if tok}
    chosen: list[str] = []
    for ln in lines:
        low = ln.lower()
        if ln.startswith("#") and any(tok in low for tok in phase_tokens):
            chosen.append(ln)
            continue
        if chosen and (ln.startswith("#") and len(chosen) > 0):
            break
        if chosen and len(chosen) < 40:
            chosen.append(ln)
    if not chosen:
        chosen = lines[:40]
    excerpt = "\n".join(chosen).strip()
    return {
        "source": str(plan_path),
        "phase_hint": phase_hint,
        "headings": headings[:30],
        "excerpt": excerpt[:8000],
    }


def log_decision(
    engine: Engine,
    *,
    run_id: str,
    jira_key: str,
    category: str,
    decision: str,
    rationale: str,
    owner: str = "system",
    commit_sha: str = "local",
    alternatives: list[str] | None = None,
) -> dict[str, Any]:
    with Session(engine) as session:
        row = DecisionLogRow(
            run_id=run_id,
            jira_key=jira_key,
            commit_sha=commit_sha,
            category=category,
            decision=decision,
            rationale=rationale,
            owner=owner,
            alternatives_json=json.dumps(alternatives or []),
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        return {
            "id": row.id,
            "run_id": row.run_id,
            "jira_key": row.jira_key,
            "commit_sha": row.commit_sha,
            "category": row.category,
            "decision": row.decision,
            "rationale": row.rationale,
            "alternatives": _loads_list(row.alternatives_json),
            "owner": row.owner,
            "superseded_by": row.superseded_by,
            "stale_flag": row.stale_flag,
            "created_at": row.created_at.isoformat(),
        }


def list_decisions(
    engine: Engine,
    *,
    jira_key: str | None = None,
    run_id: str | None = None,
    active_only: bool = False,
) -> list[dict[str, Any]]:
    with Session(engine) as session:
        stmt = select(DecisionLogRow)
        if jira_key:
            stmt = stmt.where(DecisionLogRow.jira_key == jira_key)
        if run_id:
            stmt = stmt.where(DecisionLogRow.run_id == run_id)
        if active_only:
            stmt = stmt.where(and_(DecisionLogRow.stale_flag.is_(False), DecisionLogRow.superseded_by.is_(None)))
        rows = session.exec(stmt.order_by(DecisionLogRow.created_at.desc())).all()
    out: list[dict[str, Any]] = []
    for row in rows:
        out.append(
            {
                "id": row.id,
                "run_id": row.run_id,
                "jira_key": row.jira_key,
                "commit_sha": row.commit_sha,
                "category": row.category,
                "decision": row.decision,
                "rationale": row.rationale,
                "alternatives": _loads_list(row.alternatives_json),
                "owner": row.owner,
                "superseded_by": row.superseded_by,
                "stale_flag": row.stale_flag,
                "created_at": row.created_at.isoformat(),
            }
        )
    return out


REJECTION_TAGS: set[str] = {
    "false_positive",
    "weak_assertion",
    "wrong_layer",
    "missing_edge_case",
    "other",
}


def record_learning_candidate(
    engine: Engine,
    *,
    service_scope: str,
    run_id: str,
    jira_key: str,
    rejection_tag: str,
    rationale: str,
    actor_id: str,
    entity_type: str = "defect",
    entity_key: str = "",
) -> dict[str, Any]:
    """Persist a structured HITL rejection feedback candidate in MemoryEntry."""
    tag = rejection_tag.strip().lower()
    if tag not in REJECTION_TAGS:
        raise ValueError(f"Invalid rejection_tag '{rejection_tag}'. Allowed: {sorted(REJECTION_TAGS)}")
    provenance = {
        "run_id": run_id,
        "jira_key": jira_key,
        "rejection_tag": tag,
        "entity_type": entity_type,
        "entity_key": entity_key,
        "actor_id": actor_id,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }
    content = f"[{tag}] ({entity_type}:{entity_key or jira_key}) {rationale.strip()}"
    with Session(engine) as session:
        row = MemoryEntry(
            tier="procedural_candidate",
            service_scope=service_scope or jira_key,
            content=content,
            confidence=0.8,
            provenance_json=json.dumps(provenance),
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        return _serialize_candidate(row)


def _serialize_candidate(row: MemoryEntry) -> dict[str, Any]:
    try:
        prov = json.loads(row.provenance_json or "{}")
    except json.JSONDecodeError:
        prov = {}
    return {
        "id": row.id,
        "tier": row.tier,
        "service_scope": row.service_scope,
        "content": row.content,
        "confidence": row.confidence,
        "promoted": row.promoted,
        "promoted_at": row.promoted_at.isoformat() if row.promoted_at else None,
        "promoted_by": row.promoted_by,
        "provenance": prov,
        "created_at": row.created_at.isoformat(),
    }


def list_learning_candidates(engine: Engine, *, include_promoted: bool = True) -> list[dict[str, Any]]:
    with Session(engine) as session:
        stmt = select(MemoryEntry).where(MemoryEntry.tier == "procedural_candidate")
        if not include_promoted:
            stmt = stmt.where(MemoryEntry.promoted.is_(False))  # type: ignore[attr-defined]
        rows = session.exec(stmt.order_by(MemoryEntry.created_at.desc())).all()  # type: ignore[arg-type]
    return [_serialize_candidate(r) for r in rows]


def promote_learning_candidate(
    engine: Engine,
    candidate_id: str,
    *,
    actor_id: str,
    knowledge_map_path: Path | None = None,
) -> dict[str, Any] | None:
    """Promote a learning candidate idempotently (SQLite is source of truth; KNOWLEDGE_MAP.md is projection)."""
    with Session(engine) as session:
        row = session.get(MemoryEntry, candidate_id)
        if row is None or row.tier != "procedural_candidate":
            return None
        if not row.promoted:
            now = datetime.now(timezone.utc)
            row.promoted = True
            row.promoted_at = now
            row.promoted_by = actor_id
            session.add(row)
            session.commit()
            session.refresh(row)
        result = _serialize_candidate(row)

    if knowledge_map_path is not None:
        prov = result.get("provenance") or {}
        marker = f"<!-- candidate:{candidate_id} -->"
        existing_md = knowledge_map_path.read_text(encoding="utf-8") if knowledge_map_path.exists() else "# Knowledge Map\n\n"
        if marker not in existing_md:
            entry_line = (
                f"\n- {marker} **{prov.get('rejection_tag', 'rule')}** "
                f"(run=`{prov.get('run_id', '')}`, by=`{actor_id}`, at=`{result['promoted_at']}`): "
                f"{result['content']}\n"
            )
            knowledge_map_path.write_text(existing_md + entry_line, encoding="utf-8")
    return result
