"""Progressive-disclosure loader & registry for openai/skills-compliant bundles."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
import yaml

from packages.core.contracts import SkillMetadata

SKILLS_ROOT = Path(__file__).resolve().parent.parent.parent / "skills"


@dataclass(frozen=True)
class LoadedSkill:
    name: str
    description: str
    body: str
    prompt_hash: str
    path: Path
    metadata: SkillMetadata


def _parse_skill_file(skill_md: Path) -> LoadedSkill:
    raw = skill_md.read_text(encoding="utf-8")
    if raw.startswith("---"):
        _, fm_str, body = raw.split("---", 2)
        meta = yaml.safe_load(fm_str) or {}
    else:
        meta, body = {}, raw

    raw_tools = meta.get("allowed-tools") or meta.get("tools") or []
    if isinstance(raw_tools, str):
        tools = [t.strip() for t in raw_tools.split(",") if t.strip()]
    else:
        tools = [str(t).strip() for t in raw_tools if str(t).strip()]

    nested_meta = meta.get("metadata") or {}
    skill_meta = SkillMetadata(
        name=str(meta.get("name", skill_md.parent.name)),
        description=str(meta.get("description", "")).strip(),
        execution=meta.get("execution", "inline"),
        model_tier=meta.get("model_tier", "fast"),
        max_turns=int(meta.get("max_turns", 6)),
        tools=tools,
        output_schema=meta.get("output_schema"),
        can_handoff_to=list(meta.get("can_handoff_to") or []),
        stage=str(nested_meta.get("stage", "general")),
    )
    prompt_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    return LoadedSkill(
        name=skill_meta.name,
        description=skill_meta.description,
        body=body.strip(),
        prompt_hash=prompt_hash,
        path=skill_md,
        metadata=skill_meta,
    )


def load_skill(skill_name: str) -> LoadedSkill:
    return _parse_skill_file(SKILLS_ROOT / skill_name / "SKILL.md")


def load_skill_registry(skills_dir: Path | None = None) -> dict[str, LoadedSkill]:
    """Scan skills/*/SKILL.md and return full registry keyed by skill name."""
    root = skills_dir or SKILLS_ROOT
    registry: dict[str, LoadedSkill] = {}
    if not root.exists():
        return registry
    for skill_md in sorted(root.glob("*/SKILL.md")):
        loaded = _parse_skill_file(skill_md)
        registry[loaded.name] = loaded
    return registry


def list_skill_summaries(
    stage: str | None = None,
    skills_dir: Path | None = None,
) -> list[dict[str, str]]:
    """Return lightweight (name, description, execution, model_tier) summaries for progressive discovery."""
    reg = load_skill_registry(skills_dir)
    out: list[dict[str, str]] = []
    for skill in reg.values():
        if stage and skill.metadata.stage != stage:
            continue
        out.append(
            {
                "name": skill.name,
                "description": skill.description,
                "execution": skill.metadata.execution,
                "model_tier": skill.metadata.model_tier,
                "stage": skill.metadata.stage,
            }
        )
    return out
