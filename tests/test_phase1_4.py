"""Phase 1.4 verification: SecretStore, FastAPI endpoints, CLI/MCP, symlinks, and Tier-1 Mutation Eval."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.main import create_api_app
from evals.run_mutation_eval import run_mutation_eval
from packages.cli.main import link_harnesses
from packages.cli.mcp_server import handle_request
from packages.core.secrets import SecretStore


def test_secret_store_encryption_and_masking(tmp_path: Path) -> None:
    store = SecretStore(tmp_path)
    store.set_provider_key("anthropic", "sk-ant-secret-key-9999")
    assert "sk-ant-secret-key-9999" not in (tmp_path / "secrets.enc").read_bytes().decode("latin1")
    assert store.get_provider_key("anthropic") == "sk-ant-secret-key-9999"

    providers = {p["provider"]: p for p in store.list_masked_providers()}
    assert providers["anthropic"]["configured"] is True
    assert providers["anthropic"]["masked_key"] == "sk-a...9999"

    store.set_integration_creds("jira", "https://acme.atlassian.net", "qa@acme.com", "ATATT-secret-token-4321")
    integrations = {i["tool"]: i for i in store.list_masked_integrations()}
    assert integrations["jira"]["configured"] is True
    assert integrations["jira"]["masked_token"] == "ATAT...4321"
    assert "ATATT-secret-token-4321" not in (tmp_path / "secrets.enc").read_bytes().decode("latin1")


def test_fastapi_endpoints_and_circuit_breakers(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    assert client.get("/api/health").json() == {"status": "ok"}

    # Update circuit breakers via API
    put_res = client.put(
        "/api/settings/circuit-breakers",
        json={"max_cost_usd_per_run": 1.25, "max_tokens_per_run": 50000, "max_heal_attempts": 2},
        headers={"X-Actor-Role": "admin"},
    )
    assert put_res.status_code == 200
    assert client.get("/api/settings/circuit-breakers").json()["max_cost_usd_per_run"] == 1.25

    # Save & test provider key via API
    save_res = client.post(
        "/api/settings/providers",
        json={"provider": "openai", "api_key": "sk-proj-1234567890"},
        headers={"X-Actor-Role": "admin"},
    )
    assert save_res.status_code == 200
    test_res = client.post(
        "/api/settings/providers/test",
        json={"provider": "openai", "api_key": ""},
        headers={"X-Actor-Role": "admin"},
    )
    assert test_res.json()["ok"] is True

    # Save & test Jira integration credentials via API
    int_res = client.post(
        "/api/settings/integrations",
        json={"tool": "jira", "base_url": "https://acme.atlassian.net", "username": "qa@acme.com", "token": "ATATT-987654321"},
        headers={"X-Actor-Role": "admin"},
    )
    assert int_res.status_code == 200
    assert client.post("/api/settings/integrations/test", json={"tool": "jira"}, headers={"X-Actor-Role": "admin"}).json()["ok"] is True

    # Run pipeline for SHOP-101
    run_res = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "target_url": "http://localhost:8100"},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert run_res.status_code == 200
    assert run_res.json()["status"] == "completed"


def test_link_harnesses_creates_symlinks(tmp_path: Path) -> None:
    (tmp_path / "AGENTS.md").write_text("# Root", encoding="utf-8")
    (tmp_path / "skills").mkdir()
    created = link_harnesses(root=tmp_path)
    assert "CLAUDE.md" in created
    assert (tmp_path / "CLAUDE.md").is_symlink()
    assert (tmp_path / ".claude" / "skills").is_symlink()
    assert (tmp_path / ".agents" / "skills").is_symlink()


def test_mcp_server_tools() -> None:
    init_resp = handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp and init_resp["result"]["serverInfo"]["name"] == "qa-pipe"

    list_resp = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert list_resp and list_resp["result"]["tools"][0]["name"] == "audit_invest"

    call_resp = handle_request(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "audit_invest", "arguments": {"jira_key": "SHOP-102"}}}
    )
    assert call_resp
    payload = json.loads(call_resp["result"]["content"][0]["text"])
    assert payload["proceed_recommended"] is False


@pytest.mark.asyncio
async def test_tier1_mutation_eval_gate() -> None:
    report = await run_mutation_eval()
    assert report["clean_baseline_passed"] is True
    assert report["mutation_kill_rate"] >= 0.80
    assert report["gate_passed"] is True


def test_openapi_spec_analysis(tmp_path: Path) -> None:
    import importlib.util
    app_path = Path(__file__).resolve().parent.parent / "sandbox-target" / "app.py"
    spec = importlib.util.spec_from_file_location("sandbox_openapi_test", app_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)

    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    raw_openapi = mod.app.openapi()
    res = client.post("/api/specs/openapi/analyze", json={"raw_spec": raw_openapi})
    assert res.status_code == 200
    data = res.json()
    paths = {op["path"]: op for op in data["operations"]}
    assert "/api/cart/coupon" in paths
    assert "code" in paths["/api/cart/coupon"]["request_schema_fields"]
    assert paths["/api/cart/coupon"]["requires_auth"] is True
