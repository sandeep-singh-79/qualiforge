"""CI/CD machine-readable reporters: JUnit XML and SARIF v2.1.0."""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from packages.core.contracts import DefectDraft, ExecutionResult


def write_junit_xml(results: list[ExecutionResult], out_path: Path) -> Path:
    """Emit standard JUnit XML for GitHub Actions, GitLab CI, and Jenkins."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    failures = sum(1 for r in results if r.passed_count < r.total_runs or r.a11y_violations > 0)
    suite = ET.Element(
        "testsuite",
        name="agentic-qa-pipeline",
        tests=str(len(results)),
        failures=str(failures),
    )
    for res in results:
        tc = ET.SubElement(suite, "testcase", classname="qa_pipeline", name=res.test_id)
        if res.passed_count < res.total_runs or res.a11y_violations > 0:
            fail = ET.SubElement(
                tc,
                "failure",
                message=res.failure_summary or f"Passed {res.passed_count}/{res.total_runs}",
            )
            fail.text = f"passed={res.passed_count}/{res.total_runs}, flake={res.flake_score}, a11y={res.a11y_violations}"

    ET.ElementTree(suite).write(out_path, encoding="utf-8", xml_declaration=True)
    return out_path


def write_sarif_report(drafts: list[DefectDraft], out_path: Path) -> Path:
    """Emit SARIF v2.1.0 for GitHub Security / Code Scanning tabs."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "agentic-qa-pipeline", "version": "0.1.0"}},
                "results": [
                    {
                        "ruleId": d.classification,
                        "level": "error" if d.classification == "product_bug" else "warning",
                        "message": {"text": f"{d.summary} | Expected: {d.expected_behavior} | Actual: {d.actual_behavior}"},
                        "partialFingerprints": {"idempotencyKey": d.idempotency_key},
                    }
                    for d in drafts
                ],
            }
        ],
    }
    out_path.write_text(json.dumps(sarif, indent=2), encoding="utf-8")
    return out_path
