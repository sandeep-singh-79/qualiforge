"""Phase 2.2 Closed-Loop Quality: Escaped-Defect Post-Mortem & Spec-Drift / Living-Docs Sync."""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any, Literal
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from packages.core.contracts import (
    EscapedDefectReport,
    SpecDriftItem,
    SpecDriftReport,
    TestProposal,
)
from packages.core.models import MemoryEntry, Requirement, TestCase
from packages.core.safety import scrub_secrets, wrap_untrusted_data


def analyze_escaped_defect(
    engine: Engine,
    jira_key: str,
    bug_summary: str,
    error_signature: str,
    telemetry_source: Literal["sentry", "datadog", "grafana", "jira"] = "sentry",
    endpoint: str = "/api/checkout",
    artifact_dir: Path | None = None,
) -> EscapedDefectReport:
    """Trace an escaped production bug back to Requirement/Tests, propose a regression test, and log Episodic Memory."""
    pm_id = f"pm-{uuid4().hex[:8]}"
    safe_summary = scrub_secrets(bug_summary)
    safe_sig = scrub_secrets(error_signature)
    _wrapped_sig = wrap_untrusted_data(telemetry_source, safe_sig)

    linked_req_id: str | None = None
    linked_test_ids: list[str] = []
    with Session(engine) as session:
        req = session.exec(select(Requirement).where(Requirement.jira_key == jira_key)).first()
        if req is not None:
            linked_req_id = req.id
            tests = session.exec(select(TestCase).where(TestCase.requirement_id == req.id)).all()
            linked_test_ids = [t.id for t in tests]

        mem_content = json.dumps(
            {
                "postmortem_id": pm_id,
                "jira_key": jira_key,
                "telemetry_source": telemetry_source,
                "endpoint": endpoint,
                "error_signature": safe_sig,
                "blind_spot": safe_summary,
            }
        )
        mem = MemoryEntry(
            tier="episodic",
            service_scope=endpoint,
            commit_sha="prod-telemetry",
            content=mem_content,
            source_ref=f"{telemetry_source}:{jira_key}",
        )
        session.add(mem)
        session.flush()
        mem_id = mem.id
        if engine.dialect.name == "sqlite":
            session.execute(
                text("INSERT INTO memory_fts(entry_id, service_scope, content) VALUES (:eid, :scope, :content)"),
                {"eid": mem_id, "scope": endpoint, "content": mem_content},
            )
        session.commit()

    slug = re.sub(r"[^a-z0-9]+", "_", jira_key.lower()).strip("_") or "prod"
    prop = TestProposal(
        ac_id=f"{jira_key}-REG-{pm_id[-4:].upper()}",
        title=f"Regression Guard: {safe_summary[:80]}",
        test_type="api",
        technique="negative",
        priority="P0",
        tags=["regression", "escaped-defect", telemetry_source],
        target_file_path=f"generated/test_{slug}_regression_{pm_id[-4:]}.py",
        code_diff=(
            f"def test_{slug}_escaped_defect_regression(client):\n"
            f"    # Guard against {safe_sig}\n"
            f"    res = client.post('{endpoint}', json={{}})\n"
            f"    assert res.status_code in (400, 401, 422)\n"
        ),
        data_fixtures_required=["isolated_user_session"],
    )

    out_dir = artifact_dir or (Path("artifacts") / pm_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / f"postmortem_{pm_id}.md"
    md_path.write_text(
        "\n".join(
            [
                f"# Escaped-Defect Post-Mortem ({pm_id})",
                f"- **Ticket:** {jira_key} | **Telemetry:** {telemetry_source}",
                f"- **Endpoint:** `{endpoint}` | **Signature:** `{safe_sig}`",
                f"- **Linked Requirement:** {linked_req_id or 'None'} | **Existing Tests:** {len(linked_test_ids)}",
                f"- **Episodic Memory Entry:** `{mem_id}`",
                f"- **Proposed Regression Test:** `{prop.target_file_path}`",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    return EscapedDefectReport(
        postmortem_id=pm_id,
        jira_key=jira_key,
        telemetry_source=telemetry_source,
        error_signature=safe_sig,
        linked_requirement_id=linked_req_id,
        linked_test_ids=linked_test_ids,
        regression_proposal=prop,
        memory_entry_id=mem_id,
        markdown_path=str(md_path),
    )


def detect_spec_drift(
    jira_key: str,
    acceptance_criteria: list[str],
    openapi_paths: dict[str, list[str]],
    artifact_dir: Path | None = None,
) -> SpecDriftReport:
    """Detect divergence between Jira/Confluence ACs and OpenAPI/code routes, emitting a Confluence draft."""
    drift_id = f"drift-{uuid4().hex[:8]}"
    ac_blob = "\n".join(acceptance_criteria).lower()
    drifts: list[SpecDriftItem] = []

    # 1. Endpoints in OpenAPI/code not mentioned in ACs
    for path, methods in sorted(openapi_paths.items()):
        if path in {"/health", "/", "/openapi.json"}:
            continue
        if path.lower() not in ac_blob and path.strip("/").split("/")[-1].lower() not in ac_blob:
            drifts.append(
                SpecDriftItem(
                    drift_type="undocumented_endpoint",
                    subject=f"{','.join(m.upper() for m in methods)} {path}",
                    detail=f"Endpoint '{path}' exists in OpenAPI spec but is not referenced in {jira_key} acceptance criteria.",
                )
            )

    # 2. API paths referenced in ACs that are missing from OpenAPI
    mentioned_paths = re.findall(r"/api/[a-z0-9_/-]+", ac_blob)
    norm_openapi = {p.lower() for p in openapi_paths}
    for mp in sorted(set(mentioned_paths)):
        if mp not in norm_openapi:
            drifts.append(
                SpecDriftItem(
                    drift_type="missing_endpoint",
                    subject=mp,
                    detail=f"Acceptance criteria reference '{mp}', which is missing from OpenAPI spec.",
                )
            )

    draft_lines = [
        f"# Living-Docs Confluence Update Draft — {jira_key} ({drift_id})",
        "",
        "## Detected Spec & Contract Drift",
    ]
    if not drifts:
        draft_lines.append("- No spec drift detected; Confluence documentation is aligned with OpenAPI.")
    else:
        for d in drifts:
            draft_lines.append(f"- **[{d.drift_type}]** `{d.subject}`: {d.detail}")
        draft_lines.extend(["", "## Suggested Confluence AC / API Table Additions"])
        for path, methods in sorted(openapi_paths.items()):
            if path in {"/health", "/", "/openapi.json"}:
                continue
            draft_lines.append(f"- `{','.join(m.upper() for m in methods)} {path}`")

    draft_md = "\n".join(draft_lines) + "\n"
    out_dir = artifact_dir or (Path("artifacts") / drift_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / f"confluence_draft_{drift_id}.md"
    md_path.write_text(draft_md, encoding="utf-8")

    return SpecDriftReport(
        drift_id=drift_id,
        jira_key=jira_key,
        drifts=drifts,
        drift_detected=bool(drifts),
        confluence_draft_markdown=draft_md,
        markdown_path=str(md_path),
    )
