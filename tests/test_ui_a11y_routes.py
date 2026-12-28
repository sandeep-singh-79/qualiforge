"""Blocking axe-core and keyboard checks against the running classic (/) and IA (/v2) routes."""
from __future__ import annotations

from pathlib import Path

import pytest

from packages.core.contracts import UxDeepFlowResult, UxDeepViolation
from packages.nfr.ux_deep_worker import passes_ux_deep_gate
from tests.ui_runtime import require_ui_runtime

WEB_BASE = "http://127.0.0.1:3000"
AXE_JS = Path(__file__).resolve().parents[1] / "apps" / "web" / "node_modules" / "axe-core" / "axe.min.js"
AXE_TAGS = ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]
KEYBOARD_TAB_PRESSES = 8
VIEWPORT = "desktop-1280x800"


def _run_axe(page, route: str) -> list[UxDeepViolation]:
    assert AXE_JS.exists(), f"axe-core not installed at {AXE_JS}; run npm --prefix apps/web ci"
    page.add_script_tag(path=str(AXE_JS))
    raw = page.evaluate(
        """async (tags) => {
            const result = await window.axe.run(document, { runOnly: { type: 'tag', values: tags } });
            return result.violations.map((v) => ({
                id: v.id,
                impact: v.impact,
                help: v.help,
                selector: (v.nodes[0] && v.nodes[0].target.join(' ')) || '',
            }));
        }""",
        AXE_TAGS,
    )
    return [
        UxDeepViolation(
            rule_id=item["id"],
            # axe reports a null impact for some rules; treat them as moderate so they are visible but not blocking
            impact=item["impact"] or "moderate",
            flow=route,
            viewport=VIEWPORT,
            selector=item["selector"],
            summary=item["help"],
        )
        for item in raw
    ]


def _keyboard_focus_stops(page) -> list[bool]:
    """Tab through the page and record whether each stop is a visible focused element."""
    page.evaluate("() => document.activeElement && document.activeElement.blur()")
    stops: list[bool] = []
    for _ in range(KEYBOARD_TAB_PRESSES):
        page.keyboard.press("Tab")
        stops.append(
            page.evaluate(
                """() => {
                    const el = document.activeElement;
                    if (!el || el === document.body) return false;
                    const rect = el.getBoundingClientRect();
                    return rect.width > 0 && rect.height > 0;
                }"""
            )
        )
    return stops


@pytest.mark.parametrize("route", ["/", "/v2"])
def test_route_passes_axe_and_keyboard_gate(route: str) -> None:
    require_ui_runtime()

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"{WEB_BASE}{route}", wait_until="networkidle")
            violations = _run_axe(page, route)
            stops = _keyboard_focus_stops(page)
        finally:
            browser.close()

    visible_stops = sum(1 for ok in stops if ok)
    flow = UxDeepFlowResult(
        flow=route,
        viewport=VIEWPORT,
        keyboard_steps=visible_stops,
        focus_visible_passed=visible_stops == KEYBOARD_TAB_PRESSES,
        accessible_names_passed=not any(v.rule_id == "button-name" for v in violations),
        axe_violations=violations,
        passed=visible_stops == KEYBOARD_TAB_PRESSES,
    )
    gate_passed, critical_count, serious_count = passes_ux_deep_gate([flow])
    blocking = [v for v in violations if v.impact in {"critical", "serious"}]
    assert critical_count == 0 and serious_count == 0, (
        f"{route}: blocking axe violations: {[(v.rule_id, v.impact, v.selector) for v in blocking]}"
    )
    assert flow.focus_visible_passed, f"{route}: keyboard Tab stops without a visible focused element: {stops}"
    assert gate_passed, f"{route}: UX deep gate failed for keyboard/axe results"
