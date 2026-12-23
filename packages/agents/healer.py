"""Self-Healing as Reviewable PR Diffs (0% False-Heal Gate) & Flake Quarantine."""
from __future__ import annotations

import difflib
from pydantic import BaseModel, Field

from packages.core.contracts import ExecutionResult, TestProposal


class SelfHealProposal(BaseModel):
    test_id: str
    classification: str  # selector_drift | flake | product_bug_refused
    quarantined: bool = False
    anti_weakening_passed: bool = True
    approval_status: str = "pending"
    pr_diff: str | None = None
    rationale: str


def _passes_anti_weakening(code: str) -> bool:
    banned = ("waitForTimeout", "time.sleep", "assert True", "test.skip", "pytest.mark.skip")
    return not any(tok in code for tok in banned)


def diagnose_and_propose_heal(
    results: list[ExecutionResult],
    proposals: list[TestProposal],
    available_ui_ids: list[str] | None = None,
) -> list[SelfHealProposal]:
    """Propose reviewable PR diffs ONLY for selector drift; never heal product bugs."""
    prop_map = {p.ac_id: p for p in proposals}
    ui_ids = available_ui_ids or []
    heals: list[SelfHealProposal] = []

    for res in results:
        if res.passed_count == res.total_runs:
            continue
        summary = (res.failure_summary or "").lower()

        # 1. Intermittent flake -> Quarantine, do not weaken assertions
        if 0 < res.passed_count < res.total_runs:
            heals.append(
                SelfHealProposal(
                    test_id=res.test_id,
                    classification="flake",
                    quarantined=True,
                    rationale=f"Intermittent {res.passed_count}/{res.total_runs} pass; flagged for quarantine.",
                )
            )
            continue

        # 2. Selector / Locator drift -> Propose reviewable unified diff
        if any(k in summary for k in ("locator", "selector", "not found", "timeout")) and "assertionerror" not in summary:
            prop = prop_map.get(res.test_id)
            old_code = prop.code_diff if prop else "# old selector"
            replacement_id = ui_ids[0] if ui_ids else "checkout-btn"
            new_code = old_code.replace("old-btn", replacement_id) if "old-btn" in old_code else f"# Grounded locator: #{replacement_id}\n{old_code}"
            if not _passes_anti_weakening(new_code):
                heals.append(
                    SelfHealProposal(
                        test_id=res.test_id,
                        classification="product_bug_refused",
                        quarantined=False,
                        anti_weakening_passed=False,
                        pr_diff=None,
                        rationale="0% False-Heal Gate: Proposed diff violated anti-weakening rules.",
                    )
                )
                continue
            diff = "\n".join(
                difflib.unified_diff(
                    old_code.splitlines(),
                    new_code.splitlines(),
                    fromfile=f"a/{prop.target_file_path if prop else 'test.py'}",
                    tofile=f"b/{prop.target_file_path if prop else 'test.py'}",
                    lineterm="",
                )
            )
            heals.append(
                SelfHealProposal(
                    test_id=res.test_id,
                    classification="selector_drift",
                    quarantined=False,
                    pr_diff=diff,
                    rationale=f"Locator drift detected; proposed PR diff using grounded #{replacement_id}.",
                )
            )
            continue

        # 3. Real product bug -> 0% False-Heal Gate refuses to patch test
        heals.append(
            SelfHealProposal(
                test_id=res.test_id,
                classification="product_bug_refused",
                quarantined=False,
                pr_diff=None,
                rationale="0% False-Heal Gate: Assertion/contract mismatch indicates a product bug, not a test defect.",
            )
        )

    return heals
