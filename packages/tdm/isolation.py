"""Per-run SQLite DB snapshot isolation & tenant namespacing for TDM."""
from __future__ import annotations

import shutil
from pathlib import Path


def provision_isolated_db(seed_db_path: Path, run_id: str, work_dir: Path) -> Path:
    """Copy a seeded SQLite snapshot for an isolated run/worker (<5ms)."""
    if not seed_db_path.exists():
        raise FileNotFoundError(f"Seed DB not found: {seed_db_path}")
    target_dir = work_dir / "tdm_runs"
    target_dir.mkdir(parents=True, exist_ok=True)
    isolated_path = target_dir / f"{run_id}.db"
    shutil.copy2(seed_db_path, isolated_path)
    return isolated_path


def cleanup_isolated_db(isolated_path: Path) -> None:
    if isolated_path.exists():
        isolated_path.unlink()


def isolated_tenant_namespace(run_id: str, worker_idx: int = 0) -> str:
    return f"tenant_{run_id}_w{worker_idx}"
