"""Deterministic write-blocked shadow replay classification."""
from __future__ import annotations

from typing import Any


_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _as_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def classify_shadow_replay(shadow_requests: list[dict[str, Any]]) -> dict[str, Any]:
    diffs: list[dict[str, Any]] = []
    blocked_mutations = 0

    for idx, item in enumerate(shadow_requests):
        method = str(item.get("method", "GET")).upper()
        path = str(item.get("path", "/"))
        expected_status = _as_int(item.get("expected_status"))
        observed_status = _as_int(item.get("observed_status"))
        dom_diff_pct = _as_float(item.get("dom_diff_pct"), default=0.0)
        payload_changed = bool(item.get("payload_changed", False))

        if method in _MUTATING_METHODS:
            blocked_mutations += 1
            diffs.append(
                {
                    "index": idx,
                    "classification": "MUTATION_BLOCKED",
                    "method": method,
                    "path": path,
                    "reason": f"Mutating method '{method}' is blocked in shadow mode.",
                }
            )
            continue

        if expected_status is not None and observed_status is not None and expected_status != observed_status:
            diffs.append(
                {
                    "index": idx,
                    "classification": "STATUS_DIFF",
                    "method": method,
                    "path": path,
                    "expected_status": expected_status,
                    "observed_status": observed_status,
                }
            )
        if payload_changed:
            diffs.append(
                {
                    "index": idx,
                    "classification": "PAYLOAD_DIFF",
                    "method": method,
                    "path": path,
                }
            )
        if dom_diff_pct > 0.0:
            diffs.append(
                {
                    "index": idx,
                    "classification": "DOM_DIFF",
                    "method": method,
                    "path": path,
                    "dom_diff_pct": round(dom_diff_pct, 4),
                }
            )

    classification = "SHADOW_DIFF" if diffs else "SHADOW_MATCH"
    return {
        "classification": classification,
        "blocked_mutations": blocked_mutations,
        "diff_count": len(diffs),
        "diffs": diffs,
    }
