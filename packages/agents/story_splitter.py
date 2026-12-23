"""Story-Splitting Assistant for oversized or coupled Jira stories failing INVEST S/I."""
from __future__ import annotations

from pydantic import BaseModel, Field


class SplitStoryProposal(BaseModel):
    suggested_key: str
    title: str
    acceptance_criteria: list[str] = Field(default_factory=list)
    rationale: str


def propose_story_split(issue: dict, max_acs_per_slice: int = 3) -> list[SplitStoryProposal]:
    """Split an oversized story into independently testable vertical slices."""
    key = issue.get("key", "STORY")
    acs: list[str] = list(issue.get("acceptance_criteria", []))
    if len(acs) <= max_acs_per_slice:
        return []

    slices: list[SplitStoryProposal] = []
    for idx in range(0, len(acs), max_acs_per_slice):
        chunk = acs[idx : idx + max_acs_per_slice]
        slice_num = (idx // max_acs_per_slice) + 1
        slices.append(
            SplitStoryProposal(
                suggested_key=f"{key}-PART-{slice_num}",
                title=f"{issue.get('summary', key)} (Slice {slice_num})",
                acceptance_criteria=chunk,
                rationale=f"Vertical slice of {len(chunk)} ACs to satisfy INVEST Small & Independent.",
            )
        )
    return slices
