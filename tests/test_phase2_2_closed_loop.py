"""Phase 2.2 Closed-Loop Quality & CI PR Impact Mode tests."""
from __future__ import annotations

import json
from pathlib import Path
from fastapi.testclient import TestClient
import pytest
from sqlmodel import Session, select

from apps.api.main import create_api_app
from packages.core.db import get_engine
from packages.core.models import MemoryEntry


def test_closed_loop_escaped_defect_postmortem_and_memory(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    # Run SHOP-101 first so Requirement + TestCase rows exist in traceability
    run_res = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "env_name": "local-sandbox"},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert run_res.status_code == 200

    pm = client.post(
        "/api/closed-loop/postmortem",
        json={
            "jira_key": "SHOP-101",
            "bug_summary": "Null pointer on empty checkout payload in prod",
            "error_signature": "KeyError: items",
            "telemetry_source": "sentry",
            "endpoint": "/api/checkout",
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert pm.status_code == 200
    body = pm.json()
    assert body["linked_requirement_id"] is not None
    assert len(body["linked_test_ids"]) > 0
    assert body["regression_proposal"]["priority"] == "P0"
    assert Path(body["markdown_path"]).exists()

    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    with Session(engine) as session:
        mem = session.exec(select(MemoryEntry).where(MemoryEntry.id == body["memory_entry_id"])).first()
        assert mem is not None
        assert mem.tier == "episodic"


def test_closed_loop_spec_drift_and_allowlist(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    bad = client.post(
        "/api/closed-loop/spec-drift",
        json={"jira_key": "SHOP-101", "target_url": "https://evil.example.com"},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert bad.status_code == 400

    drift = client.post(
        "/api/closed-loop/spec-drift",
        json={
            "jira_key": "SHOP-101",
            "acceptance_criteria": ["User can call /api/legacy-removed to export cart"],
            "openapi_paths": {"/api/checkout": ["post"], "/api/orders": ["get"]},
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert drift.status_code == 200
    body = drift.json()
    assert body["drift_detected"] is True
    types = {d["drift_type"] for d in body["drifts"]}
    assert "undocumented_endpoint" in types
    assert "missing_endpoint" in types
    assert "Living-Docs Confluence Update Draft" in body["confluence_draft_markdown"]
    assert Path(body["markdown_path"]).exists()


def test_cli_ci_pr_impact_mode(tmp_path: Path) -> None:
    from packages.cli.main import cli
    import pytest

    out_dir = tmp_path / "ci_out"
    with pytest.raises(SystemExit) as exc:
        cli(["ci", "--ticket", "SHOP-101", "--pr", "--changed-files", "shop_101", "--output-dir", str(out_dir)])
    assert exc.value.code == 0
    assert (out_dir / "junit.xml").exists()
    assert (out_dir / "results.sarif").exists()
    assert (out_dir / "pr_summary.json").exists()
    assert (out_dir / "pr_summary.md").exists()
    summary = json.loads((out_dir / "pr_summary.json").read_text(encoding="utf-8"))
    assert summary["ticket"] == "SHOP-101"
    assert len(summary["tier1_p0_smoke"]) > 0


@pytest.mark.asyncio
async def test_live_llm_router_invoke_json_skill_and_graph_wiring(monkeypatch: pytest.MonkeyPatch) -> None:
    from packages.agents.llm_router import LLMRouter

    router = LLMRouter()
    # Offline fallback when no key
    assert await router.invoke_json_skill("invest_auditor", "system", "user", api_key=None) is None

    async def _fake_invoke(self, skill_key: str, skill_body: str, user_payload: str, api_key: str | None = None):
        assert "INVEST" in skill_body
        return {"mode": "live", "model": "mock-llm", "content": '```json\n{"ok": true}\n```'}

    monkeypatch.setattr(LLMRouter, "invoke_skill_prompt", _fake_invoke)
    parsed = await router.invoke_json_skill("invest_auditor", "Score INVEST", "story", api_key="sk-test")
    assert parsed == {"ok": True}
