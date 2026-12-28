"""Verification that all pipeline artifacts persist to SQLite Traceability Graph across restarts."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import create_api_app


def test_all_artifacts_persisted_in_traceability_across_restarts(tmp_path: Path) -> None:
    api1 = create_api_app(root_dir=tmp_path)
    c1 = TestClient(api1)

    res = c1.post(
        "/api/pipeline/run",
        json={
            "jira_key": "SHOP-101",
            "target_url": "http://localhost:8100",
            "steering": {
                "event_id": "st-trace-1",
                "run_id": "pending",
                "checkpoint": "risk_test_plan",
                "actor_id": "sandeep",
                "edge_case_prompts": ["Negative cart quantity returns 422"],
            },
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert res.status_code == 200

    # Simulate fresh app restart reading from the same pipeline.db
    api2 = create_api_app(root_dir=tmp_path)
    c2 = TestClient(api2)
    trace = c2.get("/api/traceability").json()
    counts = trace["counts"]

    assert counts["requirements"] == 1
    assert counts["test_plans"] == 1
    assert counts["specs"] == 1
    body = res.json()
    assert counts["tests"] == len(body["manual_cases"]) + len(body["proposals"])
    assert counts["runs"] == len(body["execution_results"])
    assert len(body["proposals"]) >= 5
    assert counts["runs"] >= 5
    assert counts["steering_events"] == 1
    assert any(t["test_type"] == "manual" for t in trace["tests"])
    assert not any(t["test_type"] == "sql" for t in trace["tests"])
    assert [g["reason"] for g in body["generation_gaps"] if g["check_type"] == "sql"]
