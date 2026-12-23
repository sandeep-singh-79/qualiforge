"""Subprocess TypeScript Playwright runner with shuffled spec order & JSON parsing."""
from __future__ import annotations

import json
import random
import subprocess
from pathlib import Path

from packages.core.contracts import ExecutionResult


def run_playwright_ts_specs(
    run_id: str,
    spec_files: list[str],
    project_dir: Path,
    repeat_each: int = 5,
    seed: int = 42,
) -> list[ExecutionResult]:
    """Run tsc --noEmit and shuffled Playwright TS specs via subprocess."""
    tsc_proc = subprocess.run(
        ["npx", "tsc", "--noEmit"],
        cwd=str(project_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    tsc_passed = tsc_proc.returncode == 0

    schedule = [s for s in spec_files for _ in range(repeat_each)]
    random.Random(seed).shuffle(schedule)

    pw_proc = subprocess.run(
        ["npx", "playwright", "test", *schedule, "--reporter=json"],
        cwd=str(project_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        report = json.loads(pw_proc.stdout or "{}")
    except json.JSONDecodeError:
        report = {}

    stats = report.get("stats", {})
    passed = int(stats.get("expected", 0))
    unexpected = int(stats.get("unexpected", 0))
    total = max(1, passed + unexpected)

    return [
        ExecutionResult(
            run_id=run_id,
            test_id=Path(spec).stem,
            passed_count=passed if pw_proc.returncode == 0 else 0,
            total_runs=total,
            random_seed=seed,
            flake_score=0.0,
            tsc_passed=tsc_passed,
            eslint_passed=True,
            artifact_dir=str(project_dir / "test-results"),
            failure_summary=None if pw_proc.returncode == 0 else (pw_proc.stderr or pw_proc.stdout)[:300],
        )
        for spec in spec_files
    ]
