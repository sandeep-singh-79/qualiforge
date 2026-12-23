"""Artifact Retention TTL Enforcement."""
from __future__ import annotations

from pathlib import Path
import shutil
import time
from typing import Any


def enforce_artifact_retention(
    artifact_root: Path,
    ttl_days: int = 30,
    now_ts: float | None = None,
) -> dict[str, Any]:
    """Delete run artifact directories older than ttl_days and report reclaimed bytes."""
    if ttl_days < 0:
        raise ValueError("ttl_days must be >= 0")
    if not artifact_root.exists():
        return {"deleted_dirs": [], "reclaimed_bytes": 0, "ttl_days": ttl_days}

    cutoff = (now_ts if now_ts is not None else time.time()) - (ttl_days * 86400)
    deleted: list[str] = []
    reclaimed = 0
    for child in sorted(artifact_root.iterdir()):
        if not child.is_dir():
            continue
        if child.stat().st_mtime <= cutoff:
            size = sum(f.stat().st_size for f in child.rglob("*") if f.is_file())
            shutil.rmtree(child)
            deleted.append(child.name)
            reclaimed += size
    return {"deleted_dirs": deleted, "reclaimed_bytes": reclaimed, "ttl_days": ttl_days}
