"""Stage 0 & 1: INVEST Entry Gate + AmbiguityAuditor with delivered-story references."""
from __future__ import annotations

from packages.agents.skill_loader import load_skill
from packages.core.contracts import AmbiguityItem, AmbiguityReport, CitationSpan
from packages.core.safety import wrap_untrusted_data


def _verify_citation(source_id: str, quote: str, raw_text: str) -> list[CitationSpan]:
    if quote and quote in raw_text:
        return [CitationSpan(source_id=source_id, quote=quote)]
    return []


def audit_story_invest(
    issue: dict,
    delivered_issues: list[dict] | None = None,
) -> AmbiguityReport:
    """Score a Jira story on INVEST (0-12) and flag ambiguities with verified citations."""
    load_skill("invest-ambiguity-auditor")
    jira_key = issue["key"]
    summary = str(issue.get("summary", ""))
    description = str(issue.get("description", ""))
    acs: list[str] = list(issue.get("acceptance_criteria", []))
    comments: list[str] = [str(c.get("body", "")) for c in issue.get("comments", [])]

    raw_combined = "\n".join([summary, description, *acs, *comments])
    _ = wrap_untrusted_data(f"jira:{jira_key}", raw_combined)

    delivered = delivered_issues or []
    delivered_refs = [d["key"] for d in delivered[:2]]

    # INVEST scoring (0-2 per criterion: I, N, V, E, S, T)
    independent = 2 if len(summary) > 10 else 1
    negotiable = 2
    valuable = 2 if description.strip() else 1
    estimable = 2 if len(acs) >= 2 else (1 if len(acs) == 1 else 0)
    small = 2 if len(acs) <= 8 else 1
    testable = 2 if len(acs) >= 2 and all(len(a.strip()) >= 12 for a in acs) else (1 if len(acs) == 1 else 0)

    invest_score = independent + negotiable + valuable + estimable + small + testable

    items: list[AmbiguityItem] = []
    if testable < 2:
        quote = summary if summary in raw_combined else description[:60]
        ref_hint = f" (see delivered {', '.join(delivered_refs)})" if delivered_refs else ""
        items.append(
            AmbiguityItem(
                question=(
                    f"Acceptance criteria are missing or too vague to verify{ref_hint}. "
                    "Please specify exact HTTP status codes, inputs, and expected UI/API outcomes."
                ),
                severity="blocker",
                category="missing_ac",
                citations=_verify_citation(f"{jira_key}:summary", quote, raw_combined),
                delivered_story_refs=delivered_refs,
                recommended_default=(
                    f"Match validation & HTTP 422 pattern from {delivered_refs[0]}"
                    if delivered_refs
                    else "Return HTTP 422 with field-level error detail"
                ),
            )
        )

    vague_terms = ("nicely", "fast", "etc", "various", "properly")
    for term in vague_terms:
        if term in raw_combined.lower():
            idx = raw_combined.lower().index(term)
            snippet = raw_combined[max(0, idx - 15) : idx + len(term) + 15]
            items.append(
                AmbiguityItem(
                    question=f"Clarify subjective term '{term}' with measurable pass/fail criteria.",
                    severity="blocker" if testable < 2 else "warning",
                    category="untestable",
                    citations=_verify_citation(f"{jira_key}:text", snippet, raw_combined),
                    delivered_story_refs=delivered_refs,
                )
            )
            break

    proceed = invest_score >= 9 and testable == 2
    return AmbiguityReport(
        jira_key=jira_key,
        invest_score=invest_score,
        testable_score=testable,
        invest_breakdown={
            "Independent": independent,
            "Negotiable": negotiable,
            "Valuable": valuable,
            "Estimable": estimable,
            "Small": small,
            "Testable": testable,
        },
        items=items[:5],
        proceed_recommended=proceed,
    )
