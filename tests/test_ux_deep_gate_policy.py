from __future__ import annotations

from packages.core.contracts import UxDeepFlowResult, UxDeepViolation
from packages.nfr.ux_deep_worker import passes_ux_deep_gate


def test_ux_deep_gate_passes_with_zero_critical_and_serious_and_keyboard_smoke() -> None:
    flow_results = [
        UxDeepFlowResult(
            flow="/",
            viewport="desktop-1280x800",
            keyboard_steps=3,
            focus_visible_passed=True,
            accessible_names_passed=True,
            axe_violations=[],
            passed=True,
        ),
        UxDeepFlowResult(
            flow="/v2",
            viewport="mobile-390x844",
            keyboard_steps=2,
            focus_visible_passed=True,
            accessible_names_passed=True,
            axe_violations=[],
            passed=True,
        ),
    ]
    passed, critical_count, serious_count = passes_ux_deep_gate(flow_results)
    assert passed is True
    assert critical_count == 0
    assert serious_count == 0


def test_ux_deep_gate_fails_when_serious_or_keyboard_smoke_missing() -> None:
    flow_results = [
        UxDeepFlowResult(
            flow="/",
            viewport="desktop-1280x800",
            keyboard_steps=0,
            focus_visible_passed=True,
            accessible_names_passed=True,
            axe_violations=[
                UxDeepViolation(
                    rule_id="color-contrast",
                    impact="serious",
                    flow="/",
                    viewport="desktop-1280x800",
                    selector="#cta",
                    summary="Insufficient contrast",
                )
            ],
            passed=False,
        )
    ]
    passed, critical_count, serious_count = passes_ux_deep_gate(flow_results)
    assert passed is False
    assert critical_count == 0
    assert serious_count == 1
