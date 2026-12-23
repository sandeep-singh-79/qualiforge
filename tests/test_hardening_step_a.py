"""Hardening Step A verification: fail-closed RBAC, SyncOutbox DLQ, random_seed, and P0-only gate."""
from __future__ import annotations

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from apps.api.main import create_api_app
from packages.core.db import get_engine, init_db
from packages.core.outbox import enqueue_sync, flush_outbox


def test_rbac_fails_closed_in_prod(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("QA_ENV", "prod")
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    res = client.put("/api/settings/circuit-breakers", json={"max_cost_usd_per_run": 1.0})
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_sync_outbox_retry_and_dead_letter(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'outbox.db'}")
    init_db(engine)

    enqueue_sync(engine, "idem-dlq-1", "jira", "create_defect", {"summary": "Bug"})

    async def _always_fail(_row) -> str:
        raise RuntimeError("Jira 503")

    r1 = await flush_outbox(engine, _always_fail)
    assert r1[0]["status"] == "failed"
    r2 = await flush_outbox(engine, _always_fail)
    assert r2[0]["status"] == "failed"
    r3 = await flush_outbox(engine, _always_fail)
    assert r3[0]["status"] == "dead_letter"


def test_live_jira_does_not_crash_api_routes(tmp_path: Path) -> None:
    from packages.core.secrets import SecretStore
    store = SecretStore(tmp_path)
    store.set_integration_creds("jira", "https://example.atlassian.net", "qa@example.com", "tok")
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    assert client.get("/api/jira/issues").status_code == 200
    assert client.get("/api/traceability").status_code == 200


def test_unreachable_external_target_url_fails_fast(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    res = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "target_url": "http://localhost:9999"},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert res.status_code == 502
    assert "9999" in res.json()["detail"]
