"""Deterministic anti-weakening & deep-checkpoint validator for generated tests."""
from __future__ import annotations

import ast
import re

BANNED_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bwaitForTimeout\s*\("), "Banned fixed wait: waitForTimeout()"),
    (re.compile(r"\btime\.sleep\s*\("), "Banned fixed sleep: time.sleep()"),
    (re.compile(r"\btest\.skip\s*\("), "Banned silent skip: test.skip()"),
    (re.compile(r"\btest\.fail\s*\("), "Banned silent fail: test.fail()"),
    (re.compile(r"@pytest\.mark\.skip\b"), "Banned silent skip: @pytest.mark.skip"),
    (re.compile(r"\.first\s*\("), "Banned unverified .first() locator"),
    (re.compile(r"expect\s*\(\s*true\s*\)\s*\.toBe\s*\(\s*true\s*\)", re.IGNORECASE), "Banned tautological expect(true).toBe(true)"),
]


def _check_python_deep_assertions(code: str) -> list[str]:
    """Ensure Python tests have real, non-trivial body/state checkpoints beyond status==200."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [f"Python syntax error: {exc}"]

    asserts = [node for node in ast.walk(tree) if isinstance(node, ast.Assert)]
    if not asserts:
        return ["Test contains zero assertions"]

    trivial_only = True
    has_payload_or_state_check = False

    for node in asserts:
        src = ast.unparse(node.test)
        # Reject tautologies like `assert True` or `assert 1 == 1`
        if src in {"True", "1 == 1", "not False"}:
            return [f"Banned tautological assertion: assert {src}"]
        if not src.endswith("is not None"):
            trivial_only = False
        # Check for deep payload/state/negative-contract/SQL assertions
        if any(tok in src for tok in (".json()", "detail", "total_cents", "owner", "422", "409", "401", "404", "len(", "row[", "rows", "fetchone", "fetchall")):
            has_payload_or_state_check = True

    issues: list[str] = []
    if trivial_only:
        issues.append("Assertions only check `is not None` without validating values")
    if not has_payload_or_state_check:
        issues.append("Shallow test: missing deep checkpoint (response JSON, state change, or negative contract)")
    return issues


def validate_test_code(code: str) -> list[str]:
    """Return list of anti-weakening & shallow-assertion violations; empty list means valid."""
    violations: list[str] = []
    for pattern, message in BANNED_PATTERNS:
        if pattern.search(code):
            violations.append(message)

    if "def test_" in code:
        violations.extend(_check_python_deep_assertions(code))
    elif "expect(" not in code:
        violations.append("Test contains zero assertions (assert / expect)")
    return violations
