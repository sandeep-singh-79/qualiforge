"""Eval-Gated Self-Improvement Optimizer (Phase 2.3b)."""
from __future__ import annotations

import difflib
import inspect
import json
from pathlib import Path
from typing import Any, Callable

from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from packages.core.models import CampaignRun, OptimizerProposalRow
from packages.core.planning_memory import list_learning_candidates


def build_replay_dataset(engine: Engine, *, include_promoted: bool = False) -> dict[str, Any]:
    """Collect unpromoted learning candidates and overridden campaign verdicts for replay."""
    candidates = list_learning_candidates(engine, include_promoted=include_promoted)
    with Session(engine) as session:
        overridden_runs = session.exec(
            select(CampaignRun).where(CampaignRun.override_reason.is_not(None))  # type: ignore[union-attr]
        ).all()
    overrides = [
        {
            "run_id": r.id,
            "campaign_id": r.campaign_id,
            "verdict": r.verdict,
            "reason": r.override_reason,
            "actor": r.override_actor,
        }
        for r in overridden_runs
    ]
    return {
        "learning_candidates": candidates,
        "campaign_overrides": overrides,
        "total_signals": len(candidates) + len(overrides),
    }


def _serialize_proposal(row: OptimizerProposalRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "status": row.status,
        "target_file": row.target_file,
        "diff_text": row.diff_text,
        "candidate_ids": json.loads(row.candidate_ids_json or "[]"),
        "eval_report": json.loads(row.eval_report_json or "{}"),
        "created_by": row.created_by,
        "decided_by": row.decided_by,
        "decision_reason": row.decision_reason,
        "created_at": row.created_at.isoformat(),
    }


def _eval_report_passed(eval_report: dict[str, Any]) -> bool:
    return bool(
        eval_report.get("gate_passed", False)
        and float(eval_report.get("guardrail_pass_rate", 0.0)) >= 1.0
        and float(eval_report.get("routing_accuracy", 0.0)) >= 0.90
        and float(eval_report.get("mutation_kill_rate", 0.0)) >= 0.80
    )


async def propose_skill_update(
    engine: Engine,
    *,
    repo_root: Path,
    actor_id: str = "optimizer",
    min_candidates: int = 1,
    eval_runner: Callable[..., Any] | None = None,
    target_rel_path: str = "KNOWLEDGE_MAP.md",
    proposed_addition: str | None = None,
) -> dict[str, Any]:
    """Synthesize a candidate knowledge/skill diff and gate it with router + mutation evals."""
    dataset = build_replay_dataset(engine, include_promoted=False)
    candidates = dataset["learning_candidates"]
    if proposed_addition is None and len(candidates) < min_candidates:
        return {
            "status": "skipped_below_threshold",
            "reason": f"Only {len(candidates)} unpromoted candidate(s); min_candidates={min_candidates}",
            "total_signals": dataset["total_signals"],
        }

    safe_rel = target_rel_path.lstrip("/").replace("..", "")
    target_path = (repo_root / safe_rel).resolve()
    if not str(target_path).startswith(str(repo_root.resolve())):
        raise ValueError(f"Unsafe target_rel_path: {target_rel_path}")

    existing_text = target_path.read_text(encoding="utf-8") if target_path.exists() else "# Knowledge Map\n\n"
    if proposed_addition is not None:
        addition = proposed_addition.strip() + "\n"
    else:
        lines = [f"- [{(c.get('provenance') or {}).get('rejection_tag', 'rule')}] {c['content']}" for c in candidates[:10]]
        addition = "\n## Proposed Optimizer Rules\n" + "\n".join(lines) + "\n"

    new_text = existing_text + addition
    diff_lines = list(
        difflib.unified_diff(
            existing_text.splitlines(keepends=True),
            new_text.splitlines(keepends=True),
            fromfile=f"a/{safe_rel}",
            tofile=f"b/{safe_rel}",
        )
    )
    diff_text = "".join(diff_lines)

    if eval_runner is not None:
        raw_eval = eval_runner(safe_rel, new_text)
        eval_report = await raw_eval if inspect.isawaitable(raw_eval) else raw_eval
    else:
        from evals.run_mutation_eval import run_mutation_eval
        from evals.run_router_eval import evaluate_router

        router_report = await evaluate_router()
        mutation_report = await run_mutation_eval()
        eval_report = {
            **router_report,
            **mutation_report,
            "gate_passed": bool(router_report.get("gate_passed") and mutation_report.get("gate_passed")),
        }

    gate_ok = _eval_report_passed(eval_report)
    status = "ready_for_review" if gate_ok else "blocked_by_eval"

    with Session(engine) as session:
        row = OptimizerProposalRow(
            status=status,
            target_file=safe_rel,
            diff_text=diff_text,
            proposed_content=addition,
            candidate_ids_json=json.dumps([c["id"] for c in candidates]),
            eval_report_json=json.dumps(eval_report),
            created_by=actor_id,
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        return _serialize_proposal(row)


def list_optimizer_proposals(engine: Engine) -> list[dict[str, Any]]:
    with Session(engine) as session:
        rows = session.exec(
            select(OptimizerProposalRow).order_by(OptimizerProposalRow.created_at.desc())  # type: ignore[arg-type]
        ).all()
    return [_serialize_proposal(r) for r in rows]


def decide_optimizer_proposal(
    engine: Engine,
    proposal_id: str,
    *,
    decision: str,
    actor_id: str,
    reason: str | None = None,
    repo_root: Path | None = None,
) -> dict[str, Any] | None:
    if decision not in {"approved", "rejected"}:
        raise ValueError("decision must be 'approved' or 'rejected'")
    with Session(engine) as session:
        row = session.get(OptimizerProposalRow, proposal_id)
        if row is None:
            return None
        if decision == "approved":
            try:
                eval_rep = json.loads(row.eval_report_json or "{}")
            except json.JSONDecodeError:
                eval_rep = {}
            if row.status == "blocked_by_eval" or not _eval_report_passed(eval_rep):
                raise ValueError("Cannot approve optimizer proposal that failed or bypassed eval gates")
        row.status = decision
        row.decided_by = actor_id
        row.decision_reason = reason
        session.add(row)
        session.commit()
        session.refresh(row)
        serialized = _serialize_proposal(row)
        addition = row.proposed_content
        target_file = row.target_file

    if decision == "approved" and repo_root is not None and addition:
        target_path = (repo_root / target_file).resolve()
        if str(target_path).startswith(str(repo_root.resolve())):
            marker = f"<!-- optimizer:{proposal_id} -->"
            existing = target_path.read_text(encoding="utf-8") if target_path.exists() else ""
            if marker not in existing:
                target_path.write_text(existing + f"\n{marker}\n{addition}", encoding="utf-8")
    return serialized
