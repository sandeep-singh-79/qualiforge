"""Phase 3B Sprint 2 tests: Sprint-aware STLC, Sprint Readiness, Live/Mock Jira sprint mapping, and Dashboard control plane."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from apps.api.main import create_api_app
from packages.connectors.live_adapters import LiveJiraAdapter
from packages.connectors.mock_adapters import MockJiraAdapter
from packages.core.db import get_engine
from packages.core.models import DecisionLogRow
from packages.core.outbox import build_idempotency_key, enqueue_sync


@pytest.mark.asyncio
async def test_mock_jira_sprints_and_assignees() -> None:
    jira = MockJiraAdapter()
    sprints = await jira.list_sprints()
    ids = {s["id"]: s["state"] for s in sprints}
    assert ids == {"sprint-24": "active", "sprint-25": "future"}

    issues = await jira.list_issues()
    by_key = {i["key"]: i for i in issues}
    assert by_key["SHOP-101"]["sprint_id"] == "sprint-24"
    assert by_key["SHOP-101"]["assignee"] == "Bob Patel"
    assert by_key["SHOP-102"]["assignee"] == "Unassigned"
    assert by_key["SHOP-103"]["sprint_state"] == "backlog"
    assert by_key["EH-103"]["sprint_id"] == "sprint-25"


@pytest.mark.asyncio
async def test_live_jira_discovers_sprint_field_and_preserves_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url: str, params: dict | None = None):
            req = httpx.Request("GET", url)
            if url.endswith("/rest/api/3/field"):
                return httpx.Response(
                    200,
                    request=req,
                    json=[{"id": "customfield_10042", "name": "Sprint", "schema": {"custom": "com.pyxis.greenhopper.jira:gh-sprint"}}],
                )
            return httpx.Response(
                200,
                request=req,
                json={
                    "issues": [
                        {
                            "key": "LIVE-1",
                            "fields": {
                                "project": {"key": "LIVE"},
                                "status": {"name": "In Progress"},
                                "summary": "Mapped sprint story",
                                "description": "",
                                "assignee": {"displayName": "Dana QA"},
                                "customfield_10042": [{"id": 24, "name": "Sprint 24", "state": "active"}],
                            },
                        },
                        {
                            "key": "LIVE-2",
                            "fields": {
                                "project": {"key": "LIVE"},
                                "status": {"name": "To Do"},
                                "summary": "Missing sprint field story",
                                "description": "",
                            },
                        },
                    ]
                },
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    adapter = LiveJiraAdapter("https://jira.example.com", "u", "t")
    issues = await adapter.list_issues("LIVE")
    by_key = {i["key"]: i for i in issues}
    assert by_key["LIVE-1"]["sprint_id"] == "24"
    assert by_key["LIVE-1"]["sprint_state"] == "active"
    assert by_key["LIVE-1"]["assignee"] == "Dana QA"
    # Missing sprint field must stay unknown, NOT backlog
    assert by_key["LIVE-2"]["sprint_state"] == "unknown"
    assert by_key["LIVE-2"]["assignee"] == "Unassigned"


def test_sprint_endpoints_and_campaign_owner(tmp_path: Path) -> None:
    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)

    sp_resp = client.get("/api/sprints")
    assert sp_resp.status_code == 200
    sp_data = sp_resp.json()
    assert len(sp_data["sprints"]) == 2
    assert "SHOP-103" in sp_data["backlog_story_keys"]

    rd_resp = client.get("/api/sprints/sprint-24/readiness")
    assert rd_resp.status_code == 200
    rd = rd_resp.json()
    assert rd["sprint_id"] == "sprint-24"
    assert rd["total_stories"] >= 6
    assert rd["readiness_verdict"] in {"ready", "attention_needed", "blocked"}
    assert any(s["assignee"] == "Unassigned" for s in rd["stories"])

    c_resp = client.post(
        "/api/campaigns",
        json={
            "name": "Sprint 24 Regression",
            "campaign_type": "sprint_end",
            "story_keys": ["SHOP-101", "SHOP-102"],
            "sprint_id": "sprint-24",
            "sprint_name": "Sprint 24",
            "campaign_owner": "alice-qa",
        },
        headers={"X-Role": "admin"},
    )
    assert c_resp.status_code == 200
    camp = c_resp.json()
    assert camp["sprint_id"] == "sprint-24"
    assert camp["campaign_owner"] == "alice-qa"
    assert "assignee" not in camp


def test_dashboard_control_plane_sections_outbox_alerts_and_windowing(tmp_path: Path) -> None:
    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)
    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")

    # Seed a dead_letter outbox item -> operational_alert in Action Centre
    key = build_idempotency_key("jira", "create_defect", "SHOP-101", {"s": "dead"})
    enqueue_sync(engine, key, "jira", "create_defect", {"s": "dead"})
    from sqlmodel import select
    from packages.core.models import SyncOutbox

    with Session(engine) as session:
        ob = session.exec(select(SyncOutbox).where(SyncOutbox.idempotency_key == key)).one()
        ob.status = "dead_letter"
        ob.last_error = "HTTP 500"
        session.add(ob)
        # Seed an old DecisionLogRow (>48h ago) to verify 24h window filtering
        session.add(
            DecisionLogRow(
                run_id="old-run",
                jira_key="SHOP-100",
                category="release_gate",
                decision="approved",
                rationale="Old decision",
                owner="qa-lead",
                created_at=datetime.now(timezone.utc) - timedelta(hours=48),
            )
        )
        session.commit()

    # Create a campaign (should stay visible regardless of 24h window)
    client.post(
        "/api/campaigns",
        json={"name": "Active Sprint Campaign", "story_keys": ["SHOP-101"]},
        headers={"X-Role": "admin"},
    )

    dash_all = client.get("/api/dashboard?window=all")
    assert dash_all.status_code == 200
    d_all = dash_all.json()
    for section in (
        "release_health",
        "action_centre",
        "quality_metrics",
        "regression_campaigns",
        "agentic_pipeline_progress",
        "coverage",
        "recent_activity",
        "next_best_actions",
        "observability",
        "environment",
    ):
        assert section in d_all

    assert any(a["category"] == "operational_alert" and a["target_tab"] == "configs" for a in d_all["action_centre"])
    assert any(ev["title"] == "SHOP-100: approved" for ev in d_all["recent_activity"])
    assert d_all["environment"]["status_label"] == "sandbox"
    assert d_all["active_sprint_readiness"]["sprint_id"] == "sprint-24"
    assert d_all["active_sprint_readiness"]["sprint_state"] == "active"
    assert "verified_stories" in d_all["active_sprint_readiness"]
    assert "blocked_stories" in d_all["active_sprint_readiness"]

    dash_24h = client.get("/api/dashboard?window=24h")
    assert dash_24h.status_code == 200
    d_24h = dash_24h.json()
    assert not any(ev["title"] == "SHOP-100: approved" for ev in d_24h["recent_activity"])
    assert d_24h["regression_campaigns"]["total"] == 1

    bad_win = client.get("/api/dashboard?window=invalid")
    assert bad_win.status_code == 400


def test_dashboard_window_does_not_alter_release_health_or_leak_old_defects(tmp_path: Path) -> None:
    from packages.core.models import Defect, Requirement, TestCase, TestRun

    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)
    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")

    old_ts = datetime.now(timezone.utc) - timedelta(days=10)
    with Session(engine) as session:
        req = Requirement(jira_key="SHOP-OLD", title="Old story", spec_hash="h1", status="completed", invest_score=10)
        session.add(req)
        session.flush()
        tc = TestCase(requirement_id=req.id, title="SHOP-OLD-TC-1", test_type="api", file_path="t.py")
        session.add(tc)
        session.flush()
        run = TestRun(test_id=tc.id, passed_count=1, total_runs=1, created_at=old_ts)
        session.add(run)
        session.flush()
        session.add(
            Defect(
                run_id=run.id,
                cluster_signature="old-sig-10d",
                idempotency_key="old-def-10d",
                approval_status="pending",
            )
        )
        session.commit()

    d_all = client.get("/api/dashboard?window=all").json()
    d_24h = client.get("/api/dashboard?window=24h").json()

    # Release health stays unfiltered across windows
    assert d_all["release_health"]["tests_total"] == 1
    assert d_24h["release_health"]["tests_total"] == 1
    assert d_24h["release_health"]["tests_passed"] == 1

    # Windowed metrics & recent_activity exclude 10-day-old run and defect
    assert d_24h["quality_metrics"]["execution_pass_rate"]["denominator"] == 0
    assert not any("old-sig-10d" in ev["title"] for ev in d_24h["recent_activity"])
    assert any("old-sig-10d" in ev["title"] for ev in d_all["recent_activity"])


@pytest.mark.asyncio
async def test_live_jira_list_issues_paginates(monkeypatch: pytest.MonkeyPatch) -> None:
    pages_seen: list[str | None] = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url: str, params: dict | None = None):
            req = httpx.Request("GET", url)
            if url.endswith("/rest/api/3/field"):
                return httpx.Response(200, request=req, json=[])
            token = (params or {}).get("nextPageToken")
            pages_seen.append(token)
            if token is None:
                return httpx.Response(
                    200,
                    request=req,
                    json={
                        "issues": [{"key": "P-1", "fields": {"project": {"key": "P"}, "status": {"name": "To Do"}, "summary": "One"}}],
                        "nextPageToken": "page-2",
                    },
                )
            return httpx.Response(
                200,
                request=req,
                json={
                    "issues": [{"key": "P-2", "fields": {"project": {"key": "P"}, "status": {"name": "Done"}, "summary": "Two"}}],
                },
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    adapter = LiveJiraAdapter("https://jira.example.com", "u", "t")
    issues = await adapter.list_issues("P")
    assert pages_seen == [None, "page-2"]
    assert [i["key"] for i in issues] == ["P-1", "P-2"]
