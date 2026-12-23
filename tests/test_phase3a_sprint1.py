"""Phase 3A Sprint 1 tests: Outbox idempotency/replay, LLM failover, skill guardrails, and blast-radius blocks."""
from __future__ import annotations

from pathlib import Path
import httpx
import pytest
from fastapi.testclient import TestClient

from packages.agents.llm_router import LLMRouter
from packages.agents.skill_loader import load_skill_registry
from packages.core.contracts import EnvironmentProfile
from packages.core.db import get_engine, init_db
from packages.core.environments import upsert_environment
from packages.core.outbox import (
    build_idempotency_key,
    enqueue_sync,
    flush_outbox,
    replay_dead_letter_outbox,
)
from packages.core.safety import TargetNotAllowedError, validate_mutation_target
from apps.api.main import create_api_app


# ---------------------------------------------------------------------------
# Item 28: External sync idempotency + approval queue hardening
# ---------------------------------------------------------------------------


def test_outbox_idempotency_semantic_dedup_external_id_and_replay(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'sprint1_outbox.db'}")
    init_db(engine)

    k1 = build_idempotency_key("jira", "create_defect", "SHOP-101", {"summary": "Bug A"})
    k2 = build_idempotency_key("jira", "create_defect", "SHOP-101", {"summary": "Bug A"})
    k3 = build_idempotency_key("jira", "create_defect", "SHOP-101", {"summary": "Bug B"})
    assert k1 == k2
    assert k1 != k3

    row1 = enqueue_sync(
        engine,
        k1,
        "jira",
        "create_defect",
        {"summary": "Bug A"},
        semantic_key="jira:create_defect:SHOP-101:sig1",
    )
    # Different idempotency_key but same semantic_key -> deduplicated to existing pending/sent row
    row2 = enqueue_sync(
        engine,
        "different-idem-key",
        "jira",
        "create_defect",
        {"summary": "Bug A"},
        semantic_key="jira:create_defect:SHOP-101:sig1",
    )
    assert row1.id == row2.id

    async def ok_sender(row) -> str:
        return "JIRA-9991"

    import asyncio

    results = asyncio.run(flush_outbox(engine, ok_sender))
    assert len(results) == 1
    assert results[0]["status"] == "sent"
    assert results[0]["external_id"] == "JIRA-9991"

    # Now enqueue a failing item until dead_letter, then replay it
    fail_key = build_idempotency_key("testrail", "push_case", "SHOP-102", {"title": "TC1"})
    enqueue_sync(engine, fail_key, "testrail", "push_case", {"title": "TC1"})

    async def failing_sender(row) -> str:
        raise RuntimeError("Upstream 503")

    for _ in range(5):
        asyncio.run(flush_outbox(engine, failing_sender, idempotency_key=fail_key))

    from sqlmodel import Session, select
    from packages.core.models import SyncOutbox

    with Session(engine) as session:
        dead = session.exec(select(SyncOutbox).where(SyncOutbox.idempotency_key == fail_key)).one()
        assert dead.status == "dead_letter"

    replayed = replay_dead_letter_outbox(engine, idempotency_key=fail_key)
    assert replayed == 1

    with Session(engine) as session:
        revived = session.exec(select(SyncOutbox).where(SyncOutbox.idempotency_key == fail_key)).one()
        assert revived.status == "pending"
        assert revived.attempts == 0


def test_admin_outbox_endpoints(tmp_path: Path) -> None:
    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)

    # Enqueue & dead-letter an item via DB directly
    from packages.core.db import get_engine

    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    key = build_idempotency_key("jira", "comment", "SHOP-101", {"body": "hi"})
    enqueue_sync(engine, key, "jira", "comment", {"body": "hi"}, semantic_key="sem:1")

    from sqlmodel import Session, select
    from packages.core.models import SyncOutbox

    with Session(engine) as session:
        row = session.exec(select(SyncOutbox).where(SyncOutbox.idempotency_key == key)).one()
        row.status = "dead_letter"
        row.attempts = 5
        session.add(row)
        session.commit()

    resp = client.get("/api/admin/outbox?status_filter=dead_letter", headers={"X-Role": "admin"})
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 1
    assert items[0]["idempotency_key"] == key
    assert items[0]["semantic_key"] == "sem:1"

    replay_resp = client.post(
        "/api/admin/outbox/replay",
        json={"idempotency_key": key},
        headers={"X-Role": "admin"},
    )
    assert replay_resp.status_code == 200
    assert replay_resp.json()["replayed_to_pending"] == 1


# ---------------------------------------------------------------------------
# Item 31: Model routing resiliency & fallback failover
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_llm_router_fallback_on_429(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cfg = tmp_path / "llm_routing.yaml"
    cfg.write_text(
        """
budgets:
  max_cost_usd_per_run: 1.0
  max_heal_attempts: 3
profiles:
  balanced:
    test_skill:
      primary_model: openai/gpt-4o-mini
      fallback_models:
        - openai/gpt-4o
      max_tokens_per_call: 512
""",
        encoding="utf-8",
    )
    router = LLMRouter(config_path=cfg)

    calls: list[str] = []

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url: str, headers: dict, json: dict):
            model = json["model"]
            calls.append(model)
            req = httpx.Request("POST", url)
            if model == "openai/gpt-4o-mini":
                return httpx.Response(429, request=req, json={"error": "rate_limit"})
            return httpx.Response(
                200,
                request=req,
                json={
                    "choices": [{"message": {"content": "ok-from-fallback"}}],
                    "usage": {"total_tokens": 120},
                },
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    result = await router.invoke_skill_prompt(
        "test_skill",
        "system prompt",
        "user payload",
        api_key="sk-test-key",
    )
    assert calls == ["openai/gpt-4o-mini", "openai/gpt-4o"]
    assert result["mode"] == "live"
    assert result["model"] == "openai/gpt-4o"
    assert result["content"] == "ok-from-fallback"
    assert result["fallback_used"] is True
    assert result["latency_ms"] >= 0.0


# ---------------------------------------------------------------------------
# Item 40: Skill governance & prompt hardening
# ---------------------------------------------------------------------------


def test_skill_governance_and_guardrails() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    guardrails = repo_root / "skills" / "_shared" / "GLOBAL_GUARDRAILS.md"
    assert guardrails.exists()
    text = guardrails.read_text(encoding="utf-8")
    assert "Source Integrity & No Unapproved Defaults" in text
    assert "<untrusted_data>" in text

    reg = load_skill_registry()
    assert len(reg) == 19

    for name in [
        "invest-ambiguity-auditor",
        "script-healer",
        "risk-based-planner",
        "triage-rca-clustering",
        "nfr-performance-k6",
        "context-recovery",
        "impact-analysis",
    ]:
        assert name in reg
        assert "GLOBAL_GUARDRAILS.md" in reg[name].body


# ---------------------------------------------------------------------------
# Item 30: Expanded blast-radius guardrails (is_prod)
# ---------------------------------------------------------------------------


def test_validate_mutation_target_blocks_prod() -> None:
    assert validate_mutation_target("http://localhost:8100", is_prod=False) == "http://localhost:8100"
    with pytest.raises(TargetNotAllowedError):
        validate_mutation_target("http://localhost:8100", is_prod=True)


def test_api_blocks_is_prod_environment_across_mutating_endpoints(tmp_path: Path) -> None:
    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)

    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    upsert_environment(
        engine,
        EnvironmentProfile(
            name="prod-locked",
            base_url="http://localhost:8100",
            is_prod=True,
        ),
    )

    # 1) /api/pipeline/run blocked with 403
    r_pipe = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "env_name": "prod-locked"},
        headers={"X-Role": "admin"},
    )
    assert r_pipe.status_code == 403
    assert "is_prod=True" in r_pipe.json()["detail"]

    # 2) /api/nfr/run blocked with 403
    r_nfr = client.post(
        "/api/nfr/run",
        json={"env_name": "prod-locked"},
        headers={"X-Role": "admin"},
    )
    assert r_nfr.status_code == 403
    assert "is_prod=True" in r_nfr.json()["detail"]

    # 3) /api/campaigns/{id}/run blocked with 403
    c_resp = client.post(
        "/api/campaigns",
        json={
            "name": "Prod Guard Campaign",
            "story_keys": ["SHOP-101"],
            "env_name": "prod-locked",
        },
        headers={"X-Role": "admin"},
    )
    assert c_resp.status_code == 200
    cid = c_resp.json()["id"]
    r_camp = client.post(f"/api/campaigns/{cid}/run", headers={"X-Role": "admin"})
    assert r_camp.status_code == 403
    assert "is_prod=True" in r_camp.json()["detail"]


# ---------------------------------------------------------------------------
# Codex Adversarial Review Fixes (Sprint 1 Follow-up)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_outbox_concurrent_flush_claims_atomically(tmp_path: Path) -> None:
    import asyncio

    engine = get_engine(f"sqlite:///{tmp_path / 'race.db'}")
    init_db(engine)
    key = build_idempotency_key("jira", "create_defect", "SHOP-200", {"s": "race"})
    enqueue_sync(engine, key, "jira", "create_defect", {"s": "race"})

    send_count = 0

    async def slow_sender(row) -> str:
        nonlocal send_count
        send_count += 1
        await asyncio.sleep(0.05)
        return "JIRA-RACE-1"

    r1, r2 = await asyncio.gather(flush_outbox(engine, slow_sender), flush_outbox(engine, slow_sender))
    assert send_count == 1
    assert len(r1) + len(r2) == 1


def test_decide_defect_flushes_only_matching_idempotency_key(tmp_path: Path) -> None:
    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)

    # Seed an unrelated pending outbox row before running pipeline + approving defect
    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    unrelated_key = "unrelated-pending-key"
    enqueue_sync(engine, unrelated_key, "jira", "comment", {"body": "keep-pending"})

    run_resp = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "target_url": "http://localhost:8100"},
        headers={"X-Role": "admin"},
    )
    assert run_resp.status_code == 200
    run_data = run_resp.json()
    run_id = run_data["run_id"]
    drafts = run_data.get("defect_drafts", [])
    if drafts:
        idem = drafts[0]["idempotency_key"]
        dec = client.post(
            f"/api/pipeline/{run_id}/defects/{idem}/decide",
            json={"decision": "approved", "actor_id": "qa-lead"},
            headers={"X-Role": "admin"},
        )
        assert dec.status_code == 200
        assert dec.json().get("external_bug_key")

    from sqlmodel import Session, select
    from packages.core.models import SyncOutbox

    with Session(engine) as session:
        unrelated = session.exec(select(SyncOutbox).where(SyncOutbox.idempotency_key == unrelated_key)).one()
        assert unrelated.status == "pending"


@pytest.mark.asyncio
async def test_live_jira_adapter_persists_idempotency_across_restart(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from packages.connectors.live_adapters import LiveJiraAdapter
    from packages.core.contracts import DefectDraft

    engine = get_engine(f"sqlite:///{tmp_path / 'jira_idem.db'}")
    init_db(engine)

    post_calls = 0

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url: str, json: dict):
            nonlocal post_calls
            post_calls += 1
            req = httpx.Request("POST", url)
            return httpx.Response(201, request=req, json={"key": "PROJ-777"})

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)

    draft = DefectDraft(
        jira_key="SHOP-101",
        classification="product_bug",
        cluster_signature="sig-1",
        summary="Checkout 500",
        repro_steps=["Click pay"],
        expected_behavior="200",
        actual_behavior="500",
        idempotency_key="defect-restart-safe-1",
    )

    a1 = LiveJiraAdapter("https://jira.example.com", "u", "t", engine=engine)
    k1 = await a1.create_defect(draft)
    assert k1 == "PROJ-777"
    assert post_calls == 1

    # Simulate process restart with a fresh adapter instance
    a2 = LiveJiraAdapter("https://jira.example.com", "u", "t", engine=engine)
    k2 = await a2.create_defect(draft)
    assert k2 == "PROJ-777"
    assert post_calls == 1


def test_campaign_import_results_is_deterministic_without_idempotency_key(tmp_path: Path) -> None:
    app = create_api_app(root_dir=tmp_path)
    client = TestClient(app)

    c_resp = client.post(
        "/api/campaigns",
        json={"name": "Import Idem", "story_keys": ["SHOP-101"], "env_name": "local-sandbox"},
        headers={"X-Role": "admin"},
    )
    assert c_resp.status_code == 200
    cid = c_resp.json()["id"]

    payload = {"results": [{"ac_id": "SHOP-101-AC-1", "status": "passed"}], "tm_provider": "testrail"}
    r1 = client.post(f"/api/campaigns/{cid}/import-results", json=payload, headers={"X-Role": "admin"})
    r2 = client.post(f"/api/campaigns/{cid}/import-results", json=payload, headers={"X-Role": "admin"})
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]
    runs = client.get(f"/api/campaigns/{cid}/runs").json()
    assert len(runs) == 1


@pytest.mark.asyncio
async def test_telemetry_carries_fallback_used_and_latency_ms(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from packages.core.contracts import SubagentAssignmentEvent, SubagentRunTrace

    cfg = tmp_path / "models.yaml"
    cfg.write_text(
        """
budgets:
  max_cost_usd_per_run: 1.0
  max_heal_attempts: 3
profiles:
  balanced:
    invest_auditor:
      primary_model: openai/gpt-4o-mini
      fallback_models:
        - openai/gpt-4o
      max_tokens_per_call: 512
""",
        encoding="utf-8",
    )
    router = LLMRouter(config_path=cfg)

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url: str, headers: dict, json: dict):
            req = httpx.Request("POST", url)
            if json["model"] == "openai/gpt-4o-mini":
                return httpx.Response(503, request=req)
            return httpx.Response(
                200,
                request=req,
                json={"choices": [{"message": {"content": '{"invest_score": 10}'}}], "usage": {"total_tokens": 50}},
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    parsed, usage = await router.invoke_json_skill_with_usage("invest_auditor", "body", "payload", api_key="sk-123")
    assert parsed == {"invest_score": 10}
    assert usage["fallback_used"] is True
    assert usage["latency_ms"] >= 0.0

    ev = SubagentAssignmentEvent(
        run_id="r1",
        skill_name="invest-ambiguity-auditor",
        execution="inline",
        status="completed",
        fallback_used=bool(usage["fallback_used"]),
        latency_ms=float(usage["latency_ms"]),
    )
    trace = SubagentRunTrace(
        run_id="r1",
        final_verdict="passed",
        events=[ev],
        fallback_count=1,
        total_latency_ms=float(usage["latency_ms"]),
    )
    assert trace.fallback_count == 1
    assert trace.total_latency_ms >= 0.0


@pytest.mark.asyncio
async def test_outbox_recovers_stale_processing_rows(tmp_path: Path) -> None:
    from datetime import datetime, timedelta, timezone
    from sqlmodel import Session, select
    from packages.core.models import SyncOutbox

    engine = get_engine(f"sqlite:///{tmp_path / 'stale.db'}")
    init_db(engine)

    enqueue_sync(engine, "stale-key-1", "jira", "create_defect", {"s": "stale"})
    with Session(engine) as session:
        row = session.exec(select(SyncOutbox).where(SyncOutbox.idempotency_key == "stale-key-1")).one()
        row.status = "processing"
        row.processing_started_at = datetime.now(timezone.utc) - timedelta(seconds=600)
        session.add(row)
        session.commit()

    async def ok_sender(r) -> str:
        return "JIRA-RECOVERED-1"

    res = await flush_outbox(engine, ok_sender, stale_after_seconds=300)
    assert len(res) == 1
    assert res[0]["status"] == "sent"
    assert res[0]["external_id"] == "JIRA-RECOVERED-1"


def test_connector_idempotency_is_provider_scoped_composite_key(tmp_path: Path) -> None:
    from packages.core.outbox import get_connector_external_id, save_connector_external_id

    engine = get_engine(f"sqlite:///{tmp_path / 'comp_idem.db'}")
    init_db(engine)

    save_connector_external_id(engine, "jira", "shared-key-1", "JIRA-111")
    save_connector_external_id(engine, "testrail", "shared-key-1", "TR-222")

    assert get_connector_external_id(engine, "jira", "shared-key-1") == "JIRA-111"
    assert get_connector_external_id(engine, "testrail", "shared-key-1") == "TR-222"
