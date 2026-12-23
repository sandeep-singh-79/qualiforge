"""Phase 1.5.1 verification: Live connector factory, Graphify CodeContext, JUnit/SARIF reporters."""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from packages.connectors.code_context import LocalCodeContext
from packages.connectors.factory import build_connectors
from packages.connectors.live_adapters import LiveJiraAdapter
from packages.connectors.mock_adapters import MockJiraAdapter
from packages.core.contracts import DefectDraft, ExecutionResult
from packages.core.secrets import SecretStore
from packages.runners.reporters import write_junit_xml, write_sarif_report


def test_connector_factory_switches_mock_to_live(tmp_path: Path) -> None:
    store = SecretStore(tmp_path)
    jira, _, _ = build_connectors(store)
    assert isinstance(jira, MockJiraAdapter)

    store.set_integration_creds("jira", "https://acme.atlassian.net", "qa@acme.com", "tok-123")
    jira2, _, _ = build_connectors(store)
    assert isinstance(jira2, LiveJiraAdapter)


@pytest.mark.asyncio
async def test_graphify_code_context_traversal(tmp_path: Path) -> None:
    graph_dir = tmp_path / "graphify-out"
    graph_dir.mkdir()
    (graph_dir / "graph.json").write_text(
        json.dumps({"links": [{"source": "apply_coupon", "target": "compute_cart"}]}),
        encoding="utf-8",
    )
    ctx = LocalCodeContext(tmp_path)
    impacted = await ctx.query_impacted_symbols(["apply_coupon"])
    assert impacted == ["apply_coupon", "compute_cart"]


def test_junit_and_sarif_reporters(tmp_path: Path) -> None:
    results = [
        ExecutionResult(
            run_id="r1",
            test_id="SHOP-101-AC-1",
            passed_count=5,
            total_runs=5,
            flake_score=0.0,
            tsc_passed=True,
            eslint_passed=True,
            artifact_dir="artifacts/r1",
        ),
        ExecutionResult(
            run_id="r1",
            test_id="SHOP-101-AC-2",
            passed_count=0,
            total_runs=5,
            flake_score=0.0,
            tsc_passed=True,
            eslint_passed=True,
            artifact_dir="artifacts/r1",
            failure_summary="Expired coupon returned 200",
        ),
    ]
    junit_path = write_junit_xml(results, tmp_path / "junit.xml")
    root = ET.parse(junit_path).getroot()
    assert root.attrib["tests"] == "2"
    assert root.attrib["failures"] == "1"

    drafts = [
        DefectDraft(
            idempotency_key="k1",
            cluster_signature="Expired coupon",
            classification="product_bug",
            summary="Expired coupon accepted",
            expected_behavior="422",
            actual_behavior="200",
        )
    ]
    sarif_path = write_sarif_report(drafts, tmp_path / "results.sarif")
    sarif = json.loads(sarif_path.read_text(encoding="utf-8"))
    assert sarif["version"] == "2.1.0"
    assert len(sarif["runs"][0]["results"]) == 1
