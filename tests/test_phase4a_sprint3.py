"""Phase 4A Sprint 3 tests: OCC 409 envelope, lease reclaim/contention, bootstrap discovery, and learning loop."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session

from apps.api.main import create_api_app
from packages.core.db import (
    acquire_lease,
    get_concurrency_metrics,
    get_engine,
    init_db,
    release_lease,
    renew_lease,
)
from packages.core.models import CampaignDefinition


def test_occ_conflict_envelope_and_current_version_hint(tmp_path: Path) -> None:
    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)

    # 1) Requirement status OCC
    r1 = client.post(
        "/api/requirements/SHOP-101/status",
        json={"status": "ready"},
        headers={"X-Role": "admin"},
    )
    assert r1.status_code == 200
    v1 = r1.json()["current_version"]
    assert v1 == 1

    r2 = client.post(
        "/api/requirements/SHOP-101/status",
        json={"status": "active", "expected_version": v1},
        headers={"X-Role": "admin"},
    )
    assert r2.status_code == 200
    assert r2.json()["current_version"] == v1 + 1

    # Stale expected_version -> unified 409 envelope
    r_stale = client.post(
        "/api/requirements/SHOP-101/status",
        json={"status": "superseded", "expected_version": v1},
        headers={"X-Role": "admin"},
    )
    assert r_stale.status_code == 409
    env = r_stale.json()
    assert env["code"] == "OCC_CONFLICT"
    assert env["entity"] == "requirements"
    assert env["expected_version"] == v1
    assert env["actual_version"] == v1 + 1
    assert env["retryable"] is True

    # 2) Campaign PATCH OCC
    c_resp = client.post(
        "/api/campaigns",
        json={"name": "OCC Camp", "story_keys": ["SHOP-101"]},
        headers={"X-Role": "admin"},
    )
    assert c_resp.status_code == 200
    cid = c_resp.json()["id"]
    cv1 = c_resp.json()["version"]

    p1 = client.patch(
        f"/api/campaigns/{cid}",
        json={"name": "OCC Camp v2", "expected_version": cv1},
        headers={"X-Role": "admin"},
    )
    assert p1.status_code == 200
    assert p1.json()["current_version"] == cv1 + 1

    p_stale = client.patch(
        f"/api/campaigns/{cid}",
        json={"name": "OCC Camp stale", "expected_version": cv1},
        headers={"X-Role": "admin"},
    )
    assert p_stale.status_code == 409
    assert p_stale.json()["entity"] == "campaign_definitions"

    # Dashboard observability exposes concurrency metrics separately from release gates
    dash = client.get("/api/dashboard").json()
    assert dash["observability"]["concurrency"]["occ_conflicts"] >= 2


def test_lease_acquisition_contention_heartbeat_and_expiry_reclaim(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'leases.db'}")
    init_db(engine)

    with Session(engine) as session:
        camp = CampaignDefinition(name="Lease Camp", story_keys_json='["SHOP-101"]')
        session.add(camp)
        session.commit()
        session.refresh(camp)
        cid = camp.id

    assert acquire_lease(engine, "campaign_definitions", cid, "worker-a", ttl_seconds=30) is True
    # Concurrent acquisition by worker-b fails while lease is active
    assert acquire_lease(engine, "campaign_definitions", cid, "worker-b", ttl_seconds=30) is False
    # Heartbeat renewal by owner succeeds
    assert renew_lease(engine, "campaign_definitions", cid, "worker-a", ttl_seconds=60) is True

    # Simulate lease expiry -> worker-b reclaims it automatically
    expired_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    with Session(engine) as session:
        session.execute(
            text("UPDATE campaign_definitions SET lease_expires_at = :exp WHERE id = :id"),
            {"exp": expired_at, "id": cid},
        )
        session.commit()

    assert acquire_lease(engine, "campaign_definitions", cid, "worker-b", ttl_seconds=30) is True
    assert release_lease(engine, "campaign_definitions", cid, "worker-b") is True

    metrics = get_concurrency_metrics(engine)
    assert metrics["lease_contentions"] == 1
    assert metrics["leases_reclaimed"] == 1


def test_bootstrap_target_discovery_and_partial_failures(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)

    # Non-allowlisted target blocked with 400
    bad = client.post(
        "/api/environments/discover",
        json={"target_url": "https://evil.example.com"},
        headers={"X-Role": "admin"},
    )
    assert bad.status_code == 400

    # Local sandbox target discovers health, OpenAPI, and auth routes
    ok = client.post(
        "/api/environments/discover",
        json={"target_url": "http://localhost:8100"},
        headers={"X-Role": "admin"},
    )
    assert ok.status_code == 200
    data = ok.json()
    assert data["health_discovered"] is True
    assert data["openapi_url"] == "http://localhost:8100/openapi.json"
    assert "/api/auth/login" in data["auth_routes"]
    assert any(p["status"] == "discovered" for p in data["probe_results"])

    # Partial failure / timeout on external localhost target reports blocked/unknown cleanly
    class TimeoutClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, path: str):
            if path == "/health":
                return httpx.Response(200, request=httpx.Request("GET", path))
            raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(httpx, "Client", TimeoutClient)
    partial = client.post(
        "/api/environments/discover",
        json={"target_url": "http://localhost:9100", "timeout_s": 0.5},
        headers={"X-Role": "admin"},
    )
    assert partial.status_code == 200
    pdata = partial.json()
    assert pdata["health_discovered"] is True
    assert pdata["openapi_url"] is None
    assert any(p["status"] == "blocked" for p in pdata["probe_results"])


def test_rejection_tag_validation_learning_candidates_and_gated_promotion(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from packages.core.contracts import DefectDraft
    import packages.agents.graph as graph_mod

    monkeypatch.setattr(
        graph_mod,
        "cluster_and_draft_defects",
        lambda **kwargs: [
            DefectDraft(
                jira_key="SHOP-101",
                classification="product_bug",
                cluster_signature="promo-500",
                summary="Promo SAVE20 returns 500",
                repro_steps=["Apply SAVE20"],
                expected_behavior="200",
                actual_behavior="500",
                idempotency_key="def-learn-1",
            )
        ],
    )

    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)

    run_resp = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "target_url": "http://localhost:8100"},
        headers={"X-Role": "admin"},
    )
    assert run_resp.status_code == 200
    run_data = run_resp.json()
    run_id = run_data["run_id"]
    drafts = run_data.get("defect_drafts", [])
    assert drafts, "Expected at least one defect draft"
    idem = drafts[0]["idempotency_key"]

    # Invalid rejection_tag -> 400
    bad_tag = client.post(
        f"/api/pipeline/{run_id}/defects/{idem}/decide",
        json={"decision": "rejected", "rejection_tag": "made_up_tag", "rejection_reason": "nope"},
        headers={"X-Role": "admin"},
    )
    assert bad_tag.status_code == 400

    # 'other' without reason -> 400
    bad_other = client.post(
        f"/api/pipeline/{run_id}/defects/{idem}/decide",
        json={"decision": "rejected", "rejection_tag": "other"},
        headers={"X-Role": "admin"},
    )
    assert bad_other.status_code == 400

    # Valid rejection_tag persists learning candidate
    rej = client.post(
        f"/api/pipeline/{run_id}/defects/{idem}/decide",
        json={
            "decision": "rejected",
            "rejection_tag": "false_positive",
            "rejection_reason": "Coupon test asserted stale cart total",
            "actor_id": "qa-lead",
        },
        headers={"X-Role": "admin"},
    )
    assert rej.status_code == 200
    assert rej.json()["rejection_tag"] == "false_positive"

    cands = client.get("/api/learning/candidates", headers={"X-Role": "qa_sdet"}).json()
    assert len(cands) == 1
    cid = cands[0]["id"]
    assert "[false_positive]" in cands[0]["content"]
    assert cands[0]["promoted"] is False

    # Promotion requires manage_admin -> qa_sdet gets 403
    forbidden = client.post(
        f"/api/learning/candidates/{cid}/promote",
        json={"actor_id": "qa-sdet"},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert forbidden.status_code == 403

    # Admin promotes idempotently -> KNOWLEDGE_MAP.md written once
    p1 = client.post(
        f"/api/learning/candidates/{cid}/promote",
        json={"actor_id": "admin-user"},
        headers={"X-Role": "admin"},
    )
    p2 = client.post(
        f"/api/learning/candidates/{cid}/promote",
        json={"actor_id": "admin-user"},
        headers={"X-Role": "admin"},
    )
    assert p1.status_code == 200 and p2.status_code == 200
    assert p1.json()["promoted"] is True
    km = (tmp_path / "KNOWLEDGE_MAP.md").read_text(encoding="utf-8")
    assert km.count(f"candidate:{cid}") == 1


def test_defect_occ_blocks_side_effects_and_invalid_expected_version_returns_400(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from sqlmodel import select
    from packages.core.contracts import DefectDraft
    from packages.core.models import DecisionLogRow, MemoryEntry, SyncOutbox
    import packages.agents.graph as graph_mod

    monkeypatch.setattr(
        graph_mod,
        "cluster_and_draft_defects",
        lambda **kwargs: [
            DefectDraft(
                jira_key="SHOP-101",
                classification="product_bug",
                cluster_signature="occ-guard-500",
                summary="OCC guard test",
                repro_steps=["Step 1"],
                expected_behavior="200",
                actual_behavior="500",
                idempotency_key="def-occ-guard-1",
            )
        ],
    )

    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)

    # Non-integer expected_version -> 400 (never 500)
    bad_req = client.post(
        "/api/requirements/SHOP-101/status",
        json={"status": "ready", "expected_version": "not-an-int"},
        headers={"X-Actor-Role": "admin"},
    )
    assert bad_req.status_code == 400

    c_resp = client.post(
        "/api/campaigns",
        json={"name": "Bad Ver Camp", "story_keys": ["SHOP-101"]},
        headers={"X-Actor-Role": "admin"},
    )
    cid = c_resp.json()["id"]
    bad_camp = client.patch(
        f"/api/campaigns/{cid}",
        json={"name": "Updated", "expected_version": True},
        headers={"X-Actor-Role": "admin"},
    )
    assert bad_camp.status_code == 400

    run_data = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "target_url": "http://localhost:8100"},
        headers={"X-Actor-Role": "admin"},
    ).json()
    run_id = run_data["run_id"]

    # Stale expected_version on defect approval -> 409 and ZERO side effects
    stale = client.post(
        f"/api/pipeline/{run_id}/defects/def-occ-guard-1/decide",
        json={"decision": "approved", "expected_version": 999},
        headers={"X-Actor-Role": "admin"},
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "OCC_CONFLICT"

    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    with Session(engine) as session:
        assert session.exec(select(SyncOutbox)).all() == []
        assert session.exec(select(MemoryEntry)).all() == []
        assert session.exec(select(DecisionLogRow).where(DecisionLogRow.category == "defect_decision")).all() == []


def test_heal_decision_enforces_occ(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from types import SimpleNamespace
    import packages.agents.graph as graph_mod

    monkeypatch.setattr(
        graph_mod,
        "diagnose_and_propose_heal",
        lambda *args, **kwargs: [
            SimpleNamespace(
                model_dump=lambda: {
                    "test_id": "tc-heal-1",
                    "classification": "flake",
                    "quarantined": False,
                    "anti_weakening_passed": True,
                    "pr_diff": "--- a/t.py\n+++ b/t.py",
                    "rationale": "Update locator",
                }
            )
        ],
    )

    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)
    run_data = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "target_url": "http://localhost:8100"},
        headers={"X-Actor-Role": "admin"},
    ).json()
    run_id = run_data["run_id"]

    ok = client.post(
        f"/api/pipeline/{run_id}/heals/tc-heal-1/decide",
        json={"decision": "approved", "expected_version": 1},
        headers={"X-Actor-Role": "admin"},
    )
    assert ok.status_code == 200
    assert ok.json()["current_version"] == 2

    stale = client.post(
        f"/api/pipeline/{run_id}/heals/tc-heal-1/decide",
        json={"decision": "rejected", "rejection_tag": "weak_assertion", "expected_version": 1},
        headers={"X-Actor-Role": "admin"},
    )
    assert stale.status_code == 409
    assert stale.json()["entity"] == "heal_proposals"


def test_campaign_owner_migration_backfill_and_retryable_projection(tmp_path: Path) -> None:
    from packages.core.models import MemoryEntry
    from packages.core.planning_memory import promote_learning_candidate, record_learning_candidate

    # 1) Simulate legacy campaign_definitions table without campaign_owner column
    db_path = tmp_path / "legacy_camp.db"
    eng = get_engine(f"sqlite:///{db_path}")
    with Session(eng) as session:
        session.execute(
            text(
                "CREATE TABLE campaign_definitions ("
                "id TEXT PRIMARY KEY, name TEXT, campaign_type TEXT, story_keys_json TEXT, "
                "risk_scope TEXT, env_name TEXT, owner TEXT, created_at DATETIME, updated_at DATETIME)"
            )
        )
        session.execute(
            text(
                "INSERT INTO campaign_definitions (id, name, campaign_type, story_keys_json, risk_scope, env_name, owner) "
                "VALUES ('c1', 'Legacy', 'sprint_end', '[\"SHOP-101\"]', 'P0+P1', 'local-sandbox', 'alice-legacy')"
            )
        )
        session.commit()

    init_db(eng)
    with Session(eng) as session:
        row = session.execute(text("SELECT campaign_owner FROM campaign_definitions WHERE id = 'c1'")).one()
        assert row[0] == "alice-legacy"

    # 2) Projection retry when DB row already marked promoted=True
    cand = record_learning_candidate(
        eng,
        service_scope="SHOP-101",
        run_id="r1",
        jira_key="SHOP-101",
        rejection_tag="weak_assertion",
        rationale="Assert exact status code",
        actor_id="qa",
    )
    with Session(eng) as session:
        m = session.get(MemoryEntry, cand["id"])
        assert m is not None
        m.promoted = True
        session.add(m)
        session.commit()

    km_path = tmp_path / "KNOWLEDGE_MAP.md"
    promote_learning_candidate(eng, cand["id"], actor_id="admin", knowledge_map_path=km_path)
    assert km_path.exists()
    assert f"candidate:{cand['id']}" in km_path.read_text(encoding="utf-8")
