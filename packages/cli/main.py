"""qa-pipe CLI: run, eval, link-harnesses, and mcp."""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import sys
from pathlib import Path
from uuid import uuid4

from packages.agents.generator import GenerationPayloadError
from packages.agents.graph import (
    build_pipeline_graph,
    expand_impacted_symbols,
    is_proposal_impacted,
)
from packages.connectors import MockJiraAdapter, MockTestManagementAdapter
from packages.core.contracts import DefectDraft, ExecutionResult
from packages.runners.reporters import write_junit_xml, write_sarif_report

ROOT_DIR = Path(__file__).resolve().parent.parent.parent


def link_harnesses(root: Path | None = None) -> list[str]:
    """Create gitignored symlinks for Claude, Codex, Cursor, OpenCode, Antigravity, etc."""
    base = root or ROOT_DIR
    mappings = [
        (base / "AGENTS.md", base / "CLAUDE.md"),
        (base / "skills", base / ".claude" / "skills"),
        (base / "skills", base / ".agents" / "skills"),
        (base / "AGENTS.md", base / ".cursor" / "rules" / "agents.mdc"),
    ]
    created: list[str] = []
    for target, link_path in mappings:
        link_path.parent.mkdir(parents=True, exist_ok=True)
        if link_path.is_symlink() or link_path.exists():
            if link_path.is_symlink():
                link_path.unlink()
            else:
                continue
        rel_target = os.path.relpath(target, start=link_path.parent)
        link_path.symlink_to(rel_target)
        created.append(str(link_path.relative_to(base)))
    return created


def _load_sandbox():
    app_path = ROOT_DIR / "sandbox-target" / "app.py"
    spec = importlib.util.spec_from_file_location("sandbox_cli_app", app_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod.app


async def _cmd_run(ticket: str, target_url: str) -> int:
    jira = MockJiraAdapter()
    tm = MockTestManagementAdapter()
    app = _load_sandbox()
    run_id = f"cli-{uuid4().hex[:8]}"
    graph = build_pipeline_graph(jira, tm, app, checkpoint_db_path=ROOT_DIR / "checkpoints.db", artifact_root=ROOT_DIR / "artifacts")
    try:
        out = await graph.ainvoke(
            {"run_id": run_id, "jira_key": ticket, "target_url": target_url, "mode": "hitl"},
            config={"configurable": {"thread_id": run_id}},
        )
    except GenerationPayloadError as exc:
        print(json.dumps({"run_id": run_id, "status": "invalid_generation_payload", "error": str(exc)}, indent=2))
        return 1
    finally:
        await graph.checkpointer.conn.close()
    print(json.dumps({"run_id": run_id, "status": out["status"], "defects": len(out.get("defect_drafts", []))}, indent=2))
    if out["status"] == "needs_po_clarification":
        return 2
    return 1 if out.get("defect_drafts") else 0


def cli(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="qa-pipe", description="Agentic QA Pipeline CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Run the QA pipeline for a Jira ticket")
    p_run.add_argument("--ticket", required=True)
    p_run.add_argument("--target-url", default="http://localhost:8100")

    p_ci = sub.add_parser("ci", help="Run headless CI mode and emit JUnit XML + SARIF")
    p_ci.add_argument("--ticket", required=True)
    p_ci.add_argument("--target-url", default="http://localhost:8100")
    p_ci.add_argument("--output-dir", default="artifacts/ci")
    p_ci.add_argument("--pr", action="store_true", help="Enable PR impact mode and emit pr_summary.json/md")
    p_ci.add_argument("--changed-files", default="", help="Comma-separated changed files for PR impact selection")

    p_rel = sub.add_parser("release-check", help="Evaluate Stage 5 Release Readiness Go/No-Go")
    p_rel.add_argument("--version", default="v1.0")

    sub.add_parser("eval", help="Run Tier-1 golden-set & mutation eval suite")
    sub.add_parser("link-harnesses", help="Create zero-duplication symlinks for major agent harnesses")
    sub.add_parser("mcp", help="Start stdio MCP server")

    args = parser.parse_args(argv)
    if args.command == "link-harnesses":
        created = link_harnesses()
        print(json.dumps({"linked": created}, indent=2))
    elif args.command == "run":
        sys.exit(asyncio.run(_cmd_run(args.ticket, args.target_url)))
    elif args.command == "ci":
        async def _cmd_ci() -> int:
            jira = MockJiraAdapter()
            tm = MockTestManagementAdapter()
            app = _load_sandbox()
            run_id = f"ci-{uuid4().hex[:8]}"
            changed = [f.strip() for f in args.changed_files.split(",") if f.strip()]
            graph = build_pipeline_graph(jira, tm, app, checkpoint_db_path=ROOT_DIR / "checkpoints.db", artifact_root=ROOT_DIR / "artifacts")
            try:
                out = await graph.ainvoke(
                    {"run_id": run_id, "jira_key": args.ticket, "target_url": args.target_url, "mode": "hitl", "changed_files": changed},
                    config={"configurable": {"thread_id": run_id}},
                )
            except GenerationPayloadError as exc:
                raise SystemExit(f"Invalid generation payload: {exc}") from exc
            finally:
                await graph.checkpointer.conn.close()
            out_dir = Path(args.output_dir)
            exec_res = [ExecutionResult.model_validate(r) for r in out.get("execution_results", [])]
            drafts = [DefectDraft.model_validate(d) for d in out.get("defect_drafts", [])]
            write_junit_xml(exec_res, out_dir / "junit.xml")
            write_sarif_report(drafts, out_dir / "results.sarif")
            if args.pr:
                proposals = out.get("proposals", [])
                tier1_p0 = [p["ac_id"] for p in proposals if p.get("priority") == "P0"]
                impacted_symbols = expand_impacted_symbols(changed, repo_root=ROOT_DIR)
                tier2_impacted = [
                    p["ac_id"]
                    for p in proposals
                    if p.get("priority") != "P0"
                    and is_proposal_impacted(
                        p,
                        changed,
                        repo_root=ROOT_DIR,
                        precomputed_symbols=impacted_symbols,
                    )
                ]
                pr_summary = {
                    "run_id": run_id,
                    "ticket": args.ticket,
                    "target_url": args.target_url,
                    "changed_files": changed,
                    "tier1_p0_smoke": tier1_p0,
                    "tier2_impacted": tier2_impacted,
                    "executed_suites": len(exec_res),
                    "defects": len(drafts),
                    "artifacts": {
                        "junit": str(out_dir / "junit.xml"),
                        "sarif": str(out_dir / "results.sarif"),
                    },
                }
                (out_dir / "pr_summary.json").write_text(json.dumps(pr_summary, indent=2), encoding="utf-8")
                (out_dir / "pr_summary.md").write_text(
                    "\n".join(
                        [
                            f"## QA PR Impact Summary — `{args.ticket}` (`{run_id}`)",
                            f"- **Tier 1 P0 Smoke:** {', '.join(tier1_p0) or 'None'}",
                            f"- **Tier 2 Impacted:** {', '.join(tier2_impacted) or 'None'}",
                            f"- **Executed Suites:** {len(exec_res)} | **Defect Drafts:** {len(drafts)}",
                            f"- **Artifacts:** `{out_dir / 'junit.xml'}`, `{out_dir / 'results.sarif'}`",
                        ]
                    )
                    + "\n",
                    encoding="utf-8",
                )
            if out["status"] == "needs_po_clarification":
                return 2
            return 1 if drafts else 0

        sys.exit(asyncio.run(_cmd_ci()))
    elif args.command == "eval":
        from evals.run_mutation_eval import main as eval_main
        sys.exit(asyncio.run(eval_main()))
    elif args.command == "release-check":
        from packages.agents.release_readiness import evaluate_release_readiness
        from packages.core.db import get_engine, init_db
        engine = get_engine(f"sqlite:///{ROOT_DIR / 'pipeline.db'}")
        init_db(engine)
        report = evaluate_release_readiness(engine, args.version, artifact_dir=ROOT_DIR / "artifacts")
        print(report.model_dump_json(indent=2))
        sys.exit(0 if report.decision in ("Go", "Conditional-Go") else 1)
    elif args.command == "mcp":
        from packages.cli.mcp_server import serve_stdio
        serve_stdio()


if __name__ == "__main__":
    cli()
