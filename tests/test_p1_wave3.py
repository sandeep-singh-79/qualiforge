"""Tests for P1 Wave 3: Live Connectors (GitHub/GitLab/Confluence/Notion/Xray/ReportPortal) & Hybrid AUT Explorer."""
from __future__ import annotations

from pathlib import Path
import httpx
import pytest

from apps.api.main import _load_sandbox_app
from packages.connectors.live_adapters import (
    LiveConfluenceAdapter,
    LiveGitHubAdapter,
    LiveGitLabAdapter,
    LiveNotionAdapter,
    LiveReportPortalAdapter,
    LiveXrayAdapter,
)
from packages.runners.explorer import explore_site


@pytest.mark.asyncio
async def test_live_connectors_wave3(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str]] = []

    class _FakeResp:
        def __init__(self, data: dict | list) -> None:
            self._data = data

        def raise_for_status(self) -> None:
            return None

        def json(self):
            return self._data

    async def _fake_post(self, url: str, **kwargs):
        calls.append(("POST", url))
        return _FakeResp({"id": "ext-123", "key": "XRAY-1"})

    async def _fake_get(self, url: str, **kwargs):
        calls.append(("GET", url))
        return _FakeResp([{"filename": "apps/api/main.py"}])

    monkeypatch.setattr(httpx.AsyncClient, "post", _fake_post)
    monkeypatch.setattr(httpx.AsyncClient, "get", _fake_get)

    gh = LiveGitHubAdapter("tok", "org/repo")
    assert await gh.list_pr_changed_files(12) == ["apps/api/main.py"]
    gl = LiveGitLabAdapter("https://gitlab.example.com", "tok", "42")
    assert await gl.post_mr_comment(7, "QA Passed") == "ext-123"
    conf = LiveConfluenceAdapter("https://conf.example.com", "qa@example.com", "tok")
    assert await conf.publish_page("SPACE", "Release v1.0", "<p>Go</p>") == "ext-123"
    notion = LiveNotionAdapter("ntn-tok")
    assert await notion.publish_page("parent-1", "Release v1.0", "Go") == "ext-123"
    xray = LiveXrayAdapter("https://xray.example.com", "tok")
    assert await xray.import_execution_results("XRAY-1", [{"testKey": "T-1", "status": "PASSED"}]) == "XRAY-1"
    rp = LiveReportPortalAdapter("https://rp.example.com", "tok", "proj")
    assert await rp.start_launch("nightly", 1700000000000) == "ext-123"
    assert len(calls) == 6


def test_hybrid_aut_code_and_live_exploration(tmp_path: Path) -> None:
    aut_dir = tmp_path / "aut_src"
    aut_dir.mkdir()
    (aut_dir / "Checkout.tsx").write_text(
        '<button data-testid="pay-now-btn" id="checkout-submit" onClick={() => fetch("/api/bookings")}>Pay</button>',
        encoding="utf-8",
    )
    report = explore_site("http://localhost:8100", fallback_app=_load_sandbox_app(), aut_code_root=aut_dir)
    ids = {e.get("id") for e in report.ui_elements}
    assert "pay-now-btn" in ids
    assert "checkout-submit" in ids
    assert "CODE -> /api/bookings" in report.ui_to_api_links


@pytest.mark.asyncio
async def test_wave3_runtime_factory_secrets_and_graph_aut_wiring(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from fastapi.testclient import TestClient
    from apps.api.main import create_api_app
    from packages.agents.graph import build_pipeline_graph
    from packages.connectors.factory import build_extended_connectors
    from packages.connectors.mock_adapters import MockJiraAdapter, MockTestManagementAdapter
    from packages.core.secrets import SecretStore

    # 1. SecretStore + settings API expose notion & reportportal
    store = SecretStore(tmp_path)
    store.set_integration_creds("notion", "https://api.notion.com", "ws", "ntn-123")
    store.set_integration_creds("reportportal", "https://rp.example.com", "proj", "rp-123")
    store.set_integration_creds("github", "https://api.github.com", "org/repo", "gh-123")
    store.set_integration_creds("gitlab", "https://gitlab.example.com", "42", "gl-123")
    store.set_integration_creds("xray", "https://xray.example.com", "xr", "xr-123")

    ext = build_extended_connectors(store)
    assert set(ext.keys()) == {"github", "gitlab", "notion", "xray", "reportportal"}

    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    tools = {
        item["tool"]
        for item in client.get("/api/settings/integrations", headers={"X-Actor-Role": "admin"}).json()
    }
    assert {"notion", "reportportal", "github", "gitlab", "xray"}.issubset(tools)

    # 2. build_pipeline_graph uses aut_code_root inside explore_node
    aut_dir = tmp_path / "aut_app"
    aut_dir.mkdir()
    (aut_dir / "Cart.tsx").write_text('<button data-testid="graph-aut-btn" id="cart-go">Go</button>', encoding="utf-8")
    graph = build_pipeline_graph(
        MockJiraAdapter(),
        MockTestManagementAdapter(),
        _load_sandbox_app(),
        checkpoint_db_path=tmp_path / "cp.db",
        artifact_root=tmp_path / "art",
        aut_code_root=aut_dir,
    )
    try:
        out = await graph.ainvoke(
            {"run_id": "aut-1", "jira_key": "SHOP-101", "target_url": "http://localhost:8100", "mode": "hitl"},
            config={"configurable": {"thread_id": "aut-1"}},
        )
    finally:
        await graph.checkpointer.conn.close()
    exp_ids = {e.get("id") for e in out["exploration_report"]["ui_elements"]}
    assert "graph-aut-btn" in exp_ids

    # 3. ChatOps endpoint dispatches PR reply through extended GitHub connector
    async def _fake_post(self, url: str, **kwargs):
        class _R:
            def raise_for_status(self) -> None:
                return None

            def json(self):
                return {"id": "gh-cmt-99"}

        return _R()

    monkeypatch.setattr(httpx.AsyncClient, "post", _fake_post)
    co = client.post("/api/chatops/webhook", json={"comment": "@qa-agent verify --ticket SHOP-101", "pr_number": 42})
    assert co.status_code == 200
    assert co.json()["pr_comment_id"] == "gh-cmt-99"
