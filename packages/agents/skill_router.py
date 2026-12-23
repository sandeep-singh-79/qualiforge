"""Skill-to-Subagent Router registries: least-privilege tools, schemas, model tiers, and prompt assembly."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable

import httpx
from pydantic import BaseModel

from packages.agents.llm_router import LLMRouter
from packages.agents.skill_loader import LoadedSkill
from packages.core.contracts import (
    AmbiguityReport,
    ArtifactRef,
    DefectDraft,
    NfrSuiteReport,
    QAWorkerReport,
    RiskTestPlan,
    SubagentTask,
    UsabilityUxDeepReport,
)
from packages.core.safety import scrub_secrets, validate_target_url, wrap_untrusted_data

MAX_READ_LINES = 120
MAX_READ_BYTES = 8192
BLOCKED_PATH_TOKENS = (".env", "secrets.enc", "secret_store", "circuit_breakers.json")


class UndeclaredToolError(PermissionError):
    """Raised when a forked subagent attempts to invoke a tool not declared in SKILL.md."""


def _make_bounded_reader(allowed_read_paths: set[Path] | None = None) -> Callable[..., str]:
    def _bounded_read_file(path: str, start_line: int = 1, end_line: int = MAX_READ_LINES) -> str:
        lower = path.lower()
        if any(tok in lower for tok in BLOCKED_PATH_TOKENS):
            raise PermissionError(f"Access denied to sensitive path: {path}")
        p = Path(path).resolve()
        if allowed_read_paths is not None:
            if p not in allowed_read_paths:
                raise PermissionError(
                    f"Read path '{path}' is outside task input_artifacts pointer scope."
                )
        if not p.exists():
            raise FileNotFoundError(f"Artifact or file not found: {path}")
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        s = max(1, start_line) - 1
        e = min(len(lines), s + MAX_READ_LINES, max(s + 1, end_line))
        chunk = "\n".join(lines[s:e])
        if len(chunk.encode("utf-8")) > MAX_READ_BYTES:
            chunk = chunk.encode("utf-8")[:MAX_READ_BYTES].decode("utf-8", errors="ignore")
        return scrub_secrets(chunk)

    return _bounded_read_file


async def _allowlisted_http_get(url: str) -> dict[str, Any]:
    validate_target_url(url)
    async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
        resp = await client.get(url)
    return {"status_code": resp.status_code, "body": scrub_secrets(resp.text[:4096])}


def _artifact_writer(allowed_prefixes: tuple[str, ...]) -> Callable[[str, str], ArtifactRef]:
    allowed_roots = tuple(Path(pref).resolve() for pref in allowed_prefixes)

    def _write(path: str, content: str) -> ArtifactRef:
        raw_parts = Path(path).parts
        if ".." in raw_parts or Path(path).is_absolute():
            raise PermissionError(f"Path traversal or absolute path not allowed: '{path}'")
        resolved = Path(path).resolve()
        if not any(resolved.is_relative_to(root) for root in allowed_roots):
            raise PermissionError(f"Write path '{path}' outside allowed scope {allowed_prefixes}")
        resolved.parent.mkdir(parents=True, exist_ok=True)
        clean = scrub_secrets(content)
        resolved.write_text(clean, encoding="utf-8")
        digest = hashlib.sha256(clean.encode("utf-8")).hexdigest()[:12]
        return ArtifactRef(
            artifact_id=f"art-{digest}",
            kind=resolved.suffix.lstrip(".") or "text",
            path=str(path),
            sha256=digest,
            one_line_summary=f"Wrote {len(clean)} bytes to {path}",
        )

    return _write


BASE_TOOL_REGISTRY: dict[str, Callable[..., Any]] = {
    "read_file": _make_bounded_reader(None),
    "http_allowlisted": _allowlisted_http_get,
    "write_file(artifacts/*)": _artifact_writer(("artifacts/",)),
    "write_file(generated/*, tests/*)": _artifact_writer(("generated/", "tests/")),
    "edit_file(generated/*, tests/*)": _artifact_writer(("generated/", "tests/")),
    "rg": lambda pattern: {"pattern": pattern, "status": "ok"},
    "git_diff_readonly": lambda: {"status": "ok"},
    "traceability_read": lambda: {"status": "ok"},
    "jira_readonly": lambda: {"status": "ok"},
    "reporters": lambda: {"status": "ok"},
    "importers": lambda: {"status": "ok"},
    "validate_anti_weakening": lambda code: {"valid": "waitForTimeout" not in code and "assert True" not in code},
    "pytest": lambda: {"status": "ok"},
    "tsc": lambda: {"status": "ok"},
    "npx_playwright": lambda: {"status": "ok"},
    "ego-browser": lambda: {"status": "ok"},
    "defect_draft_create": lambda draft: draft,
    "memory_fts_write_sanitized": lambda text: scrub_secrets(text),
}

SCHEMA_REGISTRY: dict[str, type[BaseModel]] = {
    "QAWorkerReport": QAWorkerReport,
    "AmbiguityReport": AmbiguityReport,
    "RiskTestPlan": RiskTestPlan,
    "DefectDraft": DefectDraft,
    "NfrSuiteReport": NfrSuiteReport,
    "UsabilityUxDeepReport": UsabilityUxDeepReport,
}

MODEL_TIER_ROUTES: dict[str, str] = {
    "fast": "triage_rca",
    "reasoning": "risk_planner",
}


def resolve_scoped_tools(
    declared_tools: list[str],
    allowed_read_paths: set[Path] | None = None,
) -> dict[str, Callable[..., Any]]:
    """Bind ONLY the tools declared in SKILL.md frontmatter, scoping read_file to handoff artifacts."""
    scoped: dict[str, Callable[..., Any]] = {}
    for tool_name in declared_tools:
        if tool_name == "read_file" and allowed_read_paths is not None:
            scoped["read_file"] = _make_bounded_reader(allowed_read_paths)
        elif tool_name in BASE_TOOL_REGISTRY:
            scoped[tool_name] = BASE_TOOL_REGISTRY[tool_name]
    return scoped


def invoke_scoped_tool(scoped_tools: dict[str, Callable[..., Any]], tool_name: str, *args: Any, **kwargs: Any) -> Any:
    if tool_name not in scoped_tools:
        raise UndeclaredToolError(f"Tool '{tool_name}' is not permitted by this skill's allowed-tools frontmatter.")
    return scoped_tools[tool_name](*args, **kwargs)


def resolve_model_for_tier(router: LLMRouter, tier: str) -> dict[str, Any]:
    skill_key = MODEL_TIER_ROUTES.get(tier, "triage_rca")
    return router.get_skill_route(skill_key)


def assemble_subagent_prompt(skill: LoadedSkill, task: SubagentTask) -> tuple[str, str]:
    """Assemble 3-layer prompt: (1) SKILL.md system prompt, (2) SubagentTask envelope, (3) untrusted delimiters."""
    system_prompt = skill.body
    wrapped_untrusted = {
        k: wrap_untrusted_data(k, v) for k, v in task.untrusted_context.items()
    }
    envelope = {
        "objective": task.objective,
        "jira_key": task.jira_key,
        "env_name": task.env_name,
        "target_url": task.target_url,
        "input_artifacts": [a.model_dump() for a in task.input_artifacts],
        "steering_constraints": task.steering_constraints,
        "untrusted_context": wrapped_untrusted,
        "output_contract": task.output_contract,
    }
    user_prompt = json.dumps(envelope, indent=2)
    return system_prompt, user_prompt
