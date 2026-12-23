"""Stdio MCP server exposing core qa-pipe STLC tools to all major agent harnesses."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from packages.agents.ambiguity import audit_story_invest
from packages.agents.planner import build_risk_test_plan
from packages.agents.release_readiness import evaluate_release_readiness
from packages.connectors import MockJiraAdapter
from packages.core.db import get_engine, init_db
from packages.runners.explorer import explore_site

TOOLS = [
    {
        "name": "audit_invest",
        "description": "Score a Jira story on INVEST (0-12) and return grounded PO clarification questions.",
        "inputSchema": {"type": "object", "properties": {"jira_key": {"type": "string"}}, "required": ["jira_key"]},
    },
    {
        "name": "build_risk_plan",
        "description": "Generate an ISTQB Risk-Based Test Plan (P0/P1/P2) for a Jira story.",
        "inputSchema": {"type": "object", "properties": {"jira_key": {"type": "string"}}, "required": ["jira_key"]},
    },
    {
        "name": "explore_site",
        "description": "Inspect allowlisted target_url UI controls and OpenAPI endpoints.",
        "inputSchema": {"type": "object", "properties": {"target_url": {"type": "string"}}, "required": ["target_url"]},
    },
    {
        "name": "verify_5x5",
        "description": "Run the Tier-1 mutation/5x5 verification eval gate.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "release_check",
        "description": "Evaluate Stage 5 Release Readiness Go/Conditional-Go/No-Go from pipeline.db.",
        "inputSchema": {"type": "object", "properties": {"version": {"type": "string"}}, "required": ["version"]},
    },
]


def _text_result(req_id: object, payload_json: str) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": payload_json}]}}


def handle_request(req: dict) -> dict | None:
    req_id = req.get("id")
    method = req.get("method", "")
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}, "serverInfo": {"name": "qa-pipe", "version": "0.1.0"}},
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = req.get("params", {})
        name = params.get("name", "")
        args = params.get("arguments", {})
        jira = MockJiraAdapter()

        if name == "audit_invest":
            issue = asyncio.run(jira.get_issue(args.get("jira_key", "SHOP-101")))
            delivered = asyncio.run(jira.list_delivered_issues(issue["project"]))
            return _text_result(req_id, audit_story_invest(issue, delivered).model_dump_json(indent=2))
        if name == "build_risk_plan":
            issue = asyncio.run(jira.get_issue(args.get("jira_key", "SHOP-101")))
            return _text_result(req_id, build_risk_test_plan([issue]).model_dump_json(indent=2))
        if name == "explore_site":
            return _text_result(req_id, explore_site(args["target_url"]).model_dump_json(indent=2))
        if name == "verify_5x5":
            from evals.run_mutation_eval import run_mutation_eval
            return _text_result(req_id, json.dumps(asyncio.run(run_mutation_eval()), indent=2))
        if name == "release_check":
            engine = get_engine("sqlite:///pipeline.db")
            init_db(engine)
            return _text_result(req_id, evaluate_release_readiness(engine, args.get("version", "v1.0")).model_dump_json(indent=2))

    if req_id is None:
        return None
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def serve_stdio() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        resp = handle_request(json.loads(line))
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
