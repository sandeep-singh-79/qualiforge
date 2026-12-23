"""Hardening Step B verification: Full 5-tool MCP surface & LLMRouter invoke_skill_prompt."""
from __future__ import annotations

import json
import pytest

from packages.agents.llm_router import LLMRouter
from packages.cli.mcp_server import handle_request


def test_mcp_server_exposes_all_5_tools() -> None:
    resp = handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert resp
    names = {t["name"] for t in resp["result"]["tools"]}
    assert names == {"audit_invest", "build_risk_plan", "explore_site", "verify_5x5", "release_check"}

    plan_resp = handle_request(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "build_risk_plan", "arguments": {"jira_key": "SHOP-101"}}}
    )
    assert plan_resp
    plan_data = json.loads(plan_resp["result"]["content"][0]["text"])
    assert plan_data["jira_key"] == "SHOP-101"
    assert len(plan_data["items"]) >= 4


@pytest.mark.asyncio
async def test_llm_router_offline_fallback() -> None:
    router = LLMRouter()
    out = await router.invoke_skill_prompt("ambiguity_auditor", "# Skill", "Test payload", api_key=None)
    assert out["mode"] == "offline"
    assert out["content"] is None
