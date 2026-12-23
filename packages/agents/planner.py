"""Stage 2: Impact & Dedup Analyzer + Risk-Based Test Planner."""
from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from packages.agents.skill_loader import load_skill
from packages.core.contracts import HumanSteeringEvent, RiskPlanItem, RiskTestPlan


def build_risk_test_plan(
    issues: list[dict],
    existing_cases: list[dict] | None = None,
    steering: HumanSteeringEvent | None = None,
    artifact_dir: Path | None = None,
) -> RiskTestPlan:
    """Build a RiskTestPlan scored by Likelihood x Impact, applying HumanSteeringEvent overrides."""
    load_skill("risk-based-planner")
    existing_titles = {c.get("title", "").lower() for c in (existing_cases or [])}
    overrides = steering.risk_overrides if steering else {}

    items: list[RiskPlanItem] = []
    out_of_scope: list[str] = []

    for issue in issues:
        jira_key = issue["key"]
        for idx, ac in enumerate(issue.get("acceptance_criteria", []), start=1):
            ac_id = f"{jira_key}-AC-{idx}"
            if ac.lower() in existing_titles:
                continue

            lower_ac = ac.lower()
            is_critical = any(k in lower_ac for k in ("auth", "login", "checkout", "total", "order", "coupon", "422", "409"))
            impact = "critical" if is_critical else "medium"
            likelihood = "high" if any(k in lower_ac for k in ("expired", "twice", "negative", "only view")) else "medium"
            default_tier = "P0" if impact == "critical" and likelihood == "high" else ("P1" if is_critical else "P2")
            tier = overrides.get(ac_id, default_tier)

            if tier == "deferred":
                out_of_scope.append(f"{ac_id}: {ac}")
                continue

            rec_types: list[str] = ["api", "ui", "a11y"] if tier == "P0" else (["api"] if tier == "P1" else ["ui"])
            if any(k in lower_ac for k in ("order", "total", "coupon", "twice", "only view", "persist")):
                rec_types.append("sql")
            if tier == "P0":
                istqb = ["Boundary Value Analysis", "Equivalence Partitioning", "Decision Table", "Error Guessing"]
            elif tier == "P1":
                istqb = ["Equivalence Partitioning", "State Transition", "Error Guessing"]
            else:
                istqb = ["Equivalence Partitioning"]

            items.append(
                RiskPlanItem(
                    ac_id=ac_id,
                    title=ac,
                    likelihood=likelihood,
                    impact=impact,
                    risk_tier=tier,
                    recommended_types=rec_types,  # type: ignore[arg-type]
                    istqb_techniques=istqb,
                    rationale=f"Impact={impact}, Likelihood={likelihood}",
                )
            )

    plan_id = f"plan-{uuid4().hex[:8]}"
    md_path = str((artifact_dir or Path("artifacts") / plan_id) / "test-plan.md")
    md_file = Path(md_path)
    md_file.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# Risk-Based Test Plan ({plan_id})", ""]
    for item in items:
        lines.append(f"- **[{item.risk_tier}]** `{item.ac_id}`: {item.title} ({', '.join(item.recommended_types)}) — _{item.rationale}_")
    md_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return RiskTestPlan(
        plan_id=plan_id,
        jira_key=issues[0]["key"] if issues else "UNKNOWN",
        items=items,
        out_of_scope=out_of_scope,
        markdown_path=md_path,
    )
