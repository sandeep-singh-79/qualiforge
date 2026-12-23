"""Tests for P1 Wave 2: OIDC/Fail-Closed RBAC, Release Publishing, Live Skill Router Workers & ChatOps."""
from __future__ import annotations

import base64
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from apps.api.main import _load_sandbox_app, create_api_app
from packages.agents.skill_graph import build_live_worker_executor, build_skill_router_graph


def test_oidc_rbac_and_fail_closed_prod(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    # Ensure insecure local bypass is disabled
    monkeypatch.setenv("QA_ENV", "prod")
    monkeypatch.setenv("QA_ALLOW_INSECURE_LOCAL_AUTH", "0")
    # Missing headers -> 401
    assert client.post("/api/release/publish", json={"version": "v1.0"}).status_code == 401
    assert client.post(
        "/api/release/publish",
        json={"version": "v1.0"},
        headers={"X-Actor-Role": "admin"},
    ).status_code == 401

    # OIDC viewer cannot publish release (403)
    viewer_claims = base64.urlsafe_b64encode(json.dumps({"sub": "u1", "roles": ["viewer"]}).encode()).decode()
    assert (
        client.post(
            "/api/release/publish",
            json={"version": "v1.0"},
            headers={"X-OIDC-Claims": viewer_claims},
        ).status_code
        == 403
    )

    # OIDC release_lead can publish release (200)
    lead_claims = json.dumps({"sub": "u2", "role": "release_lead"})
    pub = client.post(
        "/api/release/publish",
        json={"version": "v1.0", "channels": ["confluence", "slack", "teams"]},
        headers={"X-OIDC-Claims": lead_claims},
    )
    assert pub.status_code == 200
    body = pub.json()
    assert len(body["channels"]) == 3
    assert all(c["status"] == "staged_artifact" for c in body["channels"])
    assert Path(body["markdown_path"]).exists()


@pytest.mark.asyncio
async def test_live_skill_router_workers_and_chatops(tmp_path: Path) -> None:
    sandbox = _load_sandbox_app()
    graph = build_skill_router_graph(worker_executor=build_live_worker_executor(fallback_app=sandbox))
    out = await graph.ainvoke(
        {
            "run_id": "live-nfr-1",
            "task_input": "Run live security and performance checks",
            "target_url": "http://localhost:8100",
            "env_name": "local-sandbox",
            "selected_skills": [
                {
                    "skill": "nfr-security-auditor",
                    "task": {
                        "task_id": "sec-1",
                        "skill_name": "nfr-security-auditor",
                        "objective": "Run OWASP checks",
                        "target_url": "http://localhost:8100",
                        "env_name": "local-sandbox",
                    },
                },
                {
                    "skill": "nfr-performance-k6",
                    "task": {
                        "task_id": "perf-1",
                        "skill_name": "nfr-performance-k6",
                        "objective": "Run latency probe",
                        "target_url": "http://localhost:8100",
                        "env_name": "local-sandbox",
                    },
                },
            ],
        }
    )
    assert len(out["reports"]) == 2
    assert out["reports"][0].structured_payload.get("findings") is not None
    assert out["reports"][1].structured_payload.get("metrics") is not None

    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    assert client.post("/api/chatops/webhook", json={"comment": "lgtm"}).status_code == 400

    sec_co = client.post("/api/chatops/webhook", json={"comment": "@qa-agent security --env local-sandbox"})
    assert sec_co.status_code == 200
    assert "QA ChatOps" in sec_co.json()["reply_markdown"]

    ver_co = client.post("/api/chatops/webhook", json={"comment": "@qa-agent verify --ticket SHOP-101"})
    assert ver_co.status_code == 200
    assert ver_co.json()["command"]["jira_key"] == "SHOP-101"


def test_requirements_post_jira_comment_and_refresh(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    # Auto-generated INVEST clarifying comment on untestable EH-102
    res = client.post("/api/requirements/EH-102/comment", json={}, headers={"X-Actor-Role": "qa_sdet"})
    assert res.status_code == 200
    body = res.json()
    assert body["jira_key"] == "EH-102"
    assert body["comment_id"]
    assert "INVEST Audit" in body["body"]

    # Refresh stories reflects the posted comment on EH-102
    issues = client.get("/api/jira/issues").json()
    eh102 = next(i for i in issues if i["key"] == "EH-102")
    assert len(eh102["comments"]) >= 1

    # Custom comment + 404 on unknown story
    custom = client.post(
        "/api/requirements/SHOP-101/comment",
        json={"comment": "Please confirm promo stacking."},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert custom.status_code == 200
    assert custom.json()["body"] == "Please confirm promo stacking."
    assert client.post("/api/requirements/MISSING-999/comment", json={}, headers={"X-Actor-Role": "qa_sdet"}).status_code == 404

    # LiveJiraAdapter ADF parsing for ACs & comments
    from packages.connectors.live_adapters import _normalize_jira_issue

    norm = _normalize_jira_issue(
        {
            "key": "LIVE-1",
            "fields": {
                "project": {"key": "LIVE"},
                "status": {"name": "To Do"},
                "summary": "Live story",
                "description": {
                    "type": "doc",
                    "content": [
                        {"type": "paragraph", "content": [{"type": "text", "text": "- AC one returns 200"}]},
                        {"type": "paragraph", "content": [{"type": "text", "text": "* AC two validates input"}]},
                    ],
                },
                "comment": {"comments": [{"id": "c1", "body": {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "PO note"}]}]}}]},
            },
        }
    )
    assert norm["acceptance_criteria"] == ["AC one returns 200", "AC two validates input"]
    assert norm["comments"] == [{"id": "c1", "body": "PO note"}]

    # RBAC on /api/requirements/{key}/comment
    assert (
        client.post(
            "/api/requirements/EH-102/comment",
            json={"comment": "blocked"},
            headers={"X-Actor-Role": "viewer"},
        ).status_code
        == 403
    )

    # Scoped outbox flush does not drain unrelated pending rows
    from sqlmodel import Session, select
    from packages.core.db import get_engine, init_db
    from packages.core.models import SyncOutbox
    from packages.core.outbox import enqueue_sync

    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    init_db(engine)
    enqueue_sync(engine, "unrelated:1", "jira", "create_defect", {"x": 1})
    assert (
        client.post(
            "/api/requirements/EH-102/comment",
            json={"comment": "Scoped check"},
            headers={"X-Actor-Role": "qa_sdet"},
        ).status_code
        == 200
    )
    with Session(engine) as session:
        unrelated = session.exec(select(SyncOutbox).where(SyncOutbox.idempotency_key == "unrelated:1")).first()
        assert unrelated is not None
        assert unrelated.status == "pending"
